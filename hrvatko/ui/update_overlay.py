"""Blocking startup overlay shown when a newer desktop release is available."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hrvatko.i18n import t
from hrvatko.update_gate import admin_bypass_accepted


class UpdateOverlay(QWidget):
    update_requested = Signal()
    unlocked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("updateOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            QWidget#updateOverlay {
                background: rgba(16, 18, 24, 220);
            }
            QFrame#updateCard {
                background: #181b24;
                border: 1px solid #2c3344;
                border-radius: 12px;
            }
            QLabel#updateOverlayTitle {
                color: #e8eaef;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel#updateOverlayBody {
                color: #c5cad6;
                font-size: 13px;
            }
            QLabel#updateOverlayError {
                color: #ff6b7a;
                font-size: 12px;
            }
            """
        )
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = QFrame()
        card.setObjectName("updateCard")
        card.setFixedWidth(420)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        self.title = QLabel()
        self.title.setObjectName("updateOverlayTitle")
        self.title.setWordWrap(True)
        self.body = QLabel()
        self.body.setObjectName("updateOverlayBody")
        self.body.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.body)
        self.update_btn = QPushButton()
        self.update_btn.setObjectName("primaryButton")
        self.update_btn.clicked.connect(self.update_requested.emit)
        layout.addWidget(self.update_btn)
        self.admin_label = QLabel()
        self.admin_label.setObjectName("mutedLabel")
        layout.addWidget(self.admin_label)
        row = QHBoxLayout()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self._try_unlock)
        self.unlock_btn = QPushButton()
        self.unlock_btn.clicked.connect(self._try_unlock)
        row.addWidget(self.password, 1)
        row.addWidget(self.unlock_btn)
        layout.addLayout(row)
        self.error = QLabel()
        self.error.setObjectName("updateOverlayError")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignCenter)
        self._version = ""
        self.hide()
        self.retranslate()

    def retranslate(self) -> None:
        self.title.setText(t("update_overlay_title"))
        self.body.setText(t("update_overlay_body", version=self._version or "?"))
        self.update_btn.setText(t("update_app"))
        self.admin_label.setText(t("admin_override"))
        self.password.setPlaceholderText(t("admin_password"))
        self.unlock_btn.setText(t("admin_unlock"))
        if self.error.isVisible():
            self.error.setText(t("admin_wrong_password"))

    def show_update(self, version: str) -> None:
        self._version = version
        self.password.clear()
        self.error.hide()
        self.retranslate()
        self._cover_parent()
        self.show()
        self.raise_()
        self.password.setFocus()

    def _try_unlock(self) -> None:
        if admin_bypass_accepted(self.password.text()):
            self.error.hide()
            self.hide()
            self.unlocked.emit()
            return
        self.error.setText(t("admin_wrong_password"))
        self.error.show()

    def _cover_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
