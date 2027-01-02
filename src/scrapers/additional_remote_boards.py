"""Additional public remote-job feeds with conservative validation.

Source terms are preserved by linking each listing to its source application page:
- Himalayas: applicationLink is kept byte-for-byte as the public job URL.
- We Work Remotely: public RSS URLs are linked directly.
- Arbeitnow: public API URLs are linked directly.

All network failures are isolated to the affected source; callers can continue
running the other scrapers.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import unescape
from email.utils import parsedate_to_datetime
import hashlib
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from .base import BaseScraper
from .freshness import is_stale_publication, normalize_max_age_days, normalize_publication_date
from ..models import JobPosting
from .remote_boards import HEADERS, _bounded_limit, _join_value, _plain_text, _response_json, _safe_http_url


def _stable_id(prefix: str, identity: Any) -> str:
    value = str(identity or "").strip()
    if not value:
        return ""
    return prefix + "-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def _timestamp(value: Any) -> Optional[datetime]:
    """Parse Unix seconds, ISO-8601, or an RFC-2822 date as UTC."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            stamp = float(value)
            if stamp <= 0:
                return None
            return datetime.fromtimestamp(stamp, tz=timezone.utc)
        text = str(value).strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            parsed = parsedate_to_datetime(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (OverflowError, OSError, TypeError, ValueError):
        return None


def _html_text(value: Any, max_length: int = 5000) -> str:
    """Handle both normal and HTML-entity-encoded descriptions."""
    text = str(value or "")
    for _ in range(2):
        decoded = unescape(text)
        if decoded == text:
            break
        text = decoded
    return _plain_text(text, max_length=max_length)


def _as_bool(value: Any) -> Optional[bool]:
    if value is True or value == 1:
        return True
    if value is False or value == 0:
        return False
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "1"}:
            return True
        if lowered in {"false", "no", "0"}:
            return False
    return None


def _trusted_host(value: Any, allowed: set[str]) -> bool:
    if not _safe_http_url(value):
        return False
    try:
        parsed = urlparse(str(value).strip())
    except ValueError:
        return False
    return (
        parsed.scheme.lower() == "https"
        and parsed.hostname is not None
        and parsed.hostname.lower() in allowed
        and not parsed.username
        and not parsed.password
    )


