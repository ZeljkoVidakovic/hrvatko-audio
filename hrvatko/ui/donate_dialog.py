"""Donate and contact dialog with the Croatian HUB3A payment barcode."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QMouseEvent, QPixmap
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
from hrvatko.i18n import t
from hrvatko.resources import app_icon_file


def load_barcode_pixmap() -> QPixmap:
    path = barcode_path()
    pixmap = QPixmap()
    if path.is_file():
        pixmap.load(str(path))
        if pixmap.isNull():
            pixmap.loadFromData(path.read_bytes())
    return pixmap


def sharp_barcode(pixmap: QPixmap, width: int) -> QPixmap:
    if pixmap.isNull():
        return pixmap
    return pixmap.scaledToWidth(width, Qt.TransformationMode.FastTransformation)


class BarcodeCard(QLabel):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: white; padding: 12px; border-radius: 8px;")

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class BarcodeZoomDialog(QDialog):
    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModal(True)
        self.setWindowIcon(parent.windowIcon() if parent is not None else self.windowIcon())
        self._card = QLabel()
        self._card.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._card.setStyleSheet("background: white; padding: 36px; border-radius: 8px;")
        if not pixmap.isNull():
            screen = QApplication.primaryScreen()
            max_width = 920
            if screen is not None:
                max_width = min(max_width, max(480, screen.availableGeometry().width() - 160))
            self._card.setPixmap(sharp_barcode(pixmap, max_width))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addWidget(self._card, 1)
        self.close_btn = QPushButton()
        self.close_btn.clicked.connect(self.accept)
        layout.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.retranslate()

    def retranslate(self) -> None:
        self.setWindowTitle(t("donate_enlarge_title"))
        self.close_btn.setText(t("close"))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self._card.geometry().contains(event.position().toPoint()):
            self.reject()
            return
        super().mousePressEvent(event)


class DonateDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(520)
        icon_path = app_icon_file()
        if icon_path.is_file():
            from PySide6.QtGui import QIcon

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

        self._barcode = load_barcode_pixmap()
        self.card = BarcodeCard()
        if not self._barcode.isNull():
            self.card.setPixmap(sharp_barcode(self._barcode, 460))
        self.card.clicked.connect(self._enlarge_barcode)
        layout.addWidget(self.card)

        self.enlarge_hint = QLabel()
        self.enlarge_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.enlarge_hint.setObjectName("mutedLabel")
        layout.addWidget(self.enlarge_hint)

        self.scan = QLabel()
        self.scan.setWordWrap(True)
        self.scan.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.scan)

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

    def _enlarge_barcode(self) -> None:
        if self._barcode.isNull():
            return
        BarcodeZoomDialog(self._barcode, self).exec()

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
        self.scan.setText(t("donate_scan"))
        self.enlarge_hint.setText(t("donate_enlarge"))
        self.card.setToolTip(t("donate_enlarge"))
        self.recipient_label.setText(t("recipient"))
        self.iban_label.setText(t("iban"))
        self.model_label.setText(t("model"))
        self.amount_label.setText(t("amount"))
        self.description_label.setText(t("description"))
        self.amount_note.setText(t("amount_note"))
        self.contact_label.setText(t("contact"))
        self.copy_email.setText(t("copy_email"))
        self.close_btn.setText(t("close"))
        for button in self.findChildren(QPushButton):
            if button.property("copyValue"):
                button.setText(t("copy"))


def open_release_page() -> None:
    QDesktopServices.openUrl(QUrl("https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/latest"))
