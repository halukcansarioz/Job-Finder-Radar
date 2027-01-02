"""Conservative freshness and expiry checks for incoming job listings."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from .dates import parse_source_datetime
from .models import JobPosting


def filter_fresh_listings(
    jobs: List[JobPosting],
    max_age_days: int = 90,
    now: datetime | None = None,
) -> Tuple[List[JobPosting], Dict[str, Dict[str, int]]]:
    """Exclude known-expired and old listings; retain records without source dates.

    The publication age is based only on a timestamp provided by the source.
    Missing or malformed publication dates are not treated as proof that a job
    is old. Non-job records, such as career portals, pass through unchanged.
    """
    try:
        age_limit = max(1, min(int(max_age_days), 3650))
    except (TypeError, ValueError):
        age_limit = 90

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    cutoff = current - timedelta(days=age_limit)

    accepted: List[JobPosting] = []
    metrics: Dict[str, Dict[str, int]] = {}

    for job in jobs:
        if getattr(job, "listing_type", "job") != "job":
            accepted.append(job)
            continue

        source = str(getattr(job, "source", "") or "Bilinmeyen kaynak")
        counts = metrics.setdefault(
            source,
            {
                "scanned": 0,
                "kept": 0,
                "stale": 0,
                "expired": 0,
                "missing_publication_date": 0,
                "future_publication_date": 0,
            },
        )
        counts["scanned"] += 1

        published_at = parse_source_datetime(getattr(job, "published_at", ""))
        expires_at = parse_source_datetime(getattr(job, "expires_at", ""))

        if expires_at is not None and expires_at <= current:
            counts["expired"] += 1
            continue
        if published_at is not None and published_at < cutoff:
            counts["stale"] += 1
            continue

        accepted.append(job)
        counts["kept"] += 1
        if published_at is None:
            counts["missing_publication_date"] += 1
        elif published_at > current + timedelta(days=1):
            # Keep questionable future-dated records for review rather than
            # silently discarding a listing because of a source clock issue.
            counts["future_publication_date"] += 1

    return accepted, metrics
