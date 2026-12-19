"""Resolve bundled files for source checkouts and frozen PyInstaller builds."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_roots() -> list[Path]:
    """Candidate directories that may contain packaged assets."""
    roots: list[Path] = []
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))
        roots.append(Path(sys.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parent)
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def asset_path(*parts: str) -> Path:
    """Return the first existing asset path, preferring a frozen bundle."""
    relative = Path(*parts)
    candidates: list[Path] = []
    for root in bundle_roots():
        candidates.append(root / "hrvatko" / "assets" / relative)
        candidates.append(root / "assets" / relative)
        candidates.append(root / relative)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def barcode_file() -> Path:
    return asset_path("hub3a.png")


def app_icon_file() -> Path:
    ico = asset_path("app.ico")
    if ico.is_file():
        return ico
    return asset_path("icon.png")


def app_logo_file() -> Path:
    png = asset_path("icon.png")
    if png.is_file():
        return png
    return app_icon_file()
