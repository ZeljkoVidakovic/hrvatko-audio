"""Build yt-dlp commands and parse playlist metadata plus live progress."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from hrvatko.binaries import js_runtime_args, ytdlp_command
from hrvatko.models import Track
from hrvatko.procutil import text_kwargs


PROGRESS_RE = re.compile(
    r"\[download\]\s+(?P<pct>\d+(?:\.\d+)?)%"
    r"(?:\s+of\s+~?\s*(?P<size>\S+))?"
    r"(?:\s+in\s+(?P<elapsed>\S+))?"
    r"(?:\s+at\s+(?P<speed>Unknown B/s|\S+))?"
    r"(?:\s+ETA\s+(?P<eta>\S+))?",
    re.IGNORECASE,
)
FORMAT_RE = re.compile(
    r"Downloading(?:\s+\d+)?\s+format(?:\(s\))?:\s*(?P<fmt>.+)$",
    re.IGNORECASE,
)
DEST_RE = re.compile(r"\[(?:download|ExtractAudio|ffmpeg)\]\s+Destination:\s+(?P<path>.+)$")
ALREADY_RE = re.compile(r"has already been downloaded|already been recorded in the archive", re.I)
THUMB_FAIL_RE = re.compile(r"thumbnail|embed", re.I)
ERROR_RE = re.compile(r"^(ERROR:|WARNING:)", re.I)

FORMAT_LABELS = {
    "mp3": "MP3 320 / best VBR",
    "original": "Original best audio",
    "flac": "FLAC",
}

VIDEO_QUALITIES = ("best", "2160", "1440", "1080", "720", "480", "360")
VIDEO_QUALITY_LABELS = {
    "best": "Best available (MP4)",
    "2160": "2160p (4K)",
    "1440": "1440p",
    "1080": "1080p",
    "720": "720p",
    "480": "480p",
    "360": "360p",
}
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

# Attempt 1 is highest quality. Later attempts relax format choice and player clients.
FALLBACK_ATTEMPTS: list[dict[str, str | None]] = [
    {"format": "bestaudio/best", "extractor_args": None},
    {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
        "extractor_args": "youtube:player_client=default,web,android",
    },
    {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "extractor_args": "youtube:player_client=android,web",
    },
]


@dataclass
class DownloadOptions:
    ytdlp: str
    ffmpeg: str
    output_dir: Path
    audio_format: str = "mp3"
    cookies_browser: str = "none"
    cookies_file: str = ""
    signed_in: bool = False
    use_archive: bool = True
    embed_thumbnail: bool = True
    media_kind: str = "audio"
    video_quality: str = "best"


@dataclass
class ProgressUpdate:
    percent: float | None = None
    speed: str = ""
    eta: str = ""
    quality: str = ""
    destination: str = ""
    converting: bool = False
    already_done: bool = False
    finished_path: str = ""
    error_line: str = ""


def is_youtube_url(url: str) -> bool:
    match = re.match(r"^https?://([^/]+)", url.strip(), re.I)
    if not match:
        return False
    host = match.group(1).split("@")[-1].split(":")[0].lower()
    return host in YOUTUBE_HOSTS


def parse_urls(text: str, youtube_only: bool = False) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not re.match(r"^https?://", line, re.I):
            continue
        if youtube_only and not is_youtube_url(line):
            continue
        if line not in seen:
            seen.add(line)
            urls.append(line)
    return urls


def video_format_selector(quality: str, attempt: int = 0) -> str:
    """Build a yt-dlp format string that prefers MP4 video plus audio."""
    height = None if quality == "best" or quality not in VIDEO_QUALITIES else int(quality)
    cap = f"[height<={height}]" if height else ""
    if attempt <= 0:
        return (
            f"bestvideo{cap}[ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo{cap}+bestaudio/"
            f"best{cap}[ext=mp4]/best{cap}/best"
        )
    if attempt == 1:
        return f"bestvideo{cap}+bestaudio/best{cap}/best"
    return f"best{cap}/best"


def quality_label(media_kind: str, format_key: str) -> str:
    if media_kind == "video":
        return VIDEO_QUALITY_LABELS.get(format_key, VIDEO_QUALITY_LABELS["best"])
    return FORMAT_LABELS.get(format_key, "")


def sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "_", name).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:120] or "Playlist"


def archive_path(output_dir: Path) -> Path:
    return output_dir / "downloaded.txt"


def load_archive_ids(output_dir: Path) -> set[str]:
    """Read downloaded.txt once into a set for O(1) membership checks."""
    path = archive_path(output_dir)
    ids: set[str] = set()
    if not path.is_file():
        return ids
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ids
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        ids.add(parts[-1] if parts else line)
    return ids


def output_template(track: Track) -> str:
    if track.is_playlist_track:
        folder = sanitize_folder_name(track.playlist_title)
        index = track.playlist_index if track.playlist_index is not None else 0
        return f"{folder}/{index:03d} - %(title)s.%(ext)s"
    return "%(title)s.%(ext)s"


def cookie_args(browser: str, cookies_file: str = "") -> list[str]:
    if cookies_file:
        return ["--cookies", cookies_file]
    if browser and browser != "none":
        return ["--cookies-from-browser", browser]
    return []


def ffmpeg_args(ffmpeg: str) -> list[str]:
    path = Path(ffmpeg)
    location = str(path.parent if path.is_file() else path)
    return ["--ffmpeg-location", location]


def expand_command(
    ytdlp: str,
    url: str,
    cookies_browser: str = "none",
    extractor_args: str | None = None,
    cookies_file: str = "",
) -> list[str]:
    cmd = [
        *ytdlp_command(ytdlp),
        "--flat-playlist",
        "--dump-json",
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


def download_command(
    track: Track,
    options: DownloadOptions,
    attempt: int,
    embed_thumbnail: bool = True,
) -> list[str]:
    video = (track.media_kind or options.media_kind) == "video"
    if video:
        quality = track.video_quality or options.video_quality or "best"
        format_selector = video_format_selector(quality, attempt)
        extractor_args = None if attempt <= 0 else (
            "youtube:player_client=default,web,android" if attempt == 1 else "youtube:player_client=android,web"
        )
    else:
        spec = FALLBACK_ATTEMPTS[min(attempt, len(FALLBACK_ATTEMPTS) - 1)]
        format_selector = str(spec["format"])
        extractor_args = spec["extractor_args"]
    cmd = [
        *ytdlp_command(options.ytdlp),
        "--newline",
        "--no-colors",
        "--progress",
        "--no-mtime",
        "--windows-filenames",
        "--no-playlist",
        "--retries",
        "3",
        "--fragment-retries",
        "3",
        "--socket-timeout",
        "30",
        "--encoding",
        "utf-8",
        *js_runtime_args(),
        "-f",
        format_selector,
        "-o",
        output_template(track),
        "-P",
        str(options.output_dir),
        *ffmpeg_args(options.ffmpeg),
        "--embed-metadata",
        "--print",
        "after_move:HRVATKO_FILE:%(filepath)s",
        "--no-simulate",
    ]
    if video:
        cmd.extend(["--merge-output-format", "mp4"])
    if embed_thumbnail:
        cmd.extend(["--embed-thumbnail", "--convert-thumbnails", "jpg"])
    if extractor_args:
        cmd.extend(["--extractor-args", str(extractor_args)])
    cmd.extend(cookie_args(options.cookies_browser, options.cookies_file))
    if options.use_archive:
        cmd.extend(["--download-archive", str(archive_path(options.output_dir))])

    if not video:
        if options.audio_format == "mp3":
            cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "0"])
        elif options.audio_format == "flac":
            cmd.extend(["-x", "--audio-format", "flac", "--audio-quality", "0"])
        # original: keep bestaudio container (m4a/opus/webm)

    cmd.append(track.url)
    return cmd


def tracks_from_dump_lines(lines: Iterable[str], source_url: str) -> list[Track]:
    entries: list[dict[str, Any]] = []
    for line in lines:
        text = line.strip()
        if not text.startswith("{"):
            continue
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            entries.append(payload)

    if not entries:
        return []

    playlist_title = ""
    playlist_count = 0
    for entry in entries:
        playlist_title = (
            entry.get("playlist_title")
            or entry.get("playlist")
            or playlist_title
        )
        if entry.get("playlist_count"):
            playlist_count = int(entry["playlist_count"])
    is_playlist = len(entries) > 1 or playlist_count > 1 or _looks_like_playlist(source_url)

    tracks: list[Track] = []
    for i, entry in enumerate(entries, start=1):
        video_id = str(entry.get("id") or "")
        title = str(entry.get("title") or entry.get("id") or source_url)
        url = (
            entry.get("webpage_url")
            or entry.get("url")
            or (f"https://www.youtube.com/watch?v={video_id}" if video_id else source_url)
        )
        if url and not str(url).startswith("http"):
            url = f"https://www.youtube.com/watch?v={url}"
        index = entry.get("playlist_index") or entry.get("playlist_autonumber") or i
        try:
            index_num = int(index)
        except (TypeError, ValueError):
            index_num = i
        duration_raw = entry.get("duration")
        duration_sec = 0.0
        try:
            duration_sec = float(duration_raw) if duration_raw not in (None, "") else 0.0
        except (TypeError, ValueError):
            duration_sec = 0.0
        filesize = 0
        for key in ("filesize", "filesize_approx"):
            try:
                filesize = int(entry.get(key) or 0)
            except (TypeError, ValueError):
                filesize = 0
            if filesize > 0:
                break
        from hrvatko.discover import format_duration

        tracks.append(
            Track(
                title=title,
                url=str(url),
                video_id=video_id,
                playlist_title=str(playlist_title) if is_playlist and playlist_title else (
                    "Playlist" if is_playlist else ""
                ),
                playlist_index=index_num if is_playlist else None,
                duration=format_duration(duration_sec) if duration_sec else "",
                duration_sec=duration_sec,
                filesize=filesize,
                filesize_exact=False,
            )
        )
    return tracks


def parse_progress_line(line: str) -> ProgressUpdate:
    update = ProgressUpdate()
    text = line.strip()
    if not text:
        return update

    if text.startswith("HRVATKO_FILE:"):
        update.finished_path = text.split(":", 1)[1].strip()
        return update

    if ALREADY_RE.search(text):
        update.already_done = True
        update.percent = 100.0
        return update

    dest = DEST_RE.search(text)
    if dest:
        update.destination = dest.group("path").strip()

    fmt = FORMAT_RE.search(text)
    if fmt:
        update.quality = fmt.group("fmt").strip()

    if text.startswith("[ExtractAudio]") or text.startswith("[ffmpeg]") or "Merger" in text:
        update.converting = True

    progress = PROGRESS_RE.search(text)
    if progress:
        try:
            update.percent = float(progress.group("pct"))
        except (TypeError, ValueError):
            update.percent = None
        speed = (progress.group("speed") or "").strip()
        eta = (progress.group("eta") or "").strip()
        if speed and speed.lower() != "unknown":
            update.speed = speed.replace("Unknown B/s", "").strip()
        if eta and eta.lower() != "unknown":
            update.eta = eta

    if text.startswith("ERROR:"):
        update.error_line = text
    return update


def looks_like_thumbnail_failure(output: str) -> bool:
    lowered = output.lower()
    return "thumbnail" in lowered and ("error" in lowered or "unable" in lowered or "failed" in lowered)


MEDIA_EXTS = {".mp3", ".m4a", ".opus", ".webm", ".flac", ".ogg", ".wav", ".aac", ".mp4", ".mkv", ".mov", ".m4v"}


def list_media_files(output_dir: Path) -> set[Path]:
    found: set[Path] = set()
    if not output_dir.exists():
        return found
    for path in output_dir.rglob("*"):
        try:
            if path.is_file() and path.suffix.lower() in MEDIA_EXTS:
                found.add(path.resolve())
        except OSError:
            continue
    return found


def find_output_file(
    output_dir: Path,
    track: Track,
    hinted: str = "",
    existing: set[Path] | None = None,
    started_at: float | None = None,
    assigned: set[Path] | None = None,
) -> Path | None:
    if hinted:
        path = Path(hinted)
        if path.is_file():
            return path
    search_root = output_dir
    if track.is_playlist_track:
        search_root = output_dir / sanitize_folder_name(track.playlist_title)
    audio_exts = MEDIA_EXTS
    taken = {item.resolve() for item in (assigned or set())}
    if search_root.exists():
        stem_hint = track.title
        candidates = sorted(search_root.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in candidates:
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if resolved in taken:
                continue
            if path.suffix.lower() in audio_exts and stem_hint[:20].lower() in path.stem.lower():
                return path
    newest: list[tuple[float, Path]] = []
    for path in list_media_files(output_dir):
        if path in taken:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        is_new = existing is None or path not in existing
        recent = started_at is None or mtime + 1.5 >= started_at
        if not is_new and not recent:
            continue
        newest.append((mtime, path))
    if newest:
        newest.sort(key=lambda item: item[0], reverse=True)
        return newest[0][1]
    return None


def run_expand(command: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    kwargs: dict[str, Any] = text_kwargs()
    kwargs.update({"capture_output": True, "timeout": timeout, "stdin": subprocess.DEVNULL})
    return subprocess.run(command, **kwargs)


def _looks_like_playlist(url: str) -> bool:
    lowered = url.lower()
    return "list=" in lowered or "/playlist" in lowered or "/sets/" in lowered
