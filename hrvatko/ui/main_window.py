"""Main window: music/video modes, multi-queue tabs, and live log."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from hrvatko import __app_name__, __version__
from hrvatko.binaries import check_binaries, ytdlp_self_update_target
from hrvatko.setup_binaries import auto_setup_enabled
from hrvatko.config import increment_total_downloads, load_config, save_config, should_show_donate_toast
from hrvatko.discover import DiscoveredVideo, discovery_action
from hrvatko.errors import classify_error, short_status
from hrvatko.i18n import set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.queues import (
    MODE_SINGLES,
    SINGLES_ID,
    delete_playlist_folder,
    playlist_key,
    route_kind,
    tab_needs_close_confirm,
    tab_title,
    tab_visual_state,
)
from hrvatko.resources import app_icon_file, app_logo_file
from hrvatko.sizes import apply_actual_size, apply_estimate, parse_duration_seconds
from hrvatko.winicon import apply_native_window_icon
from hrvatko.ui.donate_dialog import DonateDialog
from hrvatko.ui.donate_toast import DonateToast
from hrvatko.ui.loading_overlay import LoadingOverlay
from hrvatko.ui.update_overlay import UpdateOverlay
from hrvatko.update_gate import should_show_update_overlay
from hrvatko.ui.queue_page import QueuePage
from hrvatko.ui.settings_dialog import SettingsDialog
from hrvatko.ui.setup_dialog import SetupDialog
from hrvatko.ui.tab_bar import StatusTabBar
from hrvatko.ui.video_picker import VideoPickerDialog
from hrvatko.self_update import can_self_update
from hrvatko.updater import request_app_exit
from hrvatko.updates import EXE_URL, NOTES_URL
from hrvatko.workers import (
    DiscoverWorker,
    DownloadManager,
    ExpandWorker,
    ReleaseCheckWorker,
    SelfUpdateWorker,
    SlotPool,
    UpdateWorker,
)
from hrvatko.youtube_auth import cookie_spec, signed_in
from hrvatko.ytdlp import VIDEO_QUALITIES, DownloadOptions, parse_urls

_HEADLESS_PLATFORMS = {"offscreen", "minimal", "minimalegl"}
MODES = ("music", "video", "anywhere")


def ui_is_headless() -> bool:
    """True for offscreen/minimal Qt platforms used by CI and pytest."""
    env_platform = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    if env_platform in _HEADLESS_PLATFORMS:
        return True
    app = QApplication.instance()
    if app is not None and str(app.platformName()).strip().lower() in _HEADLESS_PLATFORMS:
        return True
    return False


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.config = load_config()
        set_language(str(self.config.get("language", "en")))
        self.pages: dict[str, QueuePage] = {}
        self.managers: dict[str, DownloadManager] = {}
        self.playlist_ids: dict[str, str] = {}
        self._archive_skipped: dict[str, list[str]] = {}
        self.mode_queue_tabs: dict[str, QTabWidget] = {}
        self.mode_tab_bars: dict[str, StatusTabBar] = {}
        self.mode_url_boxes: dict[str, QPlainTextEdit] = {}
        self.mode_paste_labels: dict[str, QLabel] = {}
        self.mode_add_btns: dict[str, QPushButton] = {}
        self.mode_quality_combos: dict[str, QComboBox] = {}
        self.mode_quality_labels: dict[str, QLabel] = {}
        self.expand_worker: ExpandWorker | None = None
        self.discover_worker: DiscoverWorker | None = None
        self._pending_inserts = 0
        self._expand_finished = False
        self._expand_added = 0
        self._active_mode = "music"
        self._pending_discoveries: list[tuple[str, list[DiscoveredVideo]]] = []
        self.update_worker: UpdateWorker | None = None
        self.release_worker: ReleaseCheckWorker | None = None
        self.self_update_worker: SelfUpdateWorker | None = None
        self.setup_dialog: SetupDialog | None = None
        self._setup_running = False
        self._release_manual = False
        self._last_release: dict = {}
        self.pool = SlotPool(int(self.config.get("concurrency", 2)))
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )

        self.setWindowTitle(__app_name__)
        icon = QIcon()
        icon_path = app_icon_file()
        logo_path = app_logo_file()
        if icon_path.is_file():
            icon.addFile(str(icon_path))
        if logo_path.is_file():
            icon.addFile(str(logo_path))
        if not icon.isNull():
            self.setWindowIcon(icon)
        self.resize(
            int(self.config.get("window_width", 1280)),
            int(self.config.get("window_height", 820)),
        )
        self.setMinimumSize(1040, 700)

        self._build_ui()
        self._connect()
        self._apply_config_to_controls()
        self._refresh_binary_banner()
        self._refresh_youtube_badge()
        self._startup_binary_timer = QTimer(self)
        self._startup_binary_timer.setSingleShot(True)
        self._startup_binary_timer.timeout.connect(self._startup_binary_check)
        self._startup_binary_timer.start(200)
        self._startup_release_timer = QTimer(self)
        self._startup_release_timer.setSingleShot(True)
        self._startup_release_timer.timeout.connect(self._startup_release_check)
        self._startup_release_timer.start(1200)
        QTimer.singleShot(400, self._show_startup_donate_toast)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.logo_label = QLabel()
        self.logo_label.setFixedSize(48, 48)
        icon_path = app_logo_file()
        if icon_path.is_file():
            from PySide6.QtGui import QPixmap

            logo = QPixmap(str(icon_path))
            if not logo.isNull():
                self.logo_label.setPixmap(
                    logo.scaled(48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )
        header.addWidget(self.logo_label, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        self.title_label = QLabel(__app_name__)
        self.title_label.setObjectName("titleLabel")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("subtitleLabel")
        titles.addWidget(self.title_label)
        titles.addWidget(self.subtitle)
        header.addLayout(titles, 1)
        self.header_links = QFrame()
        self.header_links.setObjectName("headerLinks")
        links = QVBoxLayout(self.header_links)
        links.setContentsMargins(12, 8, 12, 8)
        links.setSpacing(4)
        self.site_link = QLabel()
        self.site_link.setOpenExternalLinks(True)
        self.site_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.browser_link = QLabel()
        self.browser_link.setOpenExternalLinks(True)
        self.browser_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        links.addWidget(self.site_link, 0, Qt.AlignmentFlag.AlignRight)
        links.addWidget(self.browser_link, 0, Qt.AlignmentFlag.AlignRight)
        header.addWidget(self.header_links, 0, Qt.AlignmentFlag.AlignTop)
        self.youtube_btn = QPushButton()
        self.settings_btn = QPushButton()
        header.addWidget(self.youtube_btn, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(self.settings_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        actions = QHBoxLayout()
        self.check_updates_btn = QPushButton()
        self.download_app_btn = QPushButton()
        self.download_app_btn.setObjectName("primaryButton")
        self.donate_btn = QPushButton()
        self.update_notice = QLabel()
        self.update_notice.setObjectName("mutedLabel")
        self.update_notice.setWordWrap(True)
        actions.addWidget(self.check_updates_btn)
        actions.addWidget(self.download_app_btn)
        actions.addWidget(self.donate_btn)
        actions.addWidget(self.update_notice, 1)
        layout.addLayout(actions)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        banner_layout = QHBoxLayout(self.banner)
        self.banner_label = QLabel()
        self.banner_label.setWordWrap(True)
        self.banner_install = QPushButton()
        self.banner_install.setObjectName("primaryButton")
        self.banner_settings = QPushButton()
        banner_layout.addWidget(self.banner_label, 1)
        banner_layout.addWidget(self.banner_install)
        banner_layout.addWidget(self.banner_settings)
        layout.addWidget(self.banner)

        shared = QFrame()
        shared.setObjectName("card")
        shared_layout = QVBoxLayout(shared)
        folder_row = QHBoxLayout()
        self.folder_label = QLabel()
        folder_row.addWidget(self.folder_label)
        self.folder_edit = QLineEdit()
        self.browse_btn = QPushButton()
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(self.browse_btn)
        shared_layout.addLayout(folder_row)
        options = QHBoxLayout()
        self.archive_check = QCheckBox()
        options.addWidget(self.archive_check)
        options.addStretch(1)
        self.update_btn = QPushButton()
        options.addWidget(self.update_btn)
        shared_layout.addLayout(options)
        layout.addWidget(shared)

        self.mode_tabs = QTabWidget()
        self.mode_tabs.setObjectName("modeTabs")
        self.mode_tabs.setDocumentMode(True)
        for mode in MODES:
            self.mode_tabs.addTab(self._build_mode_panel(mode), "")
        layout.addWidget(self.mode_tabs, 1)

        self.url_box = self.mode_url_boxes["music"]
        self.add_btn = self.mode_add_btns["music"]
        self.paste_label = self.mode_paste_labels["music"]
        self.format_combo = self.mode_quality_combos["music"]
        self.format_label = self.mode_quality_labels["music"]
        self.tabs = self.mode_queue_tabs["music"]
        self.tab_bar = self.mode_tab_bars["music"]

        log_wrap = QWidget()
        log_layout = QVBoxLayout(log_wrap)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_header = QHBoxLayout()
        self.log_label = QLabel()
        self.log_toggle = QPushButton()
        log_header.addWidget(self.log_label)
        log_header.addStretch(1)
        log_header.addWidget(self.log_toggle)
        log_layout.addLayout(log_header)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(4000)
        self.log_view.setFixedHeight(140)
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_wrap)
        self._log_visible = False
        self.log_view.setVisible(False)
        self.overlay = LoadingOverlay(self)
        self.overlay.hide()
        self.update_overlay = UpdateOverlay(self)
        self.update_overlay.hide()
        self.update_overlay.update_requested.connect(self._on_update_requested)
        self.update_overlay.open_download_page.connect(self._open_download_page)
        self.donate_toast = DonateToast(self)
        self.donate_toast.donate_clicked.connect(self._open_donate)
        self.donate_toast.hide()

        QShortcut(QKeySequence("Ctrl+Return"), self, self._add_to_queue)
        QShortcut(QKeySequence("Ctrl+O"), self, self._browse_folder)
        self.retranslate()

    def _build_mode_panel(self, mode: str) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 8, 0, 0)

        input_card = QFrame()
        input_card.setObjectName("card")
        input_layout = QVBoxLayout(input_card)
        paste_label = QLabel()
        input_layout.addWidget(paste_label)
        url_box = QPlainTextEdit()
        url_box.setFixedHeight(92)
        input_layout.addWidget(url_box)

        url_row = QHBoxLayout()
        add_btn = QPushButton()
        add_btn.setObjectName("primaryButton")
        url_row.addWidget(add_btn)
        if mode == "music":
            self.resolve_label = QLabel("")
            self.resolve_label.setObjectName("mutedLabel")
            url_row.addWidget(self.resolve_label, 1)
        else:
            url_row.addStretch(1)
        input_layout.addLayout(url_row)

        quality_row = QHBoxLayout()
        quality_label = QLabel()
        quality_combo = QComboBox()
        quality_row.addWidget(quality_label)
        quality_row.addWidget(quality_combo)
        quality_row.addStretch(1)
        input_layout.addLayout(quality_row)
        layout.addWidget(input_card)

        tabs = QTabWidget()
        tab_bar = StatusTabBar()
        tabs.setTabBar(tab_bar)
        tabs.setTabsClosable(False)
        tabs.setDocumentMode(True)
        tab_bar.close_requested.connect(lambda index, current=mode: self._close_tab(index, current))
        layout.addWidget(tabs, 1)

        self.mode_url_boxes[mode] = url_box
        self.mode_paste_labels[mode] = paste_label
        self.mode_add_btns[mode] = add_btn
        self.mode_quality_combos[mode] = quality_combo
        self.mode_quality_labels[mode] = quality_label
        self.mode_queue_tabs[mode] = tabs
        self.mode_tab_bars[mode] = tab_bar
        add_btn.clicked.connect(lambda _checked=False, current=mode: self._add_to_queue(current))
        quality_combo.currentIndexChanged.connect(self._on_format_changed)

        singles_id = MODE_SINGLES[mode]
        self._add_page(singles_id, "singles", t("singles"), mode)
        return panel

    def _connect(self) -> None:
        self.browse_btn.clicked.connect(self._browse_folder)
        self.settings_btn.clicked.connect(lambda: self._open_settings(0))
        self.banner_install.clicked.connect(lambda: self.start_tool_setup(force=True))
        self.banner_settings.clicked.connect(lambda: self._open_settings(0))
        self.youtube_btn.clicked.connect(lambda: self._open_settings(1))
        self.check_updates_btn.clicked.connect(lambda: self._check_release(manual=True))
        self.download_app_btn.clicked.connect(self._open_desktop_download)
        self.donate_btn.clicked.connect(self._open_donate)
        self.update_btn.clicked.connect(self._update_ytdlp)
        self.log_toggle.clicked.connect(self._toggle_log)
        self.folder_edit.editingFinished.connect(self._persist_from_controls)
        self.archive_check.toggled.connect(self._persist_from_controls)
        self.mode_tabs.currentChanged.connect(self._on_mode_changed)

    def current_mode(self) -> str:
        index = self.mode_tabs.currentIndex()
        if 0 <= index < len(MODES):
            return MODES[index]
        return "music"

    def retranslate(self) -> None:
        self.subtitle.setText(t("app_subtitle"))
        self.site_link.setText(f'<a href="https://hrvatko.com">{t("site_home")}</a>')
        self.browser_link.setText(f'<a href="https://hrvatko.com/downloader">{t("open_in_browser")}</a>')
        self.settings_btn.setText(t("settings"))
        self.check_updates_btn.setText(t("check_updates"))
        self.download_app_btn.setText(t("download_desktop"))
        self.donate_btn.setText(t("donate"))
        self.banner_install.setText(t("install_repair_tools"))
        self.banner_settings.setText(t("open_settings"))
        if hasattr(self, "setup_dialog") and self.setup_dialog is not None:
            self.setup_dialog.retranslate()
        self.mode_tabs.setTabText(0, t("mode_music"))
        self.mode_tabs.setTabText(1, t("mode_video"))
        self.mode_tabs.setTabText(2, t("mode_anywhere"))
        self.mode_paste_labels["music"].setText(t("paste_urls"))
        self.mode_paste_labels["video"].setText(t("paste_video"))
        self.mode_paste_labels["anywhere"].setText(t("paste_anywhere"))
        self.mode_url_boxes["music"].setPlaceholderText(t("url_placeholder"))
        self.mode_url_boxes["video"].setPlaceholderText(t("url_placeholder"))
        self.mode_url_boxes["anywhere"].setPlaceholderText(t("url_placeholder_anywhere"))
        self.mode_add_btns["music"].setText(t("add_to_queue"))
        self.mode_add_btns["video"].setText(t("add_to_queue"))
        self.mode_add_btns["anywhere"].setText(t("find_videos"))
        self.folder_label.setText(t("output_folder"))
        self.browse_btn.setText(t("browse"))
        self._fill_quality_combo("music", audio=True)
        self._fill_quality_combo("video", audio=False)
        self._fill_quality_combo("anywhere", audio=False)
        self.archive_check.setText(t("skip_archive_video") if self.current_mode() != "music" else t("skip_archive"))
        self.update_btn.setText(t("update_ytdlp"))
        self.log_label.setText(t("live_log"))
        self.log_toggle.setText(t("hide_log") if self._log_visible else t("show_log"))
        self.youtube_btn.setToolTip(t("youtube_badge_tip"))
        if hasattr(self, "overlay"):
            self.overlay.retranslate()
        if hasattr(self, "update_overlay"):
            self.update_overlay.retranslate()
        if hasattr(self, "donate_toast"):
            self.donate_toast.retranslate()
        for page in self.pages.values():
            page.retranslate()
        self._refresh_tab_titles()
        self._refresh_youtube_badge()
        self._refresh_binary_banner()

    def _fill_quality_combo(self, mode: str, audio: bool) -> None:
        combo = self.mode_quality_combos[mode]
        label = self.mode_quality_labels[mode]
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        if audio:
            label.setText(t("format"))
            combo.addItem(t("format_mp3"), "mp3")
            combo.addItem(t("format_original"), "original")
            combo.addItem(t("format_flac"), "flac")
        else:
            label.setText(t("video_quality"))
            for key in VIDEO_QUALITIES:
                combo.addItem(t(f"quality_{key}"), key)
        if current:
            combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)

    def _apply_config_to_controls(self) -> None:
        self.folder_edit.setText(self.config.get("download_dir", ""))
        fmt = self.config.get("format", "mp3")
        quality = self.config.get("video_quality", "best")
        self.mode_quality_combos["music"].setCurrentIndex(max(0, self.mode_quality_combos["music"].findData(fmt)))
        self.mode_quality_combos["video"].setCurrentIndex(max(0, self.mode_quality_combos["video"].findData(quality)))
        self.mode_quality_combos["anywhere"].setCurrentIndex(
            max(0, self.mode_quality_combos["anywhere"].findData(quality))
        )
        self.archive_check.setChecked(bool(self.config.get("use_archive", True)))
        active_first = bool(self.config.get("active_downloads_first", False))
        for page in self.pages.values():
            page.set_active_first(active_first)
        mode = str(self.config.get("mode", "music"))
        if mode in MODES:
            self.mode_tabs.setCurrentIndex(MODES.index(mode))
        for page in self.pages.values():
            page.format_key = fmt if page.media_kind == "audio" else quality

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
            if self._should_auto_setup():
                self.start_tool_setup(force=False)
                return
            message = self.binaries.missing_message()
            if ui_is_headless() or not self.isVisible():
                self._append_log(message)
            else:
                QMessageBox.warning(self, __app_name__, message)

    def _should_auto_setup(self) -> bool:
        if ui_is_headless() and not auto_setup_enabled():
            return False
        return auto_setup_enabled()

    def start_tool_setup(self, force: bool = False) -> None:
        if self._setup_running:
            return
        self._setup_running = True
        dialog = SetupDialog(self, force=force)
        self.setup_dialog = dialog
        dialog.start_setup()
        accepted = dialog.exec() == SetupDialog.DialogCode.Accepted
        self._setup_running = False
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )
        self._refresh_binary_banner()
        if accepted and self.binaries.ok:
            if self.binaries.ytdlp:
                version = self.binaries.ytdlp_version or "found"
                self._append_log(f"yt-dlp: {self.binaries.ytdlp} ({version})")
            if self.binaries.ffmpeg:
                version = self.binaries.ffmpeg_version or "found"
                self._append_log(f"ffmpeg: {self.binaries.ffmpeg} ({version})")
            self._append_log(t("setup_ready"))
        elif not self.binaries.ok:
            self._append_log(self.binaries.missing_message())

    def _startup_release_check(self) -> None:
        if ui_is_headless() or not self.isVisible():
            return
        self._check_release(manual=False)

    def _refresh_binary_banner(self) -> None:
        if self.binaries.ok:
            self.banner.hide()
        else:
            self.banner_label.setText(self.binaries.missing_message())
            self.banner_install.setVisible(sys.platform == "win32" or auto_setup_enabled())
            self.banner.show()

    def _refresh_youtube_badge(self) -> None:
        if signed_in(self.config):
            self.youtube_btn.setText(t("youtube_signed_in"))
        else:
            self.youtube_btn.setText(t("youtube_signed_out"))

    def _add_page(self, queue_id: str, kind: str, name: str, mode: str = "music") -> QueuePage:
        page = QueuePage(queue_id, kind, name, self)
        page.set_active_first(bool(self.config.get("active_downloads_first", False)))
        page.active_first_changed.connect(self._on_active_first_changed)
        page.mode = mode
        page.media_kind = "audio" if mode == "music" else "video"
        combo = self.mode_quality_combos.get(mode)
        page.format_key = combo.currentData() if combo is not None and combo.currentData() else (
            "mp3" if mode == "music" else "best"
        )
        page.start_requested.connect(self._start_tab)
        page.pause_requested.connect(self._pause_tab)
        page.stop_requested.connect(self._stop_tab)
        page.retry_requested.connect(self._retry_tab)
        page.clear_requested.connect(self._clear_tab)
        page.clear_failed_requested.connect(self._clear_failed)
        page.remove_requested.connect(self._remove_tracks)
        page.open_requested.connect(self._open_output)
        manager = DownloadManager(self.pool, self)
        manager.log.connect(self._append_log)
        manager.track_progress.connect(self._on_progress)
        manager.track_status.connect(self._on_status)
        manager.track_finished.connect(self._on_track_finished)
        manager.queue_idle.connect(lambda qid=queue_id: self._on_queue_idle(qid))
        manager.slot_freed.connect(self._pump_all)
        self.pages[queue_id] = page
        self.managers[queue_id] = manager
        tabs = self.mode_queue_tabs[mode]
        tabs.addTab(page, tab_title(kind, name, page.tracks, t("singles")))
        self._refresh_tab_state(queue_id)
        return page

    def _page_for_url(self, url: str, tracks: list[Track], mode: str) -> QueuePage:
        if route_kind(url, tracks) == "singles":
            return self.pages[MODE_SINGLES[mode]]
        title = next((track.playlist_title for track in tracks if track.playlist_title), "") or t("playlist_fallback")
        key = playlist_key(title) if mode == "music" else f"{mode}:{playlist_key(title)}"
        existing = self.playlist_ids.get(key)
        if existing and existing in self.pages:
            return self.pages[existing]
        queue_id = uuid4().hex
        self.playlist_ids[key] = queue_id
        page = self._add_page(queue_id, "playlist", title, mode)
        self.mode_queue_tabs[mode].setCurrentWidget(page)
        return page

    def _add_to_queue(self, mode: str | None = None) -> None:
        mode = mode or self.current_mode()
        self._active_mode = mode
        if (self.expand_worker and self.expand_worker.isRunning()) or (
            self.discover_worker and self.discover_worker.isRunning()
        ):
            return
        youtube_only = mode in {"music", "video"}
        urls = parse_urls(self.mode_url_boxes[mode].toPlainText(), youtube_only=youtube_only)
        if not urls:
            message = t("need_youtube_urls") if youtube_only else t("need_page_urls")
            QMessageBox.information(self, __app_name__, message)
            return
        if not self.binaries.ytdlp:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return
        browser, cookies_file = cookie_spec(self.config)
        self.mode_add_btns[mode].setEnabled(False)
        if hasattr(self, "resolve_label"):
            self.resolve_label.setText(t("searching_videos") if mode == "anywhere" else t("checking_playlist"))
        self._pending_inserts = 0
        self._expand_finished = False
        self._expand_added = 0
        self._pending_discoveries = []
        if mode == "anywhere":
            self.overlay.show_searching()
            worker = DiscoverWorker(urls, self.binaries.ytdlp, browser, cookies_file, self)
            worker.log.connect(self._append_log)
            worker.url_videos.connect(self._on_url_videos)
            worker.url_failed.connect(self._on_discover_failed)
            worker.finished_ok.connect(self._on_expand_finished)
            self.discover_worker = worker
            worker.start()
            return
        self.overlay.show_checking()
        worker = ExpandWorker(urls, self.binaries.ytdlp, browser, cookies_file, self)
        worker.log.connect(self._append_log)
        worker.url_tracks.connect(self._on_url_tracks)
        worker.url_failed.connect(self._on_url_failed)
        worker.finished_ok.connect(self._on_expand_finished)
        self.expand_worker = worker
        worker.start()

    def _tag_tracks(self, tracks: list[Track], mode: str) -> list[Track]:
        quality = str(self.mode_quality_combos[mode].currentData() or ("mp3" if mode == "music" else "best"))
        for track in tracks:
            track.media_kind = "audio" if mode == "music" else "video"
            if mode != "music":
                track.video_quality = quality
            apply_estimate(track, quality)
        return tracks

    def _on_url_tracks(self, url: str, tracks: object) -> None:
        items = self._tag_tracks(list(tracks) if isinstance(tracks, list) else [], self._active_mode)
        page = self._page_for_url(url, items, self._active_mode)
        self._pending_inserts += 1
        if self.overlay.isVisible():
            self.overlay.show_adding(0, len(items))

        def _progress(done: int, total: int) -> None:
            if self.overlay.isVisible():
                self.overlay.show_adding(done, total)
            if hasattr(self, "resolve_label"):
                self.resolve_label.setText(t("adding_tracks", done=done, total=total))

        def _done() -> None:
            self._refresh_tab_titles()
            self._refresh_tab_state(page.queue_id)
            self._pending_inserts = max(0, self._pending_inserts - 1)
            self._finish_expand_if_ready()

        page.add_tracks(items, on_progress=_progress, on_done=_done)

    def _on_url_videos(self, url: str, videos: object) -> None:
        items = list(videos) if isinstance(videos, list) else []
        self._pending_discoveries.append((url, items))

    def _on_discover_failed(self, url: str, error: str) -> None:
        self._append_log(f"{url}: {error}")
        if not ui_is_headless() and self.isVisible():
            QMessageBox.information(self, __app_name__, t("no_videos_found"))

    def _on_url_failed(self, url: str, error: str) -> None:
        label = short_status(error)
        shown = error
        if classify_error(error) == "auth" and not signed_in(self.config):
            shown = f"{error} — {t('signin_hint')}"
        track = Track(
            title=url,
            url=url,
            status=TrackStatus.FAILED,
            error=shown,
            fail_label=label,
            media_kind="audio" if self._active_mode == "music" else "video",
        )
        page = self.pages[MODE_SINGLES[self._active_mode]]
        page.add_track(track)
        self._refresh_tab_titles()
        self._refresh_tab_state(page.queue_id)

    def _on_expand_finished(self, added: int) -> None:
        self._expand_finished = True
        self._expand_added = added
        if self._active_mode == "anywhere":
            self._finish_discovery()
            return
        self._finish_expand_if_ready()

    def _finish_discovery(self) -> None:
        mode = "anywhere"
        quality = str(self.mode_quality_combos[mode].currentData() or "best")
        added = 0
        collected: list[DiscoveredVideo] = []
        source_url = ""
        for url, videos in self._pending_discoveries:
            source_url = url
            collected.extend(videos)
        action = discovery_action(collected)
        self.overlay.hide()
        if action == "none":
            if not ui_is_headless() and self.isVisible():
                QMessageBox.information(self, __app_name__, t("no_videos_found"))
            else:
                self._append_log(t("no_videos_found"))
        elif action == "single":
            added = self._queue_discovered(source_url or collected[0].url, collected, quality)
        else:
            dialog = VideoPickerDialog(collected, quality, self)
            if dialog.exec() == VideoPickerDialog.DialogCode.Accepted:
                chosen = dialog.selected_videos()
                quality = dialog.selected_quality()
                added = self._queue_discovered(source_url or (chosen[0].url if chosen else ""), chosen, quality)
        self._pending_discoveries = []
        self._expand_added = added
        self._finish_expand_if_ready()

    def _queue_discovered(self, source_url: str, videos: list[DiscoveredVideo], quality: str) -> int:
        tracks: list[Track] = []
        playlist = len(videos) > 1 and any(video.playlist_title for video in videos)
        for index, video in enumerate(videos, start=1):
            tracks.append(
                Track(
                    title=video.title,
                    url=video.url,
                    video_id=video.video_id,
                    playlist_title=video.playlist_title if playlist else "",
                    playlist_index=(video.playlist_index or index) if playlist else None,
                    media_kind="video",
                    video_quality=quality,
                    duration=video.duration,
                    duration_sec=parse_duration_seconds(video.duration),
                    resolution=video.resolution,
                    source=video.source,
                    quality="",
                )
            )
        if not tracks:
            return 0
        page = self._page_for_url(source_url, tracks, "anywhere")
        page.add_tracks(tracks)
        self._refresh_tab_titles()
        self._refresh_tab_state(page.queue_id)
        return len(tracks)

    def _finish_expand_if_ready(self) -> None:
        if not self._expand_finished or self._pending_inserts:
            return
        added = self._expand_added
        mode = self._active_mode
        self.mode_add_btns[mode].setEnabled(True)
        if hasattr(self, "resolve_label"):
            self.resolve_label.setText(t("added_tracks", count=added))
        if added:
            self.mode_url_boxes[mode].clear()
        self.overlay.hide()
        self._refresh_tab_titles()

    def _find_page(self, uid: str) -> QueuePage | None:
        for page in self.pages.values():
            if uid in page.track_by_uid:
                return page
        return None

    def _on_progress(self, uid: str, percent: float, speed: str, eta: str, quality: str) -> None:
        page = self._find_page(uid)
        if page:
            page.apply_progress(uid, percent, speed, eta, quality)

    def _on_status(self, uid: str, status: str, error: str) -> None:
        page = self._find_page(uid)
        if page:
            page.apply_status(uid, status, error)
            self._refresh_tab_titles()
            self._refresh_tab_state(page.queue_id)

    def _on_track_finished(self, uid: str, ok: bool, note: str) -> None:
        page = self._find_page(uid)
        if page:
            track = page.track(uid)
            if track and ok:
                apply_actual_size(track)
            page.apply_note(uid, ok, note)
            if ok and note == "Already in archive" and self.archive_check.isChecked():
                skipped = self._archive_skipped.setdefault(page.queue_id, [])
                if uid not in skipped:
                    skipped.append(uid)
        if ok:
            count = increment_total_downloads(self.config)
            if should_show_donate_toast(count, on_open=False):
                self.donate_toast.show_count(count)

    def _show_startup_donate_toast(self) -> None:
        count = int(self.config.get("total_downloads") or 0)
        if should_show_donate_toast(count, on_open=True):
            self.donate_toast.show_count(count)

    def _on_queue_idle(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        page.set_busy(False)
        self._append_log(t("queue_finished", name=page.name if page.kind == "playlist" else t("singles")))
        self._refresh_tab_state(queue_id)
        self._pump_all()
        self._offer_archive_redownload(queue_id)

    def _offer_archive_redownload(self, queue_id: str) -> None:
        skipped_ids = [uid for uid in self._archive_skipped.get(queue_id, []) if uid]
        self._archive_skipped[queue_id] = []
        if not skipped_ids or not self.archive_check.isChecked() or ui_is_headless():
            return
        page = self.pages.get(queue_id)
        if not page:
            return
        tracks = [page.track(uid) for uid in skipped_ids]
        ready = [track for track in tracks if track is not None]
        if not ready:
            return
        box = QMessageBox(self)
        box.setWindowTitle(__app_name__)
        box.setIcon(QMessageBox.Icon.Question)
        if len(ready) == 1:
            box.setText(t("archive_prompt"))
            box.setInformativeText(ready[0].title)
        else:
            box.setText(t("archive_prompt_many", count=len(ready)))
            box.setInformativeText("\n".join(track.title for track in ready[:12]))
        download = box.addButton(t("archive_download_anyway"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(t("archive_skip"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is download:
            self._redownload_anyway(queue_id, [track.uid for track in ready])

    def _redownload_anyway(self, queue_id: str, uids: list[str]) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        output = self._ready_folder()
        if output is None:
            return
        wanted = set(uids)
        queued = False
        for track in page.tracks:
            if track.uid not in wanted:
                continue
            track.status = TrackStatus.QUEUED
            track.error = ""
            track.fail_label = ""
            track.progress = 0.0
            track.force_download = True
            track.archive_skipped = False
            queued = True
        if not queued:
            return
        page.rebuild()
        self.pool.set_limit(int(self.config.get("concurrency", 2)))
        manager.configure(self._download_options(output, page), float(self.config.get("delay_seconds", 2.5)))
        page.set_busy(True)
        manager.start(page.tracks)
        self._refresh_tab_state(queue_id)
        self._pump_all()

    def _pump_all(self) -> None:
        for manager in self.managers.values():
            if manager.is_running():
                manager.pump()
        for queue_id in self.pages:
            self._refresh_tab_state(queue_id)

    def _download_options(self, output: Path, page: QueuePage) -> DownloadOptions:
        browser, cookies_file = cookie_spec(self.config)
        mode = getattr(page, "mode", "music")
        return DownloadOptions(
            ytdlp=self.binaries.ytdlp or "",
            ffmpeg=self.binaries.ffmpeg or "",
            output_dir=output,
            audio_format=str(self.mode_quality_combos["music"].currentData() or "mp3"),
            cookies_browser=browser,
            cookies_file=cookies_file,
            signed_in=signed_in(self.config),
            use_archive=self.archive_check.isChecked(),
            media_kind="audio" if mode == "music" else "video",
            video_quality=str(self.mode_quality_combos.get(mode, self.mode_quality_combos["video"]).currentData() or "best"),
        )

    def _ready_folder(self) -> Path | None:
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )
        self._refresh_binary_banner()
        if not self.binaries.ok:
            if self._should_auto_setup() or auto_setup_enabled():
                self.start_tool_setup(force=False)
                self.binaries = check_binaries(
                    self.config.get("ytdlp_path", ""),
                    self.config.get("ffmpeg_path", ""),
                )
                self._refresh_binary_banner()
            if not self.binaries.ok:
                QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
                return None
        self._persist_from_controls()
        output = Path(self.folder_edit.text().strip())
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, __app_name__, t("bad_folder", error=exc))
            return None
        return output

    def _start_tab(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        if manager.is_running():
            QMessageBox.information(self, __app_name__, t("already_running_tab"))
            return
        pending = [track for track in page.tracks if track.status in {TrackStatus.QUEUED, TrackStatus.FAILED}]
        if not pending:
            QMessageBox.information(self, __app_name__, t("need_tracks"))
            return
        output = self._ready_folder()
        if output is None:
            return
        self.pool.set_limit(int(self.config.get("concurrency", 2)))
        manager.configure(self._download_options(output, page), float(self.config.get("delay_seconds", 2.5)))
        page.set_busy(True)
        manager.start(page.tracks)
        self._refresh_tab_state(queue_id)
        self._pump_all()

    def _pause_tab(self, queue_id: str) -> None:
        manager = self.managers.get(queue_id)
        page = self.pages.get(queue_id)
        if not manager or not page or not manager.is_running():
            return
        if manager.is_paused():
            manager.resume()
            page.set_busy(True, paused=False)
        else:
            manager.pause()
            page.set_busy(True, paused=True)

    def _stop_tab(self, queue_id: str) -> None:
        manager = self.managers.get(queue_id)
        if manager and (manager.is_running() or manager.active_count()):
            manager.stop()
            self._refresh_tab_state(queue_id)

    def _retry_tab(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        if not page:
            return
        failed = [track for track in page.tracks if track.status == TrackStatus.FAILED]
        if not failed:
            QMessageBox.information(self, __app_name__, t("no_failed"))
            return
        for track in failed:
            track.status = TrackStatus.QUEUED
            track.error = ""
            track.fail_label = ""
            track.progress = 0
        page.rebuild()
        self._start_tab(queue_id)

    def _remove_tracks(self, queue_id: str, uids: object) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        ids = [str(uid) for uid in (uids or [])]
        if not ids:
            return
        for uid in ids:
            manager.cancel_track(uid)
        page.remove_uids(ids)
        if manager.is_running():
            manager.pump()
        self._refresh_tab_titles()
        self._refresh_tab_state(queue_id)

    def _clear_failed(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        ids = page.failed_uids()
        if not ids:
            return
        for uid in ids:
            manager.cancel_track(uid)
        page.remove_uids(ids)
        self._refresh_tab_titles()
        self._refresh_tab_state(queue_id)

    def _clear_tab(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        if manager.is_running():
            QMessageBox.information(self, __app_name__, t("stop_before_clear"))
            return
        page.tracks = [track for track in page.tracks if track.status != TrackStatus.DONE]
        page.rebuild()
        self._refresh_tab_titles()
        self._refresh_tab_state(queue_id)

    def _close_tab(self, index: int, mode: str = "music") -> None:
        tabs = self.mode_queue_tabs.get(mode, self.tabs)
        page = tabs.widget(index)
        if not isinstance(page, QueuePage) or page.kind == "singles":
            return
        manager = self.managers.get(page.queue_id)
        delete_files = False
        if tab_needs_close_confirm(page.tracks) or (manager and manager.is_running()):
            box = QMessageBox(self)
            box.setWindowTitle(t("close_downloading_title"))
            box.setText(t("close_cancel"))
            check = QCheckBox(t("close_delete_files"))
            check.setChecked(False)
            box.setCheckBox(check)
            box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            box.setDefaultButton(QMessageBox.StandardButton.No)
            if box.exec() != QMessageBox.StandardButton.Yes:
                return
            delete_files = check.isChecked()
            if manager:
                manager.stop()
                self._wait_for_tab(manager)
        if delete_files:
            output = Path(self.folder_edit.text().strip() or self.config.get("download_dir", ""))
            try:
                delete_playlist_folder(output, page.name)
            except OSError as exc:
                QMessageBox.warning(self, __app_name__, str(exc))
        tabs.removeTab(index)
        self.pages.pop(page.queue_id, None)
        self.managers.pop(page.queue_id, None)
        for key, value in list(self.playlist_ids.items()):
            if value == page.queue_id:
                self.playlist_ids.pop(key, None)
        page.deleteLater()

    def _wait_for_tab(self, manager) -> None:
        from PySide6.QtWidgets import QApplication
        import time

        deadline = time.time() + 6
        while manager.active_count() and time.time() < deadline:
            QApplication.processEvents()
            time.sleep(0.05)
        time.sleep(0.4)

    def _refresh_tab_titles(self) -> None:
        for mode, tabs in self.mode_queue_tabs.items():
            for index in range(tabs.count()):
                page = tabs.widget(index)
                if isinstance(page, QueuePage):
                    tabs.setTabText(
                        index,
                        tab_title(page.kind, page.name, page.tracks, t("singles")),
                    )

    def _refresh_tab_state(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        mode = getattr(page, "mode", "music")
        tabs = self.mode_queue_tabs.get(mode)
        tab_bar = self.mode_tab_bars.get(mode)
        if tabs is None or tab_bar is None:
            return
        index = tabs.indexOf(page)
        if index < 0:
            return
        state = tab_visual_state(
            page.tracks,
            running=manager.is_running(),
            stopped_by_user=manager.stopped_by_user(),
        )
        tab_bar.set_tab_state(index, state)

    def _open_output(self) -> None:
        path = Path(self.folder_edit.text().strip() or self.config.get("download_dir", ""))
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _browse_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, t("choose_folder"), self.folder_edit.text())
        if chosen:
            self.folder_edit.setText(chosen)
            self._persist_from_controls()

    def _open_settings(self, tab: int = 0) -> None:
        dialog = SettingsDialog(self.config, self, start_tab=tab)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self.config.update(dialog.values())
            save_config(self.config)
            set_language(str(self.config.get("language", "en")))
            self.pool.set_limit(int(self.config.get("concurrency", 2)))
            self.binaries = check_binaries(
                self.config.get("ytdlp_path", ""),
                self.config.get("ffmpeg_path", ""),
            )
            self.retranslate()
            self._append_log(t("settings_saved"))
        else:
            set_language(str(self.config.get("language", "en")))
            self.retranslate()

    def _open_desktop_download(self) -> None:
        QDesktopServices.openUrl(QUrl(EXE_URL))

    def _open_download_page(self) -> None:
        url = str(self._last_release.get("notes_url") or NOTES_URL)
        QDesktopServices.openUrl(QUrl(url))

    def _on_update_requested(self) -> None:
        if can_self_update():
            self._start_self_update()
            return
        self._open_download_page()

    def _start_self_update(self) -> None:
        if self.self_update_worker and self.self_update_worker.isRunning():
            return
        if not self.update_overlay.isVisible():
            latest = str(self._last_release.get("latest") or "")
            self.update_overlay.show_update(latest)
        self.update_overlay.set_busy(True)
        self.update_overlay.set_progress(1, "update_downloading")
        worker = SelfUpdateWorker(self._last_release, self)
        worker.progress.connect(self._on_self_update_progress)
        worker.finished_update.connect(self._on_self_update_finished)
        self.self_update_worker = worker
        worker.start()

    def _on_self_update_progress(self, percent: int, status: str) -> None:
        self.update_overlay.set_progress(percent, status)
        self.update_notice.setText(t(status) if status else "")

    def _on_self_update_finished(self, result: object) -> None:
        data = result if isinstance(result, dict) else {}
        if data.get("ok"):
            self.update_overlay.set_progress(100, "update_installing")
            request_app_exit()
            return
        key = str(data.get("key") or "update_apply_failed")
        error = str(data.get("error") or "")
        if key == "update_not_writable":
            message = t("update_not_writable")
        elif key == "update_verify_failed":
            message = t("update_verify_failed")
        else:
            message = t("update_apply_failed", error=error or "GitHub")
        self.update_overlay.show_error(message)
        self.update_notice.setText(message)
        if self._release_manual:
            QMessageBox.warning(self, t("check_updates"), message)

    def _open_donate(self) -> None:
        DonateDialog(self).exec()

    def _check_release(self, manual: bool = True) -> None:
        if self.release_worker and self.release_worker.isRunning():
            return
        self._release_manual = manual
        self.check_updates_btn.setEnabled(False)
        worker = ReleaseCheckWorker(self)
        worker.finished_check.connect(self._on_release_check)
        self.release_worker = worker
        worker.start()

    def _on_release_check(self, result: object) -> None:
        self.check_updates_btn.setEnabled(True)
        data = result if isinstance(result, dict) else {}
        if not data.get("ok"):
            message = t("update_failed", error=str(data.get("message") or "GitHub"))
            self.update_notice.setText(message)
            if self._release_manual:
                QMessageBox.information(self, t("check_updates"), message)
            else:
                self._append_log(message)
            return
        if data.get("status") == "current":
            text = t("up_to_date", version=__version__)
            self.update_notice.setText(text)
            if self._release_manual:
                QMessageBox.information(self, t("check_updates"), text)
            return
        latest = str(data.get("latest") or "")
        self._last_release = data
        text = t("update_available", version=latest)
        self.update_notice.setText(text)
        if not self._release_manual:
            self._append_log(text)
            if should_show_update_overlay(data) and not ui_is_headless() and self.isVisible():
                self.update_overlay.show_update(latest)
            return
        box = QMessageBox(self)
        box.setWindowTitle(t("check_updates"))
        box.setText(text)
        if can_self_update():
            primary = box.addButton(t("update_now"), QMessageBox.ButtonRole.AcceptRole)
        else:
            primary = box.addButton(t("update_app"), QMessageBox.ButtonRole.AcceptRole)
        page = box.addButton(t("open_download_page"), QMessageBox.ButtonRole.ActionRole)
        notes = box.addButton(t("release_notes"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(t("close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is primary:
            if can_self_update():
                self._start_self_update()
            else:
                self._open_download_page()
        elif clicked is page:
            self._open_download_page()
        elif clicked is notes:
            QDesktopServices.openUrl(QUrl(str(data.get("notes_url") or NOTES_URL)))

    def _update_ytdlp(self) -> None:
        if not self.binaries.ytdlp:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return
        if self.update_worker and self.update_worker.isRunning():
            return
        self.update_btn.setEnabled(False)
        worker = UpdateWorker(ytdlp_self_update_target(self.binaries.ytdlp), self)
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
        box(self, t("update_title"), text[:2000] or t("update_empty"))

    def _toggle_log(self) -> None:
        self._log_visible = not self._log_visible
        self.log_view.setVisible(self._log_visible)
        self.log_toggle.setText(t("hide_log") if self._log_visible else t("show_log"))

    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)

    def _on_mode_changed(self, _index: int) -> None:
        self.archive_check.setText(t("skip_archive_video") if self.current_mode() != "music" else t("skip_archive"))
        self._persist_from_controls()

    def _on_format_changed(self) -> None:
        self._persist_from_controls()
        music_fmt = self.mode_quality_combos["music"].currentData()
        video_quality = self.mode_quality_combos["video"].currentData()
        anywhere_quality = self.mode_quality_combos["anywhere"].currentData()
        for page in self.pages.values():
            mode = getattr(page, "mode", "music")
            if mode == "music":
                page.refresh_format(str(music_fmt or "mp3"))
            elif mode == "video":
                page.refresh_format(str(video_quality or "best"))
            else:
                page.refresh_format(str(anywhere_quality or "best"))

    def _persist_from_controls(self) -> None:
        self.config["download_dir"] = self.folder_edit.text().strip()
        self.config["format"] = self.mode_quality_combos["music"].currentData()
        self.config["video_quality"] = self.mode_quality_combos["video"].currentData()
        self.config["mode"] = self.current_mode()
        self.config["use_archive"] = self.archive_check.isChecked()
        save_config(self.config)

    def _on_active_first_changed(self, enabled: bool) -> None:
        self.config["active_downloads_first"] = bool(enabled)
        for page in self.pages.values():
            page.set_active_first(bool(enabled))
        save_config(self.config)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        apply_native_window_icon(self, app_icon_file())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "overlay"):
            self.overlay.setGeometry(self.rect())
        if hasattr(self, "update_overlay"):
            self.update_overlay.setGeometry(self.rect())
        if hasattr(self, "donate_toast"):
            self.donate_toast.resize_with_parent()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._startup_binary_timer.stop()
        self._startup_release_timer.stop()
        self.config["window_width"] = self.width()
        self.config["window_height"] = self.height()
        self._persist_from_controls()
        for manager in self.managers.values():
            if manager.is_running():
                manager.stop()
        if self.expand_worker and self.expand_worker.isRunning():
            self.expand_worker.stop()
            self.expand_worker.wait(2000)
        if self.discover_worker and self.discover_worker.isRunning():
            self.discover_worker.stop()
            self.discover_worker.wait(2000)
        if self.release_worker and self.release_worker.isRunning():
            self.release_worker.wait(2500)
        if self.self_update_worker and self.self_update_worker.isRunning():
            self.self_update_worker.wait(2500)
        if self.update_worker and self.update_worker.isRunning():
            self.update_worker.wait(2500)
        if self.setup_dialog and self.setup_dialog.worker and self.setup_dialog.worker.isRunning():
            self.setup_dialog.worker.wait(2500)
        super().closeEvent(event)
