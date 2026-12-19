"""Apply the packaged .ico to a native Windows HWND for the taskbar."""

from __future__ import annotations

import sys
from pathlib import Path

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
GCLP_HICON = -14
GCLP_HICONSM = -34

_HANDLES: list[int] = []


def native_icon_handles() -> list[int]:
    return list(_HANDLES)


def apply_native_window_icon(widget, ico_path: str | Path) -> bool:
    """Load app.ico and send WM_SETICON. Safe on non-Windows and offscreen Qt."""
    if sys.platform != "win32":
        return False
    path = Path(ico_path)
    if not path.is_file():
        return False
    try:
        hwnd = int(widget.winId())
    except Exception:
        return False
    if not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        load_image = user32.LoadImageW
        load_image.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        load_image.restype = wintypes.HANDLE

        small = load_image(None, str(path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        big = load_image(None, str(path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        if not big:
            big = load_image(None, str(path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        if small:
            _HANDLES.append(int(small))
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small)
        if big:
            _HANDLES.append(int(big))
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, big)
        setter = getattr(user32, "SetClassLongPtrW", None) or getattr(user32, "SetClassLongW", None)
        if setter is not None:
            if big:
                setter(hwnd, GCLP_HICON, big)
            if small:
                setter(hwnd, GCLP_HICONSM, small)
        return bool(small or big)
    except Exception:
        return False
