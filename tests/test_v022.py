import os
import re
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hrvatko import __version__
from hrvatko.hub30 import HUB30_PAYLOAD, barcode_path
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.models import Track, TrackStatus
from hrvatko.queues import tab_counts, tab_title
from hrvatko.updates import is_newer, parse_version
from hrvatko.workers import DownloadManager, SlotPool


def decode_barcode(path: Path) -> str:
    from pdf417decoder import PDF417Decoder
    from PIL import Image

    decoder = PDF417Decoder(Image.open(path))
    if decoder.decode() < 1:
        raise AssertionError(f"Could not decode {path}")
    raw = decoder.barcode_data_index_to_string(0)
    return raw.encode("latin1").decode("utf-8")


class VersionTests(unittest.TestCase):
    def test_version_is_022(self):
        self.assertEqual(__version__, "0.3.2")

    def test_newer_release_comparison(self):
        self.assertEqual(parse_version("v0.2.2"), (0, 2, 2))
        self.assertTrue(is_newer("v0.2.3", "0.2.2"))
        self.assertTrue(is_newer("0.3.2", "0.2.2"))
        self.assertFalse(is_newer("v0.2.2", "0.2.2"))
        self.assertFalse(is_newer("0.2.1", "0.2.2"))
        self.assertFalse(is_newer("0.2.2", "0.2.2"))


class Hub30Tests(unittest.TestCase):
    def test_payload_keeps_blank_lines_and_utf8_name(self):
        lines = HUB30_PAYLOAD.split("\n")
        self.assertEqual(lines[-1], "")
        self.assertEqual(len(lines) - 1, 14)
        self.assertEqual(lines[0], "HRVHUB30")
        self.assertEqual(lines[1], "EUR")
        self.assertEqual(lines[2], "000000000001000")
        self.assertEqual(lines[6], "ŽELJKO VIDAKOVIĆ")
        self.assertEqual(lines[9], "HR6524020063207733180")
        self.assertEqual(lines[10], "HR99")
        self.assertEqual(lines[13], "Donation")
        self.assertTrue(HUB30_PAYLOAD.endswith("\n"))

    def test_bundled_barcode_decodes_to_payload(self):
        self.assertEqual(decode_barcode(barcode_path()), HUB30_PAYLOAD)
        web = Path(__file__).resolve().parents[1] / "web" / "public" / "hub3a.png"
        self.assertEqual(decode_barcode(web), HUB30_PAYLOAD)


class RemovalTests(unittest.TestCase):
    def test_removing_tracks_updates_remaining_counter(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        tracks = [
            Track(title="One", url="https://www.youtube.com/watch?v=one", playlist_title="Mix", playlist_index=1),
            Track(title="Two", url="https://www.youtube.com/watch?v=two", playlist_title="Mix", playlist_index=2),
            Track(title="Three", url="https://www.youtube.com/watch?v=three", playlist_title="Mix", playlist_index=3),
        ]
        window._on_url_tracks("https://www.youtube.com/playlist?list=PL022", tracks)
        page = window.pages[window.playlist_ids["mix"]]
        self.assertEqual(tab_counts(page.tracks), (3, 3, 0))
        window._remove_tracks(page.queue_id, [tracks[1].uid])
        self.assertEqual([track.title for track in page.tracks], ["One", "Three"])
        self.assertEqual(tab_counts(page.tracks), (2, 2, 0))
        self.assertIn("2/2 (0)", window.tabs.tabText(window.tabs.indexOf(page)))
        page.tracks[0].status = TrackStatus.FAILED
        window._remove_tracks(page.queue_id, [page.tracks[1].uid])
        self.assertEqual(tab_title("playlist", "Mix", page.tracks, "Singles"), "Mix 0/1 (1)")
        window.close()
        app.processEvents()

    def test_cancel_track_drops_a_queued_uid(self):
        manager = DownloadManager(SlotPool(2))
        first = Track(title="A", url="https://youtu.be/a")
        second = Track(title="B", url="https://youtu.be/b")
        manager.set_tracks([first, second])
        manager._pending = [first.uid, second.uid]
        manager.cancel_track(first.uid)
        self.assertEqual(manager._pending, [second.uid])
        self.assertNotIn(first.uid, manager._tracks)


class ParityTests(unittest.TestCase):
    def test_desktop_and_web_strings(self):
        self.assertTrue(keys_match())
        self.assertEqual(set(EN), set(HR))
        set_language("en")
        self.assertEqual(t("up_to_date", version="0.3.2"), "You're up to date (v0.3.2)")
        set_language("hr")
        self.assertEqual(t("up_to_date", version="0.3.2"), "Imate najnoviju verziju (v0.3.2)")
        self.assertEqual(t("donate"), "Doniraj / Podrži")
        set_language("en")

        text = (Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        blocks = re.findall(r"const (?:EN|HR): Record<string, string> = \{([\s\S]*?)\n\};", text)
        self.assertEqual(len(blocks), 2)
        keys = [set(re.findall(r"^\s+([A-Za-z0-9_]+):", block, re.M)) for block in blocks]
        self.assertEqual(keys[0], keys[1])
        self.assertIn("download_desktop", keys[0])
        self.assertIn("Doniraj / Podrži", text)
        self.assertIn("Imate najnoviju verziju", text)
        jobs = (Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "jobs.ts").read_text(encoding="utf-8")
        self.assertIn("export function removeTracks", jobs)
        self.assertIn("session.cancelled", jobs)


if __name__ == "__main__":
    unittest.main()
