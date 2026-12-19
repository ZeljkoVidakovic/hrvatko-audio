import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.config import increment_total_downloads, load_config, should_show_donate_toast
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track
from hrvatko.procutil import download_popen_kwargs, utf8_env
from hrvatko.update_gate import admin_bypass_accepted, should_show_update_overlay
from hrvatko.updates import is_newer
from hrvatko.workers import _popen_kwargs
from hrvatko.ytdlp import DownloadOptions, download_command, find_output_file, list_media_files

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
UNICODE_NAME = "HITOVI ZA ŽURKE 🍾 mix čćžšđ.mp3"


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
    def test_version_is_033(self):
        self.assertEqual(__version__, "0.3.7")
        self.assertIn('"version": "0.3.7"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.7"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.7"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class Utf8SpawnTests(unittest.TestCase):
    def test_desktop_utf8_env_and_encoding_flag(self):
        env = utf8_env()
        self.assertEqual(env["PYTHONUTF8"], "1")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
        kwargs = download_popen_kwargs()
        self.assertEqual(kwargs["env"]["PYTHONUTF8"], "1")
        self.assertEqual(kwargs["env"]["PYTHONIOENCODING"], "utf-8")
        worker_kwargs = _popen_kwargs()
        self.assertEqual(worker_kwargs["env"]["PYTHONUTF8"], "1")
        self.assertEqual(worker_kwargs["env"]["PYTHONIOENCODING"], "utf-8")
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        options = DownloadOptions(ytdlp="yt-dlp", ffmpeg=str(Path("/usr/bin/ffmpeg")), output_dir=Path("/tmp/out"))
        command = download_command(track, options, 0)
        self.assertIn("--encoding", command)
        self.assertEqual(command[command.index("--encoding") + 1], "utf-8")
        workers = (ROOT / "hrvatko" / "workers.py").read_text(encoding="utf-8")
        discover = (ROOT / "hrvatko" / "discover.py").read_text(encoding="utf-8")
        self.assertIn("utf8_env", workers)
        self.assertIn("utf8_env", discover)

    def test_web_utf8_env_sources(self):
        proc = (WEB / "src" / "lib" / "proc.ts").read_text(encoding="utf-8")
        jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        discover = (WEB / "src" / "lib" / "discover.ts").read_text(encoding="utf-8")
        ytdlp = (WEB / "src" / "lib" / "ytdlp.ts").read_text(encoding="utf-8")
        self.assertIn('PYTHONUTF8: "1"', proc)
        self.assertIn('PYTHONIOENCODING: "utf-8"', proc)
        self.assertIn("utf8ChildEnv", jobs)
        self.assertIn("discoverUtf8Env", discover)
        self.assertIn('"--encoding"', ytdlp)
        self.assertIn('"utf-8"', ytdlp)
        script = """
        import { utf8ChildEnv, downloadSpawnOptions } from "./src/lib/proc.ts";
        const env = utf8ChildEnv({ FOO: "1" });
        if (env.PYTHONUTF8 !== "1" || env.PYTHONIOENCODING !== "utf-8") throw new Error("utf8ChildEnv missing");
        const spawn = downloadSpawnOptions();
        if (spawn.env.PYTHONUTF8 !== "1" || spawn.env.PYTHONIOENCODING !== "utf-8") throw new Error("spawn env missing");
        console.log("ok");
        """
        self.assertEqual(_node_eval(script), "ok")


class FallbackFileMatchTests(unittest.TestCase):
    def test_desktop_fallback_matches_unicode_emoji_filename(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            existing = list_media_files(output)
            started = time.time()
            target = output / UNICODE_NAME
            target.write_bytes(b"ID3fake-mp3-bytes")
            track = Track(title="Unrelated title", url="https://example.com/song")
            found = find_output_file(
                output,
                track,
                hinted=str(output / "HITOVI ZA _URKE ??? mix ???.mp3"),
                existing=existing,
                started_at=started,
            )
            self.assertIsNotNone(found)
            self.assertEqual(found.name, UNICODE_NAME)
            self.assertTrue(found.is_file())

    def test_web_fallback_matches_unicode_emoji_filename(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / UNICODE_NAME
            script = f"""
            import {{ writeFileSync }} from "node:fs";
            import {{ join }} from "node:path";
            import {{ attachDownloadedFile, snapshotMedia }} from "./src/lib/attach-file.ts";

            const dir = {folder!r};
            const snap = snapshotMedia(dir);
            const real = join(dir, {UNICODE_NAME!r});
            writeFileSync(real, "ID3fake-mp3-bytes");
            const attached = attachDownloadedFile({{
              outputDir: dir,
              hinted: join(dir, "HITOVI ZA _URKE ??? mix ???.mp3"),
              expectedExt: "mp3",
              assigned: [],
              snapshot: snap,
            }});
            if (!attached) throw new Error("fallback matcher missed the unicode file");
            if (attached.fileName !== {UNICODE_NAME!r}) throw new Error("wrong filename: " + attached.fileName);
            if (attached.sizeBytes !== 17) throw new Error("wrong size: " + attached.sizeBytes);
            const assignedSkip = attachDownloadedFile({{
              outputDir: dir,
              hinted: join(dir, "missing.mp3"),
              expectedExt: "mp3",
              assigned: [attached.filePath],
              snapshot: snap,
            }});
            if (assignedSkip) throw new Error("assigned file should not be reused");
            console.log("ok");
            """
            self.assertEqual(_node_eval(script), "ok")
            self.assertTrue(target.is_file())
            jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
            self.assertIn("snapshotMedia", jobs)
            self.assertIn("attachDownloadedFile", jobs)
            self.assertIn("filename: track.fileName", jobs)
            self.assertIn("sizeBytes:", jobs)


class DownloadLimitTests(unittest.TestCase):
    def test_admin_limit_cannot_exceed_200(self):
        with tempfile.TemporaryDirectory() as folder:
            script = """
            import {
              HARD_DOWNLOAD_CAP,
              effectiveDownloadLimit,
              loadAdminSettings,
              saveAdminSettings,
            } from "./src/lib/runtime-store.ts";

            if (HARD_DOWNLOAD_CAP !== 200) throw new Error("hard cap");
            if (effectiveDownloadLimit(0) !== 200) throw new Error("unlimited should still cap at 200");
            if (effectiveDownloadLimit(50) !== 50) throw new Error("admin 50");
            if (effectiveDownloadLimit(200) !== 200) throw new Error("admin 200");
            if (effectiveDownloadLimit(500) !== 200) throw new Error("admin cannot exceed 200");
            saveAdminSettings({ maxDownloadsPerSession: 50 });
            if (loadAdminSettings().maxDownloadsPerSession !== 50) throw new Error("saved 50");
            if (effectiveDownloadLimit() !== 50) throw new Error("effective 50");
            let threw = false;
            try { saveAdminSettings({ maxDownloadsPerSession: 201 }); } catch { threw = true; }
            if (!threw) throw new Error("201 should be rejected");
            saveAdminSettings({ maxDownloadsPerSession: 0 });
            if (effectiveDownloadLimit() !== 200) throw new Error("0 means hard cap 200");
            console.log("ok");
            """
            self.assertEqual(_node_eval(script, {"HRVATKO_DATA_DIR": folder}), "ok")
            jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
            self.assertIn("effectiveDownloadLimit", jobs)
            self.assertIn("assertQueueRoom", jobs)
            self.assertNotIn("MAX_TRACKS = 200", jobs)
            admin = (WEB / "src" / "components" / "admin-panel.tsx").read_text(encoding="utf-8")
            self.assertIn("max={200}", admin)


class DonateCounterTests(unittest.TestCase):
    def test_desktop_counter_and_toast_rules(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ["XDG_CONFIG_HOME"] = folder
            try:
                config = load_config()
                self.assertEqual(config["total_downloads"], 0)
                self.assertFalse(should_show_donate_toast(0, on_open=True))
                count = increment_total_downloads(config)
                self.assertEqual(count, 1)
                self.assertEqual(load_config()["total_downloads"], 1)
                self.assertTrue(should_show_donate_toast(1, on_open=True))
                self.assertFalse(should_show_donate_toast(1, on_open=False))
                self.assertTrue(should_show_donate_toast(25, on_open=False))
                self.assertTrue(should_show_donate_toast(50, on_open=False))
                self.assertFalse(should_show_donate_toast(26, on_open=False))
            finally:
                os.environ.pop("XDG_CONFIG_HOME", None)

        self.assertTrue(keys_match())
        self.assertEqual(
            EN["donate_toast"],
            "You've downloaded {count} songs/videos with Hrvatko Downloader so far. Enjoying it? Support future updates!",
        )
        self.assertEqual(
            HR["donate_toast"],
            "Dosad ste preuzeli {count} pjesama/videa pomoću Hrvatko Downloadera. Sviđa vam se? Podržite razvoj!",
        )
        set_language("en")
        self.assertIn("25", t("donate_toast", count=25))
        set_language("hr")
        self.assertIn("Doniraj", t("donate_toast_donate"))
        set_language("en")
        web_i18n = (WEB / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        downloader = (WEB / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn("donate_toast", web_i18n)
        self.assertIn("hrvatko_total_downloads", downloader)
        self.assertIn("hrvatko_counted_download_ids", downloader)
        self.assertIn("download_btn", downloader)
        self.assertIn("download_all", downloader)
        self.assertEqual(
            _node_eval('import { webKeysMatch } from "./src/lib/i18n.ts"; if (!webKeysMatch()) throw new Error("web i18n keys differ"); console.log("ok");'),
            "ok",
        )


class UpdateOverlayTests(unittest.TestCase):
    def test_version_compare_and_admin_bypass(self):
        self.assertTrue(is_newer("0.3.6", "0.3.4"))
        self.assertFalse(is_newer("0.3.4", "0.3.4"))
        self.assertFalse(is_newer("0.3.3", "0.3.4"))
        self.assertTrue(admin_bypass_accepted("1102"))
        self.assertTrue(admin_bypass_accepted(" 1102 "))
        self.assertFalse(admin_bypass_accepted("1103"))
        self.assertFalse(admin_bypass_accepted(""))
        self.assertFalse(should_show_update_overlay({"ok": False, "status": "error"}))
        self.assertFalse(should_show_update_overlay({"ok": True, "status": "current", "latest": "0.3.4", "current": "0.3.4"}))
        self.assertTrue(should_show_update_overlay({"ok": True, "status": "update", "latest": "0.3.6", "current": "0.3.4"}))
        self.assertFalse(should_show_update_overlay(None))

        from PySide6.QtWidgets import QApplication

        from hrvatko.ui.update_overlay import UpdateOverlay

        app = QApplication.instance() or QApplication([])
        overlay = UpdateOverlay()
        overlay.show_update("0.3.6")
        overlay.password.setText("0000")
        overlay._try_unlock()
        self.assertTrue(overlay.isVisible())
        self.assertTrue(overlay.error.isVisible())
        set_language("en")
        overlay.retranslate()
        self.assertEqual(overlay.error.text(), "That password is incorrect.")
        set_language("hr")
        overlay.retranslate()
        self.assertEqual(overlay.error.text(), "Lozinka nije ispravna.")
        overlay.password.setText("1102")
        overlay._try_unlock()
        self.assertFalse(overlay.isVisible())
        overlay.close()
        app.processEvents()
        set_language("en")
