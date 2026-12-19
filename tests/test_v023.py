import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from hrvatko import __version__
from tests.test_web_api import web_api_skip_reason

WEB = Path(__file__).resolve().parents[1] / "web"


class VersionTests(unittest.TestCase):
    def test_version_is_023(self):
        self.assertEqual(__version__, "0.3.7")


class WebSkipTests(unittest.TestCase):
    def test_skip_when_npx_is_missing(self):
        with patch("tests.test_web_api.shutil.which", return_value=None):
            self.assertEqual(web_api_skip_reason(), "npx is not available")

    def test_skip_when_node_modules_are_missing(self):
        with patch("tests.test_web_api.shutil.which", return_value="npx"):
            with patch("tests.test_web_api.Path.is_dir", return_value=False):
                self.assertEqual(web_api_skip_reason(), "web/node_modules is missing")

    def test_npx_lookup_uses_shutil_which(self):
        source = (Path(__file__).resolve().parent / "test_web_api.py").read_text(encoding="utf-8")
        self.assertIn('shutil.which("npx")', source)
        self.assertIn("web/node_modules is missing", source)


class AdminConfigTests(unittest.TestCase):
    def test_admin_auth_and_config_reload(self):
        if not shutil.which("node") or not (WEB / "node_modules" / "bwip-js").is_dir():
            self.skipTest("Node or bwip-js is not available")
        result = subprocess.run(
            ["npx", "--yes", "tsx", "scripts/admin-selftest.mts"],
            cwd=WEB,
            capture_output=True,
            text=True,
            env={**os.environ},
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        payload = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertIn("000000000001250", payload["payload"])
        png = Path(payload["pngPath"])
        self.assertTrue(png.is_file())
        from pdf417decoder import PDF417Decoder
        from PIL import Image

        decoder = PDF417Decoder(Image.open(png))
        self.assertGreaterEqual(decoder.decode(), 1)
        text = decoder.barcode_data_index_to_string(0).encode("latin1").decode("utf-8")
        self.assertEqual(text, payload["payload"])
        import shutil as shutil_mod

        shutil_mod.rmtree(png.parent, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
