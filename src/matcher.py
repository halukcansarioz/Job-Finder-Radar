from typing import Dict, List
from .models import JobPosting


def score_job(job: JobPosting, search_cfg: Dict) -> int:
    text = f"{job.title} {job.company} {job.summary} {job.location}".lower()

    excludes: List[str] = [k.lower() for k in search_cfg.get("exclude_keywords", [])]
    if any(ex in text for ex in excludes):
        return 0

    score = 0
    keywords: List[str] = [k.lower() for k in search_cfg.get("keywords", [])]
    matched_kw = 0
    for kw in keywords:
        if kw in job.title.lower():
            score += 20
            matched_kw += 1
        elif kw in text:
            score += 8
            matched_kw += 1

    locations: List[str] = [loc.lower() for loc in search_cfg.get("preferred_locations", [])]
    if any(loc in job.location.lower() or loc in text for loc in locations):
        score += 15

    # Savunma sanayi ve öncelikli büyük şirketlere bonus
    if job.category == "savunma":
        score += 25

    # Birden fazla anahtar kelime eşleşirse küçük bonus
    if matched_kw >= 2:
        score += 10

    return min(score, 100)
