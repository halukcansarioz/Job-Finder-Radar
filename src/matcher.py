import re
from typing import Dict, List
from .models import JobPosting


def tr_lower(text: str) -> str:
    """Türkçe karakter uyumlu küçük harf dönüşümü (İ -> i, I -> ı)."""
    return (
        text.replace("İ", "i")
        .replace("I", "ı")
        .lower()
        .replace("\u0307", "")
    )


def _en_lower(text: str) -> str:
    """İngilizce kısaltmalar (örn. AI, API, CI) için standart küçük harf dönüşümü."""
    return text.replace("İ", "i").lower().replace("\u0307", "")


def _word_match(text: str, term: str) -> bool:
    escaped = re.escape(term)
    pattern = rf"(?<!\w){escaped}(?!\w)"
    return re.search(pattern, text) is not None


def _contains_term(text_raw: str, term_raw: str) -> bool:
    """Hem Türkçe (İ/I) hem İngilizce kısaltma (AI/API) uyumlu kelime sınırı eşleşmesi."""
    norm_tr = tr_lower(term_raw).strip()
    if not norm_tr:
        return False
    if _word_match(tr_lower(text_raw), norm_tr):
        return True
    if term_raw.isascii():
        return _word_match(_en_lower(text_raw), _en_lower(term_raw).strip())
    return False


def score_job(job: JobPosting, search_cfg: Dict) -> int:
    text_raw = f"{job.title} {job.company} {job.summary} {job.location}"

    excludes: List[str] = [k for k in search_cfg.get("exclude_keywords", [])]
    if any(_contains_term(text_raw, ex) for ex in excludes):
        return 0

    score = 0
    keywords: List[str] = [k for k in search_cfg.get("keywords", [])]
    matched_kw = 0
    for kw in keywords:
        if _contains_term(job.title, kw):
            score += 20
            matched_kw += 1
        elif _contains_term(text_raw, kw):
            score += 8
            matched_kw += 1

    locations: List[str] = [loc for loc in search_cfg.get("preferred_locations", [])]
    # Konum puanı yalnızca yapılandırılmış konum alanından kazanılmalı.
    # Açıklamada/özet metninde bir şehrin geçmesi, ilanın o şehirde olduğu anlamına gelmez.
    location_matches = any(_contains_term(job.location, loc) for loc in locations)

    # Uzaktan çalışma tercihi, API'nin "Anywhere"/"Worldwide" gibi coğrafi
    # uygunluk etiketleriyle "Remote"/"Uzaktan" tercihlerini de eşleştirir.
    remote_preference_terms = ("remote", "uzaktan", "anywhere", "worldwide", "global")
    prefers_remote = any(
        _contains_term(preferred, term)
        for preferred in locations
        for term in remote_preference_terms
    )
    remote_matches = job.category == "remote" and prefers_remote

    if location_matches or remote_matches:
        score += 15

    # Savunma sanayi ve öncelikli büyük şirketlere bonus
    if job.category == "savunma":
        score += 25

    # Birden fazla anahtar kelime eşleşirse küçük bonus
    if matched_kw >= 2:
        score += 10

    return min(score, 100)
