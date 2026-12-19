"""Main window: URL queue, live download table, controls, and log."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrvatko import __app_name__
from hrvatko.binaries import check_binaries
from hrvatko.config import load_config, save_config
from hrvatko.models import ACTIVE_STATUSES, Track, TrackStatus
from hrvatko.ui.settings_dialog import SettingsDialog
from hrvatko.ui.styles import ERR, INFO, MUTED, OK, WARN
from hrvatko.workers import DownloadManager, ExpandWorker, UpdateWorker
from hrvatko.ytdlp import FORMAT_LABELS, DownloadOptions, parse_urls


COLUMNS = ["#", "Title / URL", "Quality / Format", "Progress", "Speed / ETA", "Status", "Error"]

STATUS_COLORS = {
    TrackStatus.QUEUED: MUTED,
    TrackStatus.DOWNLOADING: INFO,
    TrackStatus.RETRYING: WARN,
    TrackStatus.CONVERTING: "#c3a6ff",
    TrackStatus.DONE: OK,
    TrackStatus.FAILED: ERR,
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.config = load_config()
        self.tracks: list[Track] = []
        self.row_by_uid: dict[str, int] = {}
        self.expand_worker: ExpandWorker | None = None
        self.update_worker: UpdateWorker | None = None
        self.manager = DownloadManager(self)
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )

        self.setWindowTitle(__app_name__)
        self.resize(
            int(self.config.get("window_width", 1180)),
            int(self.config.get("window_height", 780)),
        )
        self.setMinimumSize(980, 680)

        self._build_ui()
        self._connect()
        self._apply_config_to_controls()
        self._refresh_binary_banner()
        self._refresh_summary()
        QTimer.singleShot(200, self._startup_binary_check)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel(__app_name__)
        title.setObjectName("titleLabel")
        subtitle = QLabel("Download YouTube songs and playlists in the highest available audio quality.")
        subtitle.setObjectName("subtitleLabel")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.settings_btn = QPushButton("Settings")
        header.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        banner_layout = QHBoxLayout(self.banner)
        self.banner_label = QLabel()
        self.banner_label.setWordWrap(True)
        self.banner_settings = QPushButton("Open Settings")
        banner_layout.addWidget(self.banner_label, 1)
        banner_layout.addWidget(self.banner_settings)
        layout.addWidget(self.banner)

        input_card = QFrame()
        input_card.setObjectName("card")
        input_layout = QVBoxLayout(input_card)
        input_layout.addWidget(QLabel("Paste one YouTube song or playlist URL per line"))
        self.url_box = QPlainTextEdit()
        self.url_box.setPlaceholderText(
            "https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=..."
        )
        self.url_box.setFixedHeight(92)
        input_layout.addWidget(self.url_box)

        url_row = QHBoxLayout()
        self.add_btn = QPushButton("Add to Queue")
        self.add_btn.setObjectName("primaryButton")
        self.resolve_label = QLabel("")
        self.resolve_label.setObjectName("mutedLabel")
        url_row.addWidget(self.add_btn)
        url_row.addWidget(self.resolve_label, 1)
        input_layout.addLayout(url_row)

        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel("Output folder"))
        self.folder_edit = QLineEdit()
        self.browse_btn = QPushButton("Browse")
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(self.browse_btn)
        input_layout.addLayout(folder_row)

        options = QHBoxLayout()
        options.addWidget(QLabel("Format"))
        self.format_combo = QComboBox()
        self.format_combo.addItem("MP3 (320 kbps / best VBR)", "mp3")
        self.format_combo.addItem("Original best audio (M4A/Opus)", "original")
        self.format_combo.addItem("FLAC", "flac")
        options.addWidget(self.format_combo)

        options.addWidget(QLabel("Browser cookies"))
        self.cookies_combo = QComboBox()
        self.cookies_combo.addItem("None", "none")
        self.cookies_combo.addItem("Chrome", "chrome")
        self.cookies_combo.addItem("Edge", "edge")
        self.cookies_combo.addItem("Firefox", "firefox")
        self.cookies_combo.setToolTip(
            "Passes --cookies-from-browser when YouTube blocks or 403s tracks."
        )
        options.addWidget(self.cookies_combo)

        self.archive_check = QCheckBox("Skip songs already in downloaded.txt")
        options.addWidget(self.archive_check)
        options.addStretch(1)
        self.update_btn = QPushButton("Update yt-dlp")
        options.addWidget(self.update_btn)
        input_layout.addLayout(options)
        layout.addWidget(input_card)

        controls = QHBoxLayout()
        self.start_btn = QPushButton("Start")
        self.start_btn.setObjectName("primaryButton")
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setEnabled(False)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setEnabled(False)
        self.retry_btn = QPushButton("Retry Failed")
        self.clear_btn = QPushButton("Clear Completed")
        self.open_btn = QPushButton("Open Output Folder")
        for btn in (
            self.start_btn,
            self.pause_btn,
            self.stop_btn,
            self.retry_btn,
            self.clear_btn,
            self.open_btn,
        ):
            controls.addWidget(btn)
        controls.addStretch(1)
        self.summary_label = QLabel("Done 0 / 0  ·  Failed 0")
        controls.addWidget(self.summary_label)
        layout.addLayout(controls)

        self.overall_bar = QProgressBar()
        self.overall_bar.setObjectName("overallBar")
        self.overall_bar.setRange(0, 100)
        self.overall_bar.setValue(0)
        self.overall_bar.setFormat("Overall  %p%")
        layout.addWidget(self.overall_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 150)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        splitter.addWidget(self.table)

        log_wrap = QWidget()
        log_layout = QVBoxLayout(log_wrap)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_header = QHBoxLayout()
        self.log_toggle = QPushButton("Hide live log")
        log_header.addWidget(QLabel("Live yt-dlp log"))
        log_header.addStretch(1)
        log_header.addWidget(self.log_toggle)
        log_layout.addLayout(log_header)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(4000)
        log_layout.addWidget(self.log_view)
        splitter.addWidget(log_wrap)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)
        self._log_wrap = log_wrap
        self._log_visible = True

        QShortcut(QKeySequence("Ctrl+Return"), self, self._add_to_queue)
        QShortcut(QKeySequence("Ctrl+O"), self, self._browse_folder)

    def _connect(self) -> None:
        self.add_btn.clicked.connect(self._add_to_queue)
        self.browse_btn.clicked.connect(self._browse_folder)
        self.settings_btn.clicked.connect(self._open_settings)
        self.banner_settings.clicked.connect(self._open_settings)
        self.update_btn.clicked.connect(self._update_ytdlp)
        self.start_btn.clicked.connect(self._start)
        self.pause_btn.clicked.connect(self._pause_or_resume)
        self.stop_btn.clicked.connect(self._stop)
        self.retry_btn.clicked.connect(self._retry_failed)
        self.clear_btn.clicked.connect(self._clear_completed)
        self.open_btn.clicked.connect(self._open_output)
        self.log_toggle.clicked.connect(self._toggle_log)
        self.folder_edit.editingFinished.connect(self._persist_from_controls)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        self.cookies_combo.currentIndexChanged.connect(self._persist_from_controls)
        self.archive_check.toggled.connect(self._persist_from_controls)

        self.manager.log.connect(self._append_log)
        self.manager.track_progress.connect(self._on_progress)
        self.manager.track_status.connect(self._on_status)
        self.manager.track_finished.connect(self._on_track_finished)
        self.manager.queue_idle.connect(self._on_queue_idle)

    def _apply_config_to_controls(self) -> None:
        self.folder_edit.setText(self.config.get("download_dir", ""))
        fmt = self.config.get("format", "mp3")
        index = max(0, self.format_combo.findData(fmt))
        self.format_combo.setCurrentIndex(index)
        cookies = self.config.get("cookies_browser", "none")
        self.cookies_combo.setCurrentIndex(max(0, self.cookies_combo.findData(cookies)))
        self.archive_check.setChecked(bool(self.config.get("use_archive", True)))

    def _startup_binary_check(self) -> None:
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )
        self._refresh_binary_banner()
        if self.binaries.ytdlp:
            version = self.binaries.ytdlp_version or "found"
            self._append_log(f"yt-dlp: {self.binaries.ytdlp} ({version})")
        if self.binaries.ffmpeg:
            version = self.binaries.ffmpeg_version or "found"
            self._append_log(f"ffmpeg: {self.binaries.ffmpeg} ({version})")
        if not self.binaries.ok:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())

    def _refresh_binary_banner(self) -> None:
        if self.binaries.ok:
            self.banner.hide()
        else:
            self.banner_label.setText(self.binaries.missing_message())
            self.banner.show()

    def _add_to_queue(self) -> None:
        if self.expand_worker and self.expand_worker.isRunning():
            return
        urls = parse_urls(self.url_box.toPlainText())
        if not urls:
            QMessageBox.information(
                self,
                __app_name__,
                "Paste one or more http(s) song or playlist URLs, one per line.",
            )
            return
        if not self.binaries.ytdlp:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return
        self.add_btn.setEnabled(False)
        self.resolve_label.setText("Reading URLs and expanding playlists…")
        worker = ExpandWorker(
            urls,
            self.binaries.ytdlp,
            self.cookies_combo.currentData(),
            self,
        )
        worker.log.connect(self._append_log)
        worker.track_found.connect(self._on_track_found)
        worker.url_failed.connect(self._on_url_failed)
        worker.finished_ok.connect(self._on_expand_finished)
        self.expand_worker = worker
        worker.start()

    def _on_track_found(self, track: Track) -> None:
        self.tracks.append(track)
        self._append_track_row(track)
        self._refresh_summary()

    def _on_url_failed(self, url: str, error: str) -> None:
        track = Track(title=url, url=url, status=TrackStatus.FAILED, error=error)
        self.tracks.append(track)
        self._append_track_row(track)
        self._refresh_summary()

    def _on_expand_finished(self, added: int) -> None:
        self.add_btn.setEnabled(True)
        self.resolve_label.setText(f"Added {added} track(s) to the queue.")
        if added:
            self.url_box.clear()
        self._refresh_summary()

    def _append_track_row(self, track: Track) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.row_by_uid[track.uid] = row
        self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
        title_item = QTableWidgetItem(track.display_title)
        title_item.setToolTip(track.url)
        self.table.setItem(row, 1, title_item)
        fmt = FORMAT_LABELS.get(self.format_combo.currentData(), "")
        self.table.setItem(row, 2, QTableWidgetItem(track.quality or fmt))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(track.progress))
        self.table.setCellWidget(row, 3, bar)
        self.table.setItem(row, 4, QTableWidgetItem(""))
        self.table.setItem(row, 5, QTableWidgetItem(track.status.value))
        error_item = QTableWidgetItem(track.error)
        error_item.setToolTip(track.error)
        self.table.setItem(row, 6, error_item)
        self._paint_status(row, track.status)
        self.table.setRowHeight(row, 32)

    def _rebuild_table(self) -> None:
        self.table.setRowCount(0)
        self.row_by_uid.clear()
        for track in self.tracks:
            self._append_track_row(track)
        self._refresh_summary()

    def _track(self, uid: str) -> Track | None:
        for track in self.tracks:
            if track.uid == uid:
                return track
        return None

    def _on_progress(self, uid: str, percent: float, speed: str, eta: str, quality: str) -> None:
        track = self._track(uid)
        row = self.row_by_uid.get(uid)
        if track is None or row is None:
            return
        track.progress = percent
        track.speed = speed
        track.eta = eta
        if quality:
            track.quality = quality
        bar = self.table.cellWidget(row, 3)
        if isinstance(bar, QProgressBar):
            bar.setValue(int(percent))
        speed_eta = "  ·  ".join(part for part in (speed, f"ETA {eta}" if eta else "") if part)
        self.table.item(row, 4).setText(speed_eta)
        if quality:
            self.table.item(row, 2).setText(quality)
        self._refresh_summary()

    def _on_status(self, uid: str, status: str, error: str) -> None:
        track = self._track(uid)
        row = self.row_by_uid.get(uid)
        if track is None or row is None:
            return
        track.status = TrackStatus(status)
        track.error = error
        self.table.item(row, 5).setText(status)
        self.table.item(row, 6).setText(error)
        self.table.item(row, 6).setToolTip(error)
        self._paint_status(row, track.status)
        if track.status == TrackStatus.DONE:
            track.progress = 100
            bar = self.table.cellWidget(row, 3)
            if isinstance(bar, QProgressBar):
                bar.setValue(100)
        self._refresh_summary()

    def _on_track_finished(self, uid: str, ok: bool, note: str) -> None:
        track = self._track(uid)
        if track and note and ok:
            track.error = note
            row = self.row_by_uid.get(uid)
            if row is not None:
                self.table.item(row, 6).setText(note)
                self.table.item(row, 6).setToolTip(note)
        self._refresh_summary()

    def _on_queue_idle(self) -> None:
        self._set_busy(False)
        self.pause_btn.setText("Pause")
        self._append_log("Queue finished.")
        self._refresh_summary()

    def _paint_status(self, row: int, status: TrackStatus) -> None:
        item = self.table.item(row, 5)
        if item:
            item.setForeground(QColor(STATUS_COLORS.get(status, MUTED)))

    def _start(self) -> None:
        if not self._ready_to_download():
            return
        pending = [t for t in self.tracks if t.status in {TrackStatus.QUEUED, TrackStatus.FAILED}]
        if not pending:
            QMessageBox.information(self, __app_name__, "Add songs to the queue first.")
            return
        self._persist_from_controls()
        output = Path(self.folder_edit.text().strip())
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, __app_name__, f"Cannot use the output folder:\n{exc}")
            return
        options = self._download_options(output)
        self.manager.configure(
            options,
            int(self.config.get("concurrency", 2)),
            float(self.config.get("delay_seconds", 2.5)),
        )
        self._set_busy(True)
        self.pause_btn.setText("Pause")
        self.manager.start(self.tracks)

    def _pause_or_resume(self) -> None:
        if not self.manager.is_running():
            return
        if self.manager.is_paused():
            self.manager.resume()
            self.pause_btn.setText("Pause")
        else:
            self.manager.pause()
            self.pause_btn.setText("Resume")

    def _stop(self) -> None:
        if self.manager.is_running() or self.manager.active_count():
            self.manager.stop()

    def _retry_failed(self) -> None:
        failed = [t for t in self.tracks if t.status == TrackStatus.FAILED]
        if not failed:
            QMessageBox.information(self, __app_name__, "There are no failed tracks to retry.")
            return
        for track in failed:
            track.status = TrackStatus.QUEUED
            track.error = ""
            track.progress = 0
        self._rebuild_table()
        self._start()

    def _clear_completed(self) -> None:
        if self.manager.is_running():
            QMessageBox.information(self, __app_name__, "Stop or wait for the queue before clearing.")
            return
        self.tracks = [t for t in self.tracks if t.status != TrackStatus.DONE]
        self._rebuild_table()

    def _open_output(self) -> None:
        path = Path(self.folder_edit.text().strip() or self.config.get("download_dir", ""))
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _browse_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose download folder", self.folder_edit.text()
        )
        if chosen:
            self.folder_edit.setText(chosen)
            self._persist_from_controls()

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.config, self)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self.config.update(dialog.values())
            save_config(self.config)
            self.binaries = check_binaries(
                self.config.get("ytdlp_path", ""),
                self.config.get("ffmpeg_path", ""),
            )
            self._refresh_binary_banner()
            self._append_log("Settings saved.")

    def _update_ytdlp(self) -> None:
        if not self.binaries.ytdlp:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return
        if self.update_worker and self.update_worker.isRunning():
            return
        self.update_btn.setEnabled(False)
        worker = UpdateWorker(self.binaries.ytdlp, self)
        worker.log.connect(self._append_log)
        worker.finished_text.connect(self._on_update_finished)
        self.update_worker = worker
        worker.start()

    def _on_update_finished(self, text: str, ok: bool) -> None:
        self.update_btn.setEnabled(True)
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )
        box = QMessageBox.information if ok else QMessageBox.warning
        box(self, "Update yt-dlp", text[:2000] or "No output from yt-dlp -U.")

    def _toggle_log(self) -> None:
        self._log_visible = not self._log_visible
        self.log_view.setVisible(self._log_visible)
        self.log_toggle.setText("Hide live log" if self._log_visible else "Show live log")

    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)

    def _on_format_changed(self) -> None:
        self._persist_from_controls()
        label = FORMAT_LABELS.get(self.format_combo.currentData(), "")
        for track in self.tracks:
            if track.status == TrackStatus.QUEUED:
                row = self.row_by_uid.get(track.uid)
                if row is not None and not track.quality:
                    self.table.item(row, 2).setText(label)

    def _persist_from_controls(self) -> None:
        self.config["download_dir"] = self.folder_edit.text().strip()
        self.config["format"] = self.format_combo.currentData()
        self.config["cookies_browser"] = self.cookies_combo.currentData()
        self.config["use_archive"] = self.archive_check.isChecked()
        save_config(self.config)

    def _download_options(self, output: Path) -> DownloadOptions:
        return DownloadOptions(
            ytdlp=self.binaries.ytdlp or "",
            ffmpeg=self.binaries.ffmpeg or "",
            output_dir=output,
            audio_format=self.format_combo.currentData(),
            cookies_browser=self.cookies_combo.currentData(),
            use_archive=self.archive_check.isChecked(),
        )

    def _ready_to_download(self) -> bool:
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )
        self._refresh_binary_banner()
        if not self.binaries.ok:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return False
        if self.manager.is_running():
            QMessageBox.information(self, __app_name__, "A download queue is already running.")
            return False
        return True

    def _set_busy(self, busy: bool) -> None:
        self.start_btn.setEnabled(not busy)
        self.add_btn.setEnabled(not busy)
        self.pause_btn.setEnabled(busy)
        self.stop_btn.setEnabled(busy)
        self.retry_btn.setEnabled(not busy)

    def _refresh_summary(self) -> None:
        total = len(self.tracks)
        done = sum(1 for t in self.tracks if t.status == TrackStatus.DONE)
        failed = sum(1 for t in self.tracks if t.status == TrackStatus.FAILED)
        active = sum(1 for t in self.tracks if t.status in ACTIVE_STATUSES)
        self.summary_label.setText(f"Done {done} / {total}  ·  Failed {failed}  ·  Active {active}")
        if total == 0:
            self.overall_bar.setValue(0)
            return
        progress = sum(t.progress if t.status != TrackStatus.DONE else 100 for t in self.tracks)
        self.overall_bar.setValue(int(progress / total))

    def closeEvent(self, event) -> None:  # noqa: N802
        self.config["window_width"] = self.width()
        self.config["window_height"] = self.height()
        self._persist_from_controls()
        if self.manager.is_running():
            self.manager.stop()
        if self.expand_worker and self.expand_worker.isRunning():
            self.expand_worker.stop()
            self.expand_worker.wait(2000)
        super().closeEvent(event)
