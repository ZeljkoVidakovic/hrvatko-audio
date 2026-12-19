import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko.errors import classify_error, is_permanent_error, should_retry, short_status
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.queues import route_kind, tab_title, tab_visual_state
from hrvatko.ytdlp import DownloadOptions, cookie_args, download_command


class I18nTests(unittest.TestCase):
    def test_en_hr_key_parity(self):
        self.assertTrue(keys_match())
        self.assertEqual(set(EN), set(HR))
        self.assertGreater(len(EN), 80)

    def test_croatian_singles_label(self):
        set_language("hr")
        self.assertEqual(t("singles"), "Pojedinačno")
        set_language("en")
        self.assertEqual(t("singles"), "Singles")


class QueueRoutingTests(unittest.TestCase):
    def test_single_song_routes_to_singles(self):
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        self.assertEqual(route_kind(track.url, [track]), "singles")

    def test_playlist_url_routes_to_playlist_tab(self):
        track = Track(
            title="Song",
            url="https://www.youtube.com/watch?v=aaa",
            playlist_title="BEST of THOMPSON",
            playlist_index=1,
        )
        self.assertEqual(
            route_kind("https://www.youtube.com/playlist?list=PL123", [track]),
            "playlist",
        )

    def test_tab_titles_include_counts(self):
        tracks = [Track(title=str(i), url=f"https://youtu.be/{i}") for i in range(3)]
        self.assertEqual(tab_title("singles", "", tracks, "Singles"), "Singles 3/3 (0)")
        self.assertEqual(tab_title("singles", "", tracks, "Pojedinačno"), "Pojedinačno 3/3 (0)")
        playlist = [
            Track(title=str(i), url=f"https://youtu.be/{i}", playlist_title="BEST of THOMPSON")
            for i in range(61)
        ]
        self.assertEqual(tab_title("playlist", "BEST of THOMPSON", playlist, "Singles"), "BEST of THOMPSON 61/61 (0)")


class TabStateTests(unittest.TestCase):
    def test_ongoing_while_running(self):
        tracks = [Track(title="A", url="https://youtu.be/a", status=TrackStatus.DOWNLOADING)]
        self.assertEqual(tab_visual_state(tracks, running=True, stopped_by_user=False), "ongoing")

    def test_stopped_by_user_is_red_state(self):
        tracks = [Track(title="A", url="https://youtu.be/a", status=TrackStatus.QUEUED)]
        self.assertEqual(tab_visual_state(tracks, running=False, stopped_by_user=True), "stopped")

    def test_failed_tracks_are_stopped_state(self):
        tracks = [
            Track(title="A", url="https://youtu.be/a", status=TrackStatus.DONE),
            Track(title="B", url="https://youtu.be/b", status=TrackStatus.FAILED),
        ]
        self.assertEqual(tab_visual_state(tracks, running=False, stopped_by_user=False), "stopped")

    def test_all_done_is_green_state(self):
        tracks = [
            Track(title="A", url="https://youtu.be/a", status=TrackStatus.DONE),
            Track(title="B", url="https://youtu.be/b", status=TrackStatus.DONE),
        ]
        self.assertEqual(tab_visual_state(tracks, running=False, stopped_by_user=False), "done")


class ErrorTests(unittest.TestCase):
    def test_permanent_errors(self):
        self.assertEqual(classify_error("ERROR: Private video"), "private")
        self.assertTrue(is_permanent_error("Video unavailable"))
        self.assertEqual(short_status("This video is not available"), "Unavailable")
        self.assertEqual(short_status("This video has been removed"), "Unavailable")
        self.assertFalse(should_retry("Private video", signed_in=True))

    def test_auth_error_does_not_retry_when_signed_out(self):
        message = "Sign in to confirm your age"
        self.assertEqual(classify_error(message), "auth")
        self.assertFalse(should_retry(message, signed_in=False))
        self.assertTrue(should_retry(message, signed_in=True))

    def test_cookie_args_support_profile_and_file(self):
        self.assertEqual(
            cookie_args(r"edge:C:\Users\me\AppData\Roaming\HrvatkoMP3Downloader\yt-profile"),
            ["--cookies-from-browser", r"edge:C:\Users\me\AppData\Roaming\HrvatkoMP3Downloader\yt-profile"],
        )
        self.assertEqual(cookie_args("none", r"C:\cookies.txt"), ["--cookies", r"C:\cookies.txt"])
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg="/usr/bin/ffmpeg",
            output_dir=Path("/tmp/out"),
            cookies_browser="chrome",
        )
        self.assertIn("--cookies-from-browser", download_command(track, options, 0))


class PermanentFailWorkerTests(unittest.TestCase):
    def test_private_video_does_not_use_fallback_retries(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.workers import DownloadWorker

        app = QApplication.instance() or QApplication([])
        track = Track(title="Secret", url="https://www.youtube.com/watch?v=private")
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg="/usr/bin/ffmpeg",
            output_dir=Path("/tmp/out"),
        )
        launches = {"count": 0}

        class FakeProc:
            def __init__(self):
                self.stdout = iter(["ERROR: Private video\n"])
                self.returncode = 1

            def poll(self):
                return 1

            def wait(self, timeout=None):
                return 1

            def terminate(self):
                return None

        def fake_popen(*_args, **_kwargs):
            launches["count"] += 1
            return FakeProc()

        worker = DownloadWorker(track, options)
        with patch("hrvatko.workers.subprocess.Popen", side_effect=fake_popen):
            worker.run()
        self.assertEqual(launches["count"], 1)
        self.assertEqual(track.fail_label, "Private video")
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
