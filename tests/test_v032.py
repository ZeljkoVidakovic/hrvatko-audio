import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.procutil import download_popen_kwargs, kill_process_tree, stall_timeout_seconds
from hrvatko.workers import DownloadWorker, _popen_kwargs
from hrvatko.ytdlp import DownloadOptions, download_command

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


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


class VersionTests(unittest.TestCase):
    def test_version_is_032(self):
        self.assertEqual(__version__, "0.3.2")
        self.assertIn('"version": "0.3.2"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.2"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class HangFixTests(unittest.TestCase):
    def test_download_command_sets_socket_timeout(self):
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        options = DownloadOptions(ytdlp="yt-dlp", ffmpeg=str(Path("/usr/bin/ffmpeg")), output_dir=Path("/tmp/out"))
        command = download_command(track, options, 0)
        self.assertIn("--socket-timeout", command)
        self.assertEqual(command[command.index("--socket-timeout") + 1], "30")

    def test_popen_closes_stdin(self):
        kwargs = _popen_kwargs()
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.PIPE)
        source = (ROOT / "hrvatko" / "workers.py").read_text(encoding="utf-8")
        self.assertIn("download_popen_kwargs", source)
        self.assertIn("kill_process_tree", source)
        self.assertIn("stall_timeout_seconds", source)

    def test_web_download_args_and_spawn_stdio(self):
        ytdlp = (WEB / "src" / "lib" / "ytdlp.ts").read_text(encoding="utf-8")
        jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        proc = (WEB / "src" / "lib" / "proc.ts").read_text(encoding="utf-8")
        self.assertIn('"--socket-timeout"', ytdlp)
        self.assertIn('"30"', ytdlp)
        self.assertIn('stdio: ["ignore", "pipe", "pipe"]', proc)
        self.assertIn("downloadSpawnOptions", jobs)
        self.assertIn("killProcessTree", jobs)
        self.assertIn("stallTimeoutMs", jobs)
        self.assertIn("taskkill", proc)

    def test_stall_timeout_kills_silent_process(self):
        os.environ["HRVATKO_STALL_TIMEOUT_SEC"] = "0.4"
        try:
            self.assertLessEqual(stall_timeout_seconds(), 0.4)
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance() or QApplication([])
            track = Track(title="Silent", url="https://example.com/silent")
            options = DownloadOptions(
                ytdlp=sys.executable,
                ffmpeg=str(Path("/usr/bin/ffmpeg")),
                output_dir=Path(tempfile.gettempdir()),
            )
            worker = DownloadWorker(track, options)
            _ = app
            started = time.monotonic()
            with patch(
                "hrvatko.workers.download_command",
                return_value=[sys.executable, "-c", "import time; time.sleep(20)"],
            ):
                ok, error, _hint, _collected, stopped = worker._run_once(0, embed_thumbnail=True)
            elapsed = time.monotonic() - started
            self.assertFalse(ok)
            self.assertFalse(stopped)
            self.assertIn("stalled", error.lower())
            self.assertLess(elapsed, 8)
        finally:
            os.environ.pop("HRVATKO_STALL_TIMEOUT_SEC", None)

    def test_kill_process_tree_stops_child(self):
        kwargs = download_popen_kwargs()
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(20)"],
            **kwargs,
        )
        self.assertIsNone(proc.poll())
        kill_process_tree(proc)
        deadline = time.time() + 6
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.05)
        self.assertIsNotNone(proc.poll())

    def test_web_stall_helper_reads_env(self):
        script = """
        import { stallTimeoutMs } from "./src/lib/proc.ts";
        if (stallTimeoutMs() !== 400) throw new Error("expected 400, got " + stallTimeoutMs());
        console.log("ok");
        """
        self.assertEqual(_node_eval(script, {"HRVATKO_STALL_TIMEOUT_SEC": "0.4"}), "ok")


