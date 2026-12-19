import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from hrvatko import __version__
from hrvatko.app import APP_USER_MODEL_ID, load_app_icon, set_windows_app_id
from hrvatko.discover import discover_from_html, discovery_action, videos_from_dump
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track
from hrvatko.resources import app_icon_file, app_logo_file
from hrvatko.ytdlp import DownloadOptions, download_command, video_format_selector

ROOT = Path(__file__).resolve().parents[1]


class VersionTests(unittest.TestCase):
    def test_version_is_030(self):
        self.assertEqual(__version__, "0.3.3")
        web_pkg = (ROOT / "web" / "package.json").read_text(encoding="utf-8")
        self.assertIn('"version": "0.3.3"', web_pkg)
        updates = (ROOT / "web" / "src" / "lib" / "updates.ts").read_text(encoding="utf-8")
        self.assertIn('APP_VERSION = "0.3.3"', updates)


class TranslationTests(unittest.TestCase):
    def test_mode_and_log_strings_match(self):
        self.assertTrue(keys_match())
        self.assertEqual(EN["mode_music"], "Music")
        self.assertEqual(HR["mode_music"], "Glazba")
        self.assertEqual(EN["mode_video"], "Video")
        self.assertEqual(HR["mode_video"], "Video")
        self.assertEqual(EN["mode_anywhere"], "Video from anywhere")
        self.assertEqual(HR["mode_anywhere"], "Video s bilo koje stranice")
        self.assertEqual(EN["searching_videos"], "Searching for videos…")
        self.assertEqual(HR["searching_videos"], "Traženje videa…")
        self.assertEqual(EN["show_log"], "Show live log")
        self.assertEqual(HR["show_log"], "Prikaži zapisnik uživo")
        self.assertEqual(EN["hide_log"], "Hide live log")
        self.assertEqual(HR["hide_log"], "Sakrij zapisnik uživo")
        web = (ROOT / "web" / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('mode_music: "Music"', web)
        self.assertIn('mode_music: "Glazba"', web)
        self.assertIn('mode_anywhere: "Video from anywhere"', web)
        self.assertIn('mode_anywhere: "Video s bilo koje stranice"', web)
        self.assertIn('searching_videos: "Searching for videos…"', web)
        self.assertIn('searching_videos: "Traženje videa…"', web)
        self.assertIn('show_log: "Show live log"', web)
        self.assertIn('show_log: "Prikaži zapisnik uživo"', web)
        self.assertIn('archive_video: "Skip videos already in downloaded.txt"', web)
        self.assertIn('archive_video: "Preskoči videozapise koji su već u downloaded.txt"', web)
        self.assertIn("webKeysMatch", web)


class VideoFormatTests(unittest.TestCase):
    def test_quality_selector_caps_height_and_prefers_mp4(self):
        best = video_format_selector("best", 0)
        hd = video_format_selector("1080", 0)
        fallback = video_format_selector("720", 1)
        self.assertIn("bestvideo[ext=mp4]+bestaudio[ext=m4a]", best)
        self.assertIn("height<=1080", hd)
        self.assertIn("bestvideo[height<=1080][ext=mp4]", hd)
        self.assertIn("height<=720", fallback)
        self.assertNotIn("[ext=mp4]", fallback)

    def test_video_download_command_merges_mp4(self):
        track = Track(
            title="Clip",
            url="https://www.youtube.com/watch?v=aaa",
            media_kind="video",
            video_quality="720",
        )
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg="/usr/bin/ffmpeg",
            output_dir=Path("/tmp/out"),
            media_kind="video",
            video_quality="720",
        )
        command = download_command(track, options, 0)
        self.assertIn("--merge-output-format", command)
        self.assertIn("mp4", command)
        self.assertNotIn("-x", command)
        self.assertTrue(any("height<=720" in part for part in command))

    def test_web_video_format_builder_matches(self):
        source = (ROOT / "web" / "src" / "lib" / "ytdlp.ts").read_text(encoding="utf-8")
        self.assertIn("export function videoFormatSelector", source)
        self.assertIn("--merge-output-format", source)
        self.assertIn("bestvideo${cap}[ext=mp4]+bestaudio[ext=m4a]", source)


class DiscoveryTests(unittest.TestCase):
    def test_html_finds_video_tags_iframes_and_media_urls(self):
        html = """
        <html><body>
          <video src="/media/clip.mp4" title="Clip One"></video>
          <iframe src="https://www.youtube.com/embed/abc123"></iframe>
          <a href="https://cdn.example.com/live/stream.m3u8">stream</a>
        </body></html>
        """
        found = discover_from_html(html, "https://example.com/watch")
        urls = [item.url for item in found]
        self.assertIn("https://example.com/media/clip.mp4", urls)
        self.assertIn("https://www.youtube.com/embed/abc123", urls)
        self.assertIn("https://cdn.example.com/live/stream.m3u8", urls)
        self.assertEqual(discovery_action(found), "picker")
        self.assertEqual(discovery_action(found[:1]), "single")
        self.assertEqual(discovery_action([]), "none")

    def test_dump_json_playlist_becomes_discovered_videos(self):
        payload = """
        {"title":"Mix","entries":[
          {"id":"aaa","title":"First","url":"https://www.youtube.com/watch?v=aaa","duration":65,"height":1080},
          {"id":"bbb","title":"Second","url":"https://www.youtube.com/watch?v=bbb","duration":12,"height":720}
        ]}
        """
        videos = videos_from_dump(payload, "https://www.youtube.com/playlist?list=xyz")
        self.assertEqual(len(videos), 2)
        self.assertEqual(videos[0].duration, "1:05")
        self.assertEqual(videos[0].resolution, "1080p")
        self.assertEqual(discovery_action(videos), "picker")

    def test_web_discover_helpers_exist(self):
        source = (ROOT / "web" / "src" / "lib" / "discover.ts").read_text(encoding="utf-8")
        self.assertIn("export function discoverFromHtml", source)
        self.assertIn("export function discoveryAction", source)
        self.assertIn("export async function discoverUrl", source)
        route = (ROOT / "web" / "src" / "app" / "api" / "discover" / "route.ts").read_text(encoding="utf-8")
        self.assertIn("discoverUrls", route)


