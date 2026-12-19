"""Settings dialog for binary paths, concurrency, and delay."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class SettingsDialog(QDialog):
    def __init__(self, config: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Settings · Hrvatko MP3 Downloader")
        self.setMinimumWidth(560)
        self._config = dict(config)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Leave a path empty to search PATH automatically. "
            "On Windows, browse to yt-dlp.exe and ffmpeg.exe if they are not on PATH."
        )
        intro.setObjectName("mutedLabel")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        self.ytdlp_edit = QLineEdit(self._config.get("ytdlp_path", ""))
        self.ffmpeg_edit = QLineEdit(self._config.get("ffmpeg_path", ""))
        form.addRow("yt-dlp", self._path_row(self.ytdlp_edit, "yt-dlp executable"))
        form.addRow("ffmpeg", self._path_row(self.ffmpeg_edit, "ffmpeg executable"))

        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 4)
        self.concurrency.setValue(int(self._config.get("concurrency", 2)))
        self.concurrency.setToolTip("1–2 is safest against YouTube 403 throttling.")
        form.addRow("Concurrent downloads", self.concurrency)

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0.0, 30.0)
        self.delay.setSingleStep(0.5)
        self.delay.setDecimals(1)
        self.delay.setSuffix(" s")
        self.delay.setValue(float(self._config.get("delay_seconds", 2.5)))
        form.addRow("Delay between tracks", self.delay)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _path_row(self, edit: QLineEdit, title: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        browse = QPushButton("Browse")
        browse.clicked.connect(lambda: self._browse(edit, title))
        layout.addWidget(edit, 1)
        layout.addWidget(browse)
        return row

    def _browse(self, edit: QLineEdit, title: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, title, edit.text() or "")
        if path:
            edit.setText(path)

    def values(self) -> dict:
        data = dict(self._config)
        data["ytdlp_path"] = self.ytdlp_edit.text().strip()
        data["ffmpeg_path"] = self.ffmpeg_edit.text().strip()
        data["concurrency"] = int(self.concurrency.value())
        data["delay_seconds"] = float(self.delay.value())
        return data