class HimalayasApiScraper(BaseScraper):
    """Himalayas public search API; keeps its applicationLink unchanged."""

    name = "Himalayas API"
    endpoint = "https://himalayas.app/jobs/api/search"
    allowed_hosts = {"himalayas.app", "www.himalayas.app"}

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 40,
        queries: Optional[List[str]] = None,
        live_scan: bool = True,
        timeout: int = 20,
        max_pages_per_query: int = 2,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 40)
        self.max_pages_per_query = max(1, min(int(max_pages_per_query), 5))
        self.max_age_days = normalize_max_age_days(max_age_days)
        raw_queries = queries or ["software engineer", "python engineer", "QA engineer", "embedded software"]
        seen = set()
        self.queries = []
        for query in raw_queries:
            clean = str(query or "").strip()[:80]
            key = clean.casefold()
            if clean and key not in seen:
                seen.add(key)
                self.queries.append(clean)
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))

    @staticmethod
    def _parse_job(item: Dict[str, Any]) -> Optional[JobPosting]:
        title = str(item.get("title") or "").strip()
        company = str(item.get("companyName") or "").strip()
        application_link = str(item.get("applicationLink") or "").strip()
        if not title or not company or not _trusted_host(
            application_link, HimalayasApiScraper.allowed_hosts
        ):
            return None

        restrictions = item.get("locationRestrictions")
        if isinstance(restrictions, list):
            location_values = [str(value).strip() for value in restrictions if str(value).strip()]
            location = ", ".join(location_values) if location_values else "Worldwide"
        else:
            location = "Belirtilmemiş"

        published = _timestamp(item.get("pubDate"))
        published_at = published.isoformat(timespec="seconds") if published else ""
        categories = _join_value(item.get("categories"))
        seniority = _join_value(item.get("seniority"))
        employment = str(item.get("employmentType") or "").strip()
        timezone_restrictions = _join_value(item.get("timezoneRestrictions"))
        details = [
            f"Yayın: {published.date().isoformat()}" if published else "",
            f"Son tarih: {_timestamp(item.get('expiryDate')).date().isoformat()}"
            if _timestamp(item.get("expiryDate")) else "",
            categories,
            seniority,
            employment,
            f"Kabul edilen UTC farkları: {timezone_restrictions}" if timezone_restrictions else "",
        ]
        minimum = item.get("minSalary")
        maximum = item.get("maxSalary")
        currency = str(item.get("currency") or "").strip()
        period = str(item.get("salaryPeriod") or "annual").strip()
        if minimum is not None and maximum is not None and currency:
            details.append(f"Maaş: {currency} {minimum}–{maximum} ({period})")

        excerpt = _html_text(item.get("excerpt"), max_length=1200)
        description = _html_text(item.get("description") or item.get("excerpt"), max_length=5000)
        summary = " | ".join(part for part in details if part)
        if excerpt and excerpt not in description:
            summary = f"{summary} | {excerpt}" if summary else excerpt
        if description:
            summary = f"{summary} | {description}" if summary else description

        guid = str(item.get("guid") or "").strip()
        source_url = (
            guid
            if _trusted_host(guid, HimalayasApiScraper.allowed_hosts)
            else "https://himalayas.app/"
        )
        return JobPosting(
            title=title,
            company=company,
            source="Himalayas",
            url=application_link,  # API terms require applicationLink unchanged on the Apply button.
            location=location,
            category="remote",
            summary=summary[:6000],
            job_id=_stable_id("himalayas", guid or application_link),
            source_url=source_url,  # Visible source attribution link, separate from the Apply URL.
            published_at=published_at,
            expires_at=normalize_publication_date(item.get("expiryDate")),
        )

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        """Fetch each configured query fairly, paging only if the result cap needs it.

        Search results can be shorter than a full page before the end, so only an
        empty page terminates that query. Pages are interleaved to prevent the
        first query from consuming the whole source limit before later queries run.
        """
        if not self.enabled or not self.live_scan or not self.queries:
            return [], []

        query_jobs: List[List[JobPosting]] = [[] for _ in self.queries]
        query_seen: List[set[str]] = [set() for _ in self.queries]
        query_pages = [1 for _ in self.queries]
        query_active = [True for _ in self.queries]
        skipped_by_query = [0 for _ in self.queries]
        jobs: List[JobPosting] = []
        errors: List[str] = []
        seen_ids = set()
        positions = [0 for _ in self.queries]
        stale_count = 0
        now = datetime.now(timezone.utc)

        for page_round in range(1, self.max_pages_per_query + 1):
            for index, query in enumerate(self.queries):
                if not query_active[index]:
                    continue
                page_number = query_pages[index]
                try:
                    response = requests.get(
                        self.endpoint,
                        params={"q": query, "page": page_number},
                        headers={**HEADERS, "Accept": "application/json"},
                        timeout=self.timeout,
                    )
                    response.raise_for_status()
                    payload = _response_json(response)
                    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
                        raise ValueError("API yanıtındaki jobs alanı liste değil.")

                    data = payload["jobs"]
                    if not data:
                        query_active[index] = False
                        continue

                    for item in data:
                        if not isinstance(item, dict):
                            skipped_by_query[index] += 1
                            continue
                        expiry = _timestamp(item.get("expiryDate"))
                        if expiry and expiry <= now:
                            skipped_by_query[index] += 1
                            continue
                        if is_stale_publication(item.get("pubDate"), self.max_age_days):
                            stale_count += 1
                            continue
                        job = self._parse_job(item)
                        if job is None:
                            skipped_by_query[index] += 1
                            continue
                        if not job.job_id or job.job_id in query_seen[index]:
                            continue
                        query_seen[index].add(job.job_id)
                        query_jobs[index].append(job)
                except Exception as exc:
                    query_active[index] = False
                    errors.append(f"Himalayas ({query}, sayfa {page_number}): {exc}")

                query_pages[index] += 1

            # Drain the newly collected search pages in round-robin order. The
            # global GUID set removes overlap between search terms.
            progressed = True
            while progressed and len(jobs) < self.limit:
                progressed = False
                for index, candidates in enumerate(query_jobs):
                    if positions[index] >= len(candidates):
                        continue
                    candidate = candidates[positions[index]]
                    positions[index] += 1
                    progressed = True
                    if candidate.job_id not in seen_ids:
                        seen_ids.add(candidate.job_id)
                        jobs.append(candidate)
                    if len(jobs) >= self.limit:
                        break

            if len(jobs) >= self.limit or not any(query_active):
                break

        for query, skipped in zip(self.queries, skipped_by_query):
            if skipped:
                errors.append(
                    f"Himalayas ({query}): {skipped} geçersiz veya süresi dolmuş kayıt atlandı."
                )
        if stale_count:
            errors.append(
                f"Himalayas API: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
            )
        if len(jobs) < self.limit and any(query_active):
            errors.append(
                f"Himalayas: sayfa sınırı ({self.max_pages_per_query}) nedeniyle tarama üst sınırda durduruldu."
            )
        return jobs, errors


