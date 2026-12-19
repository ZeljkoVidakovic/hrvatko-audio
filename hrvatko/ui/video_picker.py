"""Dialog for choosing which discovered videos to download."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hrvatko.discover import DiscoveredVideo
from hrvatko.i18n import t
from hrvatko.resources import app_icon_file
from hrvatko.ytdlp import VIDEO_QUALITIES, VIDEO_QUALITY_LABELS


class VideoPickerDialog(QDialog):
    def __init__(
        self,
        videos: list[DiscoveredVideo],
        quality: str = "best",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.videos = list(videos)
        self.setMinimumSize(760, 460)
        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        layout = QVBoxLayout(self)
        self.intro = QLabel()
        self.intro.setWordWrap(True)
        layout.addWidget(self.intro)

        top = QHBoxLayout()
        self.master_check = QCheckBox()
        self.master_check.setTristate(True)
        self.master_check.stateChanged.connect(self._on_master_changed)
        self.select_all_btn = QPushButton()
        self.select_all_btn.clicked.connect(self._toggle_all)
        self.selected_label = QLabel()
        self.selected_label.setObjectName("mutedLabel")
        top.addWidget(self.master_check)
        top.addWidget(self.select_all_btn)
        top.addWidget(self.selected_label, 1)
        layout.addLayout(top)

        self.table = QTableWidget(0, 5)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)

        quality_row = QHBoxLayout()
        self.quality_label = QLabel()
        self.quality_combo = QComboBox()
        for key in VIDEO_QUALITIES:
            self.quality_combo.addItem(VIDEO_QUALITY_LABELS[key], key)
        index = max(0, self.quality_combo.findData(quality))
        self.quality_combo.setCurrentIndex(index)
        quality_row.addWidget(self.quality_label)
        quality_row.addWidget(self.quality_combo, 1)
        layout.addLayout(quality_row)

        buttons = QHBoxLayout()
        self.cancel_btn = QPushButton()
        self.cancel_btn.clicked.connect(self.reject)
        self.download_btn = QPushButton()
        self.download_btn.setObjectName("primaryButton")
        self.download_btn.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.download_btn)
        layout.addLayout(buttons)

        self._updating = False
        self._fill()
        self.table.itemChanged.connect(self._on_item_changed)
        self.retranslate()
        self._refresh_selection_ui()

    def retranslate(self) -> None:
        self.setWindowTitle(t("picker_title"))
        self.intro.setText(t("picker_intro", count=len(self.videos)))
        self.table.setHorizontalHeaderLabels(
            ["", t("col_title"), t("col_duration"), t("col_resolution"), t("col_source")]
        )
        self.quality_label.setText(t("video_quality"))
        current = self.quality_combo.currentData()
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        for key in VIDEO_QUALITIES:
            label_key = f"quality_{key}"
            self.quality_combo.addItem(t(label_key), key)
        self.quality_combo.setCurrentIndex(max(0, self.quality_combo.findData(current or "best")))
        self.quality_combo.blockSignals(False)
        self.master_check.setText(t("picker_select_all"))
        self.cancel_btn.setText(t("cancel"))
        self.download_btn.setText(t("picker_download"))
        self._refresh_selection_ui()

    def selected_videos(self) -> list[DiscoveredVideo]:
        chosen: list[DiscoveredVideo] = []
        for row, video in enumerate(self.videos):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                chosen.append(video)
        return chosen

    def selected_quality(self) -> str:
        return str(self.quality_combo.currentData() or "best")

    def _fill(self) -> None:
        self.table.setRowCount(0)
        for video in self.videos:
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            check.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(row, 0, check)
            title = QTableWidgetItem(video.title)
            title.setToolTip(video.url)
            self.table.setItem(row, 1, title)
            self.table.setItem(row, 2, QTableWidgetItem(video.duration))
            self.table.setItem(row, 3, QTableWidgetItem(video.resolution))
            self.table.setItem(row, 4, QTableWidgetItem(video.source))

    def _checked_count(self) -> int:
        return len(self.selected_videos())

    def _refresh_selection_ui(self) -> None:
        selected = self._checked_count()
        total = len(self.videos)
        self.selected_label.setText(t("picker_selected", selected=selected, total=total))
        all_on = total > 0 and selected == total
        self.select_all_btn.setText(t("picker_deselect_all") if all_on else t("picker_select_all"))
        self._updating = True
        if selected == 0:
            self.master_check.setCheckState(Qt.CheckState.Unchecked)
        elif selected == total:
            self.master_check.setCheckState(Qt.CheckState.Checked)
        else:
            self.master_check.setCheckState(Qt.CheckState.PartiallyChecked)
        self._updating = False

    def _set_all(self, checked: bool) -> None:
        self._updating = True
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item:
                item.setCheckState(state)
        self._updating = False
        self._refresh_selection_ui()

    def _select_all(self) -> None:
        self._set_all(True)

    def _toggle_all(self) -> None:
        self._set_all(self._checked_count() != len(self.videos))

    def _on_master_changed(self, _state: int) -> None:
        if self._updating:
            return
        self._set_all(self.master_check.checkState() != Qt.CheckState.Unchecked)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating or item.column() != 0:
            return
        self._refresh_selection_ui()
