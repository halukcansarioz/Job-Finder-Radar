from html import unescape
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .base import BaseScraper
from .freshness import (
    is_stale_publication,
    normalize_max_age_days,
    normalize_publication_date,
)
from ..models import JobPosting
from ..text_normalization import repair_utf8_mojibake


def _response_json(response: requests.Response) -> Any:
    """Decode network JSON as UTF-8, independent of a misleading HTTP charset."""
    content = getattr(response, "content", None)
    if isinstance(content, (bytes, bytearray)):
        try:
            return json.loads(bytes(content).decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("API yanıtı geçerli UTF-8 JSON değil.") from exc
    # Lightweight test doubles and compatible response objects may expose only json().
    return response.json()


HEADERS = {
    "User-Agent": "Job-Finder-Radar/1.0 (+https://github.com/halukcansarioz/Job-Finder-Radar)",
    "Accept": "application/json",
}


def _safe_http_url(value: Any) -> bool:
    """Accept public-facing HTTP(S) URLs without embedded credentials or invalid hosts."""
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value.strip())
        # Accessing .port validates malformed and out-of-range port values.
        parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme.lower() in {"http", "https"}
        and bool(parsed.netloc)
        and bool(parsed.hostname)
        and parsed.username is None
        and parsed.password is None
        and not any(char.isspace() for char in parsed.hostname)
    )


def _plain_text(value: Any, max_length: int = 5000) -> str:
    """Convert API HTML snippets to bounded plain text and repair legacy mojibake."""
    if not value:
        return ""
    soup = BeautifulSoup(str(value), "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    raw_text = unescape(soup.get_text(" ", strip=True))
    repaired = repair_utf8_mojibake(raw_text)
    return " ".join(repaired.split())[:max_length]


def _join_value(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(part).strip() for part in value if str(part).strip())
    return str(value or "").strip()


def _bounded_limit(value: Any, default: int, maximum: int = 100) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(1, min(parsed, maximum))


class RemotiveApiScraper(BaseScraper):
    name = "Remotive API"

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 20,
        live_scan: bool = True,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 20)
        self.live_scan = live_scan
        self.max_age_days = normalize_max_age_days(max_age_days)

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        stale_count = 0
        try:
            resp = requests.get(
                "https://remotive.com/api/remote-jobs",
                params={"category": "software-dev"},
                headers=HEADERS,
                timeout=15,
            )
            resp.raise_for_status()
            payload = _response_json(resp)
            data = payload.get("jobs", []) if isinstance(payload, dict) else []
            if not isinstance(data, list):
                raise ValueError("API yanıtındaki jobs alanı liste değil.")
            for item in data:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip()
                company = str(item.get("company_name") or "Remotive").strip()
                url = item.get("url", "")
                if not title or not _safe_http_url(url):
                    continue
                publication_value = item.get("publication_date")
                if is_stale_publication(publication_value, self.max_age_days):
                    stale_count += 1
                    continue
                published_at = normalize_publication_date(publication_value)
                published = published_at[:10] if published_at else ""
                category = str(item.get("category") or "").strip()
                description = _plain_text(item.get("description"), max_length=5000)
                details = [
                    f"Yayın: {published}" if published else "",
                    f"Kategori: {category}" if category else "",
                ]
                summary = " | ".join(part for part in details if part)
                if description:
                    summary = f"{summary} | {description}" if summary else description

                jobs.append(
                    JobPosting(
                        title=title,
                        company=company,
                        source="Remotive",
                        url=url.strip(),
                        location=str(item.get("candidate_required_location") or "Remote").strip(),
                        category="remote",
                        summary=summary[:6000],
                        published_at=published_at,
                    )
                )
                if len(jobs) >= self.limit:
                    break
            if stale_count:
                errors.append(
                    f"Remotive API: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
                )
        except Exception as exc:
            errors.append(f"Remotive API: {exc}")
        return jobs, errors


