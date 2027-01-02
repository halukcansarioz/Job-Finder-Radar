"""Explainable CV-to-job matching using explicit job requirement evidence."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple


def _normalise(value: Any) -> str:
    text = str(value or "").replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    return bool(phrase) and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


@lru_cache(maxsize=1)
def _skill_catalog() -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    source = (Path(__file__).resolve().parent.parent / "cv-parser.js").read_text(encoding="utf-8")
    entries = re.findall(r'\["([^"]+)", \[([^\]]*)\]\]', source)
    catalog = []
    for name, aliases_text in entries:
        aliases = tuple(_normalise(alias) for alias in re.findall(r'"([^"]+)"', aliases_text))
        if aliases:
            catalog.append((name, aliases))
    return tuple(catalog)


def _split_skills(value: Any) -> List[str]:
    if isinstance(value, str):
        values = re.split(r"[,;|\n]+", value)
    elif isinstance(value, list):
        values = [str(item) for item in value]
    else:
        values = []
    return [item.strip() for item in values if item and item.strip()]


def _catalogue_skills(text: str) -> List[str]:
    normalized = _normalise(text)
    found = []
    for name, aliases in _skill_catalog():
        positions = [
            match.start() for alias in aliases
            for match in re.finditer(rf"(?<![\w+#]){re.escape(alias)}(?![\w+#])", normalized)
        ]
        if positions:
            found.append((min(positions), name))
    return [name for _, name in sorted(found)]


def extract_profile_skills(profile: Mapping[str, Any]) -> List[str]:
    candidates = _split_skills(profile.get("skills", []))
    candidates.extend(_catalogue_skills(", ".join(candidates)))
    skills, seen = [], set()
    for candidate in candidates:
        display = re.sub(r"\s+", " ", candidate).strip()
        key = _normalise(display)
        if key and key not in seen:
            seen.add(key)
            skills.append(display)
    return skills


def _sentence_context(text: str, position: int) -> str:
    start = max(text.rfind(mark, 0, position) for mark in ".!?;\n") + 1
    ends = [text.find(mark, position) for mark in ".!?;\n"]
    ends = [end for end in ends if end >= 0]
    end = min(ends) if ends else len(text)
    return text[start:end].strip()


def _classify_requirement(context: str) -> str:
    text = _normalise(context)
    required = (
        r"\b(required|must have|must possess|mandatory|essential|minimum|need to have|requirements)\b"
        r"|zorunlu|gereklidir|gerekli|olmali|sart|aranan nitelik|temel bilgi"
    )
    preferred = (
        r"\b(preferred|nice to have|desirable|a plus|bonus|ideally)\b"
        r"|tercihen|tercih sebebi|arti puan|olursa tercih"
    )
    if re.search(required, text):
        return "required"
    if re.search(preferred, text):
        return "preferred"
    return "mentioned"


def _job_requirements(job: Mapping[str, Any]) -> List[Dict[str, str]]:
    title = str(job.get("title", "") or "")
    summary = str(job.get("summary", "") or "")
    normalized_title = _normalise(title)
    combined = _normalise(title + "\n" + summary)
    requirements: Dict[str, Dict[str, str]] = {}
    priority = {"mentioned": 1, "preferred": 2, "required": 3, "core": 4}

    for name, aliases in _skill_catalog():
        positions = [
            match.start() for alias in aliases
            for match in re.finditer(rf"(?<![\w+#]){re.escape(alias)}(?![\w+#])", combined)
        ]
        for position in sorted(set(positions)):
            source = "title" if position < len(normalized_title) else "summary"
            context = _sentence_context(combined, position)
            level = "core" if source == "title" else _classify_requirement(context)
            key = _normalise(name)
            item = {"name": name, "source": source, "level": level, "context": context[:240]}
            previous = requirements.get(key)
            if previous is None or priority[level] > priority[previous["level"]]:
                requirements[key] = item
    return list(requirements.values())


def score_profile_match(job: Mapping[str, Any], profile: Mapping[str, Any]) -> Dict[str, Any]:
    candidate_skills = extract_profile_skills(profile)
    candidate_keys = {_normalise(skill) for skill in candidate_skills}
    requirements = _job_requirements(job)

    if not requirements:
        title = _normalise(job.get("title", ""))
        summary = _normalise(job.get("summary", ""))
        matched = [
            skill for skill in candidate_skills
            if _contains_phrase(title, _normalise(skill)) or _contains_phrase(summary, _normalise(skill))
        ]
        return {
            "score": None if candidate_skills else 0, "skills_count": 0,
            "matched_skills": matched, "missing_skills": [],
            "required_skills": [], "matched_required_skills": [], "missing_required_skills": [],
            "preferred_skills": [], "matched_preferred_skills": [], "missing_preferred_skills": [],
            "required_coverage": None, "confidence": "low",
            "method": "insufficient_job_evidence", "details": [],
        }

    matched, missing = [], []
    matched_required, missing_required = [], []
    matched_preferred, missing_preferred = [], []
    details = []
    total_weight = matched_weight = required_weight = matched_required_weight = 0.0

    for requirement in requirements:
        level = requirement["level"]
        weight = 3.0 if level in {"core", "required"} else 1.0 if level == "preferred" else 1.5
        is_match = _normalise(requirement["name"]) in candidate_keys
        total_weight += weight
        (matched if is_match else missing).append(requirement["name"])
        if is_match:
            matched_weight += weight
        if level in {"core", "required"}:
            required_weight += weight
            (matched_required if is_match else missing_required).append(requirement["name"])
            if is_match:
                matched_required_weight += weight
        if level == "preferred":
            (matched_preferred if is_match else missing_preferred).append(requirement["name"])
        details.append({
            "skill": requirement["name"], "level": level,
            "where": "Başlık" if requirement["source"] == "title" else "Açıklama",
            "context": requirement["context"], "matched": is_match,
        })

    explicit = any(item["level"] in {"required", "preferred"} for item in requirements)
    return {
        "score": round(matched_weight / total_weight * 100) if total_weight else 0,
        "skills_count": len(requirements),
        "matched_skills": matched, "missing_skills": missing,
        "required_skills": [item["name"] for item in requirements if item["level"] in {"core", "required"}],
        "matched_required_skills": matched_required, "missing_required_skills": missing_required,
        "preferred_skills": [item["name"] for item in requirements if item["level"] == "preferred"],
        "matched_preferred_skills": matched_preferred, "missing_preferred_skills": missing_preferred,
        "required_coverage": round(matched_required_weight / required_weight * 100) if required_weight else None,
        "confidence": "high" if explicit else "medium",
        "method": "job_requirements", "details": details,
    }
