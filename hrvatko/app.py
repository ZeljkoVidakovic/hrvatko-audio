"""Application entry point."""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from hrvatko import __app_name__, __version__
from hrvatko.config import load_config
from hrvatko.i18n import set_language
from hrvatko.resources import app_icon_file
from hrvatko.ui.main_window import MainWindow
from hrvatko.ui.styles import apply_dark_theme


def main() -> int:
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    set_language(str(load_config().get("language", "en")))
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Hrvatko")
    icon_path = app_icon_file()
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_dark_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()
