"""Check GitHub Releases for a newer Hrvatko MP3 Downloader build."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from hrvatko import __version__

RELEASE_API = "https://api.github.com/repos/ZeljkoVidakovic/hrvatko-audio/releases/latest"
EXE_URL = "https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/latest/download/HrvatkoMP3Downloader.exe"
NOTES_URL = "https://github.com/ZeljkoVidakovic/hrvatko-audio/releases/latest"


def parse_version(value: str) -> tuple[int, ...]:
    text = (value or "").strip().lstrip("vV")
    parts: list[int] = []
    for piece in text.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or (0,))


def is_newer(latest: str, current: str = __version__) -> bool:
    left = parse_version(latest)
    right = parse_version(current)
    width = max(len(left), len(right))
    left += (0,) * (width - len(left))
    right += (0,) * (width - len(right))
    return left > right


def check_for_updates(timeout: float = 8.0) -> dict[str, str | bool]:
    request = urllib.request.Request(
        RELEASE_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HrvatkoMP3Downloader"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": "error", "message": f"GitHub returned HTTP {exc.code}."}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {"ok": False, "status": "error", "message": str(exc) or "Could not reach GitHub."}
    tag = str(payload.get("tag_name") or "")
    notes = str(payload.get("html_url") or NOTES_URL)
    if not tag:
        return {"ok": False, "status": "error", "message": "The latest release has no version tag."}
    newer = is_newer(tag, __version__)
    return {
        "ok": True,
        "status": "update" if newer else "current",
        "latest": tag.lstrip("vV"),
        "current": __version__,
        "exe_url": EXE_URL,
        "notes_url": notes,
        "message": "",
    }
