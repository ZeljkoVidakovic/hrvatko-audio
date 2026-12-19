"""Dark Fusion palette and stylesheet for Hrvatko MP3 Downloader."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


ACCENT = "#d7263d"
ACCENT_HOVER = "#ef3b52"
BG = "#101218"
PANEL = "#181b24"
PANEL_ALT = "#1f2430"
BORDER = "#2c3344"
TEXT = "#e8eaef"
MUTED = "#9aa3b5"
OK = "#3ecf8e"
WARN = "#e6b84d"
ERR = "#ff6b7a"
INFO = "#6cb6ff"


STYLESHEET = f"""
QMainWindow, QDialog, QWidget {{
    background: {BG};
    color: {TEXT};
    font-family: "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QLabel#titleLabel {{
    font-size: 22px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#subtitleLabel {{
    color: {MUTED};
    font-size: 12px;
}}
QLabel#mutedLabel {{
    color: {MUTED};
}}
QFrame#card {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#headerLinks {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#headerLinks QLabel {{
    background: transparent;
}}
QFrame#banner {{
    background: #3a1d24;
    border: 1px solid #7a3040;
    border-radius: 8px;
}}
QPlainTextEdit, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: {ACCENT};
}}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {ACCENT};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {PANEL_ALT};
    color: {TEXT};
    selection-background-color: {ACCENT};
}}
QPushButton {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
}}
QPushButton:hover {{
    border-color: #4a5570;
    background: #262c3b;
}}
QPushButton:disabled {{
    color: #6b7384;
    background: #161922;
    border-color: {BORDER};
}}
QPushButton#primaryButton {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: white;
}}
QPushButton#primaryButton:hover {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton#dangerButton {{
    background: #3a1d24;
    border-color: #7a3040;
    color: #ffd0d6;
}}
QPushButton#primaryButton:disabled,
QPushButton#dangerButton:disabled {{
    color: #6b7384;
    background: #161922;
    border-color: {BORDER};
}}
QHeaderView::section {{
    background: {PANEL_ALT};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 8px;
    font-weight: 600;
}}
QTableWidget {{
    background: {PANEL};
    alternate-background-color: #151924;
    gridline-color: {BORDER};
    border: 1px solid {BORDER};
    border-radius: 8px;
    selection-background-color: #2a3144;
}}
QTableWidget::item {{
    padding: 4px;
}}
QProgressBar {{
    background: #12151d;
    border: 1px solid {BORDER};
    border-radius: 5px;
    text-align: center;
    color: {TEXT};
    height: 16px;
}}
QProgressBar::chunk {{
    background: {ACCENT};
    border-radius: 4px;
}}
QProgressBar#overallBar::chunk {{
    background: #3ecf8e;
}}
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {BORDER};
    border-radius: 3px;
    background: {PANEL_ALT};
}}
QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}
QScrollBar:vertical {{
    background: {BG};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #3a4256;
    border-radius: 5px;
    min-height: 24px;
}}
QSplitter::handle {{
    background: {BORDER};
    height: 2px;
}}
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 8px;
    top: -1px;
    background: {PANEL};
}}
QTabBar::close-button {{
    image: none;
    subcontrol-position: right;
    margin: 4px;
}}
QTextBrowser {{
    background: {PANEL};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px;
}}
QToolTip {{
    background: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
