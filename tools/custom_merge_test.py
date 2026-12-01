"""离线检查定制合并；不读取用户配置，不调用音频、模型或网络服务。"""
from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parent.parent


def load_source(name):
    path = ROOT / "valotalk" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"custom_test_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CustomMergeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "valotalk" / "config.py"
        cls.config_tree = ast.parse(path.read_text(encoding="utf-8"))
        # 排除模块级 CONFIG 初始化；仅用临时配置验证真实 Config 读写。
        body = [node for node in cls.config_tree.body
                if not (isinstance(node, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == "CONFIG"
                                for t in node.targets))]
        cls.config_ns = {"__file__": str(path)}
        exec(compile(ast.Module(body=body, type_ignores=[]), str(path), "exec"),
             cls.config_ns)
        cls.callouts = load_source("callouts")
        cls.audio_filter = load_source("audio_filter")
        cls.team_filter = load_source("team_filter")
        app_path = ROOT / "valotalk" / "app.py"
        tree = ast.parse(app_path.read_text(encoding="utf-8"))
        nodes = [node for node in tree.body
                 if (isinstance(node, ast.FunctionDef) and node.name == "_split_calls")
                 or (isinstance(node, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "_SPLIT_SEP"
                             for t in node.targets))]
        cls.app_ns = {"re": re}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(app_path), "exec"),
             cls.app_ns)
        app_node = next(node for node in tree.body
                        if isinstance(node, ast.ClassDef) and node.name == "App")
        methods = [node for node in app_node.body if isinstance(node, ast.FunctionDef)
                   and node.name in ("_transcribe", "_boot_bg")]
        # 只载入待测方法，避免 import App 引发模块级用户配置初始化。
        app_class = ast.ClassDef(name="App", bases=[], keywords=[], body=methods,
                                 decorator_list=[])
        app_module = ast.fix_missing_locations(ast.Module(body=[
            ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
            app_class], type_ignores=[]))
        app_globals = {"time": time, "VOICE_LINES": {}}
        exec(compile(app_module, str(app_path), "exec"), app_globals)
        cls.app_class = app_globals["App"]

    def test_no_duplicate_config_keys(self):
        for node in ast.walk(self.config_tree):
            if isinstance(node, ast.Dict):
                keys = [key.value for key in node.keys
                        if isinstance(key, ast.Constant) and isinstance(key.value, str)]
                self.assertEqual(len(keys), len(set(keys)), keys)

    def test_complete_audio_and_ui_defaults(self):
        defaults = self.config_ns["DEFAULTS"]
        self.assertTrue({"game_output_device", "mic_device", "tts_output_device",
                         "capture_samplerate", "block_ms", "vad", "game_process"}
                        <= defaults["audio"].keys())
        self.assertEqual(defaults["audio"]["vad"]["silence_ms"], 420)
        self.assertIs(defaults["ui"]["hide_on_start"], False)
        self.assertIs(defaults["translate"]["copy_to_clipboard"], True)
        self.assertNotIn("copy_to_clipboard", defaults["ocr"])

    def test_old_config_preserved_and_new_fields_added(self):
        old = {"audio": {"mic_device": "custom mic", "vad": {"silence_ms": 720}},
               "asr": {"cloud_fallback": True}, "custom_local_field": "keep"}
        with tempfile.TemporaryDirectory(prefix="valotalk-merge-") as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(old), encoding="utf-8")
            cfg = self.config_ns["Config"](path)
            self.assertEqual(cfg.get("audio.mic_device"), "custom mic")
            self.assertEqual(cfg.get("audio.vad.silence_ms"), 720)
            self.assertEqual(cfg.get("audio.game_process"), "")
            self.assertEqual(cfg.get("audio.capture_samplerate"), 48000)
            self.assertIs(cfg.get("asr.cloud_fallback"), True)
            self.assertEqual(cfg.get("custom_local_field"), "keep")
            self.assertEqual(cfg.get("hotkeys.ptt_clip"), "f7")
            self.assertEqual(cfg.get("hotkeys.review_subtitles"), "f6")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), old)
            cfg.save()
            self.assertEqual(self.config_ns["Config"](path).all, cfg.all)

    def test_callout_correction_and_non_game_text(self):
        corrected, changes = self.callouts.fix("Watch flak.")
        self.assertIn("flank", corrected.lower())
        self.assertTrue(changes)
        for text in ("i love you", "Stick it.", "Eco round.", "it took a long time to finish"):
            self.assertEqual(self.callouts.fix(text)[0], text)

    def test_short_subtitle_split(self):
        split = self.app_ns["_split_calls"]
        self.assertEqual(split("B大两个，转A"), "B大两个\n转A")
        for text in ("", "B大两个\n转A", "这是一个比较长的正常句子，不应该把它切成多个字幕段落。", "一，二，三，四"):
            self.assertEqual(split(text), text)

    def test_team_voice_and_unavailable_process_filter(self):
        teammate = self.team_filter.is_teammate_voice
        self.assertFalse(teammate("Spike planted"))
        self.assertFalse(teammate("Watch this!"))
        self.assertTrue(teammate("Two B main"))
        self.assertTrue(teammate("Watch flank"))
        self.assertTrue(teammate("Spike down"))
        # 未配置进程名时必须保留队友语音，不接触 COM 音频会话。
        gate = self.audio_filter.ProcessAudioFilter(lambda key, default=None: default)
        self.assertTrue(gate.is_game_active())

    def make_cloud_app(self, fallback):
        app = self.app_class.__new__(self.app_class)
        app._get = lambda key, default=None: {"asr.cloud_fallback": fallback}.get(key, default)
        app._use_cloud_asr = Mock(return_value=True)
        app.asr_cloud = Mock(last_error="test cloud failure", last_corrections=[])
        app.asr_cloud.transcribe.return_value = ""
        app.asr = Mock(loaded=False, last_language="en", last_corrections=[])
        app.asr.transcribe.return_value = "Two B main"
        app._reload_asr = Mock(return_value=True)
        app.log = Mock()
        return app

    def test_cloud_empty_without_fallback_never_loads_local(self):
        app = self.make_cloud_app(False)
        job = SimpleNamespace(pcm=object(), asr_backend="", detected_lang="")
        self.assertEqual(app._transcribe(job, "en"), "")
        app.asr_cloud.transcribe.assert_called_once_with(job.pcm, "en")
        app._reload_asr.assert_not_called()
        app.asr.transcribe.assert_not_called()

    def test_cloud_explicit_fallback_uses_local(self):
        app = self.make_cloud_app(True)
        job = SimpleNamespace(pcm=object(), asr_backend="", detected_lang="")
        self.assertEqual(app._transcribe(job, "en"), "Two B main")
        app._reload_asr.assert_called_once_with()
        app.asr.transcribe.assert_called_once_with(job.pcm, "en")
        self.assertEqual(job.asr_backend, "local")

    def test_cloud_boot_never_loads_local_model(self):
        app = self.make_cloud_app(False)
        app._start_capture = Mock()
        app.tts = Mock()
        app._ui_state = Mock()
        app._boot_bg()
        app.asr_cloud.warmup.assert_called_once_with()
        app.asr.ensure_loaded.assert_not_called()
        app._start_capture.assert_called_once_with()


if __name__ == "__main__":
    unittest.main(verbosity=2)