class JobicyApiScraper(BaseScraper):
    """Public Jobicy remote-jobs feed. Its job URLs remain attributed to Jobicy."""

    name = "Jobicy API"
    endpoint = "https://jobicy.com/api/jobs"

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 50,
        geo: str = "anywhere,europe",
        live_scan: bool = True,
        timeout: int = 20,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 50)
        self.geo = str(geo or "").strip()
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))
        self.max_age_days = normalize_max_age_days(max_age_days)

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        params: Dict[str, Any] = {"count": self.limit}
        if self.geo:
            params["geo"] = self.geo

        try:
            resp = requests.get(
                self.endpoint,
                params=params,
                headers=HEADERS,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = _response_json(resp)
            if not isinstance(payload, dict):
                raise ValueError("API yanıtı JSON nesnesi değil.")
            if payload.get("success") is False:
                raise ValueError(str(payload.get("error") or "API success=false döndürdü."))
            data = payload.get("jobs", [])
            if not isinstance(data, list):
                raise ValueError("API yanıtındaki jobs alanı liste değil.")

            skipped = 0
            stale_count = 0
            for item in data:
                if not isinstance(item, dict):
                    skipped += 1
                    continue
                title = str(item.get("jobTitle") or "").strip()
                company = str(item.get("companyName") or "").strip()
                url = item.get("url", "")
                if not title or not company or not _safe_http_url(url):
                    skipped += 1
                    continue

                publication_value = item.get("pubDate")
                if is_stale_publication(publication_value, self.max_age_days):
                    stale_count += 1
                    continue
                published_at = normalize_publication_date(publication_value)
                published = published_at[:10] if published_at else ""
                location = str(item.get("jobGeo") or "Remote").strip()
                industry = _join_value(item.get("jobIndustry"))
                employment = _join_value(item.get("jobType"))
                description = _plain_text(item.get("jobDescription") or item.get("jobExcerpt"), max_length=5000)
                details = [f"Yayın: {published}" if published else "", industry, employment]
                summary = " | ".join(part for part in details if part)
                if description:
                    summary = f"{summary} | {description}" if summary else description

                jobs.append(
                    JobPosting(
                        title=title,
                        company=company,
                        source="Jobicy",
                        url=url.strip(),
                        location=location or "Remote",
                        category="remote",
                        summary=summary[:6000],
                        published_at=published_at,
                    )
                )
                if len(jobs) >= self.limit:
                    break

            if skipped:
                errors.append(f"Jobicy API: {skipped} geçersiz kayıt atlandı.")
            if stale_count:
                errors.append(
                    f"Jobicy API: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
                )
        except Exception as exc:
            errors.append(f"Jobicy API: {exc}")
        return jobs, errors


class RemoteOkApiScraper(BaseScraper):
    """Remote OK's public JSON feed; keeps its required source name and job link."""

    name = "Remote OK"
    endpoint = "https://remoteok.com/api"

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 30,
        tags: Optional[List[str]] = None,
        live_scan: bool = True,
        timeout: int = 20,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 30)
        self.tags = [str(tag).strip() for tag in (tags or []) if str(tag).strip()]
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))
        self.max_age_days = normalize_max_age_days(max_age_days)

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        # Remote OK's public JSON endpoint does not reliably support tag query parameters.
        # Fetch the feed once, then apply the configured tags locally.
        tag_filters = [tag.lower() for tag in self.tags if tag.strip()]

        try:
            resp = requests.get(
                self.endpoint,
                headers=HEADERS,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = _response_json(resp)
            if not isinstance(data, list):
                raise ValueError("API yanıtı ilan listesi değil.")

            skipped = 0
            stale_count = 0
            for item in data:
                if not isinstance(item, dict):
                    skipped += 1
                    continue
                # Remote OK's first feed element is legal/last-updated metadata, not a job.
                if not item.get("position") and ("legal" in item or "last_updated" in item):
                    continue
                title = str(item.get("position") or "").strip()
                company = str(item.get("company") or "").strip()
                url = item.get("url") or item.get("apply_url") or ""
                if not title or not company or not _safe_http_url(url):
                    skipped += 1
                    continue

                publication_value = item.get("date")
                if is_stale_publication(publication_value, self.max_age_days):
                    stale_count += 1
                    continue
                published_at = normalize_publication_date(publication_value)
                published = published_at[:10] if published_at else ""
                tags_text = _join_value(item.get("tags"))
                description = _plain_text(item.get("description"))
                if tag_filters:
                    searchable = f"{title} {tags_text} {description}".lower()
                    if not any(tag in searchable for tag in tag_filters):
                        continue
                details = [f"Yayın: {published}" if published else "", tags_text]
                summary = " | ".join(part for part in details if part)
                if description:
                    summary = f"{summary} | {description}" if summary else description

                jobs.append(
                    JobPosting(
                        title=title,
                        company=company,
                        source="Remote OK",
                        url=url.strip(),
                        location=str(item.get("location") or "Remote").strip(),
                        category="remote",
                        summary=summary[:6000],
                        published_at=published_at,
                    )
                )
                if len(jobs) >= self.limit:
                    break

            if skipped:
                errors.append(f"Remote OK API: {skipped} geçersiz kayıt atlandı.")
            if stale_count:
                errors.append(
                    f"Remote OK API: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
                )
        except Exception as exc:
            errors.append(f"Remote OK API: {exc}")
        return jobs, errors
