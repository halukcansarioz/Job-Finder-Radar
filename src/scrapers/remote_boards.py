from html import unescape
import json
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .base import BaseScraper
from ..models import JobPosting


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
    """Only keep real HTTP(S) source URLs; never persist javascript:/mailto: links."""
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _repair_utf8_mojibake(value: str) -> str:
    """Repair UTF-8 byte sequences that were already decoded as Latin-1.

    This is deliberately narrow: only valid 2–4 byte UTF-8 sequences represented
    as U+00xx characters are converted. Ordinary Unicode text is left untouched.
    """
    if not value:
        return value
    output = []
    index = 0
    while index < len(value):
        lead = ord(value[index])
        if 0xC2 <= lead <= 0xF4:
            length = 2 if lead <= 0xDF else 3 if lead <= 0xEF else 4
            chunk = value[index:index + length]
            byte_values = [ord(char) for char in chunk]
            if (
                len(chunk) == length
                and all(byte <= 0xFF for byte in byte_values)
                and all(0x80 <= byte <= 0xBF for byte in byte_values[1:])
            ):
                try:
                    output.append(bytes(byte_values).decode("utf-8"))
                    index += length
                    continue
                except UnicodeDecodeError:
                    pass
        output.append(value[index])
        index += 1
    return "".join(output)


def _plain_text(value: Any, max_length: int = 900) -> str:
    """Convert API HTML snippets to bounded plain text and repair legacy mojibake."""
    if not value:
        return ""
    soup = BeautifulSoup(str(value), "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    raw_text = unescape(soup.get_text(" ", strip=True))
    repaired = _repair_utf8_mojibake(raw_text)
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

    def __init__(self, enabled: bool = True, limit: int = 20, live_scan: bool = True) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 20)
        self.live_scan = live_scan

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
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
                jobs.append(
                    JobPosting(
                        title=title,
                        company=company,
                        source="Remotive",
                        url=url.strip(),
                        location=str(item.get("candidate_required_location") or "Remote").strip(),
                        category="remote",
                        summary=(
                            f"Yayın: {str(item.get('publication_date') or '')[:10]} | "
                            f"Kategori: {str(item.get('category') or '')}"
                        ),
                    )
                )
                if len(jobs) >= self.limit:
                    break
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
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 50)
        self.geo = str(geo or "").strip()
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))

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

                published = str(item.get("pubDate") or "")[:10]
                location = str(item.get("jobGeo") or "Remote").strip()
                industry = _join_value(item.get("jobIndustry"))
                employment = _join_value(item.get("jobType"))
                excerpt = _plain_text(item.get("jobExcerpt") or item.get("jobDescription"))
                details = [f"Yayın: {published}" if published else "", industry, employment]
                summary = " | ".join(part for part in details if part)
                if excerpt:
                    summary = f"{summary} | {excerpt}" if summary else excerpt

                jobs.append(
                    JobPosting(
                        title=title,
                        company=company,
                        source="Jobicy",
                        url=url.strip(),
                        location=location or "Remote",
                        category="remote",
                        summary=summary[:1200],
                    )
                )
                if len(jobs) >= self.limit:
                    break

            if skipped:
                errors.append(f"Jobicy API: {skipped} geçersiz kayıt atlandı.")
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
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 30)
        self.tags = [str(tag).strip() for tag in (tags or []) if str(tag).strip()]
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))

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

                published = str(item.get("date") or "")[:10]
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
                        summary=summary[:1200],
                    )
                )
                if len(jobs) >= self.limit:
                    break

            if skipped:
                errors.append(f"Remote OK API: {skipped} geçersiz kayıt atlandı.")
        except Exception as exc:
            errors.append(f"Remote OK API: {exc}")
        return jobs, errors
