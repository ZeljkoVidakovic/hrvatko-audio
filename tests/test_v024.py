import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from hrvatko import __version__
from hrvatko.hub30 import HUB30_PAYLOAD, barcode_path
from hrvatko.i18n import EN, HR, keys_match, set_language, t
from hrvatko.resources import app_icon_file, app_logo_file, asset_path
from tests.test_v022 import decode_barcode

ROOT = Path(__file__).resolve().parents[1]
ICO_SIZES = {(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}


class VersionTests(unittest.TestCase):
    def test_version_is_024(self):
        self.assertEqual(__version__, "0.2.4")
        web_pkg = (ROOT / "web" / "package.json").read_text(encoding="utf-8")
        self.assertIn('"version": "0.2.4"', web_pkg)
        updates = (ROOT / "web" / "src" / "lib" / "updates.ts").read_text(encoding="utf-8")
        self.assertIn('APP_VERSION = "0.2.4"', updates)


class FrozenBarcodeTests(unittest.TestCase):
    def test_source_barcode_still_decodes(self):
        path = barcode_path()
        self.assertTrue(path.is_file(), path)
        self.assertEqual(decode_barcode(path), HUB30_PAYLOAD)

    def test_frozen_meipass_barcode_path(self):
        with tempfile.TemporaryDirectory() as raw:
            bundle = Path(raw)
            target = bundle / "hrvatko" / "assets" / "hub3a.png"
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / "hrvatko" / "assets" / "hub3a.png").read_bytes())
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
            ):
                resolved = barcode_path()
            self.assertEqual(resolved, target)
            self.assertTrue(resolved.is_file())
            self.assertEqual(decode_barcode(resolved), HUB30_PAYLOAD)

    def test_frozen_falls_back_to_assets_folder_inside_meipass(self):
        with tempfile.TemporaryDirectory() as raw:
            bundle = Path(raw)
            target = bundle / "assets" / "hub3a.png"
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / "hrvatko" / "assets" / "hub3a.png").read_bytes())
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
            ):
                resolved = asset_path("hub3a.png")
            self.assertEqual(resolved, target)


class PackagingTests(unittest.TestCase):
    def test_pyinstaller_spec_bundles_barcode_and_icon(self):
        spec = (ROOT / "build_windows.spec").read_text(encoding="utf-8")
        self.assertIn('datas.append(("hrvatko/assets", "hrvatko/assets"))', spec)
        self.assertIn('icon="hrvatko/assets/app.ico"', spec)
        self.assertTrue((ROOT / "hrvatko" / "assets" / "hub3a.png").is_file())
        self.assertTrue((ROOT / "hrvatko" / "assets" / "app.ico").is_file())

    def test_windows_build_script_uses_the_spec(self):
        script = (ROOT / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("build_windows.spec", script)
        self.assertNotIn("--collect-all PySide6 main.py", script)


class IconTests(unittest.TestCase):
    def test_windows_ico_has_required_sizes(self):
        for path in (
            ROOT / "hrvatko" / "assets" / "app.ico",
            ROOT / "web" / "public" / "favicon.ico",
            ROOT / "web" / "src" / "app" / "favicon.ico",
        ):
            with Image.open(path) as image:
                self.assertEqual(set(image.ico.sizes()), ICO_SIZES, path)

    def test_logo_png_and_web_favicons_exist(self):
        logo = app_logo_file()
        icon = app_icon_file()
        self.assertTrue(logo.is_file(), logo)
        self.assertTrue(icon.is_file(), icon)
        with Image.open(logo) as image:
            self.assertGreaterEqual(image.size[0], 256)
            self.assertEqual(image.mode, "RGBA")
        for path in (
            ROOT / "web" / "public" / "icon.png",
            ROOT / "web" / "public" / "icon.svg",
            ROOT / "web" / "public" / "apple-touch-icon.png",
            ROOT / "web" / "src" / "app" / "icon.png",
            ROOT / "web" / "src" / "app" / "apple-icon.png",
        ):
            self.assertTrue(path.is_file(), path)
        layout = (ROOT / "web" / "src" / "app" / "layout.tsx").read_text(encoding="utf-8")
        self.assertIn("/favicon.ico", layout)
        self.assertIn("/icon.svg", layout)
        self.assertIn("/apple-touch-icon.png", layout)

    def test_frozen_icon_resolves_from_meipass(self):
        with tempfile.TemporaryDirectory() as raw:
            bundle = Path(raw)
            target = bundle / "hrvatko" / "assets" / "app.ico"
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT / "hrvatko" / "assets" / "app.ico").read_bytes())
            png = bundle / "hrvatko" / "assets" / "icon.png"
            png.write_bytes((ROOT / "hrvatko" / "assets" / "icon.png").read_bytes())
            with (
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle), create=True),
            ):
                self.assertEqual(app_icon_file(), target)
                self.assertEqual(app_logo_file(), png)


