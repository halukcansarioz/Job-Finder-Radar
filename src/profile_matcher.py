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


def _canonical_skill(value: str) -> str:
    key = _normalise(value)
    for name, aliases in _skill_catalog():
        if key == _normalise(name) or key in aliases:
            return name
    return value


def extract_profile_skills(profile: Mapping[str, Any]) -> List[str]:
    """Return de-duplicated profile skills with known aliases canonicalised."""
    skills, seen = [], set()
    for candidate in _split_skills(profile.get("skills", [])):
        display = re.sub(r"\s+", " ", _canonical_skill(candidate)).strip()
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


_REQUIRED_PATTERN = re.compile(
    r"\b(required|must have|must possess|mandatory|essential|minimum|need to have|requirements)\b"
    r"|zorunlu|gereklidir|gerekli|olmali|sart|aranan nitelik|temel bilgi"
)
_PREFERRED_PATTERN = re.compile(
    r"\b(preferred|nice to have|desirable|a plus|bonus|ideally)\b"
    r"|tercihen|tercih sebebi|arti puan|olursa tercih"
)
_NOT_REQUIRED_PATTERN = re.compile(
    r"\b(not required|not mandatory|not essential|not needed|no requirement|optional)\b"
    r"|zorunlu\s+degil(?:dir)?|gerekli\s+degil(?:dir)?|sart\s+degil(?:dir)?|gerekmemektedir|aranmiyor"
)
_CONTRAST_PATTERN = re.compile(r"\b(?:but|however|whereas|yet|fakat|ancak|oysa)\b", re.IGNORECASE)


def _clause_contains_skill(clause: str, skill_name: str) -> bool:
    key = _normalise(skill_name)
    if _contains_phrase(_normalise(clause), key):
        return True
    for name, aliases in _skill_catalog():
        if _normalise(name) == key:
            return any(_contains_phrase(_normalise(clause), alias) for alias in aliases)
    return False


def _clause_has_other_skill(clause: str, skill_name: str) -> bool:
    key = _normalise(skill_name)
    for name, aliases in _skill_catalog():
        if _normalise(name) == key:
            continue
        if any(_contains_phrase(_normalise(clause), alias) for alias in aliases):
            return True
    return False


def _requirement_context_for_skill(context: str, skill_name: str) -> str:
    clauses = _CONTRAST_PATTERN.split(str(context or ""))
    matching_index = next(
        (index for index, clause in enumerate(clauses) if _clause_contains_skill(clause, skill_name)),
        None,
    )
    if matching_index is None:
        return str(context or "")

    selected = clauses[matching_index]
    following = clauses[matching_index + 1] if matching_index + 1 < len(clauses) else ""
    if (
        _NOT_REQUIRED_PATTERN.search(_normalise(selected))
        and _PREFERRED_PATTERN.search(_normalise(following))
        and not _clause_has_other_skill(following, skill_name)
    ):
        selected += " preferred"
    return selected


def _classify_requirement(context: str, skill_name: str) -> str:
    text = _normalise(_requirement_context_for_skill(context, skill_name))
    not_required = bool(_NOT_REQUIRED_PATTERN.search(text))
    preferred = bool(_PREFERRED_PATTERN.search(text))
    if not_required:
        return "preferred" if preferred else "mentioned"
    if _REQUIRED_PATTERN.search(text):
        return "required"
    if preferred:
        return "preferred"
    return "mentioned"


def _job_requirements(job: Mapping[str, Any]) -> List[Dict[str, str]]:
    title = str(job.get("title", "") or "")
    summary = str(job.get("summary", "") or "")
    normalized_title = _normalise(title)
    combined = _normalise(title + "\n" + summary)
    requirements: Dict[str, Dict[str, Any]] = {}
    priority = {"mentioned": 1, "preferred": 2, "required": 3, "core": 4}

    for name, aliases in _skill_catalog():
        positions = [
            match.start() for alias in aliases
            for match in re.finditer(rf"(?<![\w+#]){re.escape(alias)}(?![\w+#])", combined)
        ]
        for position in sorted(set(positions)):
            source = "title" if position < len(normalized_title) else "summary"
            context = _sentence_context(combined, position)
            level = "core" if source == "title" else _classify_requirement(context, name)
            key = _normalise(name)
            item = {
                "name": name, "source": source, "level": level,
                "context": context[:240], "position": position,
            }
            previous = requirements.get(key)
            if previous is None or priority[level] > priority[previous["level"]]:
                requirements[key] = item

    ordered = sorted(requirements.values(), key=lambda item: item["position"])
    for item in ordered:
        item.pop("position", None)
    return ordered


def score_profile_match(job: Mapping[str, Any], profile: Mapping[str, Any]) -> Dict[str, Any]:
    """Return legacy profile overlap plus separate evidence-weighted job requirements.

    The legacy score is kept for CV email ranking; requirement_score represents
    weighted job requirement coverage. Neither metric is a hiring probability.
    """
    skills = extract_profile_skills(profile)
    title = _normalise(job.get("title", ""))
    summary = _normalise(job.get("summary", ""))
    legacy_weight = 0
    matched_profile: List[str] = []
    missing_profile: List[str] = []
    legacy_details = []

    for skill in skills:
        phrase = _normalise(skill)
        in_title = _contains_phrase(title, phrase)
        in_summary = _contains_phrase(summary, phrase)
        if in_title:
            legacy_weight += 3
            matched_profile.append(skill)
            legacy_details.append({"skill": skill, "where": "Başlık"})
        elif in_summary:
            legacy_weight += 2
            matched_profile.append(skill)
            legacy_details.append({"skill": skill, "where": "Açıklama"})
        else:
            missing_profile.append(skill)

    legacy_score = round((legacy_weight / (3 * len(skills))) * 100) if skills else 0
    requirements = _job_requirements(job)
    candidate_keys = {_normalise(skill) for skill in skills}
    matched_requirements, missing_requirements = [], []
    matched_required, missing_required = [], []
    matched_preferred, missing_preferred = [], []
    details = []
    total_weight = matched_weight = required_weight = matched_required_weight = 0.0

    for requirement in requirements:
        level = requirement["level"]
        weight = 3.0 if level in {"core", "required"} else 1.0 if level == "preferred" else 1.5
        is_match = _normalise(requirement["name"]) in candidate_keys
        total_weight += weight
        (matched_requirements if is_match else missing_requirements).append(requirement["name"])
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

    requirement_score = round((matched_weight / total_weight) * 100) if total_weight else None
    explicit = any(item["level"] in {"required", "preferred"} for item in requirements)
    return {
        "score": legacy_score,
        "skills_count": len(skills),
        "matched_skills": matched_profile,
        "missing_skills": missing_profile,
        "details": legacy_details,
        "requirements": [item["name"] for item in requirements],
        "matched_requirement_skills": matched_requirements,
        "missing_requirement_skills": missing_requirements,
        "requirement_score": requirement_score,
        "required_skills": [item["name"] for item in requirements if item["level"] in {"core", "required"}],
        "matched_required_skills": matched_required,
        "missing_required_skills": missing_required,
        "preferred_skills": [item["name"] for item in requirements if item["level"] == "preferred"],
        "matched_preferred_skills": matched_preferred,
        "missing_preferred_skills": missing_preferred,
        "required_coverage": round((matched_required_weight / required_weight) * 100) if required_weight else None,
        "confidence": "high" if explicit else "medium" if requirements else "low",
        "method": "job_requirements" if requirements else "profile_overlap",
    }
