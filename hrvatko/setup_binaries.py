"""Zero-click portable install of yt-dlp and FFmpeg into the managed bin directory."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from hrvatko.net import build_ssl_context
from hrvatko.binaries import (
    FFPROBE_NAMES,
    check_binaries,
    ensure_managed_bin_dir,
    find_named_binary,
    managed_bin_dir,
    resolve_ffmpeg,
    resolve_ffprobe,
    resolve_ytdlp,
)

ProgressFn = Callable[[int, str], None]

YTDLP_DOWNLOAD_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG_DOWNLOAD_URL = (
    "https://github.com/yt-dlp/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip"
)
USER_AGENT = "HrvatkoMP3Downloader/0.3.7"
DOWNLOAD_TIMEOUT_SEC = 180
WINGET_TIMEOUT_SEC = 300
YTDLP_WINGET_ID = "yt-dlp.yt-dlp"
FFMPEG_WINGET_ID = "yt-dlp.FFmpeg"
_HEADLESS_PLATFORMS = {"offscreen", "minimal", "minimalegl"}


@dataclass
class SetupResult:
    ok: bool
    ytdlp: str | None = None
    ffmpeg: str | None = None
    ffprobe: str | None = None
    error: str = ""
    used_winget: bool = False


def auto_setup_enabled() -> bool:
    """Windows first-run install, suppressed for headless/pytest unless a test opts in."""
    flag = os.environ.get("HRVATKO_AUTO_SETUP", "").strip().lower()
    if flag in {"0", "false", "no", "off"}:
        return False
    forced = flag in {"1", "true", "yes", "on"}
    if forced:
        if sys.platform == "win32":
            return True
        return os.environ.get("HRVATKO_AUTO_SETUP_ANY", "").strip() in {"1", "true", "yes", "on"}
    if sys.platform != "win32":
        return False
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    platform = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    if platform in _HEADLESS_PLATFORMS:
        return False
    return True


def is_pe_binary(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size < 2:
            return False
        with path.open("rb") as handle:
            return handle.read(2) == b"MZ"
    except OSError:
        return False


def _emit(progress: ProgressFn | None, percent: int, status: str) -> None:
    if progress:
        progress(max(0, min(100, percent)), status)


def download_url(
    url: str,
    destination: Path,
    progress: ProgressFn | None = None,
    percent_start: int = 0,
    percent_end: int = 100,
    status: str = "setup_downloading",
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC, context=build_ssl_context()) as response:
        total = int(response.headers.get("Content-Length") or 0)
        written = 0
        with destination.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 64)
                if not chunk:
                    break
                handle.write(chunk)
                written += len(chunk)
                if total > 0:
                    fraction = written / total
                    percent = percent_start + int((percent_end - percent_start) * fraction)
                else:
                    percent = percent_start
                _emit(progress, percent, status)
    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RuntimeError(f"Downloaded file is empty: {destination.name}")


def _atomic_replace(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, target)


def install_ytdlp_portable(
    bin_dir: Path | None = None,
    progress: ProgressFn | None = None,
    downloader: Callable[..., None] | None = None,
) -> Path:
    folder = Path(bin_dir) if bin_dir is not None else ensure_managed_bin_dir()
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / "yt-dlp.exe.part"
    final = folder / "yt-dlp.exe"
    _emit(progress, 2, "setup_downloading_ytdlp")
    fetch = downloader or download_url
    try:
        fetch(
            YTDLP_DOWNLOAD_URL,
            part,
            progress=progress,
            percent_start=2,
            percent_end=28,
            status="setup_downloading_ytdlp",
        )
        if not is_pe_binary(part):
            raise RuntimeError("Downloaded yt-dlp.exe is not a valid Windows executable.")
        _atomic_replace(part, final)
    finally:
        if part.exists():
            part.unlink(missing_ok=True)
    if sys.platform != "win32":
        final.chmod(final.stat().st_mode | 0o111)
    _emit(progress, 30, "setup_downloading_ytdlp")
    return final


def _extract_ffmpeg_tools(archive: Path, bin_dir: Path) -> tuple[Path, Path]:
    wanted = {"ffmpeg.exe": None, "ffprobe.exe": None}
    with zipfile.ZipFile(archive) as zipped:
        for info in zipped.infolist():
            name = Path(info.filename.replace("\\", "/")).name.lower()
            if name not in wanted or info.is_dir():
                continue
            target = bin_dir / name
            with zipped.open(info) as source, target.open("wb") as dest:
                shutil.copyfileobj(source, dest)
            wanted[name] = target
    missing = [name for name, path in wanted.items() if path is None or not is_pe_binary(path)]
    if missing:
        raise RuntimeError("FFmpeg archive did not contain " + ", ".join(missing))
    ffmpeg = wanted["ffmpeg.exe"]
    ffprobe = wanted["ffprobe.exe"]
    assert ffmpeg is not None and ffprobe is not None
    if sys.platform != "win32":
        ffmpeg.chmod(ffmpeg.stat().st_mode | 0o111)
        ffprobe.chmod(ffprobe.stat().st_mode | 0o111)
    return ffmpeg, ffprobe


def install_ffmpeg_portable(
    bin_dir: Path | None = None,
    progress: ProgressFn | None = None,
    downloader: Callable[..., None] | None = None,
) -> tuple[Path, Path]:
    folder = Path(bin_dir) if bin_dir is not None else ensure_managed_bin_dir()
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "ffmpeg-master-latest-win64-gpl.zip.part"
    _emit(progress, 32, "setup_downloading_ffmpeg")
    fetch = downloader or download_url
    try:
        fetch(
            FFMPEG_DOWNLOAD_URL,
            archive,
            progress=progress,
            percent_start=32,
            percent_end=78,
            status="setup_downloading_ffmpeg",
        )
        if not archive.is_file() or archive.stat().st_size <= 0:
            raise RuntimeError("Downloaded FFmpeg archive is empty.")
        _emit(progress, 82, "setup_extracting_ffmpeg")
        tools = _extract_ffmpeg_tools(archive, folder)
        _emit(progress, 92, "setup_extracting_ffmpeg")
        return tools
    finally:
        if archive.exists():
            archive.unlink(missing_ok=True)
        leftover = folder / "ffmpeg-master-latest-win64-gpl.zip"
        if leftover.exists():
            leftover.unlink(missing_ok=True)


def find_winget() -> str | None:
    found = shutil.which("winget") or shutil.which("winget.exe")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        candidate = Path(local) / "Microsoft" / "WindowsApps" / "winget.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def _hidden_run_kwargs() -> dict:
    kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": WINGET_TIMEOUT_SEC,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def winget_install(package_id: str, runner: Callable[..., subprocess.CompletedProcess] | None = None) -> None:
    winget = find_winget()
    if not winget:
        raise RuntimeError("WinGet is not available.")
    command = [
        winget,
        "install",
        "--id",
        package_id,
        "--exact",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
    ]
    run = runner or subprocess.run
    completed = run(command, **_hidden_run_kwargs())
    if completed.returncode != 0:
        detail = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
        raise RuntimeError(detail or f"WinGet exited with code {completed.returncode}")


def _needs_ytdlp() -> bool:
    return resolve_ytdlp() is None


def _needs_ffmpeg() -> bool:
    return resolve_ffmpeg() is None or resolve_ffprobe() is None


def setup_missing_binaries(
    progress: ProgressFn | None = None,
    downloader: Callable[..., None] | None = None,
    winget_runner: Callable[..., subprocess.CompletedProcess] | None = None,
    force: bool = False,
) -> SetupResult:
    """Install missing tools into the managed bin dir, then fall back to silent WinGet."""
    need_ytdlp = force or _needs_ytdlp()
    need_ffmpeg = force or _needs_ffmpeg()
    if not need_ytdlp and not need_ffmpeg:
        status = check_binaries()
        _emit(progress, 100, "setup_ready")
        return SetupResult(ok=True, ytdlp=status.ytdlp, ffmpeg=status.ffmpeg, ffprobe=status.ffprobe)

    bin_dir = ensure_managed_bin_dir()
    portable_error = ""
    try:
        if need_ytdlp:
            install_ytdlp_portable(bin_dir, progress=progress, downloader=downloader)
        if need_ffmpeg:
            install_ffmpeg_portable(bin_dir, progress=progress, downloader=downloader)
    except (OSError, URLError, RuntimeError, zipfile.BadZipFile, ValueError) as exc:
        portable_error = str(exc)

    ytdlp = resolve_ytdlp()
    ffmpeg = resolve_ffmpeg()
    ffprobe = resolve_ffprobe()
    used_winget = False
    if (not ytdlp or not ffmpeg or not ffprobe) and find_winget():
        try:
            if not ytdlp:
                _emit(progress, 70, "setup_winget_ytdlp")
                winget_install(YTDLP_WINGET_ID, runner=winget_runner)
            if not ffmpeg or not ffprobe:
                _emit(progress, 85, "setup_winget_ffmpeg")
                winget_install(FFMPEG_WINGET_ID, runner=winget_runner)
            used_winget = True
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            portable_error = portable_error or str(exc)

    ytdlp = resolve_ytdlp()
    ffmpeg = resolve_ffmpeg()
    ffprobe = resolve_ffprobe() or (find_named_binary(Path(ffmpeg).parent, FFPROBE_NAMES) if ffmpeg else None)
    if ytdlp and ffmpeg:
        _emit(progress, 100, "setup_ready")
        return SetupResult(
            ok=True,
            ytdlp=ytdlp,
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            used_winget=used_winget,
        )
    _emit(progress, 100, "setup_failed")
    return SetupResult(
        ok=False,
        ytdlp=ytdlp,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        error=portable_error or "Required audio tools could not be installed.",
        used_winget=used_winget,
    )
