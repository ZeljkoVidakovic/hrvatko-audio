"""Settings dialog: general options, YouTube account, and bilingual instructions."""

from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from hrvatko.binaries import check_binaries
from hrvatko.setup_binaries import auto_setup_enabled
from hrvatko.hub30 import CONTACT_EMAIL
from hrvatko.config import save_config
from hrvatko.resources import app_icon_file
from hrvatko.i18n import language, set_language, t
from hrvatko.workers import AuthTestWorker, SignInWaitWorker
from hrvatko.youtube_auth import (
    clear_app_session,
    find_sign_in_browser,
    signed_in,
)


class SettingsDialog(QDialog):
    def __init__(self, config: dict, parent: QWidget | None = None, start_tab: int = 0):
        super().__init__(parent)
        icon_path = app_icon_file()
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self._config = dict(config)
        self._signin_worker: SignInWaitWorker | None = None
        self._test_worker: AuthTestWorker | None = None
        self._instructions_lang = language()
        self._original_language = language()
        self.setMinimumSize(680, 560)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.general_tab = QWidget()
        self.youtube_tab = QWidget()
        self.instructions_tab = QWidget()
        self.tabs.addTab(self.general_tab, "")
        self.tabs.addTab(self.youtube_tab, "")
        self.tabs.addTab(self.instructions_tab, "")
        layout.addWidget(self.tabs, 1)

        self._build_general()
        self._build_youtube()
        self._build_instructions()

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.retranslate()
        self.tabs.setCurrentIndex(max(0, min(2, start_tab)))
        self._refresh_youtube_status()

    def _build_general(self) -> None:
        layout = QVBoxLayout(self.general_tab)
        self.intro = QLabel()
        self.intro.setObjectName("mutedLabel")
        self.intro.setWordWrap(True)
        layout.addWidget(self.intro)

        language_card = QFrame()
        language_card.setObjectName("card")
        language_layout = QVBoxLayout(language_card)
        self.language_label = QLabel()
        self.language_label.setObjectName("titleLabel")
        self.language_combo = QComboBox()
        self.language_combo.setObjectName("languageCombo")
        self.language_combo.setMinimumHeight(34)
        self.language_combo.addItem("English", "en")
        self.language_combo.addItem("Hrvatski", "hr")
        self.language_combo.blockSignals(True)
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(self._config.get("language", "en"))))
        self.language_combo.blockSignals(False)
        self.language_combo.currentIndexChanged.connect(self._preview_language)
        language_layout.addWidget(self.language_label)
        language_layout.addWidget(self.language_combo)
        layout.addWidget(language_card)

        form = QFormLayout()
        self.ytdlp_edit = QLineEdit(self._config.get("ytdlp_path", ""))
        self.ffmpeg_edit = QLineEdit(self._config.get("ffmpeg_path", ""))
        self.ytdlp_row = self._path_row(self.ytdlp_edit, "ytdlp")
        self.ffmpeg_row = self._path_row(self.ffmpeg_edit, "ffmpeg")
        self.ytdlp_label = QLabel("yt-dlp")
        self.ffmpeg_label = QLabel("ffmpeg")
        form.addRow(self.ytdlp_label, self.ytdlp_row)
        form.addRow(self.ffmpeg_label, self.ffmpeg_row)

        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 4)
        self.concurrency.setValue(int(self._config.get("concurrency", 2)))
        self.concurrent_label = QLabel()
        form.addRow(self.concurrent_label, self.concurrency)

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0.0, 30.0)
        self.delay.setSingleStep(0.5)
        self.delay.setDecimals(1)
        self.delay.setSuffix(" s")
        self.delay.setValue(float(self._config.get("delay_seconds", 2.5)))
        self.delay_label = QLabel()
        form.addRow(self.delay_label, self.delay)

        layout.addLayout(form)
        self.install_tools_btn = QPushButton()
        self.install_tools_btn.setObjectName("primaryButton")
        self.install_tools_btn.clicked.connect(self._install_tools)
        layout.addWidget(self.install_tools_btn)
        self.contact_label = QLabel()
        self.contact_email = QLabel(f'<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>')
        self.contact_email.setOpenExternalLinks(True)
        layout.addWidget(self.contact_label)
        layout.addWidget(self.contact_email)
        layout.addStretch(1)

    def _build_youtube(self) -> None:
        layout = QVBoxLayout(self.youtube_tab)
        self.yt_intro = QLabel()
        self.yt_intro.setWordWrap(True)
        self.yt_intro.setObjectName("mutedLabel")
        layout.addWidget(self.yt_intro)
        self.yt_status = QLabel()
        self.yt_status.setWordWrap(True)
        layout.addWidget(self.yt_status)

        row = QHBoxLayout()
        self.sign_in_btn = QPushButton()
        self.sign_in_btn.setObjectName("primaryButton")
        self.test_btn = QPushButton()
        self.sign_out_btn = QPushButton()
        row.addWidget(self.sign_in_btn)
        row.addWidget(self.test_btn)
        row.addWidget(self.sign_out_btn)
        row.addStretch(1)
        layout.addLayout(row)

        form = QFormLayout()
        self.cookie_combo = QComboBox()
        self.cookie_label = QLabel()
        form.addRow(self.cookie_label, self.cookie_combo)
        self.cookies_edit = QLineEdit(self._config.get("cookies_file", ""))
        self.cookies_row = self._path_row(self.cookies_edit, "cookies")
        self.cookies_file_label = QLabel()
        form.addRow(self.cookies_file_label, self.cookies_row)
        layout.addLayout(form)
        self.test_result = QLabel()
        self.test_result.setWordWrap(True)
        layout.addWidget(self.test_result)
        layout.addStretch(1)

        self.sign_in_btn.clicked.connect(self._sign_in)
        self.test_btn.clicked.connect(self._test_sign_in)
        self.sign_out_btn.clicked.connect(self._sign_out)
        self._fill_cookie_combo()

    def _build_instructions(self) -> None:
        layout = QVBoxLayout(self.instructions_tab)
        row = QHBoxLayout()
        self.instr_en = QPushButton()
        self.instr_hr = QPushButton()
        row.addWidget(self.instr_en)
        row.addWidget(self.instr_hr)
        row.addStretch(1)
        layout.addLayout(row)
        self.instructions = QTextBrowser()
        self.instructions.setOpenExternalLinks(True)
        layout.addWidget(self.instructions, 1)
        self.instr_en.clicked.connect(lambda: self._show_instructions("en"))
        self.instr_hr.clicked.connect(lambda: self._show_instructions("hr"))

    def retranslate(self) -> None:
        self.setWindowTitle(t("settings_title"))
        self.tabs.setTabText(0, t("tab_general"))
        self.tabs.setTabText(1, t("tab_youtube"))
        self.tabs.setTabText(2, t("tab_instructions"))
        self.intro.setText(t("settings_intro"))
        self.install_tools_btn.setText(t("install_repair_tools"))
        self.install_tools_btn.setVisible(sys.platform == "win32" or auto_setup_enabled())
        self.concurrent_label.setText(t("concurrent"))
        self.concurrency.setToolTip(t("concurrent_tip"))
        self.delay_label.setText(t("delay"))
        self.language_label.setText(t("language"))
        self.language_combo.setToolTip(t("language"))
        self.contact_label.setText(t("contact"))
        self.yt_intro.setText(t("yt_intro"))
        self.sign_in_btn.setText(t("sign_in"))
        self.test_btn.setText(t("test_signin"))
        self.sign_out_btn.setText(t("sign_out"))
        self.cookie_label.setText(t("cookie_source"))
        self.cookies_file_label.setText(t("cookies_file"))
        self.instr_en.setText(t("instructions_en"))
        self.instr_hr.setText(t("instructions_hr"))
        save = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        cancel = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if save:
            save.setText(t("save"))
        if cancel:
            cancel.setText(t("cancel"))
        current = self.cookie_combo.currentData()
        self._fill_cookie_combo()
        if current:
            self.cookie_combo.setCurrentIndex(max(0, self.cookie_combo.findData(current)))
        self._show_instructions(self._instructions_lang)
        self._refresh_youtube_status()
        for row in (self.ytdlp_row, self.ffmpeg_row, self.cookies_row):
            browse = row.findChild(QPushButton)
            if browse:
                browse.setText(t("browse"))

    def _fill_cookie_combo(self) -> None:
        self.cookie_combo.blockSignals(True)
        self.cookie_combo.clear()
        self.cookie_combo.addItem(t("cookie_none"), "none")
        self.cookie_combo.addItem(t("cookie_app"), "app")
        self.cookie_combo.addItem(t("cookie_chrome"), "chrome")
        self.cookie_combo.addItem(t("cookie_edge"), "edge")
        self.cookie_combo.addItem(t("cookie_firefox"), "firefox")
        self.cookie_combo.addItem(t("cookie_file"), "file")
        mode = self._config.get("cookies_mode", "none")
        browser = self._config.get("cookies_browser", "none")
        if mode == "system" and browser in {"chrome", "edge", "firefox"}:
            data = browser
        elif mode in {"app", "file"}:
            data = mode
        else:
            data = "none"
        self.cookie_combo.setCurrentIndex(max(0, self.cookie_combo.findData(data)))
        self.cookie_combo.blockSignals(False)

    def _path_row(self, edit: QLineEdit, kind: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        browse = QPushButton(t("browse"))
        browse.clicked.connect(lambda: self._browse(edit, kind))
        layout.addWidget(edit, 1)
        layout.addWidget(browse)
        return row

    def _install_tools(self) -> None:
        parent = self.parent()
        if parent is not None and hasattr(parent, "start_tool_setup"):
            parent.start_tool_setup(force=True)
            binaries = check_binaries(self.ytdlp_edit.text().strip(), self.ffmpeg_edit.text().strip())
            if binaries.ytdlp and not self.ytdlp_edit.text().strip():
                self.ytdlp_edit.setPlaceholderText(binaries.ytdlp)
            if binaries.ffmpeg and not self.ffmpeg_edit.text().strip():
                self.ffmpeg_edit.setPlaceholderText(binaries.ffmpeg)

    def _browse(self, edit: QLineEdit, kind: str) -> None:
        if kind == "cookies":
            path, _ = QFileDialog.getOpenFileName(self, t("cookies_file"), edit.text() or "", "Text (*.txt);;All files (*)")
        else:
            title = t("browse_ytdlp") if kind == "ytdlp" else t("browse_ffmpeg")
            path, _ = QFileDialog.getOpenFileName(self, title, edit.text() or "")
        if path:
            edit.setText(path)

    def _show_instructions(self, lang: str) -> None:
        self._instructions_lang = lang if lang in {"en", "hr"} else "en"
        key = "instructions_html_hr" if self._instructions_lang == "hr" else "instructions_html_en"
        self.instructions.setHtml(t(key))

    def _current_auth_config(self) -> dict:
        data = dict(self._config)
        choice = self.cookie_combo.currentData()
        data["cookies_file"] = self.cookies_edit.text().strip()
        if choice == "app":
            data["cookies_mode"] = "app"
        elif choice in {"chrome", "edge", "firefox"}:
            data["cookies_mode"] = "system"
            data["cookies_browser"] = choice
        elif choice == "file":
            data["cookies_mode"] = "file"
        else:
            data["cookies_mode"] = "none"
            data["cookies_browser"] = "none"
        return data

    def _refresh_youtube_status(self) -> None:
        self.yt_status.setText(t("yt_status_in") if signed_in(self._current_auth_config()) else t("yt_status_out"))

    def _sign_in(self) -> None:
        found = find_sign_in_browser(str(self._config.get("youtube_browser") or "edge"))
        if not found:
            QMessageBox.warning(self, t("settings"), t("signin_no_browser"))
            return
        browser, exe = found
        self._config["youtube_browser"] = browser
        self.sign_in_btn.setEnabled(False)
        self.test_result.setText(t("signin_waiting"))
        worker = SignInWaitWorker(exe, self)
        worker.finished_wait.connect(self._on_sign_in_closed)
        self._signin_worker = worker
        worker.start()

    def _on_sign_in_closed(self, ok: bool, error: str) -> None:
        self.sign_in_btn.setEnabled(True)
        if not ok:
            self.test_result.setText(error)
            return
        self._config["cookies_mode"] = "app"
        self.cookie_combo.setCurrentIndex(max(0, self.cookie_combo.findData("app")))
        from hrvatko.youtube_auth import cookies_txt_path, signed_in as auth_signed_in

        if auth_signed_in(self._current_auth_config()) or cookies_txt_path().is_file():
            self.test_result.setText(t("signin_exported"))
        else:
            self.test_result.setText(t("yt_status_out"))
        self._refresh_youtube_status()

    def _test_sign_in(self) -> None:
        binaries = check_binaries(self.ytdlp_edit.text().strip(), self.ffmpeg_edit.text().strip())
        if not binaries.ytdlp:
            QMessageBox.warning(self, t("settings"), t("test_need_ytdlp"))
            return
        self.test_btn.setEnabled(False)
        worker = AuthTestWorker(binaries.ytdlp, self._current_auth_config(), self)
        worker.finished_test.connect(self._on_test_finished)
        self._test_worker = worker
        worker.start()

    def _on_test_finished(self, ok: bool, message: str) -> None:
        self.test_btn.setEnabled(True)
        prefix = t("test_ok") if ok else t("test_fail")
        self.test_result.setText(f"{prefix}\n{message[:1500]}")
        self.test_result.setToolTip(message)

    def _sign_out(self) -> None:
        clear_app_session()
        self._config["cookies_mode"] = "none"
        self._config["cookies_browser"] = "none"
        self._config["cookies_file"] = ""
        self.cookies_edit.clear()
        self.cookie_combo.setCurrentIndex(0)
        self.test_result.setText(t("signin_cleared"))
        self._refresh_youtube_status()

    def values(self) -> dict:
        data = self._current_auth_config()
        data["ytdlp_path"] = self.ytdlp_edit.text().strip()
        data["ffmpeg_path"] = self.ffmpeg_edit.text().strip()
        data["concurrency"] = int(self.concurrency.value())
        data["delay_seconds"] = float(self.delay.value())
        data["language"] = self.language_combo.currentData() or "en"
        data["youtube_browser"] = self._config.get("youtube_browser", "edge")
        return data

    def _preview_language(self) -> None:
        code = str(self.language_combo.currentData() or "en")
        set_language(code)
        self._instructions_lang = code
        self.retranslate()
        parent = self.parent()
        if parent is not None and hasattr(parent, "retranslate"):
            parent.retranslate()

    def accept(self) -> None:  # noqa: N802
        set_language(str(self.language_combo.currentData() or "en"))
        save_config(self.values())
        super().accept()

    def reject(self) -> None:  # noqa: N802
        set_language(self._original_language)
        parent = self.parent()
        if parent is not None and hasattr(parent, "retranslate"):
            parent.retranslate()
        super().reject()
