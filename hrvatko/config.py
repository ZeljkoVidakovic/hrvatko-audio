"""Persistent local settings for Hrvatko MP3 Downloader."""

from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any


APP_DIR_NAME = "HrvatkoMP3Downloader"
CONFIG_FILE_NAME = "config.json"

DEFAULTS: dict[str, Any] = {
    "download_dir": "",
    "format": "mp3",
    "video_quality": "best",
    "mode": "music",
    "cookies_browser": "none",
    "cookies_mode": "none",
    "cookies_file": "",
    "youtube_browser": "edge",
    "language": "en",
    "use_archive": True,
    "delay_seconds": 2.5,
    "concurrency": 2,
    "ytdlp_path": "",
    "ffmpeg_path": "",
    "window_width": 1180,
    "window_height": 780,
    "active_downloads_first": False,
    "total_downloads": 0,
}


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / APP_DIR_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "hrvatko-mp3-downloader"
    return Path.home() / ".config" / "hrvatko-mp3-downloader"


def config_path() -> Path:
    return config_dir() / CONFIG_FILE_NAME


def default_download_dir() -> Path:
    music = Path.home() / "Music"
    if music.is_dir():
        return music / "Hrvatko MP3 Downloader"
    return Path.home() / "Hrvatko MP3 Downloader"


def load_config() -> dict[str, Any]:
    data = deepcopy(DEFAULTS)
    path = config_path()
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update({k: v for k, v in loaded.items() if k in DEFAULTS})
        except (OSError, json.JSONDecodeError):
            pass
    if not data.get("download_dir"):
        data["download_dir"] = str(default_download_dir())
    data["delay_seconds"] = _clamp_float(data.get("delay_seconds"), 0.0, 30.0, 2.5)
    data["concurrency"] = int(_clamp_float(data.get("concurrency"), 1, 4, 2))
    if data.get("format") not in {"mp3", "original", "flac"}:
        data["format"] = "mp3"
    if data.get("video_quality") not in {"best", "2160", "1440", "1080", "720", "480", "360"}:
        data["video_quality"] = "best"
    if data.get("mode") not in {"music", "video", "anywhere"}:
        data["mode"] = "music"
    if data.get("cookies_browser") not in {"none", "chrome", "edge", "firefox"}:
        data["cookies_browser"] = "none"
    if data.get("cookies_mode") not in {"none", "app", "system", "file"}:
        data["cookies_mode"] = "none"
    if data.get("youtube_browser") not in {"edge", "chrome"}:
        data["youtube_browser"] = "edge"
    if data.get("language") not in {"en", "hr"}:
        data["language"] = "en"
    data["cookies_file"] = str(data.get("cookies_file") or "")
    data["use_archive"] = bool(data.get("use_archive", True))
    data["active_downloads_first"] = bool(data.get("active_downloads_first", False))
    try:
        data["total_downloads"] = max(0, int(data.get("total_downloads") or 0))
    except (TypeError, ValueError):
        data["total_downloads"] = 0
    if data["cookies_mode"] == "none" and data["cookies_browser"] in {"chrome", "edge", "firefox"}:
        data["cookies_mode"] = "system"
    return data


def save_config(data: dict[str, Any]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: data.get(key, DEFAULTS[key]) for key in DEFAULTS}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def increment_total_downloads(data: dict[str, Any] | None = None) -> int:
    config = data if data is not None else load_config()
    try:
        count = max(0, int(config.get("total_downloads") or 0)) + 1
    except (TypeError, ValueError):
        count = 1
    config["total_downloads"] = count
    save_config(config)
    return count


def should_show_donate_toast(count: int, on_open: bool = False) -> bool:
    total = max(0, int(count or 0))
    if total <= 0:
        return False
    if on_open:
        return True
    return total % 25 == 0


def _clamp_float(value: Any, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))
