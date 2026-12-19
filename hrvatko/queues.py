"""Pure helpers for routing URLs into queue tabs and computing tab state."""

from __future__ import annotations

import shutil
from pathlib import Path

from hrvatko.models import ACTIVE_STATUSES, Track, TrackStatus
from hrvatko.ytdlp import _looks_like_playlist, sanitize_folder_name

SINGLES_ID = "singles"
VIDEO_SINGLES_ID = "video-singles"
ANYWHERE_SINGLES_ID = "anywhere-singles"
MODE_SINGLES = {
    "music": SINGLES_ID,
    "video": VIDEO_SINGLES_ID,
    "anywhere": ANYWHERE_SINGLES_ID,
}
REMAINING_STATUSES = {TrackStatus.QUEUED, *ACTIVE_STATUSES}


def route_kind(url: str, tracks: list[Track]) -> str:
    """Return 'playlist' or 'singles' for an expanded URL."""
    if _looks_like_playlist(url):
        return "playlist"
    if any(track.is_playlist_track for track in tracks):
        return "playlist"
    return "singles"


def playlist_key(title: str) -> str:
    return sanitize_folder_name(title or "Playlist").casefold()


def tab_counts(tracks: list[Track]) -> tuple[int, int, int]:
    """Return remaining, total, and failed counts.

    remaining = queued + downloading/retrying/converting.
    """
    total = len(tracks)
    failed = sum(1 for track in tracks if track.status == TrackStatus.FAILED)
    remaining = sum(1 for track in tracks if track.status in REMAINING_STATUSES)
    return remaining, total, failed


def tab_title(kind: str, name: str, tracks: list[Track], singles_label: str) -> str:
    label = singles_label if kind == "singles" else (name or "Playlist")
    remaining, total, failed = tab_counts(tracks)
    return f"{label} {remaining}/{total} ({failed})"


def tab_needs_close_confirm(tracks: list[Track]) -> bool:
    return any(track.status in REMAINING_STATUSES for track in tracks)


def playlist_folder(output_dir: Path, playlist_title: str) -> Path:
    return output_dir / sanitize_folder_name(playlist_title or "Playlist")


def safe_playlist_folder(output_dir: Path, playlist_title: str) -> Path | None:
    """Return the playlist subfolder only when it stays inside the output folder."""
    root = output_dir.resolve()
    folder = playlist_folder(root, playlist_title).resolve()
    if folder == root:
        return None
    try:
        folder.relative_to(root)
    except ValueError:
        return None
    return folder


def delete_playlist_folder(output_dir: Path, playlist_title: str) -> bool:
    folder = safe_playlist_folder(output_dir, playlist_title)
    if folder is None or not folder.exists():
        return False
    shutil.rmtree(folder)
    return True


def tab_visual_state(
    tracks: list[Track],
    *,
    running: bool,
    stopped_by_user: bool,
) -> str:
    """Return idle, ongoing, stopped, or done."""
    if running:
        return "ongoing"
    if stopped_by_user:
        return "stopped"
    if not tracks:
        return "idle"
    if any(track.status == TrackStatus.FAILED for track in tracks):
        return "stopped"
    if all(track.status == TrackStatus.DONE for track in tracks):
        return "done"
    return "idle"
