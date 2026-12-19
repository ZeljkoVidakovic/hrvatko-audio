"""One download queue tab: track table, progress, and controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrvatko.i18n import status_text, t
from hrvatko.models import ACTIVE_STATUSES, Track, TrackStatus
from hrvatko.sizes import apply_estimate, format_size, queue_size_bytes
from hrvatko.ui.styles import ERR, INFO, MUTED, OK, WARN
from hrvatko.ytdlp import quality_label

INSERT_CHUNK = 40
UID_ROLE = Qt.ItemDataRole.UserRole
SORTABLE_COLUMNS = {1: "title", 3: "progress", 5: "status"}

STATUS_COLORS = {
    TrackStatus.QUEUED: MUTED,
    TrackStatus.DOWNLOADING: INFO,
    TrackStatus.RETRYING: WARN,
    TrackStatus.CONVERTING: "#c3a6ff",
    TrackStatus.DONE: OK,
    TrackStatus.FAILED: ERR,
}

STATUS_ORDER = {
    TrackStatus.QUEUED: 0,
    TrackStatus.DOWNLOADING: 1,
    TrackStatus.RETRYING: 2,
    TrackStatus.CONVERTING: 3,
    TrackStatus.DONE: 4,
    TrackStatus.FAILED: 5,
}


class QueuePage(QWidget):
    start_requested = Signal(str)
    pause_requested = Signal(str)
    stop_requested = Signal(str)
    retry_requested = Signal(str)
    clear_requested = Signal(str)
    clear_failed_requested = Signal(str)
    open_requested = Signal()
    remove_requested = Signal(str, object)
    active_first_changed = Signal(bool)

    def __init__(self, queue_id: str, kind: str, name: str, parent=None) -> None:
        super().__init__(parent)
        self.queue_id = queue_id
        self.kind = kind
        self.name = name
        self.tracks: list[Track] = []
        self.row_by_uid: dict[str, int] = {}
        self.format_key = "mp3"
        self.media_kind = "audio"
        self._sort_column: int | None = None
        self._sort_desc = False
        self._active_first = False
        self._batch_queue: list[Track] = []
        self._batch_done = 0
        self._batch_total = 0
        self._batch_on_progress = None
        self._batch_on_done = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        controls = QHBoxLayout()
        self.start_btn = QPushButton()
        self.start_btn.setObjectName("primaryButton")
        self.pause_btn = QPushButton()
        self.pause_btn.setEnabled(False)
        self.stop_btn = QPushButton()
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setEnabled(False)
        self.retry_btn = QPushButton()
        self.clear_btn = QPushButton()
        self.clear_failed_btn = QPushButton()
        self.clear_failed_btn.setEnabled(False)
        self.remove_btn = QPushButton()
        self.open_btn = QPushButton()
        for btn in (
            self.start_btn,
            self.pause_btn,
            self.stop_btn,
            self.retry_btn,
            self.clear_btn,
            self.clear_failed_btn,
            self.remove_btn,
            self.open_btn,
        ):
            controls.addWidget(btn)
        self.active_first_check = QCheckBox()
        controls.addWidget(self.active_first_check)
        controls.addStretch(1)
        self.summary_label = QLabel()
        controls.addWidget(self.summary_label)
        layout.addLayout(controls)

        self.overall_bar = QProgressBar()
        self.overall_bar.setObjectName("overallBar")
        self.overall_bar.setRange(0, 100)
        layout.addWidget(self.overall_bar)

        self.table = QTableWidget(0, 8)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.setSortingEnabled(False)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 150)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._on_header_clicked)
        layout.addWidget(self.table, 1)

        self.start_btn.clicked.connect(lambda: self.start_requested.emit(self.queue_id))
        self.pause_btn.clicked.connect(lambda: self.pause_requested.emit(self.queue_id))
        self.stop_btn.clicked.connect(lambda: self.stop_requested.emit(self.queue_id))
        self.retry_btn.clicked.connect(lambda: self.retry_requested.emit(self.queue_id))
        self.clear_btn.clicked.connect(lambda: self.clear_requested.emit(self.queue_id))
        self.clear_failed_btn.clicked.connect(lambda: self.clear_failed_requested.emit(self.queue_id))
        self.remove_btn.clicked.connect(self.remove_selected)
        self.open_btn.clicked.connect(self.open_requested.emit)
        self.active_first_check.toggled.connect(self._on_active_first_toggled)
        self.table.customContextMenuRequested.connect(self._context_menu)
        QShortcut(QKeySequence.StandardKey.Delete, self.table, self.remove_selected)
        self.retranslate()

    def retranslate(self) -> None:
        self.start_btn.setText(t("start"))
        self.pause_btn.setText(t("resume") if self.pause_btn.property("resume") else t("pause"))
        self.stop_btn.setText(t("stop"))
        self.retry_btn.setText(t("retry_failed"))
        self.clear_btn.setText(t("clear_completed"))
        self.clear_failed_btn.setText(t("clear_failed"))
        self.remove_btn.setText(t("remove_selected"))
        self.open_btn.setText(t("open_output"))
        self.active_first_check.setText(t("active_first"))
        self.active_first_check.setToolTip(t("active_first_tip"))
        self.overall_bar.setFormat(t("overall"))
        self._refresh_headers()
        self.refresh_summary()
        for row, track in enumerate(self._visible_tracks()):
            self._write_status(row, track)

    def _header_label(self, column: int, text: str) -> str:
        if self._sort_column != column:
            return text
        return f"{text} {'▼' if self._sort_desc else '▲'}"

    def _refresh_headers(self) -> None:
        labels = [
            t("col_num"),
            t("col_title"),
            t("col_quality"),
            t("col_progress"),
            t("col_speed"),
            t("col_status"),
            t("col_error"),
            t("col_remove"),
        ]
        self.table.setHorizontalHeaderLabels(
            [self._header_label(index, label) for index, label in enumerate(labels)]
        )

    def _visible_tracks(self) -> list[Track]:
        return self._display_tracks()

    def _column_sort_key(self, track: Track):
        key = SORTABLE_COLUMNS.get(self._sort_column or -1)
        if key == "title":
            return track.display_title.lower()
        if key == "progress":
            return 100.0 if track.status == TrackStatus.DONE else float(track.progress)
        if key == "status":
            return STATUS_ORDER.get(track.status, 99)
        return 0

    def _sorted_group(self, tracks: list[Track]) -> list[Track]:
        if self._sort_column is None:
            return list(tracks)
        return sorted(tracks, key=self._column_sort_key, reverse=self._sort_desc)

    def _display_tracks(self) -> list[Track]:
        if not self._active_first:
            return self._sorted_group(self.tracks)
        active = [track for track in self.tracks if track.status in ACTIVE_STATUSES]
        rest = [track for track in self.tracks if track.status not in ACTIVE_STATUSES]
        return [*self._sorted_group(active), *self._sorted_group(rest)]

    def set_active_first(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self._active_first = enabled
        self.active_first_check.blockSignals(True)
        self.active_first_check.setChecked(enabled)
        self.active_first_check.blockSignals(False)
        if self.tracks:
            self.rebuild()

    def _on_active_first_toggled(self, enabled: bool) -> None:
        self._active_first = bool(enabled)
        self.active_first_changed.emit(self._active_first)
        self.rebuild()

    def _refresh_order(self) -> None:
        displayed = [self.uid_for_row(row) for row in range(self.table.rowCount())]
        wanted = [track.uid for track in self._display_tracks()]
        if displayed != wanted:
            self.rebuild()

    def add_track(self, track: Track) -> None:
        apply_estimate(track, self.format_key)
        self.tracks.append(track)
        if self._active_first or self._sort_column is not None:
            self.rebuild()
        else:
            self._append_row(track)
            self.refresh_summary()

    def add_tracks(self, tracks: list[Track], on_progress=None, on_done=None) -> None:
        items = list(tracks)
        if not items:
            if on_done:
                on_done()
            return
        if len(items) <= INSERT_CHUNK:
            self.table.setUpdatesEnabled(False)
            try:
                for track in items:
                    apply_estimate(track, self.format_key)
                    self.tracks.append(track)
                    self._append_row(track)
                self.refresh_summary()
            finally:
                self.table.setUpdatesEnabled(True)
            if self._active_first or self._sort_column is not None:
                self.rebuild()
            if on_progress:
                on_progress(len(items), len(items))
            if on_done:
                on_done()
            return
        self._batch_queue = items
        self._batch_done = 0
        self._batch_total = len(items)
        self._batch_on_progress = on_progress
        self._batch_on_done = on_done
        self.table.setUpdatesEnabled(False)
        self._insert_next_chunk()

    def _insert_next_chunk(self) -> None:
        chunk = self._batch_queue[:INSERT_CHUNK]
        self._batch_queue = self._batch_queue[INSERT_CHUNK:]
        for track in chunk:
            apply_estimate(track, self.format_key)
            self.tracks.append(track)
            self._append_row(track)
        self._batch_done += len(chunk)
        self.refresh_summary()
        if self._batch_on_progress:
            self._batch_on_progress(self._batch_done, self._batch_total)
        if self._batch_queue:
            QTimer.singleShot(0, self._insert_next_chunk)
            return
        self.table.setUpdatesEnabled(True)
        self.table.viewport().update()
        if self._active_first or self._sort_column is not None:
            self.rebuild()
        done = self._batch_on_done
        self._batch_on_done = None
        self._batch_on_progress = None
        if done:
            done()

    def track(self, uid: str) -> Track | None:
        for item in self.tracks:
            if item.uid == uid:
                return item
        return None

    def rebuild(self) -> None:
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(0)
            self.row_by_uid.clear()
            for track in self._display_tracks():
                self._append_row(track)
            self.refresh_summary()
        finally:
            self.table.setUpdatesEnabled(True)

    def set_busy(self, busy: bool, paused: bool = False) -> None:
        self.start_btn.setEnabled(not busy)
        self.pause_btn.setEnabled(busy)
        self.stop_btn.setEnabled(busy)
        self.retry_btn.setEnabled(not busy)
        self.pause_btn.setProperty("resume", paused)
        self.pause_btn.setText(t("resume") if paused else t("pause"))

    def apply_progress(self, uid: str, percent: float, speed: str, eta: str, quality: str) -> None:
        track = self.track(uid)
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
        eta_text = t("eta", eta=eta) if eta else ""
        speed_item = self.table.item(row, 4)
        if speed_item:
            speed_item.setText("  ·  ".join(part for part in (speed, eta_text) if part))
        if quality:
            quality_item = self.table.item(row, 2)
            if quality_item:
                quality_item.setText(quality)
        if self._active_first or self._sort_column == 3:
            self._refresh_order()
        self.refresh_summary()

    def apply_status(self, uid: str, status: str, error: str) -> None:
        track = self.track(uid)
        row = self.row_by_uid.get(uid)
        if track is None or row is None:
            return
        track.status = TrackStatus(status)
        track.error = error
        self._write_status(row, track)
        if self._active_first or self._sort_column in {3, 5}:
            self._refresh_order()
            row = self.row_by_uid.get(uid)
            if row is None:
                return
        if track.status == TrackStatus.DONE:
            track.progress = 100
            bar = self.table.cellWidget(row, 3)
            if isinstance(bar, QProgressBar):
                bar.setValue(100)
        self.refresh_summary()

    def apply_note(self, uid: str, ok: bool, note: str) -> None:
        track = self.track(uid)
        if track and note and ok:
            track.error = note
            row = self.row_by_uid.get(uid)
            if row is not None:
                error_item = self.table.item(row, 6)
                if error_item:
                    error_item.setText(note)
                    error_item.setToolTip(note)
        if track and ok:
            from hrvatko.sizes import apply_actual_size

            apply_actual_size(track)
        self.refresh_summary()

    def refresh_format(self, format_key: str) -> None:
        self.format_key = format_key
        label = quality_label(self.media_kind, format_key)
        for track in self.tracks:
            if track.status == TrackStatus.QUEUED and not track.quality:
                row = self.row_by_uid.get(track.uid)
                if row is not None:
                    item = self.table.item(row, 2)
                    if item:
                        item.setText(label)
            if not track.filesize_exact:
                track.filesize = 0
                apply_estimate(track, self.format_key)
        self.refresh_summary()

    def refresh_summary(self) -> None:
        total = len(self.tracks)
        done = sum(1 for track in self.tracks if track.status == TrackStatus.DONE)
        failed = sum(1 for track in self.tracks if track.status == TrackStatus.FAILED)
        active = sum(1 for track in self.tracks if track.status in ACTIVE_STATUSES)
        size_bytes, exact = queue_size_bytes(self.tracks, self.format_key)
        size_text = t("exact_size" if exact and total else "est_size", size=format_size(size_bytes))
        self.summary_label.setText(
            f"{t('summary', done=done, total=total, failed=failed, active=active)}  ·  {size_text}"
        )
        self.clear_failed_btn.setEnabled(failed > 0)
        if total == 0:
            self.overall_bar.setValue(0)
            return
        progress = sum(track.progress if track.status != TrackStatus.DONE else 100 for track in self.tracks)
        self.overall_bar.setValue(int(progress / total))

    def _append_row(self, track: Track) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.row_by_uid[track.uid] = row
        num_item = QTableWidgetItem(str(row + 1))
        num_item.setData(UID_ROLE, track.uid)
        self.table.setItem(row, 0, num_item)
        title_item = QTableWidgetItem(track.display_title)
        title_item.setToolTip(track.url)
        title_item.setData(UID_ROLE, track.uid)
        self.table.setItem(row, 1, title_item)
        fmt = quality_label(self.media_kind, self.format_key)
        self.table.setItem(row, 2, QTableWidgetItem(track.quality or fmt))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(track.progress))
        self.table.setCellWidget(row, 3, bar)
        progress_item = QTableWidgetItem("")
        progress_item.setData(UID_ROLE, track.uid)
        progress_item.setData(Qt.ItemDataRole.DisplayRole, int(track.progress))
        self.table.setItem(row, 3, progress_item)
        self.table.setItem(row, 4, QTableWidgetItem(""))
        status_item = QTableWidgetItem("")
        status_item.setData(UID_ROLE, track.uid)
        self.table.setItem(row, 5, status_item)
        error_item = QTableWidgetItem(track.error)
        error_item.setToolTip(track.error)
        self.table.setItem(row, 6, error_item)
        remove = QPushButton("×")
        remove.setToolTip(t("remove"))
        remove.setFixedWidth(32)
        remove.clicked.connect(lambda _checked=False, uid=track.uid: self.remove_requested.emit(self.queue_id, [uid]))
        self.table.setCellWidget(row, 7, remove)
        self._write_status(row, track)
        self.table.setRowHeight(row, 32)

    def uid_for_row(self, row: int) -> str:
        item = self.table.item(row, 0) or self.table.item(row, 1)
        if item:
            uid = item.data(UID_ROLE)
            if uid:
                return str(uid)
        if 0 <= row < len(self.tracks):
            return self.tracks[row].uid
        return ""

    def selected_uids(self) -> list[str]:
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        uids: list[str] = []
        for row in rows:
            uid = self.uid_for_row(row)
            if uid:
                uids.append(uid)
        return uids

    def remove_selected(self) -> None:
        uids = self.selected_uids()
        if uids:
            self.remove_requested.emit(self.queue_id, uids)

    def remove_uids(self, uids: list[str]) -> None:
        drop = set(uids)
        self.tracks = [track for track in self.tracks if track.uid not in drop]
        self.rebuild()

    def failed_uids(self) -> list[str]:
        return [track.uid for track in self.tracks if track.status == TrackStatus.FAILED]

    def _on_header_clicked(self, column: int) -> None:
        if column not in SORTABLE_COLUMNS:
            return
        if self._sort_column == column:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_column = column
            self._sort_desc = False
        self._refresh_headers()
        self.rebuild()

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        action = QAction(t("remove_selected"), self)
        action.triggered.connect(self.remove_selected)
        menu.addAction(action)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _write_status(self, row: int, track: Track) -> None:
        label = track.fail_label if track.status == TrackStatus.FAILED and track.fail_label else track.status.value
        item = self.table.item(row, 5)
        if item:
            item.setText(status_text(label))
            item.setForeground(QColor(STATUS_COLORS.get(track.status, MUTED)))
            item.setToolTip(track.error)
            item.setData(UID_ROLE, track.uid)
        error_item = self.table.item(row, 6)
        if error_item:
            error_item.setText(track.error)
            error_item.setToolTip(track.error)
        progress_item = self.table.item(row, 3)
        if progress_item:
            progress_item.setData(Qt.ItemDataRole.DisplayRole, int(track.progress if track.status != TrackStatus.DONE else 100))
