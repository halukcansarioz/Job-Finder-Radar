"""Shared parsing helpers for source-provided listing dates."""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional


def parse_source_datetime(value: Any) -> Optional[datetime]:
    """Parse Unix timestamps, ISO-8601, or RFC-2822 dates as timezone-aware UTC."""
    if value is None or value == "" or isinstance(value, bool):
        return None

    try:
        if isinstance(value, (int, float)):
            stamp = float(value)
            if stamp <= 0:
                return None
            # A few APIs serialize Unix milliseconds instead of seconds.
            if stamp > 100_000_000_000:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, tz=timezone.utc)

        text = str(value).strip()
        if not text:
            return None
        if text.isdigit():
            stamp = float(text)
            if stamp <= 0:
                return None
            if stamp > 100_000_000_000:
                stamp /= 1000
            return datetime.fromtimestamp(stamp, tz=timezone.utc)

        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            parsed = parsedate_to_datetime(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (OverflowError, OSError, TypeError, ValueError):
        return None


def source_datetime_iso(value: Any) -> str:
    """Return a canonical ISO-8601 UTC string, or an empty string if unknown."""
    parsed = parse_source_datetime(value)
    return parsed.isoformat(timespec="seconds") if parsed else ""
