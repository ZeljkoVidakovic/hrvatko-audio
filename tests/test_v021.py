import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko.cdp_cookies import has_signed_in_cookies, write_netscape_cookies, youtube_cookies
from hrvatko.i18n import keys_match, set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.queues import (
    delete_playlist_folder,
    safe_playlist_folder,
    tab_counts,
    tab_needs_close_confirm,
    tab_title,
)
from hrvatko.youtube_auth import chrome_cookie_problem, cookie_spec


class CounterTests(unittest.TestCase):
    def test_remaining_total_failed(self):
        tracks = [
            Track(title="a", url="https://youtu.be/a", status=TrackStatus.QUEUED),
            Track(title="b", url="https://youtu.be/b", status=TrackStatus.DOWNLOADING),
            Track(title="c", url="https://youtu.be/c", status=TrackStatus.DONE),
            Track(title="d", url="https://youtu.be/d", status=TrackStatus.FAILED),
        ]
        self.assertEqual(tab_counts(tracks), (2, 4, 1))
        self.assertEqual(tab_title("playlist", "BEST of THOMPSON", tracks, "Singles"), "BEST of THOMPSON 2/4 (1)")

    def test_close_confirm_only_when_queued_or_downloading(self):
        queued = [Track(title="a", url="https://youtu.be/a", status=TrackStatus.QUEUED)]
        done = [Track(title="b", url="https://youtu.be/b", status=TrackStatus.DONE)]
        self.assertTrue(tab_needs_close_confirm(queued))
        self.assertFalse(tab_needs_close_confirm(done))


class FolderDeleteTests(unittest.TestCase):
    def test_deletes_only_playlist_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            playlist = root / "BEST of THOMPSON"
            playlist.mkdir()
            (playlist / "song.mp3").write_text("x", encoding="utf-8")
            (root / "keep.mp3").write_text("y", encoding="utf-8")
            self.assertTrue(delete_playlist_folder(root, "BEST of THOMPSON"))
            self.assertFalse(playlist.exists())
            self.assertTrue((root / "keep.mp3").exists())

    def test_refuses_root_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = safe_playlist_folder(root, "../outside")
            self.assertIsNotNone(folder)
            self.assertEqual(folder.parent, root.resolve())
            self.assertNotEqual(folder, root.resolve())


class CookieExportTests(unittest.TestCase):
    def test_netscape_export_keeps_youtube_cookies(self):
        cookies = [
            {"name": "SID", "value": "abc", "domain": ".youtube.com", "path": "/", "secure": True, "expires": 2000000000},
            {"name": "other", "value": "no", "domain": ".example.com", "path": "/", "secure": False, "expires": 0},
        ]
        self.assertEqual(len(youtube_cookies(cookies)), 1)
        self.assertTrue(has_signed_in_cookies(cookies))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cookies.txt"
            self.assertEqual(write_netscape_cookies(path, cookies), 1)
            text = path.read_text(encoding="utf-8")
            self.assertIn("SID", text)
            self.assertNotIn("example.com", text)

    def test_app_mode_uses_cookies_file(self):
        browser, cookies_file = cookie_spec({"cookies_mode": "app"})
        self.assertEqual(browser, "none")
        self.assertTrue(cookies_file.endswith("cookies.txt") or cookies_file == "")

    def test_chrome_cookie_lock_hint(self):
        self.assertTrue(chrome_cookie_problem("ERROR: Could not copy Chrome cookie database"))
        set_language("hr")
        self.assertIn("Želite li otkazati preuzimanje?", t("close_cancel"))
        set_language("en")
        self.assertTrue(keys_match())


class DesktopUiTests(unittest.TestCase):
    def test_playlist_tab_counter_and_no_empty_placeholder(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window._on_url_failed("https://www.youtube.com/playlist?list=PLmissing", "Video unavailable")
        self.assertEqual(window.tabs.count(), 1)
        tracks = [
            Track(title="One", url="https://www.youtube.com/watch?v=bbb", playlist_title="BEST of THOMPSON", playlist_index=1),
            Track(title="Two", url="https://www.youtube.com/watch?v=ccc", playlist_title="BEST of THOMPSON", playlist_index=2),
        ]
        window._on_url_tracks("https://www.youtube.com/playlist?list=PL123", tracks)
        self.assertEqual(window.tabs.count(), 2)
        self.assertIn("2/2 (0)", window.tabs.tabText(1))
        tracks[0].status = TrackStatus.FAILED
        window.pages[window.playlist_ids["best of thompson"]].tracks[0].status = TrackStatus.FAILED
        window._refresh_tab_titles()
        self.assertIn("1/2 (1)", window.tabs.tabText(1))
        window.close()
        app.processEvents()


class WebParityTests(unittest.TestCase):
    def test_web_i18n_and_queue_helpers_exist(self):
        root = Path(__file__).resolve().parents[1] / "web" / "src"
        i18n = (root / "lib" / "i18n.ts").read_text(encoding="utf-8")
        queues = (root / "lib" / "queues.ts").read_text(encoding="utf-8")
        jobs = (root / "lib" / "jobs.ts").read_text(encoding="utf-8")
        self.assertIn("Želite li otkazati preuzimanje?", i18n)
        self.assertIn("remaining", queues)
        self.assertIn("__hrvatkoSessions", jobs)
        self.assertIn("cookies.txt", jobs)
        rule = Path(__file__).resolve().parents[1] / ".cursor" / "rules" / "desktop-web-parity.mdc"
        self.assertTrue(rule.is_file())
        self.assertIn("BOTH", rule.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
