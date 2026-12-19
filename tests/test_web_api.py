import json
import os
import shutil
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
PORT = 43191
BASE = f"http://127.0.0.1:{PORT}"


def web_api_skip_reason() -> str:
    if not shutil.which("npx"):
        return "npx is not available"
    if not (WEB / "node_modules").is_dir():
        return "web/node_modules is missing"
    return ""


def _alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except Exception:  # noqa: BLE001
        return False


def _request(opener, path, data=None, method=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = urllib.request.Request(
        BASE + path,
        data=body,
        method=method or ("POST" if body is not None else "GET"),
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    try:
        with opener.open(request, timeout=90) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8")
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            parsed = {"error": payload}
        return exc.code, parsed


@unittest.skipIf(web_api_skip_reason(), web_api_skip_reason() or "web API tests skipped")
class WebApiTests(unittest.TestCase):
    server = None

    @classmethod
    def setUpClass(cls):
        global BASE
        if _alive("http://127.0.0.1:43187/api/status"):
            BASE = "http://127.0.0.1:43187"
            return
        npx = shutil.which("npx")
        cls.server = subprocess.Popen(
            [npx, "next", "dev", "-H", "127.0.0.1", "-p", str(PORT)],
            cwd=WEB,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        deadline = time.time() + 60
        last_error = ""
        while time.time() < deadline:
            if _alive(BASE + "/api/status"):
                return
            last_error = "connection refused"
            time.sleep(0.5)
        raise RuntimeError(f"Web server did not start: {last_error}")

    @classmethod
    def tearDownClass(cls):
        if cls.server and cls.server.poll() is None:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.server.kill()

    def opener(self):
        jar = CookieJar()
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def test_sessions_are_isolated_and_start_with_singles_tab(self):
        first = self.opener()
        second = self.opener()
        status, snap = _request(first, "/api/queue")
        self.assertEqual(status, 200)
        self.assertEqual(snap["tabs"][0]["id"], "singles")
        self.assertEqual(snap["tabs"][0]["kind"], "singles")
        status, other = _request(second, "/api/queue")
        self.assertEqual(status, 200)
        self.assertEqual(other["summary"]["total"], 0)
        status, added = _request(first, "/api/queue", {"urls": "https://www.youtube.com/watch?v=not-a-real-id-021"})
        self.assertEqual(status, 200)
        self.assertGreaterEqual(added["summary"]["total"], 1)
        status, other = _request(second, "/api/queue")
        self.assertEqual(status, 200)
        self.assertEqual(other["summary"]["total"], 0)

    def test_failed_playlist_does_not_create_empty_tab(self):
        client = self.opener()
        status, snap = _request(
            client,
            "/api/queue",
            {"urls": "https://www.youtube.com/playlist?list=PLdoesnotexist021"},
        )
        self.assertEqual(status, 200)
        playlist_tabs = [tab for tab in snap["tabs"] if tab["kind"] == "playlist"]
        self.assertEqual(playlist_tabs, [])
        self.assertGreaterEqual(len(snap["tabs"][0]["tracks"]), 1)

    def test_hub30_payload_and_update_check(self):
        client = self.opener()
        status, payload = _request(client, "/api/hub30")
        self.assertEqual(status, 200)
        self.assertEqual(payload["lines"], 14)
        self.assertIn("ŽELJKO VIDAKOVIĆ", payload["payload"])
        self.assertTrue(payload["payload"].endswith("Donation\n"))
        self.assertEqual(payload["donation"]["iban"], "HR6524020063207733180")
        status, updates = _request(client, "/api/updates")
        self.assertEqual(status, 200)
        self.assertIn(updates.get("status"), {"current", "update", "error"})
        if updates.get("ok"):
            self.assertEqual(updates.get("current"), "0.3.3")

    def test_admin_login_is_disabled_without_credentials(self):
        client = self.opener()
        status, session = _request(client, "/api/admin/session")
        self.assertEqual(status, 200)
        self.assertIn("configured", session)
        if not session["configured"]:
            status, denied = _request(client, "/api/admin/login", {"user": "owner", "password": "nope"})
            self.assertEqual(status, 503)
            self.assertIn("disabled", denied.get("error", "").lower())

    def test_remove_track_updates_queue(self):
        client = self.opener()
        status, added = _request(client, "/api/queue", {"urls": "https://www.youtube.com/watch?v=not-a-real-id-022"})
        self.assertEqual(status, 200)
        tracks = added["tabs"][0]["tracks"]
        self.assertGreaterEqual(len(tracks), 1)
        track_id = tracks[0]["id"]
        status, removed = _request(client, "/api/queue/remove", {"tabId": "singles", "trackIds": [track_id]})
        self.assertEqual(status, 200)
        self.assertEqual(removed["tabs"][0]["tracks"], [])
        self.assertEqual(removed["summary"]["total"], 0)

    def test_cookie_upload_is_per_session(self):
        first = self.opener()
        second = self.opener()
        status, snap = _request(
            first,
            "/api/youtube/cookies",
            {"text": "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t2000000000\tSID\tabc\n"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(snap["signedIn"])
        status, other = _request(second, "/api/queue")
        self.assertEqual(status, 200)
        self.assertFalse(other["signedIn"])
        status, cleared = _request(first, "/api/youtube/cookies", method="DELETE")
        self.assertEqual(status, 200)
        self.assertFalse(cleared["signedIn"])


if __name__ == "__main__":
    unittest.main()
