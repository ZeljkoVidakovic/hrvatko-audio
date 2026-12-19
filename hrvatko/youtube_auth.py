"""YouTube sign-in via a dedicated Edge/Chrome profile, system browsers, or cookies.txt."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from hrvatko.config import config_dir
from hrvatko.procutil import text_kwargs

SIGN_IN_URL = "https://accounts.google.com/ServiceLogin?service=youtube"
TEST_VIDEO_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def yt_profile_dir() -> Path:
    return config_dir() / "yt-profile"


def find_sign_in_browser(preferred: str = "") -> tuple[str, str] | None:
    """Return (yt-dlp browser name, executable path). Prefer Edge, then Chrome."""
    found = _installed_browsers()
    order = ["edge", "chrome"]
    if preferred in order:
        order = [preferred, *[name for name in order if name != preferred]]
    for name in order:
        path = found.get(name)
        if path:
            return name, path
    return None


def launch_sign_in(browser_exe: str, profile_dir: Path | None = None) -> subprocess.Popen[str]:
    profile = profile_dir or yt_profile_dir()
    profile.mkdir(parents=True, exist_ok=True)
    command = [
        browser_exe,
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        SIGN_IN_URL,
    ]
    # Keep the process attached so the app can wait until the user closes the window.
    return subprocess.Popen(command)


def profile_has_session(profile_dir: Path | None = None) -> bool:
    profile = profile_dir or yt_profile_dir()
    candidates = [
        profile / "Default" / "Network" / "Cookies",
        profile / "Default" / "Cookies",
        profile / "Cookies",
        profile / "Network" / "Cookies",
    ]
    return any(path.is_file() and path.stat().st_size > 0 for path in candidates)


def clear_app_session(profile_dir: Path | None = None) -> None:
    profile = profile_dir or yt_profile_dir()
    if profile.exists():
        shutil.rmtree(profile, ignore_errors=True)


def cookie_spec(config: dict) -> tuple[str, str]:
    """Return (cookies_browser spec, cookies_file path) for yt-dlp."""
    mode = str(config.get("cookies_mode") or "none")
    if mode == "file":
        path = str(config.get("cookies_file") or "").strip()
        return "none", path
    if mode == "app":
        browser = str(config.get("youtube_browser") or "edge")
        if browser not in {"edge", "chrome"}:
            browser = "edge"
        return f"{browser}:{yt_profile_dir()}", ""
    if mode == "system":
        browser = str(config.get("cookies_browser") or "none")
        if browser in {"chrome", "edge", "firefox"}:
            return browser, ""
    # Backward compatible with the old cookies_browser field.
    browser = str(config.get("cookies_browser") or "none")
    if browser in {"chrome", "edge", "firefox"}:
        return browser, ""
    return "none", ""


def signed_in(config: dict) -> bool:
    browser, cookies_file = cookie_spec(config)
    if cookies_file:
        return Path(cookies_file).is_file()
    if browser.startswith(("edge:", "chrome:")):
        return profile_has_session()
    return browser in {"chrome", "edge", "firefox"}


def test_sign_in(ytdlp_cmd: list[str], config: dict, timeout: int = 45) -> tuple[bool, str]:
    from hrvatko.ytdlp import cookie_args

    browser, cookies_file = cookie_spec(config)
    command = [
        *ytdlp_cmd,
        "--skip-download",
        "--no-warnings",
        "--print",
        "%(id)s",
        *cookie_args(browser, cookies_file),
        TEST_VIDEO_URL,
    ]
    kwargs = text_kwargs()
    kwargs.update({"capture_output": True, "timeout": timeout})
    try:
        result = subprocess.run(command, **kwargs)
    except subprocess.TimeoutExpired:
        return False, "Timed out while testing YouTube sign-in."
    except OSError as exc:
        return False, str(exc)
    output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
    if result.returncode == 0 and (result.stdout or "").strip():
        return True, output
    return False, output or f"yt-dlp exited with code {result.returncode}"


def _installed_browsers() -> dict[str, str]:
    found: dict[str, str] = {}
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        edge_paths = [
            Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        ]
        chrome_paths = [
            Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe" if local else Path(),
        ]
    else:
        edge_paths = [
            Path(p) for p in (shutil.which("microsoft-edge"), shutil.which("microsoft-edge-stable")) if p
        ]
        chrome_paths = [
            Path(p)
            for p in (
                shutil.which("google-chrome"),
                shutil.which("google-chrome-stable"),
                shutil.which("chromium"),
                shutil.which("chromium-browser"),
            )
            if p
        ]
    for path in edge_paths:
        if path and path.is_file():
            found["edge"] = str(path)
            break
    for path in chrome_paths:
        if path and path.is_file():
            found["chrome"] = str(path)
            break
    return found
