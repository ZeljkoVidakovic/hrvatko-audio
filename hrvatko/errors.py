"""Classify yt-dlp failures so permanent errors fail immediately."""

from __future__ import annotations

import re

PRIVATE_RE = re.compile(r"private video", re.I)
UNAVAILABLE_RE = re.compile(
    r"video unavailable|this video is not available|this video has been removed|"
    r"video has been removed|this video is unavailable",
    re.I,
)
AUTH_RE = re.compile(
    r"sign in to confirm|confirm you.?re not a bot|confirm your age|"
    r"age[- ]restricted|login required|please sign in|sign in to view|"
    r"this video may be inappropriate|members[- ]only|join this channel|"
    r"http error 403|403: forbidden|unable to download video data: http error 403",
    re.I,
)


def classify_error(message: str) -> str:
    """Return private, unavailable, auth, or other."""
    text = message or ""
    if PRIVATE_RE.search(text):
        return "private"
    if UNAVAILABLE_RE.search(text):
        return "unavailable"
    if AUTH_RE.search(text):
        return "auth"
    return "other"


def is_permanent_error(message: str) -> bool:
    return classify_error(message) in {"private", "unavailable"}


def short_status(message: str) -> str:
    kind = classify_error(message)
    if kind == "private":
        return "Private video"
    if kind == "unavailable":
        return "Unavailable"
    return ""


def should_retry(message: str, signed_in: bool) -> bool:
    """Permanent errors never retry. Auth errors skip fallbacks when signed out."""
    kind = classify_error(message)
    if kind in {"private", "unavailable"}:
        return False
    if kind == "auth" and not signed_in:
        return False
    return True
