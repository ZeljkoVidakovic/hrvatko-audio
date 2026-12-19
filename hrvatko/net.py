"""HTTPS helpers that work on fresh Windows PCs and frozen PyInstaller builds."""

from __future__ import annotations

import os
import ssl
import sys
from pathlib import Path


def certifi_cafile() -> str | None:
    """Return a readable CA bundle path, including frozen ``sys._MEIPASS`` layouts."""
    candidates: list[Path] = []
    try:
        import certifi
    except ImportError:
        certifi = None  # type: ignore[assignment]
    if certifi is not None:
        try:
            where = certifi.where()
        except Exception:
            where = ""
        if where:
            candidates.append(Path(where))
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = Path(meipass)
        candidates.extend(
            [
                root / "certifi" / "cacert.pem",
                root / "cacert.pem",
            ]
        )
    seen: set[str] = set()
    for candidate in candidates:
        key = os.path.normcase(str(candidate))
        if key in seen:
            continue
        seen.add(key)
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None


def _truststore_context() -> ssl.SSLContext | None:
    try:
        import truststore
    except ImportError:
        return None
    try:
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return None


def _certifi_context() -> ssl.SSLContext | None:
    cafile = certifi_cafile()
    if not cafile:
        return None
    try:
        return ssl.create_default_context(cafile=cafile)
    except Exception:
        return None


def build_ssl_context() -> ssl.SSLContext:
    """Build an SSL context for urllib HTTPS calls.

    Prefer the OS certificate store (Windows, including corporate TLS proxies),
    then the bundled certifi CA file, then the interpreter default.
    """
    context = _truststore_context()
    if context is not None:
        return context
    context = _certifi_context()
    if context is not None:
        return context
    return ssl.create_default_context()
