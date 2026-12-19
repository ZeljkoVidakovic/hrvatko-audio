import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track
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
    def test_version_is_034(self):
        self.assertEqual(__version__, "0.3.7")
        self.assertIn('"version": "0.3.7"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.7"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.7"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class ArchiveUxTests(unittest.TestCase):
    def test_desktop_archive_prompt_and_force_redownload(self):
        self.assertTrue(keys_match())
        self.assertEqual(
            EN["archive_prompt"],
            "This song is already in your downloaded list (`downloaded.txt`). Would you still like to download it?",
        )
        self.assertEqual(
            HR["archive_prompt"],
            "Ova pjesma je već na vašem popisu preuzetih (`downloaded.txt`). Želite li je ipak ponovno preuzeti?",
        )
        self.assertEqual(EN["archive_download_anyway"], "Download anyway")
        self.assertEqual(HR["archive_download_anyway"], "Preuzmi svejedno")
        self.assertEqual(EN["archive_skip"], "Skip")
        self.assertEqual(HR["archive_skip"], "Preskoči")
        set_language("en")
        self.assertIn("downloaded.txt", t("archive_prompt"))
        set_language("hr")
        self.assertIn("Preuzmi svejedno", t("archive_download_anyway"))
        set_language("en")

        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        self.assertFalse(track.force_download)
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg=str(Path("/usr/bin/ffmpeg")),
            output_dir=Path("/tmp/out"),
            use_archive=True,
        )
        archived = download_command(track, options, 0)
        self.assertIn("--download-archive", archived)
        options.use_archive = False
        forced = download_command(track, options, 0)
        self.assertNotIn("--download-archive", forced)

        workers = (ROOT / "hrvatko" / "workers.py").read_text(encoding="utf-8")
        window = (ROOT / "hrvatko" / "ui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn("force_download", workers)
        self.assertIn("use_archive=False", workers)
        self.assertIn("archive_prompt", window)
        self.assertIn("_redownload_anyway", window)
        self.assertIn("ui_is_headless", window)

    def test_web_archive_defaults_off_and_force_bypass(self):
        jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        downloader = (WEB / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        web_i18n = (WEB / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn("useArchive: false", jobs)
        self.assertIn("forceDownload", jobs)
        self.assertIn("redownloadAnyway", jobs)
        self.assertIn("session.useArchive && !track.forceDownload", jobs)
        self.assertIn("snapshot?.useArchive ?? false", downloader)
        self.assertIn("/api/queue/redownload", downloader)
        self.assertIn("archive_prompt", downloader)
        self.assertIn(
            'archive_prompt: "This song is already in your downloaded list (`downloaded.txt`). Would you still like to download it?"',
            web_i18n,
        )
        self.assertIn(
            'archive_prompt: "Ova pjesma je već na vašem popisu preuzetih (`downloaded.txt`). Želite li je ipak ponovno preuzeti?"',
            web_i18n,
        )
        self.assertIn('archive_download_anyway: "Download anyway"', web_i18n)
        self.assertIn('archive_download_anyway: "Preuzmi svejedno"', web_i18n)
        self.assertEqual(
            _node_eval('import { webKeysMatch } from "./src/lib/i18n.ts"; if (!webKeysMatch()) throw new Error("web i18n keys differ"); console.log("ok");'),
            "ok",
        )
        self.assertTrue((WEB / "src" / "app" / "api" / "queue" / "redownload" / "route.ts").is_file())
        ytdlp = (WEB / "src" / "lib" / "ytdlp.ts").read_text(encoding="utf-8")
        self.assertIn('args.push("--download-archive"', ytdlp)
        self.assertIn("if (options.useArchive)", ytdlp)
        self.assertIn("useArchive: session.useArchive && !track.forceDownload", jobs)


class StreamingDownloadTests(unittest.TestCase):
    def test_file_route_streams_with_length_and_range(self):
        route = (WEB / "src" / "app" / "api" / "files" / "[trackId]" / "route.ts").read_text(encoding="utf-8")
        helper = (WEB / "src" / "lib" / "file-download.ts").read_text(encoding="utf-8")
        zip_route = (WEB / "src" / "app" / "api" / "files" / "zip" / "route.ts").read_text(encoding="utf-8")
        self.assertNotIn("readFile(", route)
        self.assertIn("streamFileResponse", route)
        self.assertIn("createReadStream", helper)
        self.assertIn("Readable.toWeb", helper)
        self.assertIn("Accept-Ranges", helper)
        self.assertIn("Content-Length", helper)
        self.assertIn("request.signal", helper)
        self.assertIn("zipReadableStream", zip_route)
        self.assertIn("Content-Length", zip_route)
        self.assertNotIn("readFileSync", zip_route)

        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "song.mp3"
            payload = b"abcdefghij" * 20
            sample.write_bytes(payload)
            script = f"""
            import {{ streamFileResponse, parseByteRange }} from "./src/lib/file-download.ts";
            const path = {sample.as_posix()!r};
            const full = streamFileResponse({{
              path,
              fileName: "Pjesma čć.mp3",
              request: new Request("http://127.0.0.1/api/files/demo"),
            }});
            if (full.status !== 200) throw new Error("status " + full.status);
            if (full.headers.get("content-length") !== String({len(payload)})) throw new Error("missing length");
            if (full.headers.get("accept-ranges") !== "bytes") throw new Error("missing accept-ranges");
            const body = Buffer.from(await full.arrayBuffer());
            if (body.toString() !== {payload.decode()!r}) throw new Error("body mismatch");

            const ranged = streamFileResponse({{
              path,
              fileName: "song.mp3",
              request: new Request("http://127.0.0.1/api/files/demo", {{ headers: {{ Range: "bytes=2-5" }} }}),
            }});
            if (ranged.status !== 206) throw new Error("range status " + ranged.status);
            if (ranged.headers.get("content-range") !== "bytes 2-5/{len(payload)}") throw new Error("content-range");
            if (ranged.headers.get("content-length") !== "4") throw new Error("range length");
            const part = Buffer.from(await ranged.arrayBuffer()).toString();
            if (part !== "cdef") throw new Error("range body " + part);

            const bad = parseByteRange("bytes=999-1000", {len(payload)});
            if (bad !== "unsatisfiable") throw new Error("expected unsatisfiable");
            console.log("ok");
            """
            self.assertEqual(_node_eval(script), "ok")

    def test_zip_stream_sets_content_length(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "one.mp3"
            second = Path(folder) / "two.mp3"
            first.write_bytes(b"one-one")
            second.write_bytes(b"two-two")
            script = f"""
            import {{ iterateZip, zipContentLength }} from "./src/lib/zip.ts";
            const files = [
              {{ path: {first.as_posix()!r}, name: "one.mp3" }},
              {{ path: {second.as_posix()!r}, name: "two.mp3" }},
            ];
            const expected = zipContentLength(files);
            const chunks = [];
            for await (const chunk of iterateZip(files)) chunks.push(chunk);
            const zip = Buffer.concat(chunks);
            if (zip.subarray(0, 2).toString() !== "PK") throw new Error("missing zip header");
            if (zip.length !== expected) throw new Error("length " + zip.length + " != " + expected);
            console.log("ok");
            """
            self.assertEqual(_node_eval(script), "ok")


class PerformanceTests(unittest.TestCase):
    def test_cached_binaries_and_throttled_analytics(self):
        binaries = (WEB / "src" / "lib" / "binaries.ts").read_text(encoding="utf-8")
        jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        store = (WEB / "src" / "lib" / "runtime-store.ts").read_text(encoding="utf-8")
        downloader = (WEB / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn("BINARY_CACHE_TTL_MS", binaries)
        self.assertIn("invalidateBinaryCache", binaries)
        self.assertIn("invalidateBinaryCache", jobs)
        self.assertIn("QUEUE_LOG_LIMIT = 200", jobs)
        self.assertIn("ANALYTICS_FLUSH_MS", store)
        self.assertIn("flushAnalytics", store)
        self.assertIn("1500", downloader)
        self.assertIn("15000", downloader)
        self.assertIn("queueInFlight", downloader)
        self.assertIn("visibilitychange", downloader)
        self.assertIn("document.hidden", downloader)

        cache_script = """
        import { checkBinaries, invalidateBinaryCache } from "./src/lib/binaries.ts";
        const first = checkBinaries();
        const second = checkBinaries();
        if (first !== second) throw new Error("checkBinaries was not cached");
        invalidateBinaryCache();
        const third = checkBinaries();
        if (third === first) throw new Error("cache was not invalidated");
        console.log("ok");
        """
        self.assertEqual(_node_eval(cache_script), "ok")

        with tempfile.TemporaryDirectory() as folder:
            script = """
            import { readFileSync, existsSync } from "node:fs";
            import {
              analyticsPath,
              flushAnalytics,
              loadAnalytics,
              touchSession,
            } from "./src/lib/runtime-store.ts";

            const sid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
            touchSession(sid, true);
            if (!existsSync(analyticsPath())) throw new Error("first visit was not flushed");
            const firstDisk = JSON.parse(readFileSync(analyticsPath(), "utf8"));
            const firstSeen = firstDisk.sessions[sid].lastSeen;
            await new Promise((resolve) => setTimeout(resolve, 5));
            touchSession(sid, false);
            const memory = loadAnalytics();
            if (memory.sessions[sid].lastSeen <= firstSeen) throw new Error("heartbeat did not update memory");
            const midDisk = JSON.parse(readFileSync(analyticsPath(), "utf8"));
            if (midDisk.sessions[sid].lastSeen !== firstSeen) throw new Error("heartbeat wrote analytics.json immediately");
            flushAnalytics();
            const flushed = JSON.parse(readFileSync(analyticsPath(), "utf8"));
            if (flushed.sessions[sid].lastSeen !== memory.sessions[sid].lastSeen) {
              throw new Error("flush did not persist heartbeat");
            }
            console.log("ok");
            """
            self.assertEqual(_node_eval(script, {"HRVATKO_DATA_DIR": folder}), "ok")
            disk = json.loads((Path(folder) / "analytics.json").read_text(encoding="utf-8"))
            self.assertIn("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", disk["sessions"])
