"""Translucent loading overlay used while playlists are expanded and queued."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget

from hrvatko.i18n import t


class LoadingOverlay(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("loadingOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            QWidget#loadingOverlay {
                background: rgba(16, 18, 24, 188);
            }
            QLabel#loadingTitle {
                color: #e8eaef;
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#loadingDetail {
                color: #9aa3b5;
                font-size: 12px;
            }
            """
        )
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = QLabel()
        self.title.setObjectName("loadingTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail = QLabel()
        self.detail.setObjectName("loadingDetail")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setFixedWidth(280)
        self.bar.setTextVisible(False)
        layout.addWidget(self.title)
        layout.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.detail)
        self.hide()
        self.retranslate()

    def retranslate(self) -> None:
        if self.property("mode") == "searching":
            self.title.setText(t("searching_videos"))
        else:
            self.title.setText(t("checking_playlist"))
        if self.property("mode") == "adding" and self.bar.maximum() > 0:
            self.detail.setText(t("adding_tracks", done=self.bar.value(), total=self.bar.maximum()))

    def show_checking(self) -> None:
        self.setProperty("mode", "checking")
        self.title.setText(t("checking_playlist"))
        self.detail.setText("")
        self.bar.setRange(0, 0)
        self._cover_parent()
        self.show()
        self.raise_()

    def show_searching(self) -> None:
        self.setProperty("mode", "searching")
        self.title.setText(t("searching_videos"))
        self.detail.setText("")
        self.bar.setRange(0, 0)
        self._cover_parent()
        self.show()
        self.raise_()

    def show_adding(self, done: int, total: int) -> None:
        self.setProperty("mode", "adding")
        self.title.setText(t("checking_playlist"))
        self.detail.setText(t("adding_tracks", done=done, total=total))
        if total > 0:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
        else:
            self.bar.setRange(0, 0)
        self._cover_parent()
        self.show()
        self.raise_()

    def _cover_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
