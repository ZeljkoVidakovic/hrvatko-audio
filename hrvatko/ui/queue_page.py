"""One download queue tab: track table, progress, and controls."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrvatko.i18n import status_text, t
from hrvatko.models import ACTIVE_STATUSES, Track, TrackStatus
from hrvatko.sizes import apply_estimate, format_size, queue_size_bytes
from hrvatko.ui.styles import ACCENT, BORDER, ERR, INFO, MUTED, OK, TEXT, WARN
from hrvatko.ytdlp import quality_label

INSERT_CHUNK = 80
BULK_INSERT_THRESHOLD = 100
SORT_DEBOUNCE_MS = 150
UID_ROLE = Qt.ItemDataRole.UserRole
PROGRESS_ROLE = Qt.ItemDataRole.UserRole + 1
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


class ProgressDelegate(QStyledItemDelegate):
    """Paint a progress bar in the table cell without creating a QWidget per row."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)

        raw = index.data(PROGRESS_ROLE)
        if raw is None:
            raw = index.data(Qt.ItemDataRole.DisplayRole)
        try:
            percent = max(0, min(100, int(raw or 0)))
        except (TypeError, ValueError):
            percent = 0

        rect = option.rect.adjusted(8, 8, -8, -8)
        if rect.width() <= 2 or rect.height() <= 2:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(BORDER)))
        painter.setBrush(QColor("#12151d"))
        painter.drawRoundedRect(rect, 4, 4)
        if percent > 0:
            fill = QRect(rect)
            fill.setWidth(max(2, int(rect.width() * percent / 100)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawRoundedRect(fill, 4, 4)
        painter.setPen(QColor(TEXT))
        painter.drawText(option.rect, Qt.AlignmentFlag.AlignCenter, f"{percent}%")
        painter.restore()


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
        self.track_by_uid: dict[str, Track] = {}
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
        self._batch_sorting_was_enabled = False
        self._sort_timer = QTimer(self)
        self._sort_timer.setSingleShot(True)
        self._sort_timer.setInterval(SORT_DEBOUNCE_MS)
        self._sort_timer.timeout.connect(self._apply_deferred_sort)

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
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.progress_delegate = ProgressDelegate(self.table)
        self.table.setItemDelegateForColumn(3, self.progress_delegate)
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
        self.table.cellClicked.connect(self._on_cell_clicked)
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
        for row in range(self.table.rowCount()):
            uid = self.uid_for_row(row)
            track = self.track(uid)
            if track is not None:
                self._write_status(row, track)
                remove_item = self.table.item(row, 7)
                if remove_item:
                    remove_item.setToolTip(t("remove"))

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

    def _needs_status_sort(self) -> bool:
        return self._active_first or self._sort_column in {3, 5}

    def _schedule_status_sort(self) -> None:
        if self._needs_status_sort():
            self._sort_timer.start()

    def _apply_deferred_sort(self) -> None:
        self._refresh_order()

    def _refresh_order(self) -> None:
        displayed = [self.uid_for_row(row) for row in range(self.table.rowCount())]
        wanted = [track.uid for track in self._display_tracks()]
        if displayed != wanted:
            self.rebuild()

    def _remember_track(self, track: Track) -> None:
        self.tracks.append(track)
        self.track_by_uid[track.uid] = track

    def add_track(self, track: Track) -> None:
        apply_estimate(track, self.format_key)
        self._remember_track(track)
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
        if len(items) <= BULK_INSERT_THRESHOLD:
            self._begin_bulk_update()
            try:
                for track in items:
                    apply_estimate(track, self.format_key)
                    self._remember_track(track)
                    self._append_row(track)
                self.refresh_summary()
            finally:
                self._end_bulk_update()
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
        self._begin_bulk_update()
        self._insert_next_chunk()

    def _begin_bulk_update(self) -> None:
        self._batch_sorting_was_enabled = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setUpdatesEnabled(False)

    def _end_bulk_update(self) -> None:
        self.table.setUpdatesEnabled(True)
        self.table.setSortingEnabled(self._batch_sorting_was_enabled)
        self.table.viewport().update()

    def _insert_next_chunk(self) -> None:
        chunk = self._batch_queue[:INSERT_CHUNK]
        self._batch_queue = self._batch_queue[INSERT_CHUNK:]
        for track in chunk:
            apply_estimate(track, self.format_key)
            self._remember_track(track)
            self._append_row(track)
        self._batch_done += len(chunk)
        self.refresh_summary()
        if self._batch_on_progress:
            self._batch_on_progress(self._batch_done, self._batch_total)
        if self._batch_queue:
            QTimer.singleShot(0, self._insert_next_chunk)
            return
        self._end_bulk_update()
        if self._active_first or self._sort_column is not None:
            self.rebuild()
        done = self._batch_on_done
        self._batch_on_done = None
        self._batch_on_progress = None
        if done:
            done()

    def track(self, uid: str) -> Track | None:
        return self.track_by_uid.get(uid)

    def rebuild(self) -> None:
        self._sort_timer.stop()
        sorting_was_enabled = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(0)
            self.row_by_uid.clear()
            self.track_by_uid = {track.uid: track for track in self.tracks}
            for track in self._display_tracks():
                self._append_row(track)
            self.refresh_summary()
        finally:
            self.table.setUpdatesEnabled(True)
            self.table.setSortingEnabled(sorting_was_enabled)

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
        self._write_progress(row, track)
        eta_text = t("eta", eta=eta) if eta else ""
        speed_item = self.table.item(row, 4)
        if speed_item:
            speed_item.setText("  ·  ".join(part for part in (speed, eta_text) if part))
        if quality:
            quality_item = self.table.item(row, 2)
            if quality_item:
                quality_item.setText(quality)
        self.refresh_summary()

    def apply_status(self, uid: str, status: str, error: str) -> None:
        track = self.track(uid)
        row = self.row_by_uid.get(uid)
        if track is None or row is None:
            return
        previous = track.status
        track.status = TrackStatus(status)
        track.error = error
        self._write_status(row, track)
        if track.status == TrackStatus.DONE:
            track.progress = 100
            self._write_progress(row, track)
        if track.status != previous:
            self._schedule_status_sort()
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

    def _write_progress(self, row: int, track: Track) -> None:
        percent = int(track.progress if track.status != TrackStatus.DONE else 100)
        progress_item = self.table.item(row, 3)
        if progress_item is None:
            progress_item = QTableWidgetItem("")
            progress_item.setData(UID_ROLE, track.uid)
            self.table.setItem(row, 3, progress_item)
        progress_item.setData(Qt.ItemDataRole.DisplayRole, percent)
        progress_item.setData(PROGRESS_ROLE, percent)
        self.table.viewport().update()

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
        progress_item = QTableWidgetItem("")
        progress_item.setData(UID_ROLE, track.uid)
        percent = int(track.progress if track.status != TrackStatus.DONE else 100)
        progress_item.setData(Qt.ItemDataRole.DisplayRole, percent)
        progress_item.setData(PROGRESS_ROLE, percent)
        self.table.setItem(row, 3, progress_item)
        self.table.setItem(row, 4, QTableWidgetItem(""))
        status_item = QTableWidgetItem("")
        status_item.setData(UID_ROLE, track.uid)
        self.table.setItem(row, 5, status_item)
        error_item = QTableWidgetItem(track.error)
        error_item.setToolTip(track.error)
        self.table.setItem(row, 6, error_item)
        remove_item = QTableWidgetItem("×")
        remove_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        remove_item.setToolTip(t("remove"))
        remove_item.setData(UID_ROLE, track.uid)
        self.table.setItem(row, 7, remove_item)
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
        self.track_by_uid = {track.uid: track for track in self.tracks}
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

    def _on_cell_clicked(self, row: int, column: int) -> None:
        if column != 7:
            return
        uid = self.uid_for_row(row)
        if uid:
            self.remove_requested.emit(self.queue_id, [uid])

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
        self._write_progress(row, track)
