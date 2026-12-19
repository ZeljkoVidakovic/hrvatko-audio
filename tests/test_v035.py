import io
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.binaries import (
    check_binaries,
    js_runtime_args,
    managed_bin_dir,
    resolve_ffmpeg,
    resolve_ffprobe,
    resolve_ytdlp,
    ytdlp_self_update_target,
)
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track
from hrvatko.setup_binaries import (
    auto_setup_enabled,
    install_ffmpeg_portable,
    install_ytdlp_portable,
    is_pe_binary,
    setup_missing_binaries,
)
from hrvatko.ytdlp import DownloadOptions, download_command, expand_command

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
PE_BYTES = b"MZ" + b"\0" * 64


def _node_eval(script: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", script],
        cwd=WEB,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **(env or {})},
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout or "node eval failed")
    return result.stdout.strip()


def _write_pe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PE_BYTES)
    return path


def _fake_downloader(payloads: dict[str, bytes]):
    def fetch(url, destination, progress=None, percent_start=0, percent_end=100, status=""):
        data = payloads.get(url)
        if data is None:
            raise RuntimeError(f"unexpected download URL: {url}")
        Path(destination).write_bytes(data)
        if progress:
            progress(percent_end, status)

    return fetch


def _ffmpeg_zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ffmpeg-master-latest-win64-gpl/bin/ffmpeg.exe", PE_BYTES)
        archive.writestr("ffmpeg-master-latest-win64-gpl/bin/ffprobe.exe", PE_BYTES)
        archive.writestr("ffmpeg-master-latest-win64-gpl/bin/ffplay.exe", PE_BYTES)
    return buffer.getvalue()