class WeWorkRemotelyRssScraper(BaseScraper):
    """We Work Remotely's official public RSS feed for programming jobs."""

    name = "We Work Remotely"
    default_feed = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
    allowed_host = "weworkremotely.com"

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 50,
        feed_url: str = "",
        live_scan: bool = True,
        timeout: int = 20,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 50, maximum=100)
        self.feed_url = str(feed_url or self.default_feed).strip()
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))
        self.max_age_days = normalize_max_age_days(max_age_days)

    @staticmethod
    def _item_text(item: ET.Element, tag: str) -> str:
        element = item.find(tag)
        if element is None or element.text is None:
            return ""
        return element.text.strip()

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        if not _trusted_host(self.feed_url, {self.allowed_host}):
            return [], ["We Work Remotely RSS: Güvenilmeyen feed adresi."]

        jobs: List[JobPosting] = []
        errors: List[str] = []
        seen_ids = set()
        stale_count = 0
        now = datetime.now(timezone.utc)
        try:
            response = requests.get(
                self.feed_url,
                headers={**HEADERS, "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8"},
                timeout=self.timeout,
            )
            response.raise_for_status()
            content = getattr(response, "content", None)
            if not isinstance(content, (bytes, bytearray)):
                content = str(getattr(response, "text", "")).encode("utf-8")
            root = ET.fromstring(bytes(content))
            items = root.findall(".//item")
            if not items:
                # An empty, well-formed RSS feed is valid.
                channel = root.find("channel")
                if channel is None and root.tag.lower() not in {"rss", "rdf:rdf"}:
                    raise ValueError("Yanıt RSS 2.0/XML belgesi değil.")

            skipped = 0
            for item in items:
                raw_title = self._item_text(item, "title")
                company, separator, title = raw_title.partition(": ")
                link = self._item_text(item, "link")
                guid = self._item_text(item, "guid") or link
                if not separator or not company.strip() or not title.strip():
                    skipped += 1
                    continue
                if not _trusted_host(link, {self.allowed_host}) or not urlparse(link).path.startswith("/remote-jobs/"):
                    skipped += 1
                    continue

                expiry = _timestamp(self._item_text(item, "expires_at"))
                if expiry and expiry <= now:
                    skipped += 1
                    continue
                if not _trusted_host(guid, {self.allowed_host}):
                    guid = link
                job_id = _stable_id("wwr", guid)
                if not job_id or job_id in seen_ids:
                    continue

                published = _timestamp(self._item_text(item, "pubDate"))
                if published and is_stale_publication(published, self.max_age_days):
                    stale_count += 1
                    continue
                published_at = published.isoformat(timespec="seconds") if published else ""
                region = self._item_text(item, "region")
                country = self._item_text(item, "country")
                state = self._item_text(item, "state")
                skills = self._item_text(item, "skills")
                category = self._item_text(item, "category")
                employment = self._item_text(item, "type")
                description = _html_text(self._item_text(item, "description"), max_length=5000)
                location = country or region or "Remote (konum koşulunu doğrula)"
                details = [
                    f"Yayın: {published.date().isoformat()}" if published else "",
                    f"Bölge: {region}" if region and country else "",
                    f"Eyalet: {state}" if state else "",
                    category,
                    f"Beceriler: {skills}" if skills else "",
                    f"Çalışma türü: {employment}" if employment else "",
                ]
                summary = " | ".join(part for part in details if part)
                if description:
                    summary = f"{summary} | {description}" if summary else description

                jobs.append(
                    JobPosting(
                        title=title.strip(),
                        company=company.strip(),
                        source="We Work Remotely",
                        url=link,
                        location=location,
                        category="remote",
                        summary=summary[:6000],
                        job_id=job_id,
                        published_at=published_at,
                        expires_at=normalize_publication_date(expiry),
                    )
                )
                seen_ids.add(job_id)
                if len(jobs) >= self.limit:
                    break

            if skipped:
                errors.append(f"We Work Remotely RSS: {skipped} geçersiz veya süresi dolmuş kayıt atlandı.")
            if stale_count:
                errors.append(
                    f"We Work Remotely RSS: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
                )
        except Exception as exc:
            errors.append(f"We Work Remotely RSS: {exc}")
        return jobs, errors


