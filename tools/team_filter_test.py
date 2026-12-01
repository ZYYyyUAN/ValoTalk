"""v3.3.6-beta 过滤接线与当前规则的离线测试；不调用API、UI或音频。"""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parent.parent


class TeamFilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "valotalk" / "team_filter.py"
        spec = importlib.util.spec_from_file_location("tested_team_filter", path)
        cls.team_filter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.team_filter)
        path = ROOT / "valotalk" / "app.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        app = next(node for node in tree.body
                   if isinstance(node, ast.ClassDef) and node.name == "App")
        method = next(node for node in app.body
                      if isinstance(node, ast.FunctionDef) and node.name == "_dispatch")
        subset = ast.fix_missing_locations(ast.Module(body=[
            ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
            ast.ClassDef(name="App", bases=[], keywords=[], body=[method], decorator_list=[])
        ], type_ignores=[]))
        cls.app_globals = {"is_teammate_voice": cls.team_filter.is_teammate_voice}
        exec(compile(subset, str(path), "exec"), cls.app_globals)
        cls.app_type = cls.app_globals["App"]

    def setUp(self):
        self.timeline = []
        self.rule = Mock(side_effect=self.check_team)
        self.app_globals["is_teammate_voice"] = self.rule
        self.app = self.app_type.__new__(self.app_type)
        self.app.flags = {"team": True, "me": True, "chat": True}
        self.app.audio_filter = Mock()
        self.app.audio_filter.is_game_active.side_effect = lambda: self.step("process", True)
        self.app.translator = Mock()
        self.app.translator.translate.side_effect = lambda *args: self.step("translate", "B大两个")
        self.app._overlay = Mock(side_effect=lambda *args: self.step("overlay", None))
        self.app.log = Mock()
        self.settings = {}
        self.app._get = lambda key, default=None: self.settings.get(key, default)

    def step(self, label, value):
        self.timeline.append(label)
        return value

    def check_team(self, text):
        return self.step("team_rule", self.team_filter.is_teammate_voice(text))

    def dispatch(self, text, kind="teammates"):
        self.app._dispatch(SimpleNamespace(kind=kind, text=text,
                                           detected_lang="en", asr_backend="cloud"))

    def test_typical_teammate_calls_allowed(self):
        for text in ("Two B main", "Rotate!", "Low!", "Nice!", "Back!", "Watch flank",
                     "I'm going in", "B大两个，转A", "他们在B"):
            with self.subTest(text=text):
                self.assertTrue(self.team_filter.is_teammate_voice(text))

    def test_known_agent_lines_rejected(self):
        for text in ("Spike planted", "Watch this!", "I am the hunter", "Scatter!",
                     "jokes over you are dead", "回合胜利"):
            with self.subTest(text=text):
                self.assertFalse(self.team_filter.is_teammate_voice(text))

    def test_current_strict_policy_rejects_unlisted_and_ambiguous_calls(self):
        # 记录上游当前边界，不代表这些真实队友说法应当被过滤。
        for text in ("", "unknown utterance", "Heal me", "He is behind you",
                     "Need backup", "Good job", "ありがとう", "Сзади"):
            with self.subTest(text=text):
                self.assertFalse(self.team_filter.is_teammate_voice(text))

    def test_process_then_rule_then_translation_then_overlay(self):
        self.dispatch("Two B main")
        self.assertEqual(self.timeline, ["process", "team_rule", "translate", "overlay"])
        self.app.translator.translate.assert_called_once_with("Two B main", "en", "zh-CN")
        self.app._overlay.assert_called_once_with("队友", "B大两个", "Two B main")

    def test_disabled_teammates_skip_all_processing(self):
        self.app.flags["team"] = False
        self.dispatch("Two B main")
        self.assertEqual(self.timeline, [])
        self.rule.assert_not_called()
        self.app.translator.translate.assert_not_called()

    def test_inactive_process_skips_rule_and_translation(self):
        self.app.audio_filter.is_game_active.side_effect = lambda: self.step("process", False)
        self.dispatch("Two B main")
        self.assertEqual(self.timeline, ["process"])
        self.rule.assert_not_called()
        self.app.translator.translate.assert_not_called()

    def test_rejected_text_never_calls_translator(self):
        for text in ("Spike planted", "unknown utterance", "He is behind you"):
            with self.subTest(text=text):
                self.dispatch(text)
        self.app.translator.translate.assert_not_called()
        self.app._overlay.assert_not_called()

    def test_llm_skip_exact_and_prefix_suppress_overlay(self):
        for result in ("[SKIP]", "[SKIP] B大两个", "SKIP: game dialogue", "跳过"):
            with self.subTest(result=result):
                self.app.translator.translate.side_effect = None
                self.app.translator.translate.return_value = result
                self.dispatch("Two B main")
        self.assertEqual(self.app.translator.translate.call_count, 4)
        self.app._overlay.assert_not_called()

    def test_llm_skip_switch_does_not_disable_team_rule(self):
        self.settings["ocr.skip_game_audio"] = False
        self.dispatch("He is behind you")
        self.app.translator.translate.assert_not_called()

    def test_llm_skip_switch_can_allow_marker_to_be_displayed(self):
        self.settings["ocr.skip_game_audio"] = False
        self.app.translator.translate.side_effect = None
        self.app.translator.translate.return_value = "[SKIP] B大两个"
        self.dispatch("Two B main")
        self.app._overlay.assert_called_once_with("队友", "[SKIP] B大两个", "Two B main")

    def test_chat_text_does_not_use_team_or_process_rule(self):
        self.dispatch("hello", kind="chat")
        self.rule.assert_not_called()
        self.app.audio_filter.is_game_active.assert_not_called()
        self.app.translator.translate.assert_called_once_with("hello", "en", "zh-CN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
