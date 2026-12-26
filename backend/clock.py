"""The three ways the program writes the time of now, so every module writes it the same way."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> str:
    """For stored records and history: UTC, ISO 8601, seconds ('2026-12-09T05:30:17+00:00')."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def local_now() -> str:
    """For a person to read in a result file: local time ('2026-12-09 09:00:17')."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def local_now_iso() -> str:
    """Local time, ISO shaped, for the date of a profile or a backup file ('2026-12-09T09:00:17')."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
