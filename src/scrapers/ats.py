from typing import Dict, List, Tuple
from urllib.parse import quote, urlparse, urlunparse
import requests

from .base import BaseScraper
from ..models import JobPosting

LEVER_API_HOST = "api.lever.co"
LEVER_EU_API_HOST = "api.eu.lever.co"
GREENHOUSE_API_HOST = "boards-api.greenhouse.io"


def _safe_http_url(raw: str) -> str:
    value = str(raw or "").strip()
    if not value:
        return ""
    try:
        parsed = urlparse(value)
        # Accessing .port validates malformed and out-of-range port values.
        parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme.lower() in ("http", "https")
        and parsed.hostname
        and parsed.netloc
        and parsed.username is None
        and parsed.password is None
        and not any(char.isspace() for char in parsed.hostname)
    ):
        return value
    return ""


def _bounded_limit(value: int, default: int = 40, max_limit: int = 100) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(num, max_limit))


def _clean_text(value: object, max_len: int = 240) -> str:
    text = " ".join(str(value or "").split())
    return text[:max_len]


class LeverApiScraper(BaseScraper):
    """Lever herkese açık JSON ilan API'sinden (ör. Trendyol) gerçek ilanları çeker."""

    name = "Lever ATS API"

    def __init__(
        self,
        companies: List[Dict],
        live_scan: bool = True,
        timeout: int = 20,
    ) -> None:
        self.companies = [c for c in (companies or []) if c.get("enabled", True)]
        self.live_scan = live_scan
        self.timeout = timeout

    def _parse_postings(self, company: Dict, payload: object) -> List[JobPosting]:
        if not isinstance(payload, list):
            return []
        limit = _bounded_limit(company.get("limit", 40))
        comp_name = _clean_text(company.get("name", "Lever"), 80)
        category = _clean_text(company.get("category", "genel"), 40) or "genel"
        source = f"{comp_name} (Lever)"

        jobs: List[JobPosting] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            title = _clean_text(item.get("text"), 160)
            url = _safe_http_url(item.get("hostedUrl") or item.get("applyUrl") or "")
            if not title or not url:
                continue
            cats = item.get("categories") if isinstance(item.get("categories"), dict) else {}
            location = _clean_text(cats.get("location") or company.get("default_location") or "Türkiye", 120)
            team = _clean_text(cats.get("team") or cats.get("department") or "", 80)
            commitment = _clean_text(cats.get("commitment") or "", 60)
            summary_parts = [p for p in (team, commitment) if p]
            summary = " | ".join(summary_parts) if summary_parts else f"{comp_name} resmi Lever ilanı."
            jobs.append(
                JobPosting(
                    title=title,
                    company=comp_name,
                    source=source,
                    url=url,
                    location=location,
                    category=category,
                    summary=summary,
                )
            )
            if len(jobs) >= limit:
                break
        return jobs

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.live_scan or not self.companies:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        for company in self.companies:
            slug = str(company.get("slug", "")).strip()
            name = str(company.get("name", slug or "Lever")).strip()
            if not slug:
                continue
            region = str(company.get("region", "us")).strip().lower()
            host = LEVER_EU_API_HOST if region == "eu" else LEVER_API_HOST
            endpoint = urlunparse(("https", host, f"/v0/postings/{quote(slug, safe='')}", "", "mode=json", ""))
            try:
                resp = requests.get(endpoint, timeout=self.timeout)
                resp.raise_for_status()
                jobs.extend(self._parse_postings(company, resp.json()))
            except Exception as exc:
                errors.append(f"Lever ({name}): {exc}")
        return jobs, errors


class GreenhouseApiScraper(BaseScraper):
    """Greenhouse herkese açık JSON ilan API'sinden gerçek ilanları çeker."""

    name = "Greenhouse ATS API"

    def __init__(
        self,
        companies: List[Dict],
        live_scan: bool = True,
        timeout: int = 20,
    ) -> None:
        self.companies = [c for c in (companies or []) if c.get("enabled", True)]
        self.live_scan = live_scan
        self.timeout = timeout

    def _parse_jobs(self, company: Dict, payload: object) -> List[JobPosting]:
        raw_jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
        if not isinstance(raw_jobs, list):
            return []
        limit = _bounded_limit(company.get("limit", 40))
        comp_name = _clean_text(company.get("name", "Greenhouse"), 80)
        category = _clean_text(company.get("category", "genel"), 40) or "genel"
        source = f"{comp_name} (Greenhouse)"

        jobs: List[JobPosting] = []
        for item in raw_jobs:
            if not isinstance(item, dict):
                continue
            title = _clean_text(item.get("title"), 160)
            url = _safe_http_url(item.get("absolute_url") or "")
            if not title or not url:
                continue
            loc_obj = item.get("location") if isinstance(item.get("location"), dict) else {}
            location = _clean_text(loc_obj.get("name") or company.get("default_location") or "Belirtilmemiş", 120)
            updated_at = _clean_text(item.get("updated_at") or "", 10)
            summary = f"Güncelleme: {updated_at}" if updated_at else f"{comp_name} resmi Greenhouse ilanı."
            jobs.append(
                JobPosting(
                    title=title,
                    company=comp_name,
                    source=source,
                    url=url,
                    location=location,
                    category=category,
                    summary=summary,
                )
            )
            if len(jobs) >= limit:
                break
        return jobs

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.live_scan or not self.companies:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        for company in self.companies:
            board_token = str(company.get("board_token", "")).strip()
            name = str(company.get("name", board_token or "Greenhouse")).strip()
            if not board_token:
                continue
            endpoint = urlunparse(("https", GREENHOUSE_API_HOST, f"/v1/boards/{quote(board_token, safe='')}/jobs", "", "", ""))
            try:
                resp = requests.get(endpoint, timeout=self.timeout)
                resp.raise_for_status()
                jobs.extend(self._parse_jobs(company, resp.json()))
            except Exception as exc:
                errors.append(f"Greenhouse ({name}): {exc}")
        return jobs, errors
