"""Application entry point."""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from hrvatko import __app_name__, __version__
from hrvatko.config import load_config
from hrvatko.i18n import set_language
from hrvatko.resources import app_icon_file, app_logo_file
from hrvatko.ui.main_window import MainWindow
from hrvatko.ui.styles import apply_dark_theme
from hrvatko.winicon import apply_native_window_icon

APP_USER_MODEL_ID = "Hrvatko.MP3Downloader.0.3"


def set_windows_app_id() -> None:
    """Give the packaged Windows process a stable taskbar identity."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


def load_app_icon() -> QIcon:
    icon = QIcon()
    ico = app_icon_file()
    png = app_logo_file()
    if ico.is_file():
        icon.addFile(str(ico))
    if png.is_file() and png != ico:
        icon.addFile(str(png))
    return icon


def main() -> int:
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    set_windows_app_id()
    set_language(str(load_config().get("language", "en")))
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Hrvatko")
    icon = load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    apply_dark_theme(app)
    window = MainWindow()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    apply_native_window_icon(window, app_icon_file())
    return app.exec()