class TranslationAndUiTests(unittest.TestCase):
    def test_remove_column_and_enlarge_strings(self):
        self.assertTrue(keys_match())
        self.assertEqual(EN["col_remove"], "Remove")
        self.assertEqual(HR["col_remove"], "Ukloni")
        set_language("en")
        self.assertEqual(t("col_remove"), "Remove")
        self.assertEqual(t("donate_enlarge"), "Click to enlarge")
        set_language("hr")
        self.assertEqual(t("col_remove"), "Ukloni")
        self.assertEqual(t("donate_enlarge"), "Kliknite za povećanje")
        set_language("en")
        web = (ROOT / "web" / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('col_remove: "Remove"', web)
        self.assertIn('col_remove: "Ukloni"', web)
        self.assertIn('donate_enlarge: "Click to enlarge"', web)
        self.assertIn('donate_enlarge: "Kliknite za povećanje"', web)
        downloader = (ROOT / "web" / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn('t(lang, "col_remove")', downloader)
        self.assertIn("setBarcodeZoom(true)", downloader)
        self.assertIn('imageRendering: "pixelated"', downloader)

    def test_desktop_queue_header_and_donate_barcode_load(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.ui.donate_dialog import DonateDialog, load_barcode_pixmap
        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        page = next(iter(window.pages.values()))
        headers = [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())]
        self.assertEqual(headers[-1], "Remove")
        set_language("hr")
        page.retranslate()
        self.assertEqual(page.table.horizontalHeaderItem(page.table.columnCount() - 1).text(), "Ukloni")
        set_language("en")
        pixmap = load_barcode_pixmap()
        self.assertFalse(pixmap.isNull())
        self.assertGreater(pixmap.width(), 100)
        dialog = DonateDialog(window)
        self.assertFalse(dialog.card.pixmap().isNull())
        self.assertEqual(dialog.card.toolTip(), "Click to enlarge")
        dialog.close()
        window.close()
        app.processEvents()

    def test_settings_language_selector_switches_desktop_ui(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.config import load_config
        from hrvatko.ui.main_window import MainWindow
        from hrvatko.ui.settings_dialog import SettingsDialog

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window.config["language"] = "en"
        set_language("en")
        window.retranslate()
        dialog = SettingsDialog(window.config, window)
        self.assertEqual(dialog.language_label.text(), "Language / Jezik")
        self.assertEqual(dialog.language_combo.objectName(), "languageCombo")
        self.assertEqual(
            [dialog.language_combo.itemText(i) for i in range(dialog.language_combo.count())],
            ["English", "Hrvatski"],
        )
        dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("hr"))
        app.processEvents()
        self.assertEqual(window.settings_btn.text(), "Postavke")
        self.assertEqual(window.add_btn.text(), "Dodaj u red")
        page = next(iter(window.pages.values()))
        self.assertEqual(page.table.horizontalHeaderItem(page.table.columnCount() - 1).text(), "Ukloni")
        self.assertEqual(dialog.tabs.tabText(0), "Općenito")
        dialog.language_combo.setCurrentIndex(dialog.language_combo.findData("en"))
        app.processEvents()
        self.assertEqual(window.settings_btn.text(), "Settings")
        dialog.accept()
        self.assertEqual(load_config().get("language"), "en")
        dialog.close()
        window.close()
        app.processEvents()
        set_language("en")

    def test_large_playlist_insert_is_batched_and_overlay_exists(self):
        from PySide6.QtWidgets import QApplication

        from hrvatko.models import Track
        from hrvatko.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        self.assertTrue(hasattr(window, "overlay"))
        window.overlay.show_checking()
        self.assertFalse(window.overlay.isHidden())
        self.assertEqual(window.overlay.title.text(), "Checking / adding playlist…")
        set_language("hr")
        window.retranslate()
        self.assertEqual(window.overlay.title.text(), "Provjera / dodavanje playliste…")
        set_language("en")
        window.retranslate()
        tracks = [
            Track(
                title=f"Song {index}",
                url=f"https://www.youtube.com/watch?v=batch{index}",
                playlist_title="Huge Mix",
                playlist_index=index,
            )
            for index in range(1, 86)
        ]
        window._on_url_tracks("https://www.youtube.com/playlist?list=PLbatch", tracks)
        page = window.pages[window.playlist_ids["huge mix"]]
        deadline_loops = 0
        while page.table.rowCount() < 85 and deadline_loops < 50:
            app.processEvents()
            deadline_loops += 1
        self.assertEqual(len(page.tracks), 85)
        self.assertEqual(page.table.rowCount(), 85)
        window.overlay.hide()
        window.close()
        app.processEvents()

        downloader = (ROOT / "web" / "src" / "components" / "downloader.tsx").read_text(encoding="utf-8")
        self.assertIn('t(lang, "checking_playlist")', downloader)
        self.assertIn("setAdding(true)", downloader)
        web = (ROOT / "web" / "src" / "lib" / "i18n.ts").read_text(encoding="utf-8")
        self.assertIn('checking_playlist: "Checking / adding playlist…"', web)
        self.assertIn('checking_playlist: "Provjera / dodavanje playliste…"', web)
