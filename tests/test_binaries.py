import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hrvatko.binaries import app_search_dirs, resolve_binary, resolve_ytdlp, ytdlp_command


class FrozenLookupTests(unittest.TestCase):
    def test_search_dirs_include_exe_folder_and_meipass(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            exe = root / "HrvatkoMP3Downloader.exe"
            exe.write_text("", encoding="utf-8")
            bundle = root / "_internal"
            bundle.mkdir()
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "executable", str(exe)),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
            ):
                dirs = [path.resolve() for path in app_search_dirs()]
            self.assertIn(root.resolve(), dirs)
            self.assertIn(bundle.resolve(), dirs)

    def test_configured_settings_path_wins(self):
        with tempfile.TemporaryDirectory() as raw:
            chosen = Path(raw) / "custom-yt-dlp.exe"
            chosen.write_text("", encoding="utf-8")
            found = resolve_binary(str(chosen), ("yt-dlp.exe",))
            self.assertEqual(found, str(chosen))

    def test_frozen_app_does_not_relaunch_itself_as_python(self):
        with (
            patch("hrvatko.binaries.resolve_binary", return_value=None),
            patch.object(sys, "frozen", True, create=True),
            patch("hrvatko.binaries.subprocess.run") as run,
        ):
            self.assertIsNone(resolve_ytdlp())
            run.assert_not_called()

    def test_frozen_ytdlp_command_rejects_python_module_fallback(self):
        with patch.object(sys, "frozen", True, create=True):
            with self.assertRaises(RuntimeError):
                ytdlp_command(f"{sys.executable} -m yt_dlp")


if __name__ == "__main__":
    unittest.main()
