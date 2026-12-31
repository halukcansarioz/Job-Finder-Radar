"""Deterministic candidate-profile matching for locally stored job listings."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping


def _normalise(value: Any) -> str:
    """Normalise Turkish casing and accents while preserving technical symbols."""
    text = str(value or "").replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\\s+", " ", text).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    return bool(phrase) and re.search(rf"(?<!\\w){re.escape(phrase)}(?!\\w)", text) is not None


def extract_profile_skills(profile: Mapping[str, Any]) -> List[str]:
    """Read skills from a comma/semicolon/newline-separated string or a list."""
    raw: Any = profile.get("skills", [])
    if isinstance(raw, str):
        candidates: Iterable[Any] = re.split(r"[,;|\\n]+", raw)
    elif isinstance(raw, list):
        candidates = raw
    else:
        candidates = []

    skills: List[str] = []
    seen = set()
    for candidate in candidates:
        display = re.sub(r"\\s+", " ", str(candidate or "")).strip()
        normalised = _normalise(display)
        if normalised and normalised not in seen:
            seen.add(normalised)
            skills.append(display)
    return skills


def score_profile_match(job: Mapping[str, Any], profile: Mapping[str, Any]) -> Dict[str, Any]:
    """
    Return an explainable 0-100 skills-overlap score.

    Title matches count 3, summary matches count 2. This deterministic matcher
    is a transparent keyword overlap measure, not semantic AI or a hiring prediction.
    """
    skills = extract_profile_skills(profile)
    if not skills:
        return {
            "score": 0,
            "skills_count": 0,
            "matched_skills": [],
            "missing_skills": [],
            "details": [],
        }

    title = _normalise(job.get("title", ""))
    summary = _normalise(job.get("summary", ""))
    weighted_matches = 0
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    details: List[Dict[str, str]] = []

    for skill in skills:
        phrase = _normalise(skill)
        in_title = _contains_phrase(title, phrase)
        in_summary = _contains_phrase(summary, phrase)
        if in_title:
            weighted_matches += 3
            matched_skills.append(skill)
            details.append({"skill": skill, "where": "Başlık"})
        elif in_summary:
            weighted_matches += 2
            matched_skills.append(skill)
            details.append({"skill": skill, "where": "Açıklama"})
        else:
            missing_skills.append(skill)

    score = round((weighted_matches / (3 * len(skills))) * 100)
    return {
        "score": score,
        "skills_count": len(skills),
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "details": details,
    }
