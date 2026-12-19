"""Queue item model and download status values."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4


class TrackStatus(str, Enum):
    QUEUED = "Queued"
    DOWNLOADING = "Downloading"
    RETRYING = "Retrying (fallback)"
    CONVERTING = "Converting"
    DONE = "Done"
    FAILED = "Failed"


ACTIVE_STATUSES = {
    TrackStatus.DOWNLOADING,
    TrackStatus.RETRYING,
    TrackStatus.CONVERTING,
}


@dataclass
class Track:
    title: str
    url: str
    uid: str = field(default_factory=lambda: uuid4().hex)
    video_id: str = ""
    playlist_title: str = ""
    playlist_index: int | None = None
    quality: str = ""
    progress: float = 0.0
    speed: str = ""
    eta: str = ""
    status: TrackStatus = TrackStatus.QUEUED
    error: str = ""
    fail_label: str = ""
    output_path: str = ""
    skipped: bool = False
    force_download: bool = False
    archive_skipped: bool = False
    media_kind: str = "audio"
    video_quality: str = "best"
    duration: str = ""
    duration_sec: float = 0.0
    filesize: int = 0
    filesize_exact: bool = False
    resolution: str = ""
    source: str = ""

    @property
    def display_title(self) -> str:
        if self.playlist_title:
            return f"{self.title}  ·  {self.playlist_title}"
        return self.title or self.url

    @property
    def is_playlist_track(self) -> bool:
        return bool(self.playlist_title)
