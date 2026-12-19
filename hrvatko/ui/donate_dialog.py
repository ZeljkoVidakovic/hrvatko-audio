"""Donate and contact dialog with IBAN payment details."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hrvatko.hub30 import AMOUNT_EUR, CONTACT_EMAIL, DESCRIPTION, IBAN, MODEL, RECIPIENT, barcode_path
from hrvatko.i18n import language, t
from hrvatko.resources import app_icon_file


def load_barcode_pixmap():
    """Kept for packaging tests; the Donate dialog no longer shows the barcode."""
    from PySide6.QtGui import QPixmap

    path = barcode_path()
    pixmap = QPixmap()
    if path.is_file():
        pixmap.load(str(path))
        if pixmap.isNull():
            pixmap.loadFromData(path.read_bytes())
    return pixmap


class DonateDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(520)
        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        layout = QVBoxLayout(self)

        self.beer = QLabel()
        self.beer.setObjectName("titleLabel")
        self.beer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub = QLabel()
        self.sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub.setWordWrap(True)
        layout.addWidget(self.beer)
        layout.addWidget(self.sub)

        form = QFormLayout()
        self.recipient_label = QLabel()
        self.iban_label = QLabel()
        self.model_label = QLabel()
        self.amount_label = QLabel()
        self.description_label = QLabel()
        form.addRow(self.recipient_label, self._copy_row(RECIPIENT))
        form.addRow(self.iban_label, self._copy_row(IBAN))
        form.addRow(self.model_label, self._copy_row(MODEL))
        form.addRow(self.amount_label, self._copy_row(f"{AMOUNT_EUR} EUR"))
        form.addRow(self.description_label, self._copy_row(DESCRIPTION))
        layout.addLayout(form)

        self.amount_note = QLabel()
        self.amount_note.setWordWrap(True)
        self.amount_note.setObjectName("mutedLabel")
        layout.addWidget(self.amount_note)

        self.diacritics_note = QLabel()
        self.diacritics_note.setWordWrap(True)
        self.diacritics_note.setObjectName("mutedLabel")
        layout.addWidget(self.diacritics_note)

        self.contact_label = QLabel()
        layout.addWidget(self.contact_label)
        email_row = QHBoxLayout()
        self.email_link = QLabel(f'<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>')
        self.email_link.setOpenExternalLinks(True)
        self.email_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.copy_email = QPushButton()
        self.copy_email.clicked.connect(lambda: self._copy(CONTACT_EMAIL, self.copy_email))
        email_row.addWidget(self.email_link, 1)
        email_row.addWidget(self.copy_email)
        layout.addLayout(email_row)

        self.close_btn = QPushButton()
        self.close_btn.clicked.connect(self.accept)
        layout.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.retranslate()

    def _copy_row(self, value: str) -> QWidget:
        wrap = QWidget()
        row = QHBoxLayout(wrap)
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(value)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        button = QPushButton()
        button.setProperty("copyValue", value)
        button.clicked.connect(lambda _checked=False, text=value, btn=button: self._copy(text, btn))
        row.addWidget(label, 1)
        row.addWidget(button)
        wrap.setProperty("copyButton", button)
        return wrap

    def _copy(self, value: str, button: QPushButton) -> None:
        QApplication.clipboard().setText(value)
        button.setText(t("copied"))

    def retranslate(self) -> None:
        self.setWindowTitle(t("donate_title"))
        self.beer.setText(t("donate_beer"))
        self.sub.setText(t("donate_sub"))
        self.recipient_label.setText(t("recipient"))
        self.iban_label.setText(t("iban"))
        self.model_label.setText(t("model"))
        self.amount_label.setText(t("amount"))
        self.description_label.setText(t("description"))
        self.amount_note.setText(t("amount_note"))
        if language() == "en":
            self.diacritics_note.setText(t("donate_diacritics"))
            self.diacritics_note.show()
        else:
            self.diacritics_note.clear()
            self.diacritics_note.hide()
        self.contact_label.setText(t("contact"))
        self.copy_email.setText(t("copy_email"))
        self.close_btn.setText(t("close"))
        for button in self.findChildren(QPushButton):
            if button.property("copyValue"):
                button.setText(t("copy"))


def open_release_page() -> None:
    QDesktopServices.openUrl(QUrl("https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/latest"))
