"""Read Chrome/Edge cookies through the local DevTools protocol and save Netscape cookies.txt."""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from hrvatko.net import build_ssl_context

AUTH_COOKIE_NAMES = {
    "SID",
    "HSID",
    "SSID",
    "APISID",
    "SAPISID",
    "LOGIN_INFO",
    "__Secure-1PSID",
    "__Secure-3PSID",
    "__Secure-1PAPISID",
    "__Secure-3PAPISID",
}


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def debugging_ready(port: int) -> bool:
    try:
        _http_json(f"http://127.0.0.1:{port}/json/version")
        return True
    except OSError:
        return False


def read_browser_cookies(port: int) -> list[dict[str, Any]]:
    version = _http_json(f"http://127.0.0.1:{port}/json/version")
    browser_ws = str(version.get("webSocketDebuggerUrl") or "")
    if browser_ws:
        try:
            result = cdp_call(browser_ws, "Storage.getCookies")
            cookies = result.get("cookies")
            if isinstance(cookies, list) and cookies:
                return [cookie for cookie in cookies if isinstance(cookie, dict)]
        except OSError:
            pass
    pages = _http_json(f"http://127.0.0.1:{port}/json/list")
    if not isinstance(pages, list):
        return []
    for page in pages:
        if not isinstance(page, dict):
            continue
        ws_url = str(page.get("webSocketDebuggerUrl") or "")
        if not ws_url:
            continue
        try:
            cdp_call(ws_url, "Network.enable")
            result = cdp_call(ws_url, "Network.getAllCookies")
        except OSError:
            continue
        cookies = result.get("cookies")
        if isinstance(cookies, list) and cookies:
            return [cookie for cookie in cookies if isinstance(cookie, dict)]
    return []


def youtube_cookies(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for cookie in cookies:
        domain = str(cookie.get("domain") or "").lower()
        if "youtube.com" in domain or "google.com" in domain or domain.endswith(".google"):
            kept.append(cookie)
    return kept


def has_signed_in_cookies(cookies: list[dict[str, Any]]) -> bool:
    names = {str(cookie.get("name") or "") for cookie in youtube_cookies(cookies)}
    return bool(names & AUTH_COOKIE_NAMES)


def write_netscape_cookies(path: Path, cookies: list[dict[str, Any]]) -> int:
    lines = ["# Netscape HTTP Cookie File", "# https://curl.se/docs/http-cookies.html", ""]
    count = 0
    for cookie in youtube_cookies(cookies):
        name = str(cookie.get("name") or "")
        value = str(cookie.get("value") or "")
        if not name:
            continue
        domain = str(cookie.get("domain") or "")
        include_sub = "TRUE" if domain.startswith(".") else "FALSE"
        cookie_path = str(cookie.get("path") or "/")
        secure = "TRUE" if cookie.get("secure") else "FALSE"
        expires = cookie.get("expires")
        try:
            expiry = int(float(expires)) if expires not in (None, -1, "-1") else 0
        except (TypeError, ValueError):
            expiry = 0
        if expiry < 0:
            expiry = 0
        lines.append("\t".join([domain, include_sub, cookie_path, secure, str(expiry), name, value]))
        count += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return count


def cookies_file_ready(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    return any(name in text for name in AUTH_COOKIE_NAMES)


def cdp_call(ws_url: str, method: str, params: dict[str, Any] | None = None, timeout: float = 5.0) -> dict[str, Any]:
    parsed = urlparse(ws_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 80
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    sock = socket.create_connection((host, port), timeout=timeout)
    try:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        sock.sendall(request.encode("ascii"))
        header = _read_http_header(sock)
        if "101" not in header.split("\r\n", 1)[0]:
            raise OSError("Chrome DevTools WebSocket handshake failed.")
        payload = json.dumps({"id": 1, "method": method, "params": params or {}}).encode("utf-8")
        sock.sendall(_mask_frame(payload))
        while True:
            message = _read_frame(sock)
            data = json.loads(message)
            if data.get("id") == 1:
                if "error" in data:
                    raise OSError(str(data["error"]))
                result = data.get("result")
                return result if isinstance(result, dict) else {}
    finally:
        sock.close()


def _http_json(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=2, context=build_ssl_context()) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def _read_http_header(sock: socket.socket) -> str:
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    return data.decode("iso-8859-1", errors="replace")


def _mask_frame(payload: bytes) -> bytes:
    mask = os.urandom(4)
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    header = bytearray([0x81])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + mask + masked


def _read_frame(sock: socket.socket) -> str:
    header = _recv_exact(sock, 2)
    opcode = header[0] & 0x0F
    masked = bool(header[1] & 0x80)
    length = header[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _recv_exact(sock, 8))[0]
    mask = _recv_exact(sock, 4) if masked else b""
    payload = _recv_exact(sock, length)
    if masked:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    if opcode == 0x8:
        raise OSError("Chrome DevTools closed the WebSocket.")
    if opcode == 0x9:
        return _read_frame(sock)
    return payload.decode("utf-8", errors="replace")


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise OSError("Chrome DevTools WebSocket closed early.")
        data += chunk
    return data
