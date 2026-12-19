"""Main window: multi-queue tabs, YouTube sign-in badge, and live log."""

from __future__ import annotations

import os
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
from hrvatko.binaries import check_binaries
from hrvatko.config import load_config, save_config
from hrvatko.errors import classify_error, short_status
from hrvatko.i18n import set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.queues import (
    SINGLES_ID,
    delete_playlist_folder,
    playlist_key,
    route_kind,
    tab_needs_close_confirm,
    tab_title,
    tab_visual_state,
)
from hrvatko.resources import app_icon_file, app_logo_file
from hrvatko.ui.donate_dialog import DonateDialog
from hrvatko.ui.loading_overlay import LoadingOverlay
from hrvatko.ui.queue_page import QueuePage
from hrvatko.ui.settings_dialog import SettingsDialog
from hrvatko.ui.tab_bar import StatusTabBar
from hrvatko.updates import EXE_URL, NOTES_URL
from hrvatko.workers import DownloadManager, ExpandWorker, ReleaseCheckWorker, SlotPool, UpdateWorker
from hrvatko.youtube_auth import cookie_spec, signed_in
from hrvatko.ytdlp import DownloadOptions, parse_urls

_HEADLESS_PLATFORMS = {"offscreen", "minimal", "minimalegl"}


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
        self.expand_worker: ExpandWorker | None = None
        self._pending_inserts = 0
        self._expand_finished = False
        self._expand_added = 0
        self.update_worker: UpdateWorker | None = None
        self.release_worker: ReleaseCheckWorker | None = None
        self._release_manual = False
        self.pool = SlotPool(int(self.config.get("concurrency", 2)))
        self.binaries = check_binaries(
            self.config.get("ytdlp_path", ""),
            self.config.get("ffmpeg_path", ""),
        )

        self.setWindowTitle(__app_name__)
        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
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
        self.banner_settings = QPushButton()
        banner_layout.addWidget(self.banner_label, 1)
        banner_layout.addWidget(self.banner_settings)
        layout.addWidget(self.banner)

        input_card = QFrame()
        input_card.setObjectName("card")
        input_layout = QVBoxLayout(input_card)
        self.paste_label = QLabel()
        input_layout.addWidget(self.paste_label)
        self.url_box = QPlainTextEdit()
        self.url_box.setFixedHeight(92)
        input_layout.addWidget(self.url_box)

        url_row = QHBoxLayout()
        self.add_btn = QPushButton()
        self.add_btn.setObjectName("primaryButton")
        self.resolve_label = QLabel("")
        self.resolve_label.setObjectName("mutedLabel")
        url_row.addWidget(self.add_btn)
        url_row.addWidget(self.resolve_label, 1)
        input_layout.addLayout(url_row)

        folder_row = QHBoxLayout()
        self.folder_label = QLabel()
        folder_row.addWidget(self.folder_label)
        self.folder_edit = QLineEdit()
        self.browse_btn = QPushButton()
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(self.browse_btn)
        input_layout.addLayout(folder_row)

        options = QHBoxLayout()
        self.format_label = QLabel()
        options.addWidget(self.format_label)
        self.format_combo = QComboBox()
        options.addWidget(self.format_combo)
        self.archive_check = QCheckBox()
        options.addWidget(self.archive_check)
        options.addStretch(1)
        self.update_btn = QPushButton()
        options.addWidget(self.update_btn)
        input_layout.addLayout(options)
        layout.addWidget(input_card)

        self.tabs = QTabWidget()
        self.tab_bar = StatusTabBar()
        self.tabs.setTabBar(self.tab_bar)
        self.tabs.setTabsClosable(False)
        self.tabs.setDocumentMode(True)
        self.tab_bar.close_requested.connect(self._close_tab)
        layout.addWidget(self.tabs, 1)
        self._add_page(SINGLES_ID, "singles", t("singles"))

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
        self._log_visible = True
        self.overlay = LoadingOverlay(self)
        self.overlay.hide()

        QShortcut(QKeySequence("Ctrl+Return"), self, self._add_to_queue)
        QShortcut(QKeySequence("Ctrl+O"), self, self._browse_folder)
        self.retranslate()

    def _connect(self) -> None:
        self.add_btn.clicked.connect(self._add_to_queue)
        self.browse_btn.clicked.connect(self._browse_folder)
        self.settings_btn.clicked.connect(lambda: self._open_settings(0))
        self.banner_settings.clicked.connect(lambda: self._open_settings(0))
        self.youtube_btn.clicked.connect(lambda: self._open_settings(1))
        self.check_updates_btn.clicked.connect(lambda: self._check_release(manual=True))
        self.download_app_btn.clicked.connect(self._open_desktop_download)
        self.donate_btn.clicked.connect(self._open_donate)
        self.update_btn.clicked.connect(self._update_ytdlp)
        self.log_toggle.clicked.connect(self._toggle_log)
        self.folder_edit.editingFinished.connect(self._persist_from_controls)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        self.archive_check.toggled.connect(self._persist_from_controls)

    def retranslate(self) -> None:
        self.subtitle.setText(t("app_subtitle"))
        self.settings_btn.setText(t("settings"))
        self.check_updates_btn.setText(t("check_updates"))
        self.download_app_btn.setText(t("download_desktop"))
        self.donate_btn.setText(t("donate"))
        self.banner_settings.setText(t("open_settings"))
        self.paste_label.setText(t("paste_urls"))
        self.url_box.setPlaceholderText(t("url_placeholder"))
        self.add_btn.setText(t("add_to_queue"))
        self.folder_label.setText(t("output_folder"))
        self.browse_btn.setText(t("browse"))
        self.format_label.setText(t("format"))
        current = self.format_combo.currentData()
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        self.format_combo.addItem(t("format_mp3"), "mp3")
        self.format_combo.addItem(t("format_original"), "original")
        self.format_combo.addItem(t("format_flac"), "flac")
        if current:
            self.format_combo.setCurrentIndex(max(0, self.format_combo.findData(current)))
        self.format_combo.blockSignals(False)
        self.archive_check.setText(t("skip_archive"))
        self.update_btn.setText(t("update_ytdlp"))
        self.log_label.setText(t("live_log"))
        self.log_toggle.setText(t("hide_log") if self._log_visible else t("show_log"))
        self.youtube_btn.setToolTip(t("youtube_badge_tip"))
        if hasattr(self, "overlay"):
            self.overlay.retranslate()
        for page in self.pages.values():
            page.retranslate()
        self._refresh_tab_titles()
        self._refresh_youtube_badge()
        self._refresh_binary_banner()

    def _apply_config_to_controls(self) -> None:
        self.folder_edit.setText(self.config.get("download_dir", ""))
        fmt = self.config.get("format", "mp3")
        self.format_combo.setCurrentIndex(max(0, self.format_combo.findData(fmt)))
        self.archive_check.setChecked(bool(self.config.get("use_archive", True)))
        for page in self.pages.values():
            page.format_key = fmt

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
            message = self.binaries.missing_message()
            if ui_is_headless() or not self.isVisible():
                self._append_log(message)
            else:
                QMessageBox.warning(self, __app_name__, message)

    def _startup_release_check(self) -> None:
        if ui_is_headless() or not self.isVisible():
            return
        self._check_release(manual=False)

    def _refresh_binary_banner(self) -> None:
        if self.binaries.ok:
            self.banner.hide()
        else:
            self.banner_label.setText(self.binaries.missing_message())
            self.banner.show()

    def _refresh_youtube_badge(self) -> None:
        if signed_in(self.config):
            self.youtube_btn.setText(t("youtube_signed_in"))
        else:
            self.youtube_btn.setText(t("youtube_signed_out"))

    def _add_page(self, queue_id: str, kind: str, name: str) -> QueuePage:
        page = QueuePage(queue_id, kind, name, self)
        page.format_key = self.format_combo.currentData() if hasattr(self, "format_combo") else "mp3"
        page.start_requested.connect(self._start_tab)
        page.pause_requested.connect(self._pause_tab)
        page.stop_requested.connect(self._stop_tab)
        page.retry_requested.connect(self._retry_tab)
        page.clear_requested.connect(self._clear_tab)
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
        self.tabs.addTab(page, tab_title(kind, name, page.tracks, t("singles")))
        self._refresh_tab_state(queue_id)
        return page

    def _page_for_url(self, url: str, tracks: list[Track]) -> QueuePage:
        if route_kind(url, tracks) == "singles":
            return self.pages[SINGLES_ID]
        title = next((track.playlist_title for track in tracks if track.playlist_title), "") or t("playlist_fallback")
        key = playlist_key(title)
        existing = self.playlist_ids.get(key)
        if existing and existing in self.pages:
            return self.pages[existing]
        queue_id = uuid4().hex
        self.playlist_ids[key] = queue_id
        page = self._add_page(queue_id, "playlist", title)
        self.tabs.setCurrentWidget(page)
        return page

    def _add_to_queue(self) -> None:
        if self.expand_worker and self.expand_worker.isRunning():
            return
        urls = parse_urls(self.url_box.toPlainText())
        if not urls:
            QMessageBox.information(self, __app_name__, t("need_urls"))
            return
        if not self.binaries.ytdlp:
            QMessageBox.warning(self, __app_name__, self.binaries.missing_message())
            return
        browser, cookies_file = cookie_spec(self.config)
        self.add_btn.setEnabled(False)
        self.resolve_label.setText(t("checking_playlist"))
        self._pending_inserts = 0
        self._expand_finished = False
        self._expand_added = 0
        self.overlay.show_checking()
        worker = ExpandWorker(urls, self.binaries.ytdlp, browser, cookies_file, self)
        worker.log.connect(self._append_log)
        worker.url_tracks.connect(self._on_url_tracks)
        worker.url_failed.connect(self._on_url_failed)
        worker.finished_ok.connect(self._on_expand_finished)
        self.expand_worker = worker
        worker.start()

    def _on_url_tracks(self, url: str, tracks: object) -> None:
        items = list(tracks) if isinstance(tracks, list) else []
        page = self._page_for_url(url, items)
        self._pending_inserts += 1
        if self.overlay.isVisible():
            self.overlay.show_adding(0, len(items))

        def _progress(done: int, total: int) -> None:
            if self.overlay.isVisible():
                self.overlay.show_adding(done, total)
            self.resolve_label.setText(t("adding_tracks", done=done, total=total))

        def _done() -> None:
            self._refresh_tab_titles()
            self._refresh_tab_state(page.queue_id)
            self._pending_inserts = max(0, self._pending_inserts - 1)
            self._finish_expand_if_ready()

        page.add_tracks(items, on_progress=_progress, on_done=_done)

    def _on_url_failed(self, url: str, error: str) -> None:
        label = short_status(error)
        shown = error
        if classify_error(error) == "auth" and not signed_in(self.config):
            shown = f"{error} — {t('signin_hint')}"
        track = Track(title=url, url=url, status=TrackStatus.FAILED, error=shown, fail_label=label)
        page = self.pages[SINGLES_ID]
        page.add_track(track)
        self._refresh_tab_titles()
        self._refresh_tab_state(page.queue_id)

    def _on_expand_finished(self, added: int) -> None:
        self._expand_finished = True
        self._expand_added = added
        self._finish_expand_if_ready()

    def _finish_expand_if_ready(self) -> None:
        if not self._expand_finished or self._pending_inserts:
            return
        added = self._expand_added
        self.add_btn.setEnabled(True)
        self.resolve_label.setText(t("added_tracks", count=added))
        if added:
            self.url_box.clear()
        self.overlay.hide()
        self._refresh_tab_titles()

    def _find_page(self, uid: str) -> QueuePage | None:
        for page in self.pages.values():
            if page.track(uid):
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
            page.apply_note(uid, ok, note)

    def _on_queue_idle(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        page.set_busy(False)
        self._append_log(t("queue_finished", name=page.name if page.kind == "playlist" else t("singles")))
        self._refresh_tab_state(queue_id)
        self._pump_all()

    def _pump_all(self) -> None:
        for manager in self.managers.values():
            if manager.is_running():
                manager.pump()
        for queue_id in self.pages:
            self._refresh_tab_state(queue_id)

    def _download_options(self, output: Path) -> DownloadOptions:
        browser, cookies_file = cookie_spec(self.config)
        return DownloadOptions(
            ytdlp=self.binaries.ytdlp or "",
            ffmpeg=self.binaries.ffmpeg or "",
            output_dir=output,
            audio_format=self.format_combo.currentData(),
            cookies_browser=browser,
            cookies_file=cookies_file,
            signed_in=signed_in(self.config),
            use_archive=self.archive_check.isChecked(),
        )

    def _ready_folder(self) -> Path | None:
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
        manager.configure(self._download_options(output), float(self.config.get("delay_seconds", 2.5)))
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

    def _close_tab(self, index: int) -> None:
        page = self.tabs.widget(index)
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
        self.tabs.removeTab(index)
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
        for index in range(self.tabs.count()):
            page = self.tabs.widget(index)
            if isinstance(page, QueuePage):
                self.tabs.setTabText(
                    index,
                    tab_title(page.kind, page.name, page.tracks, t("singles")),
                )

    def _refresh_tab_state(self, queue_id: str) -> None:
        page = self.pages.get(queue_id)
        manager = self.managers.get(queue_id)
        if not page or not manager:
            return
        index = self.tabs.indexOf(page)
        if index < 0:
            return
        state = tab_visual_state(
            page.tracks,
            running=manager.is_running(),
            stopped_by_user=manager.stopped_by_user(),
        )
        self.tab_bar.set_tab_state(index, state)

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
        text = t("update_available", version=latest)
        self.update_notice.setText(text)
        if not self._release_manual:
            self._append_log(text)
            return
        box = QMessageBox(self)
        box.setWindowTitle(t("check_updates"))
        box.setText(text)
        download = box.addButton(t("download_update"), QMessageBox.ButtonRole.AcceptRole)
        notes = box.addButton(t("release_notes"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(t("close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is download:
            QDesktopServices.openUrl(QUrl(str(data.get("exe_url") or EXE_URL)))
        elif clicked is notes:
            QDesktopServices.openUrl(QUrl(str(data.get("notes_url") or NOTES_URL)))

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
        box(self, t("update_title"), text[:2000] or t("update_empty"))

    def _toggle_log(self) -> None:
        self._log_visible = not self._log_visible
        self.log_view.setVisible(self._log_visible)
        self.log_toggle.setText(t("hide_log") if self._log_visible else t("show_log"))

    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)

    def _on_format_changed(self) -> None:
        self._persist_from_controls()
        fmt = self.format_combo.currentData()
        for page in self.pages.values():
            page.refresh_format(fmt)

    def _persist_from_controls(self) -> None:
        self.config["download_dir"] = self.folder_edit.text().strip()
        self.config["format"] = self.format_combo.currentData()
        self.config["use_archive"] = self.archive_check.isChecked()
        save_config(self.config)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "overlay"):
            self.overlay.setGeometry(self.rect())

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
        if self.release_worker and self.release_worker.isRunning():
            self.release_worker.wait(2500)
        if self.update_worker and self.update_worker.isRunning():
            self.update_worker.wait(2500)
        super().closeEvent(event)
