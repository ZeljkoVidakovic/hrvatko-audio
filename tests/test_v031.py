import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.app import APP_USER_MODEL_ID
from hrvatko.i18n import EN, HR, keys_match, language, set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.sizes import estimate_bytes, format_size, parse_duration_seconds, queue_size_bytes
from hrvatko.winicon import apply_native_window_icon

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def _node_eval(script: str) -> str:
    result = subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", script],
        cwd=WEB,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout or "node eval failed")
    return result.stdout.strip()


class VersionTests(unittest.TestCase):
    def test_version_is_031(self):
        self.assertEqual(__version__, "0.3.3")
        self.assertIn('"version": "0.3.3"', (WEB / "package.json").read_text(encoding="utf-8"))
        self.assertIn('"version": "0.3.3"', (WEB / "package-lock.json").read_text(encoding="utf-8"))
        self.assertIn('APP_VERSION = "0.3.3"', (WEB / "src" / "lib" / "updates.ts").read_text(encoding="utf-8"))


class TranslationTests(unittest.TestCase):
    def test_new_strings_match(self):
        self.assertTrue(keys_match())
        self.assertEqual(EN["clear_failed"], "Clear failed")
        self.assertEqual(HR["clear_failed"], "Očisti neuspjele")
        self.assertEqual(EN["est_size"], "Est. size: ~{size}")
        self.assertEqual(HR["est_size"], "Procijenjena veličina: ~{size}")
        self.assertEqual(EN["open_in_browser"], "Open in browser")
        self.assertEqual(HR["open_in_browser"], "Otvori u pregledniku")
        self.assertEqual(EN["picker_deselect_all"], "Deselect all")
        self.assertEqual(HR["picker_deselect_all"], "Poništi odabir")
        web = (WEB / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('download_all: "Download all"', web)
        self.assertIn('download_all: "Preuzmi sve"', web)
        self.assertIn('download_zip: "Download as ZIP (recommended)"', web)
        self.assertIn('download_zip: "Preuzmi kao ZIP (preporučeno)"', web)
        self.assertIn("ZELJKO VIDAKOVIC", web)
        self.assertIn("webKeysMatch", web)


class SizeTests(unittest.TestCase):
    def test_duration_and_estimate(self):
        self.assertEqual(parse_duration_seconds("1:05"), 65)
        self.assertEqual(parse_duration_seconds("1:02:03"), 3723)
        mp3 = estimate_bytes(60, "audio", "mp3")
        self.assertGreater(mp3, 60 * 320 * 125)
        video = estimate_bytes(60, "video", "720")
        self.assertGreater(video, mp3)
        dumped = Track(
            title="Song",
            url="https://example.com/song",
            duration="3:33",
            duration_sec=213,
            filesize=232_500_000,
            media_kind="audio",
        )
        from hrvatko.sizes import apply_estimate

        apply_estimate(dumped, "mp3")
        self.assertLess(dumped.filesize, 20_000_000)
        self.assertGreater(dumped.filesize, 5_000_000)

    def test_queue_total_drops_when_track_removed(self):
        first = Track(title="A", url="https://example.com/a", duration="1:00", duration_sec=60, media_kind="audio")
        second = Track(title="B", url="https://example.com/b", duration="2:00", duration_sec=120, media_kind="audio")
        total, exact = queue_size_bytes([first, second], "mp3")
        self.assertFalse(exact)
        self.assertGreater(total, 0)
        remaining, _ = queue_size_bytes([first], "mp3")
        self.assertLess(remaining, total)
        self.assertEqual(format_size(remaining), format_size(remaining))

    def test_finished_file_replaces_estimate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "song.mp3"
            path.write_bytes(b"x" * 4096)
            track = Track(
                title="A",
                url="https://example.com/a",
                duration_sec=60,
                media_kind="audio",
                output_path=str(path),
                status=TrackStatus.DONE,
            )
            from hrvatko.sizes import apply_actual_size

            apply_actual_size(track)
            self.assertTrue(track.filesize_exact)
            self.assertEqual(track.filesize, 4096)
            total, exact = queue_size_bytes([track], "mp3")
            self.assertTrue(exact)
            self.assertEqual(total, 4096)


class WindowsIconTests(unittest.TestCase):
    def test_icon_wiring_uses_new_app_id_and_native_seticon(self):
        self.assertEqual(APP_USER_MODEL_ID, "Hrvatko.MP3Downloader.0.3")
        app_source = (ROOT / "hrvatko" / "app.py").read_text(encoding="utf-8")
        main_source = (ROOT / "main.py").read_text(encoding="utf-8")
        window_source = (ROOT / "hrvatko" / "ui" / "main_window.py").read_text(encoding="utf-8")
        spec = (ROOT / "build_windows.spec").read_text(encoding="utf-8")
        helper = (ROOT / "hrvatko" / "winicon.py").read_text(encoding="utf-8")
        self.assertIn("Hrvatko.MP3Downloader.0.3", main_source)
        self.assertLess(app_source.index("set_windows_app_id()"), app_source.index("QApplication(sys.argv)"))
        self.assertIn("apply_native_window_icon", app_source)
        self.assertIn("showEvent", window_source)
        self.assertIn("WM_SETICON", helper)
        self.assertIn("LoadImageW", helper)
        self.assertIn("ICON_SMALL", helper)
        self.assertIn("ICON_BIG", helper)
        self.assertIn("SetClassLongPtrW", helper)
        self.assertIn("ICON_PATH", spec)
        self.assertIn("icon=str(ICON_PATH)", spec)
        self.assertFalse(apply_native_window_icon(object(), ROOT / "hrvatko" / "assets" / "app.ico"))


class DesktopUiTests(unittest.TestCase):
    def test_queue_picker_donate_and_links(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QLabel

        from hrvatko.discover import DiscoveredVideo
        from hrvatko.ui.donate_dialog import DonateDialog
        from hrvatko.ui.main_window import MainWindow
        from hrvatko.ui.video_picker import VideoPickerDialog

        app = QApplication.instance() or QApplication([])
        set_language("en")
        window = MainWindow()
        self.assertIn("https://hrvatko.com", window.site_link.text())
        self.assertIn("https://hrvatko.com/downloader", window.browser_link.text())
        self.assertIn("Open in browser", window.browser_link.text())
        page = window.pages["singles"]
        self.assertEqual(page.clear_failed_btn.text(), "Clear failed")
        first = Track(title="Alpha", url="https://example.com/a", duration_sec=60, status=TrackStatus.FAILED)
        second = Track(title="Beta", url="https://example.com/b", duration_sec=120, status=TrackStatus.DONE)
        third = Track(title="Gamma", url="https://example.com/c", duration_sec=30, status=TrackStatus.QUEUED)
        page.add_tracks([first, second, third])
        self.assertIn("Est. size:", page.summary_label.text())
        before = page.summary_label.text()
        page.remove_uids([second.uid])
        self.assertNotEqual(page.summary_label.text(), before)
        self.assertTrue(page.clear_failed_btn.isEnabled())
        page._on_header_clicked(1)
        self.assertIn("▲", page.table.horizontalHeaderItem(1).text())
        self.assertEqual(page.uid_for_row(0), first.uid)
        page.table.selectRow(0)
        self.assertEqual(page.selected_uids(), [first.uid])
        window._clear_failed(page.queue_id)
        self.assertEqual([track.title for track in page.tracks], ["Gamma"])
        self.assertFalse(page.clear_failed_btn.isEnabled())

        dialog = DonateDialog(window)
        texts = " ".join(label.text() for label in dialog.findChildren(QLabel))
        self.assertIn("ZELJKO VIDAKOVIC", texts)
        dialog.close()
        set_language("hr")
        dialog_hr = DonateDialog(window)
        texts_hr = " ".join(label.text() for label in dialog_hr.findChildren(QLabel))
        self.assertNotIn("You don't need Croatian accents", texts_hr)
        dialog_hr.close()
        set_language("en")

        picker = VideoPickerDialog(
            [
                DiscoveredVideo(title="One", url="https://example.com/1.mp4", duration="0:10", resolution="720p", source="video tag"),
                DiscoveredVideo(title="Two", url="https://example.com/2.mp4", duration="0:12", resolution="1080p", source="iframe"),
            ],
            "best",
            window,
        )
        self.assertEqual(picker.selected_label.text(), "2 / 2 selected")
        picker._set_all(False)
        self.assertEqual(picker.selected_videos(), [])
        self.assertEqual(picker.select_all_btn.text(), "Select all")
        picker._toggle_all()
        self.assertEqual(len(picker.selected_videos()), 2)
        picker.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(picker.selected_label.text(), "1 / 2 selected")
        picker.close()
        window.close()
        app.processEvents()
        self.assertEqual(language(), "en")


class WebSourceTests(unittest.TestCase):
    def test_web_parity_and_hosting(self):
        downloader = (WEB / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertNotIn('t(lang, "check_updates")', downloader)
        self.assertIn('t(lang, "clear_failed")', downloader)
        self.assertIn('t(lang, "download_all")', downloader)
        self.assertIn("/api/files/zip?tabId=", downloader)
        self.assertIn("picker_deselect_all", downloader)
        self.assertIn("picker_selected", downloader)
        self.assertIn("donate_diacritics", downloader)
        self.assertIn("withBase", downloader)
        self.assertIn("toggleSort", downloader)
        config = (WEB / "next.config.ts").read_text(encoding="utf-8")
        self.assertIn("NEXT_PUBLIC_BASE_PATH", config)
        layout = (WEB / "src" / "app" / "layout.tsx").read_text(encoding="utf-8")
        self.assertIn("NEXT_PUBLIC_PERSONAL_USE_BANNER", layout)
        self.assertIn("Personal Use Only", layout)
        self.assertIn("Samo za osobnu upotrebu", layout)
        self.assertIn("index: false", layout)
        self.assertTrue((WEB / "src" / "app" / "api" / "files" / "zip" / "route.ts").is_file())
        self.assertTrue((WEB / "src" / "app" / "api" / "queue" / "clear-failed" / "route.ts").is_file())
        jobs = (WEB / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        self.assertIn("clearFailed", jobs)
        self.assertIn("resolveTabZip", jobs)
        cleanup = (WEB / "src" / "lib" / "cleanup.ts").read_text(encoding="utf-8")
        self.assertIn("HRVATKO_FILE_TTL_MS", cleanup)
        self.assertIn("HRVATKO_MAX_DISK_BYTES", cleanup)
        self.assertIn("unref", cleanup)


class WebCleanupAndZipTests(unittest.TestCase):
    def test_ttl_and_disk_cap_eviction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = root / "old-session"
            new = root / "new-session"
            active = root / "active-session"
            old.mkdir()
            new.mkdir()
            active.mkdir()
            old_file = old / "done.mp3"
            new_file = new / "fresh.mp3"
            active_file = active / "writing.mp3"
            old_file.write_bytes(b"a" * 1000)
            new_file.write_bytes(b"b" * 1000)
            active_file.write_bytes(b"c" * 1000)
            old_mtime = time.time() - 10
            os.utime(old_file, (old_mtime, old_mtime))
            script = f"""
            import {{ runCleanup }} from "./src/lib/cleanup.ts";
            const ttl = runCleanup({{
              root: {root.as_posix()!r},
              now: Date.now(),
              ttlMs: 5000,
              maxBytes: 10_000_000,
              activePaths: [{active_file.as_posix()!r}],
            }});
            if (!ttl.removedFiles.some((path) => path.endsWith("done.mp3"))) {{
              throw new Error("TTL did not remove the expired file");
            }}
            if (ttl.removedFiles.some((path) => path.endsWith("writing.mp3"))) {{
              throw new Error("Active download file was deleted");
            }}
            const cap = runCleanup({{
              root: {root.as_posix()!r},
              now: Date.now(),
              ttlMs: 60_000,
              maxBytes: 1500,
              activePaths: [{active_file.as_posix()!r}],
            }});
            if (cap.remainingBytes > 1500) {{
              throw new Error("Disk cap was not enforced: " + cap.remainingBytes);
            }}
            console.log("ok");
            """
            self.assertEqual(_node_eval(script), "ok")
            self.assertFalse(old_file.exists())
            self.assertTrue(active_file.exists())

    def test_web_estimate_prefers_duration_over_source_filesize(self):
        script = """
        import { trackSizeBytes } from "./src/lib/sizes.ts";
        const size = trackSizeBytes({
          duration: "3:33",
          durationSec: 213,
          fileSize: 232500000,
          fileSizeExact: false,
          mediaKind: "audio",
        }, "mp3");
        if (size.bytes >= 20000000) throw new Error("used source video filesize: " + size.bytes);
        if (size.bytes <= 5000000) throw new Error("mp3 estimate too small: " + size.bytes);
        console.log("ok");
        """
        self.assertEqual(_node_eval(script), "ok")

    def test_zip_builder_writes_pk_header(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "one.mp3"
            second = Path(folder) / "two.mp3"
            first.write_bytes(b"one")
            second.write_bytes(b"two")
            script = f"""
            import {{ buildZip }} from "./src/lib/zip.ts";
            const zip = buildZip([
              {{ path: {first.as_posix()!r}, name: "one.mp3" }},
              {{ path: {second.as_posix()!r}, name: "two.mp3" }},
            ]);
            if (zip.subarray(0, 2).toString() !== "PK") throw new Error("missing zip header");
            if (zip.length < 40) throw new Error("zip too small");
            console.log(zip.length);
            """
            size = int(_node_eval(script))
            self.assertGreater(size, 40)
