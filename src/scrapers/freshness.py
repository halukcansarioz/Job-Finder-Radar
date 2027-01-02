"""Shared publication-date parsing and age checks for job feeds."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional


DEFAULT_MAX_LISTING_AGE_DAYS = 60
MAX_LISTING_AGE_DAYS = 3650


def normalize_max_age_days(value: Any) -> int:
    """Keep source-age settings within a predictable, safe range."""
    try:
        days = int(value)
    except (TypeError, ValueError):
        days = DEFAULT_MAX_LISTING_AGE_DAYS
    return max(1, min(days, MAX_LISTING_AGE_DAYS))


def parse_publication_date(value: Any) -> Optional[datetime]:
    """Parse supported source date formats and return an aware UTC datetime.

    Unknown or malformed values return None; callers should not treat an
    unavailable publication date as evidence that a listing is stale.
    """
    if value is None or isinstance(value, bool) or value == "":
        return None

    try:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, datetime.min.time())
        elif isinstance(value, (int, float)):
            if value <= 0:
                return None
            parsed = datetime.fromtimestamp(float(value), tz=timezone.utc)
        else:
            text = str(value).strip()
            if not text:
                return None
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                parsed = parsedate_to_datetime(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (OverflowError, OSError, TypeError, ValueError):
        return None


def normalize_publication_date(value: Any) -> str:
    """Return a normalized ISO-8601 timestamp, or an empty string if unknown."""
    parsed = parse_publication_date(value)
    return parsed.isoformat(timespec="seconds") if parsed else ""


def is_stale_publication(
    value: Any,
    max_age_days: Any = DEFAULT_MAX_LISTING_AGE_DAYS,
    now: Optional[datetime] = None,
) -> bool:
    """Return True only when a known publication date exceeds the age limit."""
    published = parse_publication_date(value)
    if published is None:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    cutoff = current - timedelta(days=normalize_max_age_days(max_age_days))
    return published < cutoff
