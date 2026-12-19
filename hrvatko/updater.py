"""Coordinate one-click in-place updates for installed and portable Windows builds."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from hrvatko.net import build_ssl_context
from hrvatko.self_update import (
    PORTABLE_EXE_NAME,
    SETUP_EXE_NAME,
    SUMS_NAME,
    SelfUpdateError,
    build_installed_update_launcher,
    build_portable_update_script,
    can_self_update,
    current_exe_path,
    directory_is_writable,
    download_update_asset,
    installed_app_exe,
    installed_update_script_path,
    is_installed_mode,
    launch_detached,
    managed_tools_dir,
    parse_sha256sums,
    portable_update_script_path,
    select_release_asset,
    update_temp_dir,
    verify_downloaded_file,
    write_windows_script,
)
from hrvatko.updates import EXE_URL, NOTES_URL, SETUP_URL, SUMS_URL

ProgressFn = Callable[[int, str], None]


def _emit(progress: ProgressFn | None, percent: int, status: str) -> None:
    if progress:
        progress(max(0, min(100, percent)), status)


def _download_progress(progress: ProgressFn | None, start: int, end: int, status: str) -> Callable[[int, int], None]:
    def _inner(written: int, total: int) -> None:
        if total > 0:
            fraction = written / total
            percent = start + int((end - start) * fraction)
        else:
            percent = start
        _emit(progress, percent, status)

    return _inner


def fetch_sha256sums(url: str, timeout: float = 20.0) -> dict[str, str]:
    if not url:
        return {}
    request = Request(url, headers={"User-Agent": "HrvatkoMP3Downloader", "Accept": "text/plain"})
    try:
        with urlopen(request, timeout=timeout, context=build_ssl_context()) as response:
            text = response.read().decode("utf-8", errors="replace")
    except Exception:
        return {}
    return parse_sha256sums(text)


def release_assets_from_check(result: dict[str, Any] | None) -> list[dict[str, str]]:
    data = result or {}
    assets = data.get("assets")
    collected: list[dict[str, str]] = []
    if isinstance(assets, list):
        for item in assets:
            if isinstance(item, dict) and item.get("name"):
                collected.append(
                    {
                        "name": str(item.get("name") or ""),
                        "browser_download_url": str(item.get("browser_download_url") or item.get("url") or ""),
                    }
                )
    names = {item["name"] for item in collected}
    if PORTABLE_EXE_NAME not in names:
        collected.append({"name": PORTABLE_EXE_NAME, "browser_download_url": str(data.get("exe_url") or EXE_URL)})
    if SETUP_EXE_NAME not in names:
        collected.append({"name": SETUP_EXE_NAME, "browser_download_url": str(data.get("setup_url") or SETUP_URL)})
    if SUMS_NAME not in names:
        collected.append({"name": SUMS_NAME, "browser_download_url": str(data.get("sums_url") or SUMS_URL)})
    return collected


def plan_self_update(
    result: dict[str, Any] | None = None,
    *,
    exe_path: str | Path | None = None,
    frozen: bool | None = None,
    platform: str | None = None,
) -> dict[str, Any]:
    path = Path(exe_path) if exe_path is not None else current_exe_path()
    installed = is_installed_mode(path, frozen=frozen, platform=platform)
    selected = select_release_asset(release_assets_from_check(result), installed)
    selected["exe_path"] = str(path)
    selected["notes_url"] = str((result or {}).get("notes_url") or NOTES_URL)
    selected["can_self_update"] = can_self_update(frozen=frozen, platform=platform)
    return selected


def apply_installed_update(
    setup_path: Path,
    *,
    launch: bool = True,
    pid: int | None = None,
) -> Path:
    script = write_windows_script(
        installed_update_script_path(pid),
        build_installed_update_launcher(setup_path, installed_app_exe()),
    )
    if launch:
        launch_detached(["cmd.exe", "/c", str(script)])
    return script


def apply_portable_update(
    exe_path: Path,
    new_path: Path,
    *,
    launch: bool = True,
    pid: int | None = None,
) -> Path:
    if not directory_is_writable(exe_path.parent):
        raise SelfUpdateError(
            "The portable executable folder is not writable.",
            key="update_not_writable",
        )
    script = write_windows_script(
        portable_update_script_path(pid),
        build_portable_update_script(exe_path, new_path, int(pid or os.getpid())),
    )
    if launch:
        launch_detached(["cmd.exe", "/c", str(script)])
    return script


def run_self_update(
    result: dict[str, Any] | None = None,
    progress: ProgressFn | None = None,
    *,
    exe_path: str | Path | None = None,
    frozen: bool | None = None,
    platform: str | None = None,
    launch: bool = True,
    downloader: Callable[..., Path] | None = None,
) -> dict[str, Any]:
    """Download and stage an in-place update. Does not touch the managed tools folder."""
    tools_dir = managed_tools_dir()
    plan = plan_self_update(result, exe_path=exe_path, frozen=frozen, platform=platform)
    if not plan["can_self_update"]:
        raise SelfUpdateError("Self-update is only available in the packaged Windows app.", key="update_apply_failed")
    path = Path(plan["exe_path"])
    installed = bool(plan["installed_mode"])
    _emit(progress, 2, "update_downloading")
    sums = fetch_sha256sums(str(plan.get("sums_url") or SUMS_URL))
    expected = sums.get(str(plan["name"]))
    fetch = downloader or download_update_asset
    if installed and not plan.get("fallback_portable"):
        dest = update_temp_dir() / SETUP_EXE_NAME
        dest.parent.mkdir(parents=True, exist_ok=True)
        fetch(
            str(plan["url"] or SETUP_URL),
            dest,
            progress_cb=_download_progress(progress, 5, 80, "update_downloading"),
            expected_sha256=expected,
        )
        _emit(progress, 85, "update_verifying")
        verify_downloaded_file(dest, expected)
        _emit(progress, 92, "update_installing")
        script = apply_installed_update(dest, launch=launch)
        plan.update({"dest": str(dest), "script": str(script), "tools_dir": str(tools_dir)})
    else:
        if not directory_is_writable(path.parent):
            raise SelfUpdateError(
                "The portable executable folder is not writable.",
                key="update_not_writable",
            )
        dest = path.with_name(path.name + ".new")
        fetch(
            str(plan["url"] or EXE_URL),
            dest,
            progress_cb=_download_progress(progress, 5, 80, "update_downloading"),
            expected_sha256=expected,
        )
        _emit(progress, 85, "update_verifying")
        verify_downloaded_file(dest, expected)
        _emit(progress, 92, "update_installing")
        script = apply_portable_update(path, dest, launch=launch)
        plan.update({"dest": str(dest), "script": str(script), "tools_dir": str(tools_dir)})
    _emit(progress, 100, "update_installing")
    return plan


def request_app_exit() -> None:
    try:
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.quit()
            return
    except Exception:
        pass
    sys.exit(0)
