import re
from typing import Dict
from .models import JobPosting


def _lower(text: str) -> str:
    return text.replace("İ", "i").lower()


def _has(keyword: str, text: str) -> bool:
    """Kelime başından eşleşir; kısa kelimeler ("ai") yalnızca tam kelime olarak."""
    kw = _lower(keyword)
    end = r"(?!\w)" if len(kw) <= 3 else ""
    return re.search(r"(?<!\w)" + re.escape(kw) + end, text) is not None


def is_excluded(job: JobPosting, search_cfg: Dict) -> bool:
    text = _lower(f"{job.title} {job.summary}")
    return any(_has(k, text) for k in search_cfg.get("exclude_keywords", []))


def score_job(job: JobPosting, search_cfg: Dict) -> int:
    if is_excluded(job, search_cfg):
        return 0

    title = _lower(job.title)
    text = _lower(f"{job.title} {job.company} {job.summary} {job.location}")
    score = 0
    matched = 0
    for kw in search_cfg.get("keywords", []):
        if _has(kw, title):
            score += 20
            matched += 1
        elif _has(kw, text):
            score += 8
            matched += 1

    if any(_has(loc, text) for loc in search_cfg.get("preferred_locations", [])):
        score += 15
    if job.category == "savunma":
        score += 25
    if matched >= 2:
        score += 10
    return min(score, 100)
