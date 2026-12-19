"""UTF-8 subprocess helpers so yt-dlp output keeps Croatian characters intact."""

from __future__ import annotations

import os
import sys
from typing import Any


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
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return kwargs