class DesktopUiTests(unittest.TestCase):
    def test_header_box_and_active_first_checkbox(self):
        from PySide6.QtWidgets import QApplication, QFrame

        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        set_language("en")
        window = MainWindow()
        self.assertIsInstance(window.header_links, QFrame)
        self.assertEqual(window.header_links.objectName(), "headerLinks")
        page = window.pages["singles"]
        self.assertEqual(page.active_first_check.text(), "Active downloads first")
        self.assertIn("converting", page.active_first_check.toolTip().lower())
        queued = Track(title="Queued", url="https://example.com/q", status=TrackStatus.QUEUED)
        active = Track(title="Active", url="https://example.com/a", status=TrackStatus.DOWNLOADING)
        done = Track(title="Done", url="https://example.com/d", status=TrackStatus.DONE)
        page.add_tracks([queued, active, done])
        page.active_first_check.setChecked(True)
        self.assertEqual(page.uid_for_row(0), active.uid)
        page._on_header_clicked(1)
        self.assertEqual(page.uid_for_row(0), active.uid)
        set_language("hr")
        page.retranslate()
        self.assertEqual(page.active_first_check.text(), "Aktivna preuzimanja na vrhu")
        self.assertEqual(HR["active_first"], "Aktivna preuzimanja na vrhu")
        self.assertTrue(keys_match())
        self.assertEqual(EN["active_first"], "Active downloads first")
        window.close()
        app.processEvents()
        set_language("en")


class WebRuntimeTests(unittest.TestCase):
    def test_data_dir_csv_and_limit_helpers(self):
        with tempfile.TemporaryDirectory() as folder:
            script = f"""
            import {{ dataDir }} from "./src/lib/data-dir.ts";
            import {{
              csvEscape,
              downloadsCsv,
              publicLimitState,
              recordCompletedDownload,
              saveAdminSettings,
              touchSession,
            }} from "./src/lib/runtime-store.ts";

            if (dataDir() !== {folder!r}) {{
              throw new Error("HRVATKO_DATA_DIR was not used: " + dataDir());
            }}
            saveAdminSettings({{ maxDownloadsPerSession: 2 }});
            touchSession("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", true);
            recordCompletedDownload({{
              id: "1",
              timestamp: "2026-12-19T00:00:00.000Z",
              title: "Pjesma, \\"Ča\\"",
              url: "https://example.com/watch?v=aaa",
              filename: "song.mp3",
              mode: "music",
              format: "mp3",
              sizeBytes: 12,
              sessionId: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
              status: "Done",
            }});
            const state = publicLimitState("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa");
            if (state.maxDownloadsPerSession !== 2) throw new Error("limit not saved");
            if (state.sessionDownloadedCount !== 1) throw new Error("count not incremented");
            if (state.remainingDownloads !== 1) throw new Error("remaining wrong: " + state.remainingDownloads);
            const csv = downloadsCsv();
            if (!csv.startsWith("\\uFEFF")) throw new Error("missing BOM");
            if (!csv.includes("Pjesma") || !csv.includes("Ča")) throw new Error("CSV escaping failed: " + csv);
            if (csvEscape('a"b') !== '"a""b"') throw new Error("quote escape failed");
            console.log("ok");
            """
            self.assertEqual(_node_eval(script, {"HRVATKO_DATA_DIR": folder}), "ok")
            self.assertTrue((Path(folder) / "downloads.jsonl").is_file())
            self.assertTrue((Path(folder) / "admin-settings.json").is_file())
            session_script = """
            import { ensureSession, jsonWithSession } from "./src/lib/session.ts";
            const request = new Request("http://127.0.0.1/api/settings/public");
            const first = ensureSession(request);
            const second = ensureSession(request);
            if (first.sid !== second.sid) throw new Error("session id changed within one request");
            const response = jsonWithSession(request, { ok: true });
            const cookie = response.headers.get("set-cookie") || "";
            if (!cookie.includes(first.sid)) throw new Error("cookie sid mismatch: " + cookie);
            console.log("ok");
            """
            self.assertEqual(_node_eval(session_script), "ok")

    def test_web_i18n_and_admin_sources(self):
        from pathlib import Path as PathLib

        web_i18n = (WEB / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('active_first: "Active downloads first"', web_i18n)
        self.assertIn('active_first: "Aktivna preuzimanja na vrhu"', web_i18n)
        self.assertIn("limit_banner_body", web_i18n)
        self.assertIn("Da se nađe za pivo", web_i18n)
        admin = (WEB / "src" / "components" / "admin-panel.tsx").read_text(encoding="utf-8")
        downloader = (WEB / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn("/api/admin/settings", admin)
        self.assertIn("/api/admin/downloads/csv", admin)
        self.assertIn('rel="noopener noreferrer"', admin)
        self.assertIn("/api/settings/public", downloader)
        self.assertIn("withBase", downloader)
        self.assertIn("limit_donate", downloader)
        self.assertTrue((WEB / "src" / "app" / "api" / "settings" / "public" / "route.ts").is_file())
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("web/.data/", gitignore)
        self.assertFalse((WEB / ".env.local").exists() and "HRVATKO_ADMIN_PASSWORD=secret" in (WEB / ".env.local").read_text(encoding="utf-8"))
        _ = PathLib
