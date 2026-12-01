"""Offline regression checks for custom-build update protection."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from valotalk import updater


class CustomUpdaterTests(unittest.TestCase):
    def test_apply_preserves_local_source_and_download(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "valotalk" / "app.py"
            target.parent.mkdir()
            target.write_text("LOCAL CUSTOM", encoding="utf-8")
            staging = root / "staging"
            downloaded = staging / "valotalk" / "app.py"
            downloaded.parent.mkdir(parents=True)
            downloaded.write_text("UPSTREAM", encoding="utf-8")
            with patch.object(updater, "ROOT", root):
                instance = updater.Updater(lambda key, default=None: default)
                self.assertFalse(instance.apply(staging))
                self.assertIn("本地定制版", instance.last_error)
                self.assertEqual(target.read_text(encoding="utf-8"), "LOCAL CUSTOM")
                self.assertEqual(downloaded.read_text(encoding="utf-8"), "UPSTREAM")
                self.assertFalse((root / "cache").exists())

    def test_download_can_still_stage_source_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(updater, "ROOT", Path(folder)):
                instance = updater.Updater(lambda key, default=None: default)

                def stage_source(info, progress):
                    (instance._staging / "upstream.txt").write_text("SOURCE", encoding="utf-8")
                    return True

                with patch.object(instance, "_download_zip", side_effect=stage_source):
                    result = instance.download(updater.UpdateInfo("3.3.5"))
                self.assertEqual(result, instance._staging)
                self.assertEqual((result / "upstream.txt").read_text(encoding="utf-8"), "SOURCE")

    def test_manifest_includes_new_modules_and_resources(self):
        for path in ("valotalk/audio_filter.py", "valotalk/callouts.py", "valotalk/team_filter.py",
                     "valotalk/assets/thanks.csv", "valotalk/assets/thanks.json"):
            self.assertIn(path, updater.UPDATE_FILES)

    def test_dialog_download_never_applies_or_restarts(self):
        from valotalk.update_ui import UpdateDialog
        dialog = UpdateDialog.__new__(UpdateDialog)
        dialog.info = updater.UpdateInfo("3.3.5")
        dialog.updater = Mock()
        dialog.updater.download.return_value = Path("downloaded-source")
        dialog.on_applied = Mock()
        dialog.log = Mock()
        dialog._worker()
        self.assertEqual(dialog._state, "done")
        self.assertEqual(dialog._staging, Path("downloaded-source"))
        dialog.updater.apply.assert_not_called()
        dialog.on_applied.assert_not_called()
        for name in ("prog", "prog_lbl", "btn_now", "btn_later", "txt", "top"):
            setattr(dialog, name, Mock())
        dialog._set_hint = Mock()
        dialog._downloaded()
        dialog.btn_now.set_text.assert_called_once_with("关闭")
        dialog.btn_now.set_command.assert_called_once_with(dialog.top.destroy)
        dialog.on_applied.assert_not_called()


if __name__ == "__main__":
    unittest.main()
