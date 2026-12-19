"""UTF-8 subprocess helpers so yt-dlp output keeps Croatian characters intact."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from typing import Any


DEFAULT_STALL_TIMEOUT_SEC = 180.0


def utf8_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def text_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "env": utf8_env(),
        "stdin": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return kwargs


def stall_timeout_seconds() -> float:
    raw = os.environ.get("HRVATKO_STALL_TIMEOUT_SEC", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_STALL_TIMEOUT_SEC
    except ValueError:
        value = DEFAULT_STALL_TIMEOUT_SEC
    return max(0.05, value)


def download_popen_kwargs() -> dict[str, Any]:
    kwargs = text_kwargs()
    kwargs.update(
        {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "bufsize": 1,
            "stdin": subprocess.DEVNULL,
        }
    )
    if sys.platform != "win32":
        kwargs["start_new_session"] = True
    return kwargs


def kill_process_tree(proc: subprocess.Popen[Any] | None) -> None:
    """Stop yt-dlp and any child ffmpeg process so pipes cannot stay open."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except OSError:
        return
    pid = getattr(proc, "pid", None)
    if sys.platform == "win32" and pid:
        try:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                capture_output=True,
                timeout=8,
                stdin=subprocess.DEVNULL,
                creationflags=0x08000000,
            )
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
            except OSError:
                pass
        return
    if pid and sys.platform != "win32":
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            proc.wait(timeout=4)
            return
        except subprocess.TimeoutExpired:
            try:
                os.killpg(pid, signal.SIGKILL)
            except OSError:
                try:
                    proc.kill()
                except OSError:
                    pass
            return
        except OSError:
            pass
    try:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
    except OSError:
        pass