class VersionTests(unittest.TestCase):
    def test_version_is_035(self):
        self.assertEqual(__version__, "0.3.6")
        self.assertIn('"version": "0.3.6"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.6"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.6"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class ManagedBinDiscoveryTests(unittest.TestCase):
    def test_windows_managed_bin_uses_localappdata(self):
        with tempfile.TemporaryDirectory() as raw:
            local = Path(raw) / "AppData" / "Local"
            local.mkdir(parents=True)
            with (
                patch.dict(os.environ, {"LOCALAPPDATA": str(local), "HRVATKO_BIN_DIR": ""}, clear=False),
                patch("hrvatko.binaries.sys.platform", "win32"),
            ):
                os.environ.pop("HRVATKO_BIN_DIR", None)
                folder = managed_bin_dir()
            self.assertEqual(folder, local / "HrvatkoDownloader" / "bin")
            self.assertEqual(folder.name, "bin")
            self.assertIn("HrvatkoDownloader", folder.parts)

    def test_managed_bin_override_is_discovered_for_all_tools(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw) / "HrvatkoDownloader" / "bin"
            ytdlp = _write_pe(folder / "yt-dlp.exe")
            ffmpeg = _write_pe(folder / "ffmpeg.exe")
            ffprobe = _write_pe(folder / "ffprobe.exe")
            env = {"HRVATKO_BIN_DIR": str(folder), "PATH": str(Path(raw) / "empty-path")}
            Path(env["PATH"]).mkdir()
            with (
                patch.dict(os.environ, env, clear=False),
                patch("hrvatko.binaries.shutil.which", return_value=None),
                patch("hrvatko.binaries.is_frozen", return_value=True),
            ):
                self.assertEqual(Path(resolve_ytdlp() or ""), ytdlp)
                self.assertEqual(Path(resolve_ffmpeg() or ""), ffmpeg)
                self.assertEqual(Path(resolve_ffprobe() or ""), ffprobe)
                status = check_binaries()
            self.assertTrue(status.ok)
            self.assertEqual(Path(status.ytdlp or ""), ytdlp)
            self.assertEqual(Path(status.ffmpeg or ""), ffmpeg)
            self.assertEqual(Path(status.ffprobe or ""), ffprobe)

    def test_web_managed_bin_discovery_matches_desktop(self):
        source = (WEB / "src" / "lib" / "binaries.ts").read_text(encoding="utf-8")
        self.assertIn("HrvatkoDownloader", source)
        self.assertIn("HRVATKO_BIN_DIR", source)
        self.assertIn("WinGet", source)
        self.assertIn("resolveJsRuntime", source)

    def test_ytdlp_update_prefers_writable_managed_copy(self):
        with tempfile.TemporaryDirectory() as raw:
            managed = Path(raw) / "bin"
            writable = _write_pe(managed / "yt-dlp.exe")
            locked_dir = Path(raw) / "Program Files" / "yt-dlp"
            locked = _write_pe(locked_dir / "yt-dlp.exe")
            with (
                patch.dict(os.environ, {"HRVATKO_BIN_DIR": str(managed)}, clear=False),
                patch("hrvatko.binaries.directory_is_writable", side_effect=lambda folder: Path(folder) == managed),
            ):
                self.assertEqual(Path(ytdlp_self_update_target(str(writable))), writable)
                self.assertEqual(Path(ytdlp_self_update_target(str(locked))), writable)


class PortableInstallTests(unittest.TestCase):
    def test_direct_download_writes_ytdlp_and_extracts_ffmpeg_tools(self):
        from hrvatko.setup_binaries import FFMPEG_DOWNLOAD_URL, YTDLP_DOWNLOAD_URL

        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw) / "bin"
            folder.mkdir()
            downloader = _fake_downloader(
                {
                    YTDLP_DOWNLOAD_URL: PE_BYTES,
                    FFMPEG_DOWNLOAD_URL: _ffmpeg_zip_bytes(),
                }
            )
            ytdlp = install_ytdlp_portable(folder, downloader=downloader)
            ffmpeg, ffprobe = install_ffmpeg_portable(folder, downloader=downloader)
            self.assertEqual(ytdlp, folder / "yt-dlp.exe")
            self.assertEqual(ffmpeg, folder / "ffmpeg.exe")
            self.assertEqual(ffprobe, folder / "ffprobe.exe")
            self.assertTrue(is_pe_binary(ytdlp))
            self.assertTrue(is_pe_binary(ffmpeg))
            self.assertTrue(is_pe_binary(ffprobe))
            self.assertFalse((folder / "yt-dlp.exe.part").exists())
            self.assertFalse((folder / "ffmpeg-master-latest-win64-gpl.zip.part").exists())
            self.assertFalse((folder / "ffmpeg-master-latest-win64-gpl.zip").exists())
            self.assertFalse((folder / "ffplay.exe").exists())

    def test_setup_falls_back_to_silent_winget_when_direct_download_fails(self):
        with tempfile.TemporaryDirectory() as raw:
            folder = Path(raw) / "bin"
            folder.mkdir()
            calls: list[list[str]] = []

            def failing_download(*_args, **_kwargs):
                raise RuntimeError("offline")

            def fake_winget(command, **_kwargs):
                calls.append(list(command))
                if "yt-dlp.yt-dlp" in command:
                    _write_pe(folder / "yt-dlp.exe")
                if "yt-dlp.FFmpeg" in command:
                    _write_pe(folder / "ffmpeg.exe")
                    _write_pe(folder / "ffprobe.exe")
                return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

            with (
                patch.dict(os.environ, {"HRVATKO_BIN_DIR": str(folder)}, clear=False),
                patch("hrvatko.setup_binaries.resolve_ytdlp", side_effect=lambda: str(folder / "yt-dlp.exe") if (folder / "yt-dlp.exe").is_file() else None),
                patch("hrvatko.setup_binaries.resolve_ffmpeg", side_effect=lambda: str(folder / "ffmpeg.exe") if (folder / "ffmpeg.exe").is_file() else None),
                patch("hrvatko.setup_binaries.resolve_ffprobe", side_effect=lambda: str(folder / "ffprobe.exe") if (folder / "ffprobe.exe").is_file() else None),
                patch("hrvatko.setup_binaries.find_winget", return_value="winget"),
                patch("hrvatko.binaries.shutil.which", return_value=None),
            ):
                result = setup_missing_binaries(
                    downloader=failing_download,
                    winget_runner=fake_winget,
                    force=True,
                )
            self.assertTrue(result.ok, result.error)
            self.assertTrue(result.used_winget)
            self.assertTrue(any("yt-dlp.yt-dlp" in command for command in calls))
            self.assertTrue(any("yt-dlp.FFmpeg" in command for command in calls))
            for command in calls:
                self.assertIn("--silent", command)
                self.assertIn("--exact", command)
                self.assertIn("--accept-package-agreements", command)
                self.assertIn("--accept-source-agreements", command)
            self.assertTrue((folder / "yt-dlp.exe").is_file())
            self.assertTrue((folder / "ffmpeg.exe").is_file())
            self.assertTrue((folder / "ffprobe.exe").is_file())


