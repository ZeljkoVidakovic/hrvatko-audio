"""Subtle, non-blocking donate toast with the lifetime download counter."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from hrvatko.i18n import t


class DonateToast(QFrame):
    donate_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("donateToast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            QFrame#donateToast {
                background: #181b24;
                border: 1px solid #2c3344;
                border-radius: 12px;
            }
            QLabel#donateToastText {
                color: #e8eaef;
                font-size: 12px;
            }
            QPushButton#donateToastClose {
                background: transparent;
                border: none;
                color: #9aa3b5;
                font-size: 16px;
                padding: 0 4px;
                min-width: 22px;
            }
            """
        )
        self.setFixedWidth(320)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 10, 12)
        layout.setSpacing(8)
        header = QHBoxLayout()
        self.message = QLabel()
        self.message.setObjectName("donateToastText")
        self.message.setWordWrap(True)
        header.addWidget(self.message, 1)
        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("donateToastClose")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide)
        header.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)
        self.donate_btn = QPushButton()
        self.donate_btn.setObjectName("primaryButton")
        self.donate_btn.clicked.connect(self._on_donate)
        layout.addWidget(self.donate_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self._count = 0
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        self.hide()
        self.retranslate()

    def retranslate(self) -> None:
        self.message.setText(t("donate_toast", count=self._count))
        self.donate_btn.setText(t("donate_toast_donate"))
        self.close_btn.setToolTip(t("donate_toast_dismiss"))

    def show_count(self, count: int, auto_hide_ms: int = 12000) -> None:
        self._count = max(0, int(count))
        self.retranslate()
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self._hide_timer.stop()
        if auto_hide_ms > 0:
            self._hide_timer.start(auto_hide_ms)

    def _on_donate(self) -> None:
        self.hide()
        self.donate_clicked.emit()

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 16
        self.adjustSize()
        x = max(margin, parent.width() - self.width() - margin)
        y = max(margin, parent.height() - self.height() - margin)
        self.move(x, y)

    def resize_with_parent(self) -> None:
        if self.isVisible():
            self._place()
