"""Startup update overlay helpers: version comparison and admin bypass."""

from __future__ import annotations

from typing import Any

from hrvatko.updates import is_newer

ADMIN_BYPASS_CODE = "1102"


def should_show_update_overlay(result: dict[str, Any] | None) -> bool:
    """Show the blocking overlay only when GitHub reports a newer release."""
    if not isinstance(result, dict):
        return False
    if not result.get("ok"):
        return False
    if result.get("status") != "update":
        return False
    latest = str(result.get("latest") or "")
    current = str(result.get("current") or "")
    if latest and current:
        return is_newer(latest, current)
    return True


def admin_bypass_accepted(password: str) -> bool:
    return (password or "").strip() == ADMIN_BYPASS_CODE
