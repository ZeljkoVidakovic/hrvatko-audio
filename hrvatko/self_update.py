"""Windows in-place self-update helpers for installed and portable builds."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from hrvatko import __version__
from hrvatko.net import build_ssl_context

PORTABLE_EXE_NAME = "HrvatkoMP3Downloader.exe"
SETUP_EXE_NAME = "HrvatkoMP3Downloader-Setup.exe"
SUMS_NAME = "SHA256SUMS.txt"
INSTALL_DIR_NAME = "HrvatkoDownloader"
INSTALLED_MARKER = ".installed"
UNINSTALLER_NAME = "unins000.exe"
USER_AGENT = f"HrvatkoMP3Downloader/{__version__}"
DOWNLOAD_TIMEOUT_SEC = 180
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
ProgressCb = Callable[[int, int], None]


class SelfUpdateError(RuntimeError):
    """Raised when a self-update cannot be downloaded, verified, or applied."""

    def __init__(self, message: str, *, key: str = "update_apply_failed") -> None:
        super().__init__(message)
        self.key = key


def can_self_update(*, frozen: bool | None = None, platform: str | None = None) -> bool:
    """True when this process is a packaged Windows executable."""
    plat = sys.platform if platform is None else platform
    running_frozen = bool(getattr(sys, "frozen", False) if frozen is None else frozen)
    return plat == "win32" and running_frozen


def current_exe_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return Path(sys.argv[0]).resolve()


def is_installed_mode(
    exe_path: str | Path,
    *,
    frozen: bool | None = None,
    platform: str | None = None,
) -> bool:
    """True when a frozen Windows build sits next to Inno Setup uninstall files."""
    if not can_self_update(frozen=frozen, platform=platform):
        return False
    parent = Path(exe_path).expanduser().resolve().parent
    return (parent / UNINSTALLER_NAME).is_file() or (parent / INSTALLED_MARKER).is_file()


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse `SHA256SUMS.txt` lines (`<hash>  <filename>` or `<hash> *<filename>`)."""
    sums: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts
        digest = digest.strip().lower()
        name = name.strip()
        if name.startswith("*"):
            name = name[1:].strip()
        name = Path(name.replace("\\", "/")).name
        if len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest) and name:
            sums[name] = digest
    return sums


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 64)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_downloaded_file(path: str | Path, expected_sha256: str | None = None) -> None:
    """Reject missing, empty, non-PE, or hash-mismatched update files."""
    target = Path(path)
    if not target.is_file():
        raise SelfUpdateError(f"Downloaded file is missing: {target.name}", key="update_verify_failed")
    size = target.stat().st_size
    if size <= 0:
        raise SelfUpdateError(f"Downloaded file is empty: {target.name}", key="update_verify_failed")
    lowered = target.name.lower()
    if lowered.endswith(".exe") or lowered.endswith(".exe.new") or lowered.endswith(".exe.part"):
        with target.open("rb") as handle:
            header = handle.read(2)
        if header != b"MZ":
            raise SelfUpdateError(
                f"Downloaded file is not a Windows executable: {target.name}",
                key="update_verify_failed",
            )
    if expected_sha256:
        actual = sha256_file(target)
        if actual.lower() != str(expected_sha256).strip().lower():
            raise SelfUpdateError(
                f"SHA-256 mismatch for {target.name}.",
                key="update_verify_failed",
            )


def _asset_name(asset: Mapping[str, Any] | str) -> str:
    if isinstance(asset, str):
        return Path(asset).name
    return str(asset.get("name") or Path(str(asset.get("browser_download_url") or "")).name)


def _asset_url(asset: Mapping[str, Any] | str) -> str:
    if isinstance(asset, str):
        return asset
    return str(asset.get("browser_download_url") or asset.get("url") or "")


def select_release_asset(
    release_assets: Iterable[Mapping[str, Any] | str] | None,
    installed_mode: bool,
) -> dict[str, Any]:
    """Pick the Setup.exe for installed copies, otherwise the portable .exe."""
    by_name: dict[str, dict[str, str]] = {}
    for asset in release_assets or []:
        name = _asset_name(asset)
        url = _asset_url(asset)
        if name:
            by_name[name] = {"name": name, "url": url}
    preferred = SETUP_EXE_NAME if installed_mode else PORTABLE_EXE_NAME
    chosen = by_name.get(preferred)
    if chosen is None and installed_mode:
        chosen = by_name.get(PORTABLE_EXE_NAME)
    if chosen is None:
        chosen = {"name": preferred, "url": ""}
    sums = by_name.get(SUMS_NAME)
    return {
        "name": chosen["name"],
        "url": chosen["url"],
        "sums_name": SUMS_NAME if sums else "",
        "sums_url": (sums or {}).get("url", ""),
        "installed_mode": bool(installed_mode),
        "fallback_portable": bool(installed_mode and chosen["name"] == PORTABLE_EXE_NAME),
    }