class IconAndWindowsTests(unittest.TestCase):
    def test_logo_corners_are_transparent(self):
        logo = app_logo_file()
        self.assertTrue(logo.is_file(), logo)
        with Image.open(logo) as image:
            rgba = image.convert("RGBA")
            self.assertEqual(rgba.getpixel((0, 0))[3], 0)
            self.assertEqual(rgba.getpixel((rgba.size[0] - 1, 0))[3], 0)
            self.assertGreater(rgba.getpixel((rgba.size[0] // 2, rgba.size[1] // 2))[3], 200)
        icon = app_icon_file()
        self.assertTrue(icon.is_file(), icon)

    def test_windows_app_id_and_icon_wiring(self):
        app_source = (ROOT / "hrvatko" / "app.py").read_text(encoding="utf-8")
        self.assertIn("SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)", app_source)
        self.assertIn('sys.platform != "win32"', app_source)
        self.assertIn("app.setWindowIcon(icon)", app_source)
        self.assertIn("window.setWindowIcon(icon)", app_source)
        spec = (ROOT / "build_windows.spec").read_text(encoding="utf-8")
        self.assertIn("app.ico", spec)
        self.assertIn("ICON_PATH", spec)
        self.assertIn('datas.append(("hrvatko/assets", "hrvatko/assets"))', spec)
        self.assertEqual(APP_USER_MODEL_ID, "Hrvatko.MP3Downloader.0.3")
        set_windows_app_id()
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])
        icon = load_app_icon()
        self.assertFalse(icon.isNull())

    def test_set_windows_app_id_is_safe_off_windows(self):
        set_windows_app_id()
        source = (ROOT / "hrvatko" / "app.py").read_text(encoding="utf-8")
        self.assertIn("def set_windows_app_id()", source)
        self.assertLess(source.index("set_windows_app_id()"), source.index("QApplication(sys.argv)"))


class DesktopUiTests(unittest.TestCase):
    def test_mode_tabs_hidden_log_and_donate_without_barcode(self):
        from PySide6.QtWidgets import QApplication, QLabel

        from hrvatko.hub30 import IBAN
        from hrvatko.ui.donate_dialog import DonateDialog
        from hrvatko.ui.main_window import MainWindow
        from hrvatko.ui.video_picker import VideoPickerDialog
        from hrvatko.discover import DiscoveredVideo

        app = QApplication.instance() or QApplication([])
        set_language("en")
        window = MainWindow()
        self.assertEqual(window.mode_tabs.tabText(0), "Music")
        self.assertEqual(window.mode_tabs.tabText(1), "Video")
        self.assertEqual(window.mode_tabs.tabText(2), "Video from anywhere")
        self.assertTrue(window.log_view.isHidden())
        self.assertEqual(window.log_toggle.text(), "Show live log")
        window._toggle_log()
        self.assertFalse(window.log_view.isHidden())
        self.assertEqual(window.log_toggle.text(), "Hide live log")
        window._toggle_log()
        self.assertIn("video-singles", window.pages)
        self.assertIn("anywhere-singles", window.pages)
        qualities = [window.mode_quality_combos["video"].itemData(i) for i in range(window.mode_quality_combos["video"].count())]
        self.assertEqual(qualities, ["best", "2160", "1440", "1080", "720", "480", "360"])
        set_language("hr")
        window.retranslate()
        self.assertEqual(window.mode_tabs.tabText(0), "Glazba")
        self.assertEqual(window.mode_tabs.tabText(2), "Video s bilo koje stranice")
        self.assertEqual(window.log_toggle.text(), "Prikaži zapisnik uživo")
        set_language("en")
        window.retranslate()
        dialog = DonateDialog(window)
        texts = " ".join(label.text() for label in dialog.findChildren(QLabel))
        self.assertIn(IBAN, texts)
        self.assertFalse(hasattr(dialog, "card"))
        dialog.close()
        picker = VideoPickerDialog(
            [
                DiscoveredVideo(title="One", url="https://example.com/1.mp4", duration="0:10", resolution="720p", source="video tag"),
                DiscoveredVideo(title="Two", url="https://example.com/2.mp4", duration="0:12", resolution="1080p", source="iframe"),
            ],
            "best",
            window,
        )
        self.assertEqual(picker.table.rowCount(), 2)
        self.assertEqual(len(picker.selected_videos()), 2)
        picker.table.item(1, 0).setCheckState(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.CheckState.Unchecked)
        self.assertEqual([video.title for video in picker.selected_videos()], ["One"])
        picker.close()
        window.close()
        app.processEvents()

    def test_web_hides_log_and_barcode_by_default(self):
        downloader = (ROOT / "web" / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn("useState(false)", downloader)
        self.assertIn("mode_music", downloader)
        self.assertIn("mode_anywhere", downloader)
        self.assertIn("/api/discover", downloader)
        self.assertIn('t(lang, "searching_videos")', downloader)
        self.assertIn('t(lang, "picker_title")', downloader)
        self.assertNotIn("HUB3A PDF417", downloader)
        self.assertNotIn("setBarcodeZoom", downloader)
        self.assertIn('t(lang, "iban")', downloader)