class I18nAndRuntimeTests(unittest.TestCase):
    def test_setup_strings_exist_in_english_and_croatian(self):
        self.assertTrue(keys_match())
        self.assertEqual(EN["setup_title"], "First-time setup")
        self.assertEqual(HR["setup_title"], "Prvo postavljanje")
        self.assertEqual(
            EN["setup_subtitle"],
            "Downloading required audio tools (yt-dlp & FFmpeg) automatically — please wait...",
        )
        self.assertEqual(
            HR["setup_subtitle"],
            "Automatsko preuzimanje potrebnih alata (yt-dlp i FFmpeg) — pričekajte trenutak...",
        )
        self.assertEqual(EN["setup_downloading_ytdlp"], "Downloading yt-dlp...")
        self.assertEqual(EN["setup_downloading_ffmpeg"], "Downloading FFmpeg...")
        self.assertEqual(EN["setup_extracting_ffmpeg"], "Extracting FFmpeg...")
        self.assertEqual(EN["setup_ready"], "Ready!")
        self.assertEqual(EN["setup_retry"], "Retry Setup")
        self.assertEqual(HR["setup_retry"], "Pokušaj ponovno")
        self.assertEqual(EN["install_repair_tools"], "Install / Repair Tools")
        self.assertEqual(HR["install_repair_tools"], "Instaliraj / popravi alate")
        set_language("hr")
        self.assertEqual(t("setup_title"), "Prvo postavljanje")
        set_language("en")
        web = (WEB / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('setup_title: "First-time setup"', web)
        self.assertIn('setup_title: "Prvo postavljanje"', web)
        self.assertIn('setup_retry: "Retry Setup"', web)
        self.assertIn('setup_retry: "Pokušaj ponovno"', web)
        _node_eval(
            'import { webKeysMatch } from "./src/lib/i18n.ts"; if (!webKeysMatch()) throw new Error("web i18n keys differ"); console.log("ok");'
        )

    def test_missing_deno_does_not_force_js_runtimes_deno(self):
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg=str(Path("/usr/bin/ffmpeg")),
            output_dir=Path("/tmp/out"),
        )
        with (
            patch("hrvatko.binaries.shutil.which", return_value=None),
            patch("hrvatko.binaries.resolve_js_runtime", return_value=None),
        ):
            self.assertEqual(js_runtime_args(), [])
            command = download_command(track, options, 0)
            expand = expand_command("yt-dlp", track.url)
        self.assertNotIn("--js-runtimes", command)
        self.assertNotIn("deno", command)
        self.assertNotIn("--js-runtimes", expand)
        web = (WEB / "src" / "lib" / "ytdlp.ts").read_text(encoding="utf-8")
        self.assertIn("resolveJsRuntime", web)
        self.assertNotIn('return ["--js-runtimes", "node"];', web)

    def test_found_deno_is_passed_explicitly(self):
        with patch("hrvatko.binaries.resolve_js_runtime", return_value=("deno", "/usr/bin/deno")):
            with patch("hrvatko.binaries.shutil.which", return_value="/usr/bin/deno"):
                self.assertEqual(js_runtime_args(), ["--js-runtimes", "deno"])

    def test_headless_pytest_does_not_auto_start_windows_setup(self):
        with patch.dict(os.environ, {"HRVATKO_AUTO_SETUP": "", "QT_QPA_PLATFORM": "offscreen"}, clear=False):
            os.environ.pop("HRVATKO_AUTO_SETUP", None)
            self.assertFalse(auto_setup_enabled())
        window = (ROOT / "hrvatko" / "ui" / "main_window.py").read_text(encoding="utf-8")
        startup = window.split("def _startup_binary_check")[1].split("def _should_auto_setup")[0]
        self.assertIn("start_tool_setup", window)
        self.assertIn("install_repair_tools", window)
        self.assertLess(startup.find("start_tool_setup"), startup.find("QMessageBox.warning"))


class StartupSetupUiTests(unittest.TestCase):
    def test_windows_startup_auto_setup_skips_missing_binary_modal(self):
        from PySide6.QtWidgets import QApplication, QMessageBox

        from hrvatko.binaries import BinaryStatus
        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        missing = BinaryStatus(ytdlp=None, ffmpeg=None)
        with (
            patch("hrvatko.ui.main_window.check_binaries", return_value=missing),
            patch("hrvatko.ui.main_window.ui_is_headless", return_value=False),
            patch("hrvatko.ui.main_window.auto_setup_enabled", return_value=True),
            patch.object(MainWindow, "start_tool_setup") as start_setup,
            patch.object(QMessageBox, "warning") as warning,
        ):
            window = MainWindow()
            window.show()
            app.processEvents()
            window._startup_binary_check()
            start_setup.assert_called_once_with(force=False)
            warning.assert_not_called()
            window.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
