"""Discover downloadable videos from a media URL or an ordinary webpage."""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.error import URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from hrvatko.net import build_ssl_context
from hrvatko.procutil import utf8_env
from hrvatko.ytdlp import cookie_args, js_runtime_args, run_expand
from hrvatko.binaries import ytdlp_command

MEDIA_EXTS = (".mp4", ".webm", ".m3u8", ".mov", ".mkv", ".m4v", ".mpd")
MEDIA_RE = re.compile(
    r"""(?P<url>https?://[^\s"'<>\\]+?\.(?:mp4|webm|m3u8|mov|mkv|m4v|mpd)(?:\?[^\s"'<>\\]*)?)""",
    re.I,
)
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HrvatkoMP3Downloader/0.3.7"
MAX_HTML_BYTES = 2_000_000


@dataclass
class DiscoveredVideo:
    title: str
    url: str
    duration: str = ""
    resolution: str = ""
    source: str = ""
    video_id: str = ""
    playlist_title: str = ""
    playlist_index: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def discovery_action(videos: list[DiscoveredVideo]) -> str:
    if not videos:
        return "none"
    if len(videos) == 1:
        return "single"
    return "picker"


def format_duration(seconds: Any) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_resolution(entry: dict[str, Any]) -> str:
    height = entry.get("height") or entry.get("resolution")
    if isinstance(height, str) and height:
        return height if "p" in height or "x" in height else f"{height}p"
    try:
        value = int(height)
    except (TypeError, ValueError):
        width = entry.get("width")
        try:
            if width and height:
                return f"{int(width)}x{int(height)}"
        except (TypeError, ValueError):
            return ""
        return ""
    return f"{value}p" if value else ""


def is_direct_media_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return any(path.endswith(ext) for ext in MEDIA_EXTS)


def is_public_http_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "localhost.localdomain"}:
        return False
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
    return True


def info_command(
    ytdlp: str,
    url: str,
    cookies_browser: str = "none",
    cookies_file: str = "",
    extractor_args: str | None = None,
) -> list[str]:
    cmd = [
        *ytdlp_command(ytdlp),
        "-J",
        "--flat-playlist",
        "--skip-download",
        "--no-warnings",
        "--ignore-errors",
        "--yes-playlist",
        *js_runtime_args(),
        *cookie_args(cookies_browser, cookies_file),
    ]
    if extractor_args:
        cmd.extend(["--extractor-args", extractor_args])
    cmd.append(url)
    return cmd


def videos_from_info(payload: dict[str, Any], source_url: str) -> list[DiscoveredVideo]:
    entries = payload.get("entries")
    playlist_title = str(payload.get("title") or payload.get("playlist_title") or "")
    if isinstance(entries, list) and entries:
        videos: list[DiscoveredVideo] = []
        for index, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict):
                continue
            video = _video_from_entry(entry, source_url, playlist_title, index)
            if video:
                videos.append(video)
        return videos
    video = _video_from_entry(payload, source_url, "", None)
    if video and (payload.get("formats") or payload.get("url") or payload.get("webpage_url") or payload.get("id")):
        extractor = str(payload.get("extractor") or payload.get("ie_key") or "")
        if extractor.lower() in {"generic"} and not payload.get("formats") and not is_direct_media_url(video.url):
            return []
        return [video]
    return []


def videos_from_dump(text: str, source_url: str) -> list[DiscoveredVideo]:
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            found = videos_from_info(payload, source_url)
            if found:
                return found
    videos: list[DiscoveredVideo] = []
    for line in text.splitlines():
        piece = line.strip()
        if not piece.startswith("{"):
            continue
        try:
            entry = json.loads(piece)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            video = _video_from_entry(entry, source_url, str(entry.get("playlist_title") or ""), None)
            if video:
                videos.append(video)
    return _dedupe(videos)