def download_update_asset(
    url: str,
    dest_path: str | Path,
    progress_cb: ProgressCb | None = None,
    expected_sha256: str | None = None,
) -> Path:
    """Stream a release asset to a `.part` file, verify it, then rename into place."""
    if not url:
        raise SelfUpdateError("The update download URL is missing.", key="update_apply_failed")
    destination = Path(dest_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_name(destination.name + ".part")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/octet-stream"})
    try:
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC, context=build_ssl_context()) as response:
            total = int(response.headers.get("Content-Length") or 0)
            written = 0
            with part.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 64)
                    if not chunk:
                        break
                    handle.write(chunk)
                    written += len(chunk)
                    if progress_cb:
                        progress_cb(written, total)
        verify_downloaded_file(part, expected_sha256)
        os.replace(part, destination)
    except SelfUpdateError:
        if part.exists():
            part.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if part.exists():
            part.unlink(missing_ok=True)
        raise SelfUpdateError(str(exc) or "Could not download the update.", key="update_apply_failed") from exc
    finally:
        if part.exists() and destination.exists():
            part.unlink(missing_ok=True)
    verify_downloaded_file(destination, expected_sha256)
    return destination


def directory_is_writable(folder: str | Path) -> bool:
    path = Path(folder)
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".hrvatko-write-test-{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def cmd_quote(value: str | Path) -> str:
    text = str(value).replace('"', '""')
    return f'"{text}"'


def batch_escape(value: str | Path) -> str:
    """Escape a path for a quoted Windows batch assignment."""
    return str(value).replace("%", "%%")


def installed_app_exe(local_appdata: str | Path | None = None) -> Path:
    if local_appdata:
        base = Path(local_appdata)
    else:
        local = os.environ.get("LOCALAPPDATA", "").strip()
        base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / INSTALL_DIR_NAME / PORTABLE_EXE_NAME


def update_temp_dir() -> Path:
    return Path(tempfile.gettempdir()) / "hrvatko-update"


def build_installed_update_command(setup_path: str | Path) -> list[str]:
    return [
        str(setup_path),
        "/SILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "/CLOSEAPPLICATIONS",
        "/RESTARTAPPLICATIONS",
    ]


def build_installed_update_launcher(
    setup_path: str | Path,
    app_exe: str | Path | None = None,
) -> str:
    """Batch launcher that runs the silent installer and relaunches the app if needed."""
    setup = batch_escape(setup_path)
    target = batch_escape(app_exe or installed_app_exe())
    flags = " ".join(build_installed_update_command("SETUP")[1:])
    return "\r\n".join(
        [
            "@echo off",
            "chcp 65001 >nul",
            "setlocal EnableExtensions",
            f"set \"SETUP={setup}\"",
            f"set \"APP={target}\"",
            f"\"%SETUP%\" {flags}",
            "set /a N=0",
            ":waitapp",
            'tasklist /FI "IMAGENAME eq HrvatkoMP3Downloader.exe" 2>nul | find /I "HrvatkoMP3Downloader.exe" >nul',
            "if not errorlevel 1 goto done",
            "timeout /t 1 /nobreak >nul",
            "set /a N+=1",
            "if %N% LSS 10 goto waitapp",
            'start "" "%APP%"',
            ":done",
            'del "%~f0"',
            "",
        ]
    )


def build_portable_update_script(
    exe_path: str | Path,
    new_path: str | Path,
    pid: int,
    wait_seconds: int = 30,
) -> str:
    """Self-deleting batch script that waits for the old PID, replaces the exe, and relaunches."""
    target = batch_escape(exe_path)
    incoming = batch_escape(new_path)
    wait_seconds = max(1, int(wait_seconds))
    return "\r\n".join(
        [
            "@echo off",
            "chcp 65001 >nul",
            "setlocal EnableExtensions",
            f"set \"TARGET={target}\"",
            f"set \"NEWFILE={incoming}\"",
            f"set \"PID={int(pid)}\"",
            "set /a TRIES=0",
            ":waitloop",
            'tasklist /FI "PID eq %PID%" 2>nul | find "%PID%" >nul',
            "if errorlevel 1 goto replace",
            "timeout /t 1 /nobreak >nul",
            "set /a TRIES+=1",
            f"if %TRIES% LSS {wait_seconds} goto waitloop",
            ":replace",
            "set /a REPL=0",
            ":replaceloop",
            'move /Y "%NEWFILE%" "%TARGET%" >nul 2>&1',
            'if not exist "%NEWFILE%" goto launch',
            "timeout /t 1 /nobreak >nul",
            "set /a REPL+=1",
            "if %REPL% LSS 15 goto replaceloop",
            ":launch",
            'if exist "%TARGET%" start "" "%TARGET%"',
            'del "%~f0"',
            "",
        ]
    )


def write_windows_script(path: str | Path, content: str) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 with BOM keeps Unicode paths readable after `chcp 65001`.
    target.write_text(content, encoding="utf-8-sig")
    return target


def portable_update_script_path(pid: int | None = None) -> Path:
    return Path(tempfile.gettempdir()) / f"hrvatko-portable-update-{int(pid or os.getpid())}.cmd"


def installed_update_script_path(pid: int | None = None) -> Path:
    return Path(tempfile.gettempdir()) / f"hrvatko-installed-update-{int(pid or os.getpid())}.cmd"


def detached_popen_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = CREATE_NO_WINDOW | DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return kwargs


def launch_detached(command: list[str], cwd: str | Path | None = None) -> subprocess.Popen[Any]:
    return subprocess.Popen(command, cwd=str(cwd) if cwd else None, **detached_popen_kwargs())


def managed_tools_dir() -> Path:
    """Keep `%LOCALAPPDATA%\\HrvatkoDownloader\\bin` out of every update path."""
    from hrvatko.binaries import managed_bin_dir

    return managed_bin_dir()
