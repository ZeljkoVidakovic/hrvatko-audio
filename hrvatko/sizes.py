"""Estimate and format queue/playlist download sizes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from hrvatko.models import Track

AUDIO_BITRATES_KBPS = {
    "mp3": 320,
    "original": 160,
    "flac": 900,
}

VIDEO_BITRATES_KBPS = {
    "best": 4500,
    "2160": 15000,
    "1440": 8000,
    "1080": 4500,
    "720": 2500,
    "480": 1000,
    "360": 600,
}

OVERHEAD_BYTES = 64 * 1024
_DURATION_RE = re.compile(r"^\d+(?:\.\d+)?$")


def parse_duration_seconds(value: object) -> float:
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    text = str(value).strip()
    if not text:
        return 0.0
    if _DURATION_RE.fullmatch(text):
        return max(0.0, float(text))
    parts = text.split(":")
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return 0.0
    seconds = 0.0
    for number in numbers:
        seconds = seconds * 60.0 + number
    return max(0.0, seconds)


def bitrate_kbps(media_kind: str, format_key: str) -> int:
    if media_kind == "video":
        return VIDEO_BITRATES_KBPS.get(format_key or "best", VIDEO_BITRATES_KBPS["best"])
    return AUDIO_BITRATES_KBPS.get(format_key or "mp3", AUDIO_BITRATES_KBPS["mp3"])


def estimate_bytes(duration_sec: float, media_kind: str, format_key: str) -> int:
    if duration_sec <= 0:
        return 0
    payload = int(duration_sec * bitrate_kbps(media_kind, format_key) * 125)
    return payload + OVERHEAD_BYTES


def parse_filesize(value: object) -> int:
    try:
        size = int(float(value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return size if size > 0 else 0


def apply_estimate(track: Track, format_key: str) -> None:
    if track.filesize_exact and track.filesize > 0:
        return
    duration = track.duration_sec or parse_duration_seconds(track.duration)
    track.duration_sec = duration
    estimated = estimate_bytes(duration, track.media_kind, format_key)
    if estimated:
        track.filesize = estimated
        track.filesize_exact = False
        return
    if track.filesize > 0:
        track.filesize_exact = False


def apply_actual_size(track: Track, path: str | Path | None = None) -> None:
    candidate = Path(path or track.output_path or "")
    if candidate.is_file():
        track.output_path = str(candidate)
        track.filesize = candidate.stat().st_size
        track.filesize_exact = True


def queue_size_bytes(tracks: Iterable[Track], format_key: str) -> tuple[int, bool]:
    total = 0
    exact = True
    count = 0
    for track in tracks:
        count += 1
        if track.filesize_exact and track.filesize > 0:
            total += track.filesize
            continue
        apply_estimate(track, format_key)
        total += max(0, int(track.filesize or 0))
        exact = False
    if count == 0:
        return 0, True
    return total, exact


def format_size(num_bytes: int) -> str:
    size = max(0, int(num_bytes))
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)
    unit = units[0]
    for unit in units:
        if value < 1024 or unit == units[-1]:
            break
        value /= 1024.0
    if unit == "B":
        return f"{int(value)} B"
    return f"{value:.1f} {unit}"