class ArbeitnowApiScraper(BaseScraper):
    """Arbeitnow's no-key job API; defaults to explicitly remote listings only."""

    name = "Arbeitnow API"
    endpoint = "https://www.arbeitnow.com/api/job-board-api"
    allowed_hosts = {"arbeitnow.com", "www.arbeitnow.com"}

    def __init__(
        self,
        enabled: bool = True,
        limit: int = 50,
        remote_only: bool = True,
        live_scan: bool = True,
        timeout: int = 20,
        max_pages: int = 5,
        max_age_days: int = 60,
    ) -> None:
        self.enabled = enabled
        self.limit = _bounded_limit(limit, 50)
        self.remote_only = bool(remote_only)
        self.live_scan = live_scan
        self.timeout = max(5, min(int(timeout), 30))
        self.max_pages = max(1, min(int(max_pages), 10))
        self.max_age_days = normalize_max_age_days(max_age_days)

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        if not self.enabled or not self.live_scan:
            return [], []
        jobs: List[JobPosting] = []
        errors: List[str] = []
        seen_ids = set()
        skipped = 0
        stale_count = 0
        now = datetime.now(timezone.utc)
        request_url = self.endpoint
        request_params: Optional[Dict[str, Any]] = {"page": 1}
        visited_pages = set()
        reached_end = False

        for page_number in range(1, self.max_pages + 1):
            if request_url in visited_pages:
                errors.append("Arbeitnow API: Sayfalama bağlantısı döngüye girdi; tarama durduruldu.")
                break
            visited_pages.add(request_url)

            # The API supplies absolute next links. Validate every one before
            # following it so a malformed response cannot redirect the scraper
            # to an unrelated host or an unexpected API endpoint.
            if not _trusted_host(request_url, self.allowed_hosts):
                errors.append("Arbeitnow API: Güvenilmeyen sayfalama adresi; tarama durduruldu.")
                break
            try:
                parsed_request = urlparse(request_url)
                if parsed_request.path != "/api/job-board-api":
                    errors.append("Arbeitnow API: Beklenmeyen sayfalama yolu; tarama durduruldu.")
                    break

                response = requests.get(
                    request_url,
                    params=request_params,
                    headers=HEADERS,
                    timeout=self.timeout,
                )
                response.raise_for_status()
                payload = _response_json(response)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("API yanıtındaki data alanı liste değil.")

                for item in payload["data"]:
                    if not isinstance(item, dict):
                        skipped += 1
                        continue
                    is_remote = _as_bool(item.get("remote"))
                    if self.remote_only and is_remote is not True:
                        skipped += 1
                        continue
                    title = str(item.get("title") or "").strip()
                    company = str(item.get("company_name") or "").strip()
                    url = str(item.get("url") or "").strip()
                    if (
                        not title or not company
                        or not _trusted_host(url, self.allowed_hosts)
                        or not urlparse(url).path.startswith("/jobs/companies/")
                    ):
                        skipped += 1
                        continue
                    created = _timestamp(item.get("created_at"))
                    if created and is_stale_publication(created, self.max_age_days):
                        stale_count += 1
                        continue
                    published_at = created.isoformat(timespec="seconds") if created else ""
                    slug = str(item.get("slug") or "").strip()
                    job_id = _stable_id("arbeitnow", slug or url)
                    if not job_id or job_id in seen_ids:
                        continue

                    location = str(item.get("location") or "").strip()
                    if not location:
                        location = "Remote (konum koşulunu doğrula)" if is_remote else "Belirtilmemiş"
                    tags = _join_value(item.get("tags"))
                    job_types = _join_value(item.get("job_types"))
                    description = _html_text(item.get("description"), max_length=5000)
                    details = [
                        f"Yayın: {created.date().isoformat()}" if created else "",
                        tags,
                        job_types,
                        "Uzaktan çalışma olarak işaretlenmiş" if is_remote else "",
                    ]
                    summary = " | ".join(part for part in details if part)
                    if description:
                        summary = f"{summary} | {description}" if summary else description

                    jobs.append(
                        JobPosting(
                            title=title,
                            company=company,
                            source="Arbeitnow",
                            url=url,
                            location=location,
                            category="remote" if is_remote else "genel",
                            summary=summary[:6000],
                            job_id=job_id,
                            published_at=published_at,
                        )
                    )
                    seen_ids.add(job_id)
                    if len(jobs) >= self.limit:
                        break

                if len(jobs) >= self.limit:
                    reached_end = True
                    break

                links = payload.get("links")
                next_url = links.get("next") if isinstance(links, dict) else None
                if not next_url:
                    reached_end = True
                    break
                if not _trusted_host(next_url, self.allowed_hosts):
                    errors.append("Arbeitnow API: API güvenilmeyen bir sonraki sayfa bağlantısı döndürdü.")
                    reached_end = True
                    break
                next_path = urlparse(str(next_url)).path
                if next_path != "/api/job-board-api":
                    errors.append("Arbeitnow API: API beklenmeyen bir sonraki sayfa yolu döndürdü.")
                    reached_end = True
                    break
                request_url = str(next_url)
                request_params = None
            except Exception as exc:
                errors.append(f"Arbeitnow API (sayfa {page_number}): {exc}")
                break

        if skipped:
            errors.append(f"Arbeitnow API: {skipped} kayıt filtre veya veri doğrulamasından geçemedi.")
        if stale_count:
            errors.append(
                f"Arbeitnow API: {stale_count} ilan {self.max_age_days} günlük yayın tarihi sınırını aştığı için atlandı."
            )
        if not reached_end and len(jobs) < self.limit and len(visited_pages) >= self.max_pages:
            errors.append(
                f"Arbeitnow API: sayfa sınırına ({self.max_pages}) ulaşıldı; daha fazla kayıt olabilir."
            )
        return jobs, errors
