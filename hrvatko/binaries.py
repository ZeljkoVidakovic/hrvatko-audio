"""Locate yt-dlp and ffmpeg on PATH or from user-selected executables."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


YTDLP_NAMES = ("yt-dlp", "yt-dlp.exe", "youtube-dl", "youtube-dl.exe")
FFMPEG_NAMES = ("ffmpeg", "ffmpeg.exe")


@dataclass
class BinaryStatus:
    ytdlp: str | None
    ffmpeg: str | None
    ytdlp_version: str = ""
    ffmpeg_version: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.ytdlp and self.ffmpeg)

    def missing_message(self) -> str:
        missing: list[str] = []
        if not self.ytdlp:
            missing.append("yt-dlp")
        if not self.ffmpeg:
            missing.append("ffmpeg")
        if not missing:
            return ""
        from hrvatko.i18n import t

        names = " and ".join(missing)
        verb = t("missing_is") if len(missing) == 1 else t("missing_are")
        return t("missing_bins", names=names, verb=verb)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_search_dirs() -> list[Path]:
    """Directories to scan beside PATH, including a frozen PyInstaller bundle."""
    dirs: list[Path] = []
    executable_dir = Path(sys.executable).resolve().parent
    dirs.append(executable_dir)
    if sys.platform == "win32" and not is_frozen():
        dirs.append(executable_dir / "Scripts")
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
    # Keep order stable while dropping duplicates.
    unique: list[Path] = []
    seen: set[str] = set()
    for folder in dirs:
        key = str(folder)
        if key not in seen:
            seen.add(key)
            unique.append(folder)
    return unique


def resolve_binary(configured: str, names: tuple[str, ...]) -> str | None:
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return str(path)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    for folder in app_search_dirs():
        for name in names:
            candidate = folder / name
            if candidate.is_file():
                return str(candidate)
    return None


def resolve_ytdlp(configured: str = "") -> str | None:
    found = resolve_binary(configured, YTDLP_NAMES)
    if found:
        return found
    # A frozen .exe is not a Python interpreter, so never relaunch it with -m yt_dlp.
    if is_frozen():
        return None
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            **_hidden_kwargs(),
        )
        if completed.returncode == 0:
            return f"{sys.executable} -m yt_dlp"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def resolve_ffmpeg(configured: str = "") -> str | None:
    return resolve_binary(configured, FFMPEG_NAMES)


def ytdlp_command(resolved: str) -> list[str]:
    if resolved.endswith(" -m yt_dlp"):
        if is_frozen():
            raise RuntimeError("yt-dlp must be an executable when the app is packaged.")
        return [sys.executable, "-m", "yt_dlp"]
    return [resolved]


def probe_version(command: list[str], flag: str = "--version") -> str:
    try:
        completed = subprocess.run(
            [*command, flag],
            capture_output=True,
            text=True,
            timeout=20,
            **_hidden_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    text = (completed.stdout or completed.stderr or "").strip()
    return text.splitlines()[0] if text else ""


def check_binaries(ytdlp_path: str = "", ffmpeg_path: str = "") -> BinaryStatus:
    ytdlp = resolve_ytdlp(ytdlp_path)
    ffmpeg = resolve_ffmpeg(ffmpeg_path)
    status = BinaryStatus(ytdlp=ytdlp, ffmpeg=ffmpeg)
    if ytdlp:
        status.ytdlp_version = probe_version(ytdlp_command(ytdlp))
    if ffmpeg:
        status.ffmpeg_version = probe_version([ffmpeg], "-version")
    return status


def _hidden_kwargs() -> dict:
    kwargs: dict = {"stdin": subprocess.DEVNULL}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs
