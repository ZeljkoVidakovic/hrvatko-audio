import os
import subprocess
import sys
import textwrap
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko.binaries import BinaryStatus


MISSING_BINARIES = BinaryStatus(ytdlp=None, ffmpeg=None)


def _qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


class HeadlessStartupTests(unittest.TestCase):
    def test_offscreen_missing_binaries_do_not_open_modal_warning(self):
        from PySide6.QtWidgets import QMessageBox

        from hrvatko.ui.main_window import MainWindow, ui_is_headless

        app = _qt_app()
        self.assertTrue(ui_is_headless())
        with (
            patch("hrvatko.ui.main_window.check_binaries", return_value=MISSING_BINARIES),
            patch.object(QMessageBox, "warning") as warning,
        ):
            window = MainWindow()
            window._startup_binary_check()
            warning.assert_not_called()
            self.assertFalse(window.banner.isHidden())
            window.close()
            app.processEvents()

    def test_visible_interactive_window_still_warns_when_binaries_are_missing(self):
        from PySide6.QtWidgets import QMessageBox

        from hrvatko.ui.main_window import MainWindow

        app = _qt_app()
        with (
            patch("hrvatko.ui.main_window.check_binaries", return_value=MISSING_BINARIES),
            patch("hrvatko.ui.main_window.ui_is_headless", return_value=False),
            patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Ok) as warning,
        ):
            window = MainWindow()
            window.show()
            app.processEvents()
            self.assertTrue(window.isVisible())
            window._startup_binary_check()
            warning.assert_called_once()
            window.close()
            app.processEvents()

    def test_headless_startup_skips_automatic_release_check(self):
        from hrvatko.ui.main_window import MainWindow

        app = _qt_app()
        with patch("hrvatko.ui.main_window.check_binaries", return_value=MISSING_BINARIES):
            window = MainWindow()
            with patch.object(window, "_check_release") as check_release:
                window._startup_release_check()
                check_release.assert_not_called()
            window.close()
            app.processEvents()

    def test_visible_interactive_window_still_runs_automatic_release_check(self):
        from hrvatko.ui.main_window import MainWindow

        app = _qt_app()
        with (
            patch("hrvatko.ui.main_window.check_binaries", return_value=MISSING_BINARIES),
            patch("hrvatko.ui.main_window.ui_is_headless", return_value=False),
        ):
            window = MainWindow()
            window.show()
            app.processEvents()
            with patch.object(window, "_check_release") as check_release:
                window._startup_release_check()
                check_release.assert_called_once_with(manual=False)
            window.close()
            app.processEvents()

    def test_offscreen_mainwindow_with_missing_binaries_exits_promptly(self):
        script = textwrap.dedent(
            """
            import os
            import sys
            import time
            from unittest.mock import patch

            os.environ["QT_QPA_PLATFORM"] = "offscreen"

            from PySide6.QtWidgets import QApplication
            from hrvatko.binaries import BinaryStatus
            from hrvatko.ui.main_window import MainWindow

            missing = BinaryStatus(ytdlp=None, ffmpeg=None)
            app = QApplication.instance() or QApplication([])
            with patch("hrvatko.ui.main_window.check_binaries", return_value=missing):
                window = MainWindow()
                deadline = time.time() + 1.6
                while time.time() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                window.close()
                app.processEvents()
            print("headless-mainwindow-ok", flush=True)
            """
        )
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["PYTHONPATH"] = os.pathsep.join(
            [os.getcwd(), env.get("PYTHONPATH", "")]
        ).rstrip(os.pathsep)
        started = time.time()
        try:
            completed = subprocess.run(
                [sys.executable, "-c", script],
                cwd=os.getcwd(),
                env=env,
                capture_output=True,
                text=True,
                timeout=8,
            )
        except subprocess.TimeoutExpired as exc:
            self.fail(f"Headless MainWindow hung with missing binaries: {exc}")
        elapsed = time.time() - started
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)
        self.assertIn("headless-mainwindow-ok", completed.stdout)
        self.assertLess(elapsed, 8)


if __name__ == "__main__":
    unittest.main()
