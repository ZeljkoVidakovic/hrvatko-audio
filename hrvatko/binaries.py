"""Locate yt-dlp and ffmpeg on PATH, managed app bins, WinGet folders, or user-selected executables."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


YTDLP_NAMES = ("yt-dlp", "yt-dlp.exe", "youtube-dl", "youtube-dl.exe")
FFMPEG_NAMES = ("ffmpeg", "ffmpeg.exe")
FFPROBE_NAMES = ("ffprobe", "ffprobe.exe")
DENO_NAMES = ("deno", "deno.exe")
NODE_NAMES = ("node", "node.exe")
BUN_NAMES = ("bun", "bun.exe")
QUICKJS_NAMES = ("qjs", "qjs.exe", "quickjs", "quickjs.exe")
JS_RUNTIME_CANDIDATES = (
    ("deno", DENO_NAMES),
    ("node", NODE_NAMES),
    ("bun", BUN_NAMES),
    ("quickjs", QUICKJS_NAMES),
)

APP_DATA_DIR_NAME = "HrvatkoDownloader"
MANAGED_BIN_ENV = "HRVATKO_BIN_DIR"


@dataclass
class BinaryStatus:
    ytdlp: str | None
    ffmpeg: str | None
    ytdlp_version: str = ""
    ffmpeg_version: str = ""
    ffprobe: str | None = None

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


def managed_bin_dir() -> Path:
    """User-writable folder for portable yt-dlp / FFmpeg binaries."""
    override = os.environ.get(MANAGED_BIN_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local) if local else Path.home() / "AppData" / "Local"
        return base / APP_DATA_DIR_NAME / "bin"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DATA_DIR_NAME / "bin"
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / APP_DATA_DIR_NAME / "bin"


def ensure_managed_bin_dir() -> Path:
    folder = managed_bin_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def winget_search_dirs() -> list[Path]:
    """WinGet Links, Packages, and WindowsApps folders used after a silent install."""
    if sys.platform != "win32":
        return []
    dirs: list[Path] = []
    local = os.environ.get("LOCALAPPDATA", "").strip()
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    candidates = []
    if local:
        local_path = Path(local)
        candidates.extend(
            [
                local_path / "Microsoft" / "WinGet" / "Links",
                local_path / "Microsoft" / "WinGet" / "Packages",
                local_path / "Microsoft" / "WindowsApps",
            ]
        )
    for root in (program_files, program_files_x86):
        if root:
            candidates.extend(
                [
                    Path(root) / "WinGet" / "Links",
                    Path(root) / "WinGet" / "Packages",
                ]
            )
    seen: set[str] = set()
    for folder in candidates:
        key = str(folder)
        if key in seen:
            continue
        seen.add(key)
        dirs.append(folder)
    return dirs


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
    dirs.append(managed_bin_dir())
    dirs.extend(winget_search_dirs())
    unique: list[Path] = []
    seen: set[str] = set()
    for folder in dirs:
        key = str(folder)
        if key not in seen:
            seen.add(key)
            unique.append(folder)
    return unique


def _is_winget_packages_dir(folder: Path) -> bool:
    parts = {part.lower() for part in folder.parts}
    return "packages" in parts and "winget" in parts


def find_named_binary(folder: Path, names: tuple[str, ...], recursive: bool = False) -> str | None:
    if not folder:
        return None
    try:
        if not folder.is_dir():
            return None
    except OSError:
        return None
    for name in names:
        candidate = folder / name
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    if not recursive:
        return None
    for name in names:
        try:
            matches = folder.rglob(name)
        except OSError:
            continue
        for candidate in matches:
            try:
                if candidate.is_file():
                    return str(candidate)
            except OSError:
                continue
    return None


def resolve_binary(configured: str, names: tuple[str, ...]) -> str | None:
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return str(path)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    managed = find_named_binary(managed_bin_dir(), names)
    if managed:
        return managed
    for folder in winget_search_dirs():
        found = find_named_binary(folder, names, recursive=_is_winget_packages_dir(folder))
        if found:
            return found
    for folder in app_search_dirs():
        found = find_named_binary(folder, names, recursive=_is_winget_packages_dir(folder))
        if found:
            return found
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
    found = resolve_binary(configured, FFMPEG_NAMES)
    if found and find_named_binary(Path(found).expanduser().parent, FFPROBE_NAMES):
        return found
    managed_ffmpeg = find_named_binary(managed_bin_dir(), FFMPEG_NAMES)
    if managed_ffmpeg and find_named_binary(managed_bin_dir(), FFPROBE_NAMES):
        return managed_ffmpeg
    return found


def resolve_ffprobe(configured: str = "") -> str | None:
    if configured:
        path = Path(configured).expanduser()
        sibling_names = FFPROBE_NAMES
        if path.is_file():
            sibling = find_named_binary(path.parent, sibling_names)
            if sibling:
                return sibling
        elif path.is_dir():
            sibling = find_named_binary(path, sibling_names)
            if sibling:
                return sibling
    found = resolve_binary("", FFPROBE_NAMES)
    if found:
        return found
    ffmpeg = resolve_ffmpeg(configured)
    if ffmpeg:
        return find_named_binary(Path(ffmpeg).parent, FFPROBE_NAMES)
    return None


def resolve_js_runtime() -> tuple[str, str] | None:
    """Return (runtime_name, executable_path) when a JS runtime binary is actually present."""
    search_dirs = [managed_bin_dir(), *app_search_dirs()]
    for runtime, names in JS_RUNTIME_CANDIDATES:
        for name in names:
            found = shutil.which(name)
            if found and Path(found).is_file():
                return runtime, found
        for folder in search_dirs:
            found = find_named_binary(folder, names)
            if found:
                return runtime, found
    return None


def js_runtime_args() -> list[str]:
    """Pass --js-runtimes only when a runtime executable exists.

    yt-dlp enables deno by default. Fresh Windows PCs usually have no deno, so
    never request deno unless the binary is present. If another runtime is
    available, enable that one explicitly. If none are available, leave yt-dlp
    on its default path: a missing deno is a warning, not a hard failure.
    """
    found = resolve_js_runtime()
    if not found:
        return []
    runtime, path = found
    on_path = shutil.which(runtime) or shutil.which(f"{runtime}.exe")
    if runtime == "quickjs":
        on_path = on_path or shutil.which("qjs") or shutil.which("qjs.exe")
    if on_path:
        if runtime == "deno":
            return ["--js-runtimes", "deno"]
        return ["--no-js-runtimes", "--js-runtimes", runtime]
    return ["--no-js-runtimes", "--js-runtimes", f"{runtime}:{path}"]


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


def directory_is_writable(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".hrvatko-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def ytdlp_self_update_target(resolved: str) -> str:
    """Prefer a user-writable yt-dlp so `yt-dlp -U` works without admin rights."""
    if not resolved or resolved.endswith(" -m yt_dlp"):
        return resolved
    path = Path(resolved)
    if path.is_file() and directory_is_writable(path.parent):
        return str(path)
    managed = find_named_binary(managed_bin_dir(), YTDLP_NAMES)
    if managed:
        return managed
    return resolved


def check_binaries(ytdlp_path: str = "", ffmpeg_path: str = "") -> BinaryStatus:
    ytdlp = resolve_ytdlp(ytdlp_path)
    ffmpeg = resolve_ffmpeg(ffmpeg_path)
    ffprobe = resolve_ffprobe(ffmpeg_path or (ffmpeg or ""))
    status = BinaryStatus(ytdlp=ytdlp, ffmpeg=ffmpeg, ffprobe=ffprobe)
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
