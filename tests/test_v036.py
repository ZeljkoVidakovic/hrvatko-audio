import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.self_update import (
    PORTABLE_EXE_NAME,
    SETUP_EXE_NAME,
    SUMS_NAME,
    SelfUpdateError,
    build_installed_update_command,
    build_installed_update_launcher,
    build_portable_update_script,
    can_self_update,
    is_installed_mode,
    parse_sha256sums,
    select_release_asset,
    verify_downloaded_file,
)
from hrvatko.updater import apply_installed_update, apply_portable_update, plan_self_update, run_self_update

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
ISS = ROOT / "installer" / "hrvatko.iss"
WORKFLOW = ROOT / ".github" / "workflows" / "release-windows.yml"
PE_BYTES = b"MZ" + b"\0" * 64


def _write_pe(path: Path, payload: bytes = PE_BYTES) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class VersionTests(unittest.TestCase):
    def test_version_is_036(self):
        self.assertEqual(__version__, "0.3.6")
        self.assertIn('"version": "0.3.6"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.6"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.6"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class InstalledModeTests(unittest.TestCase):
    def test_unins000_marks_installed_mode(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            exe = _write_pe(folder / PORTABLE_EXE_NAME)
            _write_pe(folder / "unins000.exe")
            self.assertTrue(is_installed_mode(exe, frozen=True, platform="win32"))
            self.assertFalse(is_installed_mode(exe, frozen=False, platform="win32"))
            self.assertFalse(is_installed_mode(exe, frozen=True, platform="linux"))

    def test_installed_marker_marks_installed_mode(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            exe = _write_pe(folder / PORTABLE_EXE_NAME)
            (folder / ".installed").write_text("installed", encoding="utf-8")
            self.assertTrue(is_installed_mode(exe, frozen=True, platform="win32"))

    def test_portable_dir_is_not_installed_mode(self):
        with tempfile.TemporaryDirectory() as raw:
            exe = _write_pe(Path(raw) / PORTABLE_EXE_NAME)
            self.assertFalse(is_installed_mode(exe, frozen=True, platform="win32"))
            self.assertFalse(can_self_update(frozen=True, platform="linux"))
            self.assertTrue(can_self_update(frozen=True, platform="win32"))


class HashAndVerifyTests(unittest.TestCase):
    def test_parse_sha256sums_accepts_both_formats(self):
        digest_a = "a" * 64
        digest_b = "b" * 64
        text = "\n".join(
            [
                f"{digest_a}  {PORTABLE_EXE_NAME}",
                f"{digest_b.upper()} *{SETUP_EXE_NAME}",
                f"{'c' * 64}  dist/{SUMS_NAME}",
                "# comment",
                "not-a-sum",
            ]
        )
        parsed = parse_sha256sums(text)
        self.assertEqual(parsed[PORTABLE_EXE_NAME], digest_a)
        self.assertEqual(parsed[SETUP_EXE_NAME], digest_b)
        self.assertEqual(parsed[SUMS_NAME], "c" * 64)

    def test_verify_downloaded_file_accepts_pe_and_matching_hash(self):
        with tempfile.TemporaryDirectory() as raw:
            path = _write_pe(Path(raw) / PORTABLE_EXE_NAME)
            verify_downloaded_file(path, _sha256(path))
            verify_downloaded_file(path, _sha256(path).upper())

    def test_verify_downloaded_file_rejects_hash_mismatch_and_non_pe(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            good = _write_pe(folder / PORTABLE_EXE_NAME)
            with self.assertRaises(SelfUpdateError):
                verify_downloaded_file(good, "0" * 64)
            bad = folder / "broken.exe"
            bad.write_bytes(b"not-an-exe")
            with self.assertRaises(SelfUpdateError):
                verify_downloaded_file(bad)
            empty = folder / "empty.exe"
            empty.write_bytes(b"")
            with self.assertRaises(SelfUpdateError):
                verify_downloaded_file(empty)


class AssetSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.assets = [
            {"name": PORTABLE_EXE_NAME, "browser_download_url": "https://example.test/portable.exe"},
            {"name": SETUP_EXE_NAME, "browser_download_url": "https://example.test/setup.exe"},
            {"name": SUMS_NAME, "browser_download_url": "https://example.test/SHA256SUMS.txt"},
        ]

    def test_installed_mode_prefers_setup_exe(self):
        selected = select_release_asset(self.assets, installed_mode=True)
        self.assertEqual(selected["name"], SETUP_EXE_NAME)
        self.assertEqual(selected["url"], "https://example.test/setup.exe")
        self.assertEqual(selected["sums_url"], "https://example.test/SHA256SUMS.txt")
        self.assertFalse(selected["fallback_portable"])

    def test_portable_mode_prefers_portable_exe(self):
        selected = select_release_asset(self.assets, installed_mode=False)
        self.assertEqual(selected["name"], PORTABLE_EXE_NAME)
        self.assertEqual(selected["url"], "https://example.test/portable.exe")

    def test_installed_mode_falls_back_to_portable_exe(self):
        assets = [item for item in self.assets if item["name"] != SETUP_EXE_NAME]
        selected = select_release_asset(assets, installed_mode=True)
        self.assertEqual(selected["name"], PORTABLE_EXE_NAME)
        self.assertTrue(selected["fallback_portable"])


class UpdateScriptTests(unittest.TestCase):
    def test_portable_script_quotes_unicode_paths_and_relaunches(self):
        exe = Path(r"C:\Users\Željko Vidaković\Hrvatko MP3\HrvatkoMP3Downloader.exe")
        incoming = Path(str(exe) + ".new")
        script = build_portable_update_script(exe, incoming, pid=4321, wait_seconds=30)
        self.assertIn("4321", script)
        self.assertIn("PID eq %PID%", script)
        self.assertIn("if %TRIES% LSS 30", script)
        self.assertIn('move /Y "%NEWFILE%" "%TARGET%"', script)
        self.assertIn('start "" "%TARGET%"', script)
        self.assertIn('del "%~f0"', script)
        self.assertIn("Željko Vidaković", script)
        self.assertIn("Hrvatko MP3", script)
        self.assertIn(str(exe).replace("%", "%%"), script)

    def test_installed_update_command_and_launcher(self):
        setup = Path(r"C:\Users\Željko Vidaković\AppData\Local\Temp\hrvatko-update\HrvatkoMP3Downloader-Setup.exe")
        command = build_installed_update_command(setup)
        self.assertEqual(command[0], str(setup))
        for flag in ("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"):
            self.assertIn(flag, command)
        launcher = build_installed_update_launcher(setup, Path(r"C:\Users\Željko Vidaković\AppData\Local\HrvatkoDownloader\HrvatkoMP3Downloader.exe"))
        self.assertIn("/SILENT", launcher)
        self.assertIn("/CLOSEAPPLICATIONS", launcher)
        self.assertIn("/RESTARTAPPLICATIONS", launcher)
        self.assertIn("HrvatkoMP3Downloader.exe", launcher)
        self.assertIn('start "" "%APP%"', launcher)
        self.assertIn("Željko Vidaković", launcher)

    def test_apply_helpers_write_scripts_without_launching(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            exe = _write_pe(folder / PORTABLE_EXE_NAME)
            incoming = _write_pe(folder / f"{PORTABLE_EXE_NAME}.new")
            setup = _write_pe(folder / SETUP_EXE_NAME)
            with patch("hrvatko.updater.portable_update_script_path", return_value=folder / "portable.cmd"):
                script = apply_portable_update(exe, incoming, launch=False, pid=99)
            self.assertTrue(script.is_file())
            text = script.read_text(encoding="utf-8-sig")
            self.assertIn("99", text)
            self.assertIn(PORTABLE_EXE_NAME, text)
            with patch("hrvatko.updater.installed_update_script_path", return_value=folder / "installed.cmd"):
                installed = apply_installed_update(setup, launch=False, pid=77)
            self.assertTrue(installed.is_file())
            self.assertIn("/SILENT", installed.read_text(encoding="utf-8-sig"))


class InnoSetupAndWorkflowTests(unittest.TestCase):
    def test_inno_script_is_per_user_and_preserves_bin(self):
        text = ISS.read_text(encoding="utf-8")
        self.assertIn("PrivilegesRequired=lowest", text)
        self.assertIn(r"DefaultDirName={localappdata}\HrvatkoDownloader", text)
        self.assertIn("AppId={{8F3C2A91-6B47-4E1D-9C58-2A7F0D4B91E6}", text)
        self.assertIn("Hrvatko MP3 Downloader", text)
        self.assertIn("Zeljko Vidakovic", text)
        self.assertIn("hrvatko.com", text)
        self.assertIn("CloseApplications=yes", text)
        self.assertIn("RestartApplications=yes", text)
        self.assertIn("desktopicon", text)
        self.assertIn("nowait postinstall skipifsilent", text)
        self.assertIn("skipifnotsilent", text)
        self.assertIn(".installed", text)
        files_section = text.split("[Files]")[1].split("[Icons]")[0]
        self.assertNotIn("bin", files_section.lower())
        self.assertNotIn("[InstallDelete]", text)
        self.assertIn("never listed here, so upgrades leave it untouched", text)
        self.assertIn("yt-dlp and FFmpeg", text)
        self.assertIn("UninstallSilent", text)
        self.assertTrue((ROOT / "hrvatko" / "assets" / "app.ico").is_file())
        self.assertTrue((ROOT / "installer" / "installed.marker").is_file())

    def test_windows_workflow_builds_and_uploads_both_assets(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("HrvatkoMP3Downloader.exe", text)
        self.assertIn("HrvatkoMP3Downloader-Setup.exe", text)
        self.assertIn("SHA256SUMS.txt", text)
        self.assertIn("Inno Setup 6", text)
        self.assertIn("choco install innosetup -y --no-progress", text)
        self.assertIn("/DMyAppVersion=", text)
        self.assertIn("dist/HrvatkoMP3Downloader-Setup.exe", text)
        self.assertIn("dist/SHA256SUMS.txt", text)


class SelfUpdatePlanTests(unittest.TestCase):
    def test_plan_selects_setup_for_installed_copy(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            exe = _write_pe(folder / PORTABLE_EXE_NAME)
            (folder / ".installed").write_text("1", encoding="utf-8")
            plan = plan_self_update(
                {
                    "assets": [
                        {"name": PORTABLE_EXE_NAME, "browser_download_url": "https://example.test/app.exe"},
                        {"name": SETUP_EXE_NAME, "browser_download_url": "https://example.test/setup.exe"},
                    ]
                },
                exe_path=exe,
                frozen=True,
                platform="win32",
            )
            self.assertTrue(plan["installed_mode"])
            self.assertEqual(plan["name"], SETUP_EXE_NAME)

    def test_run_self_update_portable_stages_new_exe_and_leaves_bin_alone(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw)
            exe = _write_pe(folder / PORTABLE_EXE_NAME, b"MZOLD")
            tools = folder / "HrvatkoDownloader" / "bin"
            tools.mkdir(parents=True)
            marker = tools / "ffmpeg.exe"
            marker.write_bytes(b"MZTOOLS")

            def fake_download(url, dest_path, progress_cb=None, expected_sha256=None):
                path = Path(dest_path)
                path.write_bytes(PE_BYTES)
                if progress_cb:
                    progress_cb(len(PE_BYTES), len(PE_BYTES))
                return path

            with (
                patch.dict(os.environ, {"HRVATKO_BIN_DIR": str(tools)}, clear=False),
                patch("hrvatko.updater.fetch_sha256sums", return_value={}),
                patch("hrvatko.updater.portable_update_script_path", return_value=folder / "update.cmd"),
            ):
                plan = run_self_update(
                    {"exe_url": "https://example.test/app.exe", "assets": []},
                    exe_path=exe,
                    frozen=True,
                    platform="win32",
                    launch=False,
                    downloader=fake_download,
                )
            self.assertEqual(Path(plan["dest"]).name, f"{PORTABLE_EXE_NAME}.new")
            self.assertTrue(Path(plan["dest"]).is_file())
            self.assertEqual(marker.read_bytes(), b"MZTOOLS")
            self.assertEqual(exe.read_bytes(), b"MZOLD")
            self.assertTrue((folder / "update.cmd").is_file())


class I18nAndOverlayTests(unittest.TestCase):
    def test_self_update_strings_exist_in_english_and_croatian(self):
        self.assertTrue(keys_match())
        self.assertEqual(EN["update_now"], "Update Now")
        self.assertEqual(HR["update_now"], "Ažuriraj sada")
        self.assertEqual(EN["open_download_page"], "Open download page")
        self.assertEqual(HR["open_download_page"], "Otvori stranicu za preuzimanje")
        self.assertEqual(EN["update_downloading"], "Downloading update...")
        self.assertEqual(HR["update_downloading"], "Preuzimanje ažuriranja...")
        self.assertEqual(EN["update_verifying"], "Verifying download...")
        self.assertEqual(HR["update_verifying"], "Provjera preuzimanja...")
        self.assertEqual(EN["update_installing"], "Installing and restarting...")
        self.assertEqual(HR["update_installing"], "Instalacija i ponovno pokretanje...")
        for key in (
            "update_now",
            "open_download_page",
            "update_downloading",
            "update_verifying",
            "update_installing",
            "update_apply_failed",
            "update_verify_failed",
            "update_not_writable",
        ):
            self.assertTrue(EN[key])
            self.assertTrue(HR[key])
            self.assertNotEqual(EN[key], HR[key])

    def test_overlay_shows_update_now_on_frozen_windows(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.ui.update_overlay import UpdateOverlay

        app = QApplication.instance() or QApplication([])
        overlay = UpdateOverlay()
        set_language("en")
        with patch("hrvatko.ui.update_overlay.can_self_update", return_value=True):
            overlay.show_update("0.3.7")
            self.assertEqual(overlay.update_btn.text(), "Update Now")
            self.assertEqual(overlay.page_btn.text(), "Open download page")
            overlay.set_progress(40, "update_downloading")
            self.assertTrue(overlay.progress.isVisible())
            self.assertEqual(overlay.status.text(), "Downloading update...")
        set_language("hr")
        with patch("hrvatko.ui.update_overlay.can_self_update", return_value=True):
            overlay.retranslate()
            self.assertEqual(overlay.update_btn.text(), "Ažuriraj sada")
            self.assertEqual(overlay.page_btn.text(), "Otvori stranicu za preuzimanje")
        overlay.password.setText("1102")
        overlay.set_busy(False)
        overlay._try_unlock()
        self.assertFalse(overlay.isVisible())
        overlay.close()
        app.processEvents()
        set_language("en")
        self.assertEqual(t("admin_unlock"), "Unlock")
