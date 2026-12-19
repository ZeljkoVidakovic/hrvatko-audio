"""First-run setup dialog that installs yt-dlp and FFmpeg without extra clicks."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hrvatko.i18n import t
from hrvatko.setup_binaries import SetupResult, setup_missing_binaries
from hrvatko.ui.styles import BG, BORDER, MUTED, PANEL, TEXT


class SetupWorker(QThread):
    progress = Signal(int, str)
    finished_setup = Signal(object)

    def __init__(self, force: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.force = force

    def run(self) -> None:
        def _progress(percent: int, status: str) -> None:
            self.progress.emit(percent, status)

        result = setup_missing_binaries(progress=_progress, force=self.force)
        self.finished_setup.emit(result)


class SetupDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, force: bool = False) -> None:
        super().__init__(parent)
        self.force = force
        self.result_data: SetupResult | None = None
        self.worker: SetupWorker | None = None
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {BG};
                color: {TEXT};
            }}
            QLabel#setupTitle {{
                color: {TEXT};
                font-size: 18px;
                font-weight: 700;
            }}
            QLabel#setupSubtitle, QLabel#setupStatus {{
                color: {MUTED};
                font-size: 12px;
            }}
            QProgressBar {{
                background: {PANEL};
                border: 1px solid {BORDER};
                border-radius: 6px;
                text-align: center;
                color: {TEXT};
                min-height: 16px;
            }}
            QProgressBar::chunk {{
                background: #d7263d;
                border-radius: 5px;
            }}
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        self.title = QLabel()
        self.title.setObjectName("setupTitle")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("setupSubtitle")
        self.subtitle.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.status = QLabel()
        self.status.setObjectName("setupStatus")
        self.status.setWordWrap(True)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.retry_btn = QPushButton()
        self.retry_btn.setObjectName("primaryButton")
        self.close_btn = QPushButton()
        self.retry_btn.hide()
        self.close_btn.hide()
        buttons.addWidget(self.retry_btn)
        buttons.addWidget(self.close_btn)
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addWidget(self.bar)
        layout.addWidget(self.status)
        layout.addWidget(self.error)
        layout.addLayout(buttons)
        self.retry_btn.clicked.connect(self.start_setup)
        self.close_btn.clicked.connect(self.reject)
        self.retranslate()

    def retranslate(self) -> None:
        self.setWindowTitle(t("setup_title"))
        self.title.setText(t("setup_title"))
        self.subtitle.setText(t("setup_subtitle"))
        self.retry_btn.setText(t("setup_retry"))
        self.close_btn.setText(t("close"))
        if self.result_data and not self.result_data.ok:
            self.error.setText(t("setup_failed_body", error=self.result_data.error))

    def start_setup(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self.result_data = None
        self.error.hide()
        self.retry_btn.hide()
        self.close_btn.hide()
        self.bar.setValue(0)
        self.status.setText(t("setup_downloading_ytdlp"))
        worker = SetupWorker(force=self.force, parent=self)
        worker.progress.connect(self._on_progress)
        worker.finished_setup.connect(self._on_finished)
        self.worker = worker
        worker.start()

    def _on_progress(self, percent: int, status_key: str) -> None:
        self.bar.setValue(percent)
        self.status.setText(t(status_key) if status_key else "")

    def _on_finished(self, result: object) -> None:
        data = result if isinstance(result, SetupResult) else SetupResult(ok=False, error=str(result))
        self.result_data = data
        if data.ok:
            self.bar.setValue(100)
            self.status.setText(t("setup_ready"))
            self.accept()
            return
        self.status.setText(t("setup_failed"))
        self.error.setText(t("setup_failed_body", error=data.error or t("setup_failed")))
        self.error.show()
        self.retry_btn.show()
        self.close_btn.show()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.worker and self.worker.isRunning():
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self) -> None:  # noqa: N802
        if self.worker and self.worker.isRunning():
            return
        super().reject()
