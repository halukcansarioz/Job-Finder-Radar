"""Conservative cross-source duplicate detection for job postings.

A posting is considered a duplicate only when company, title and location
normalize to the same values and the descriptions are nearly identical.
This intentionally favours precision over recall to avoid merging distinct
openings that happen to share a title.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


_MISSING_VALUES = {"", "belirtilmemis", "belirtilmedi", "unknown", "n a", "na"}
_LEGAL_SUFFIXES = (
    ("a", "s"),
    ("as",),
    ("anonim", "sirketi"),
    ("ltd", "sti"),
    ("limited", "sirketi"),
    ("limited",),
    ("ltd",),
    ("inc",),
    ("llc",),
    ("corp",),
    ("corporation",),
)


def normalize_text(value: Any) -> str:
    """Normalize Turkish/English text for deterministic comparison."""
    text = str(value or "").strip().lower().replace("ı", "i")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def normalize_company(value: Any) -> str:
    tokens = normalize_text(value).split()
    changed = True
    while changed and tokens:
        changed = False
        for suffix in _LEGAL_SUFFIXES:
            if len(tokens) > len(suffix) and tuple(tokens[-len(suffix):]) == suffix:
                tokens = tokens[:-len(suffix)]
                changed = True
                break
    return " ".join(tokens)


_TRACKING_PARAMETERS = {
    "fbclid", "gclid", "dclid", "msclkid", "gbraid", "wbraid",
    "mc_cid", "mc_eid", "_ga", "_gl",
}


def build_url_key(value: Any) -> str | None:
    """Build a stable URL identity without changing the URL shown to applicants.

    Only well-formed HTTP(S) URLs are accepted. Known analytics parameters and
    fragments are removed for duplicate detection; the stored application URL
    is never rewritten.
    """
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = urlsplit(raw)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        if scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
            return None
        try:
            port = parsed.port
        except ValueError:
            return None
        if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
            netloc = f"{host}:{port}"
        else:
            netloc = host
        if ":" in host and not host.startswith("["):
            netloc = f"[{host}]" + (f":{port}" if port else "")
        query_items = []
        for key, item_value in parse_qsl(parsed.query, keep_blank_values=True):
            lowered = key.lower()
            if lowered in _TRACKING_PARAMETERS or lowered.startswith("utm_"):
                continue
            query_items.append((key, item_value))
        canonical = urlunsplit((scheme, netloc, parsed.path or "/", urlencode(sorted(query_items)), ""))
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_duplicate_key(job: Mapping[str, Any]) -> str | None:
    """Return a stable company/title/location key, or None for weak records."""
    company = normalize_company(job.get("company"))
    title = normalize_text(job.get("title"))
    location = normalize_text(job.get("location"))
    if not company or not title or not location or location in _MISSING_VALUES:
        return None
    raw = "|".join((company, title, location))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def descriptions_match(left: Any, right: Any) -> bool:
    """Require very similar descriptions before combining different URLs."""
    first = normalize_text(left)
    second = normalize_text(right)
    if not first or not second:
        return False
    if first == second:
        return len(first) >= 80 and len(set(first.split())) >= 8
    if min(len(first), len(second)) < 80:
        return False

    ratio = SequenceMatcher(None, first, second, autojunk=False).ratio()
    if ratio >= 0.93:
        return True

    first_words = set(first.split())
    second_words = set(second.split())
    union = first_words | second_words
    if len(union) < 10:
        return False
    jaccard = len(first_words & second_words) / len(union)
    return jaccard >= 0.90


def are_duplicate_postings(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    """Check strict metadata identity and high description similarity."""
    left_key = build_duplicate_key(left)
    return left_key is not None and left_key == build_duplicate_key(right) and descriptions_match(
        left.get("summary"), right.get("summary")
    )
