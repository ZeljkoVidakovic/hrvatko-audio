import inspect
import os
import ssl
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.models import Track, TrackStatus
from hrvatko.net import build_ssl_context, certifi_cafile
from hrvatko.self_update import download_update_asset
from hrvatko.setup_binaries import download_url
from hrvatko.updater import fetch_sha256sums
from hrvatko.ytdlp import load_archive_ids

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
HRVATKO = ROOT / "hrvatko"


class FakeResponse:
    def __init__(self, payload: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self._payload = payload
        self._offset = 0
        self.headers = headers or {"Content-Length": str(len(payload))}

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            chunk = self._payload[self._offset :]
            self._offset = len(self._payload)
            return chunk
        chunk = self._payload[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class VersionTests(unittest.TestCase):
    def test_version_is_037(self):
        self.assertEqual(__version__, "0.3.7")
        self.assertIn('"version": "0.3.7"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.7"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.7"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class SslContextTests(unittest.TestCase):
    def test_truststore_path_is_preferred(self):
        sentinel = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with patch("hrvatko.net._truststore_context", return_value=sentinel):
            with patch("hrvatko.net._certifi_context") as certifi_ctx:
                context = build_ssl_context()
        self.assertIs(context, sentinel)
        certifi_ctx.assert_not_called()

    def test_certifi_fallback_when_truststore_unavailable(self):
        sentinel = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with patch("hrvatko.net._truststore_context", return_value=None):
            with patch("hrvatko.net._certifi_context", return_value=sentinel):
                context = build_ssl_context()
        self.assertIs(context, sentinel)

    def test_default_fallback_when_truststore_and_certifi_fail(self):
        with patch("hrvatko.net._truststore_context", return_value=None):
            with patch("hrvatko.net._certifi_context", return_value=None):
                context = build_ssl_context()
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_certifi_cafile_finds_frozen_meipass_bundle(self):
        with tempfile.TemporaryDirectory() as raw:
            pem = Path(raw) / "certifi" / "cacert.pem"
            pem.parent.mkdir(parents=True)
            pem.write_text("frozen-ca", encoding="utf-8")
            missing = str(Path(raw) / "missing.pem")
            with patch("certifi.where", return_value=missing):
                with patch("hrvatko.net.sys") as fake_sys:
                    fake_sys._MEIPASS = raw
                    found = certifi_cafile()
        self.assertEqual(found, str(pem))

    def test_live_context_builds(self):
        context = build_ssl_context()
        self.assertIsInstance(context, ssl.SSLContext)


class UrlopenSslWiringTests(unittest.TestCase):
    def _assert_context(self, mocked, expected) -> None:
        self.assertTrue(mocked.called)
        kwargs = mocked.call_args.kwargs
        self.assertIn("context", kwargs)
        self.assertIs(kwargs["context"], expected)
        self.assertIsInstance(kwargs["context"], ssl.SSLContext)

    def test_updater_fetch_sha256sums_passes_ssl_context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        payload = b"a" * 64 + b"  HrvatkoMP3Downloader.exe\n"
        with patch("hrvatko.updater.build_ssl_context", return_value=context):
            with patch("hrvatko.updater.urlopen", return_value=FakeResponse(payload)) as mocked:
                sums = fetch_sha256sums("https://example.test/SHA256SUMS.txt")
        self._assert_context(mocked, context)
        self.assertEqual(sums["HrvatkoMP3Downloader.exe"], "a" * 64)

    def test_setup_binaries_download_passes_ssl_context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with tempfile.TemporaryDirectory() as raw:
            dest = Path(raw) / "tool.bin"
            with patch("hrvatko.setup_binaries.build_ssl_context", return_value=context):
                with patch("hrvatko.setup_binaries.urlopen", return_value=FakeResponse(b"MZ-tool")) as mocked:
                    download_url("https://example.test/tool.bin", dest)
            self.assertEqual(dest.read_bytes(), b"MZ-tool")
        self._assert_context(mocked, context)

    def test_self_update_download_passes_ssl_context(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        payload = b"MZ" + b"\0" * 64
        with tempfile.TemporaryDirectory() as raw:
            dest = Path(raw) / "HrvatkoMP3Downloader.exe"
            with patch("hrvatko.self_update.build_ssl_context", return_value=context):
                with patch("hrvatko.self_update.urlopen", return_value=FakeResponse(payload)) as mocked:
                    download_update_asset("https://example.test/app.exe", dest)
            self.assertTrue(dest.is_file())
        self._assert_context(mocked, context)

    def test_every_hrvatko_urlopen_passes_ssl_context(self):
        missing: list[str] = []
        for path in sorted(HRVATKO.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            if "urlopen(" not in source:
                continue
            for line_no, line in enumerate(source.splitlines(), start=1):
                if "urlopen(" not in line or line.strip().startswith("#"):
                    continue
                window = "\n".join(source.splitlines()[line_no - 1 : line_no + 2])
                if "context=build_ssl_context()" not in window:
                    missing.append(f"{path.relative_to(ROOT)}:{line_no}")
        self.assertEqual(missing, [])

    def test_https_modules_import_build_ssl_context(self):
        for module_name in (
            "hrvatko.updater",
            "hrvatko.setup_binaries",
            "hrvatko.self_update",
            "hrvatko.updates",
            "hrvatko.discover",
        ):
            module = __import__(module_name, fromlist=["build_ssl_context"])
            self.assertTrue(hasattr(module, "build_ssl_context"), module_name)
            self.assertIn("context=build_ssl_context()", inspect.getsource(module))


class PackagingTests(unittest.TestCase):
    def test_requirements_and_windows_build_bundle_certs(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("certifi", requirements)
        self.assertIn("truststore", requirements)
        spec = (ROOT / "build_windows.spec").read_text(encoding="utf-8")
        self.assertIn("collect_data_files(\"certifi\")", spec)
        self.assertIn("truststore", spec)
        workflow = (ROOT / ".github" / "workflows" / "release-windows.yml").read_text(encoding="utf-8")
        self.assertIn("certifi", workflow)
        self.assertIn("truststore", workflow)


class LargeQueueUiTests(unittest.TestCase):
    def _wait_until(self, app, predicate, timeout: float = 3.0) -> bool:
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            if predicate():
                return True
            app.processEvents()
            time.sleep(0.01)
        return predicate()

    def test_bulk_insert_1200_tracks_stays_responsive(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QProgressBar, QPushButton

        from hrvatko.ui.queue_page import INSERT_CHUNK, PROGRESS_ROLE, ProgressDelegate, QueuePage

        app = QApplication.instance() or QApplication([])
        page = QueuePage("playlist-037", "playlist", "Huge Mix")
        tracks = [
            Track(
                title=f"Song {index:04d}",
                url=f"https://www.youtube.com/watch?v=bulk{index:04d}",
                video_id=f"bulk{index:04d}",
                playlist_title="Huge Mix",
                playlist_index=index,
            )
            for index in range(1, 1201)
        ]
        finished = {"done": False}

        started = time.perf_counter()
        page.add_tracks(tracks, on_done=lambda: finished.update(done=True))
        self.assertTrue(self._wait_until(app, lambda: finished["done"] and page.table.rowCount() == 1200))
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 3.0, f"inserting 1200 tracks took {elapsed:.2f}s")
        self.assertEqual(len(page.tracks), 1200)
        self.assertEqual(page.table.rowCount(), 1200)
        self.assertEqual(len(page.row_by_uid), 1200)
        self.assertEqual(len(page.track_by_uid), 1200)
        self.assertIsInstance(page.table.itemDelegateForColumn(3), ProgressDelegate)
        self.assertEqual(page.table.findChildren(QProgressBar), [])
        self.assertEqual(page.table.findChildren(QPushButton), [])
        for row in (0, 599, 1199):
            self.assertIsNone(page.table.cellWidget(row, 3))
            self.assertIsNone(page.table.cellWidget(row, 7))
        self.assertGreaterEqual(INSERT_CHUNK, 50)
        self.assertLessEqual(INSERT_CHUNK, 100)

        page._on_header_clicked(1)
        sorted_uids = [page.uid_for_row(row) for row in range(page.table.rowCount())]
        target = page.tracks[10]
        row = page.row_by_uid[target.uid]
        page.apply_progress(target.uid, 42.0, "1.2MiB/s", "00:08", "mp3")
        self.assertEqual(int(page.table.item(row, 3).data(Qt.ItemDataRole.DisplayRole)), 42)
        self.assertEqual(int(page.table.item(row, 3).data(PROGRESS_ROLE)), 42)
        self.assertEqual([page.uid_for_row(r) for r in range(page.table.rowCount())], sorted_uids)
        self.assertEqual(page.track(target.uid).progress, 42.0)

        page.apply_status(target.uid, TrackStatus.DOWNLOADING.value, "")
        self.assertEqual(page.track(target.uid).status, TrackStatus.DOWNLOADING)
        page.set_active_first(True)
        self.assertTrue(self._wait_until(app, lambda: page.uid_for_row(0) == target.uid, timeout=1.0))
        page.apply_progress(target.uid, 77.0, "900KiB/s", "00:04", "mp3")
        self.assertEqual(page.uid_for_row(0), target.uid)
        progress_row = page.row_by_uid[target.uid]
        self.assertEqual(int(page.table.item(progress_row, 3).data(PROGRESS_ROLE)), 77)
        page.close()
        app.processEvents()

    def test_start_queue_uses_set_lookups_for_archive_and_pending(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.workers import DownloadManager, SlotPool
        from hrvatko.ytdlp import DownloadOptions

        app = QApplication.instance() or QApplication([])
        tracks = [
            Track(
                title=f"Song {index}",
                url=f"https://youtu.be/id{index}",
                video_id=f"id{index}",
                status=TrackStatus.QUEUED,
            )
            for index in range(1200)
        ]
        with tempfile.TemporaryDirectory() as raw:
            output = Path(raw)
            archive = output / "downloaded.txt"
            archive.write_text("".join(f"youtube id{index}\n" for index in range(1200)), encoding="utf-8")
            ids = load_archive_ids(output)
            self.assertEqual(len(ids), 1200)
            self.assertIn("id42", ids)
            manager = DownloadManager(SlotPool(1))
            manager.configure(
                DownloadOptions(
                    ytdlp="yt-dlp-missing-for-test",
                    ffmpeg="",
                    output_dir=output,
                    use_archive=True,
                ),
                0.0,
            )
            started = time.perf_counter()
            manager.start(tracks)
            elapsed = time.perf_counter() - started
            manager.stop()
            deadline = time.perf_counter() + 3.0
            while manager.active_count() and time.perf_counter() < deadline:
                app.processEvents()
                time.sleep(0.01)
            app.processEvents()
        self.assertLess(elapsed, 1.5, f"starting 1200 queued tracks took {elapsed:.2f}s")
        self.assertEqual(len(manager._archive_ids), 1200)
        self.assertIsInstance(manager._pending_ids, set)
        self.assertIsInstance(manager._tracks, dict)
