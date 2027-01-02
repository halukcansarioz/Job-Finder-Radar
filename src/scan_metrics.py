from collections import Counter
from typing import Iterable


def format_source_counts(jobs: Iterable[object]) -> str:
    """Return privacy-safe per-source job counts without titles, URLs, or candidate data."""
    counts = Counter(
        (str(getattr(job, "source", "") or "").strip() or "Bilinmeyen kaynak")
        for job in jobs
    )
    if not counts:
        return "kayıt yok"
    return " | ".join(f"{source}={count}" for source, count in sorted(counts.items()))
