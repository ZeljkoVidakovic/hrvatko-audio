"""Application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from hrvatko import __app_name__, __version__
from hrvatko.ui.main_window import MainWindow
from hrvatko.ui.styles import apply_dark_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Hrvatko")
    apply_dark_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()