class _MediaHTMLParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.found: list[DiscoveredVideo] = []
        self._in_video = False
        self._video_title = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key.lower(): (value or "") for key, value in attrs}
        if tag == "video":
            self._in_video = True
            self._video_title = data.get("title") or data.get("aria-label") or ""
            self._add(data.get("src"), "video tag", self._video_title)
        elif tag == "source" and (self._in_video or data.get("type", "").startswith("video") or is_direct_media_url(data.get("src", ""))):
            self._add(data.get("src"), data.get("type") or "source tag", self._video_title)
        elif tag == "iframe":
            self._add(data.get("src"), "iframe", data.get("title") or "")
        elif tag == "meta":
            key = (data.get("property") or data.get("name") or "").lower()
            if key in {"og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream"}:
                self._add(data.get("content"), key, "")
        elif tag == "a":
            href = data.get("href") or ""
            if is_direct_media_url(href):
                self._add(href, "link", data.get("title") or "")
        elif tag in {"embed", "object"}:
            self._add(data.get("src") or data.get("data"), tag, "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "video":
            self._in_video = False
            self._video_title = ""

    def _add(self, raw: str | None, source: str, title: str) -> None:
        if not raw:
            return
        url = urljoin(self.base_url, raw.strip())
        if not url.startswith(("http://", "https://")):
            return
        kind = "media" if is_direct_media_url(url) else source
        name = title or urlparse(url).path.rsplit("/", 1)[-1] or url
        self.found.append(DiscoveredVideo(title=name, url=url, source=kind or source))


def discover_from_html(html: str, base_url: str) -> list[DiscoveredVideo]:
    parser = _MediaHTMLParser(base_url)
    try:
        parser.feed(html)
        parser.close()
    except Exception:
        pass
    for match in MEDIA_RE.finditer(html):
        url = urljoin(base_url, match.group("url"))
        parser.found.append(
            DiscoveredVideo(
                title=urlparse(url).path.rsplit("/", 1)[-1] or url,
                url=url,
                source="media url",
            )
        )
    return _dedupe(parser.found)


def fetch_html(url: str, timeout: int = 15) -> str:
    if not is_public_http_url(url):
        raise ValueError("That URL is not a public http(s) address.")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    with urlopen(request, timeout=timeout, context=build_ssl_context()) as response:  # noqa: S310 - URL is validated as public http(s)
        content_type = str(response.headers.get("Content-Type") or "")
        raw = response.read(MAX_HTML_BYTES + 1)
    if len(raw) > MAX_HTML_BYTES:
        raw = raw[:MAX_HTML_BYTES]
    if "html" not in content_type.lower() and not raw.lstrip().startswith((b"<", b"<!")):
        return ""
    return raw.decode("utf-8", errors="replace")


def discover_url(
    url: str,
    ytdlp: str,
    cookies_browser: str = "none",
    cookies_file: str = "",
    timeout: int = 60,
) -> tuple[list[DiscoveredVideo], str]:
    last_error = ""
    if ytdlp:
        for extractor_args in (None, "youtube:player_client=default,web,android"):
            command = info_command(ytdlp, url, cookies_browser, cookies_file, extractor_args)
            utf8_env()
            try:
                result = run_expand(command, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                continue
            output = (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
            videos = videos_from_dump(result.stdout or "", url)
            if videos:
                return videos, ""
            last_error = _last_error(output) or last_error

    html = ""
    try:
        html = fetch_html(url)
    except (URLError, OSError, ValueError, TimeoutError) as exc:
        last_error = last_error or str(exc)
    if html:
        found = discover_from_html(html, url)
        resolved: list[DiscoveredVideo] = []
        for item in found:
            if is_direct_media_url(item.url) or not ytdlp:
                resolved.append(item)
                continue
            nested, _error = _extract_nested(item.url, ytdlp, cookies_browser, cookies_file, timeout=min(timeout, 40))
            if nested:
                resolved.extend(nested)
            else:
                resolved.append(item)
        resolved = _dedupe(resolved)
        if resolved:
            return resolved, ""
    return [], last_error or "No videos were found on this page."


def _extract_nested(
    url: str,
    ytdlp: str,
    cookies_browser: str,
    cookies_file: str,
    timeout: int,
) -> tuple[list[DiscoveredVideo], str]:
    command = info_command(ytdlp, url, cookies_browser, cookies_file)
    try:
        result = run_expand(command, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return [], str(exc)
    videos = videos_from_dump(result.stdout or "", url)
    return videos, ""


def _video_from_entry(
    entry: dict[str, Any],
    source_url: str,
    playlist_title: str,
    index: int | None,
) -> DiscoveredVideo | None:
    video_id = str(entry.get("id") or "")
    title = str(entry.get("title") or entry.get("id") or source_url)
    url = str(entry.get("webpage_url") or entry.get("url") or "")
    if url and not url.startswith("http"):
        if video_id:
            url = f"https://www.youtube.com/watch?v={video_id}"
        else:
            url = source_url
    if not url:
        url = source_url
    playlist_index = entry.get("playlist_index") or entry.get("playlist_autonumber") or index
    try:
        playlist_index_num = int(playlist_index) if playlist_index is not None else None
    except (TypeError, ValueError):
        playlist_index_num = index
    source = str(entry.get("extractor_key") or entry.get("extractor") or entry.get("ie_key") or "yt-dlp")
    return DiscoveredVideo(
        title=title,
        url=url,
        duration=format_duration(entry.get("duration")),
        resolution=format_resolution(entry),
        source=source,
        video_id=video_id,
        playlist_title=playlist_title or str(entry.get("playlist_title") or ""),
        playlist_index=playlist_index_num,
    )


def _dedupe(videos: list[DiscoveredVideo]) -> list[DiscoveredVideo]:
    unique: list[DiscoveredVideo] = []
    seen: set[str] = set()
    for video in videos:
        key = video.url.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(video)
    return unique


def _last_error(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("ERROR:"):
            return line[6:].strip() or line
    return lines[-1] if lines else ""
