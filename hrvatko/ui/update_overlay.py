"""Blocking startup overlay shown when a newer desktop release is available."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hrvatko.i18n import t
from hrvatko.self_update import can_self_update
from hrvatko.update_gate import admin_bypass_accepted


class UpdateOverlay(QWidget):
    update_requested = Signal()
    open_download_page = Signal()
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
            QLabel#updateOverlayStatus {
                color: #9aa3b5;
                font-size: 12px;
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
        self.page_btn = QPushButton()
        self.page_btn.clicked.connect(self.open_download_page.emit)
        layout.addWidget(self.page_btn)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = QLabel()
        self.status.setObjectName("updateOverlayStatus")
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)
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
        self._busy = False
        self._status_key = ""
        self.hide()
        self.retranslate()

    def retranslate(self) -> None:
        self.title.setText(t("update_overlay_title"))
        self.body.setText(t("update_overlay_body", version=self._version or "?"))
        self.update_btn.setText(t("update_now") if can_self_update() else t("update_app"))
        self.page_btn.setText(t("open_download_page"))
        self.admin_label.setText(t("admin_override"))
        self.password.setPlaceholderText(t("admin_password"))
        self.unlock_btn.setText(t("admin_unlock"))
        if self._status_key:
            self.status.setText(t(self._status_key))
        if self.error.isVisible() and not self._busy:
            current = self.error.text()
            if current in {t("admin_wrong_password"), "That password is incorrect.", "Lozinka nije ispravna."}:
                self.error.setText(t("admin_wrong_password"))

    def show_update(self, version: str) -> None:
        self._version = version
        self.password.clear()
        self.error.hide()
        self.set_busy(False)
        self.retranslate()
        self._cover_parent()
        self.show()
        self.raise_()
        self.password.setFocus()

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self.update_btn.setEnabled(not self._busy)
        self.page_btn.setEnabled(not self._busy)
        self.password.setEnabled(not self._busy)
        self.unlock_btn.setEnabled(not self._busy)
        self.progress.setVisible(self._busy)
        self.status.setVisible(self._busy)
        if not self._busy:
            self.progress.setValue(0)
            self._status_key = ""
            self.status.clear()

    def set_progress(self, percent: int, status_key: str) -> None:
        self._busy = True
        self.progress.show()
        self.status.show()
        self.progress.setValue(max(0, min(100, int(percent))))
        self._status_key = status_key
        self.status.setText(t(status_key) if status_key else "")

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        self.error.setText(message)
        self.error.show()

    def _try_unlock(self) -> None:
        if self._busy:
            return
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
