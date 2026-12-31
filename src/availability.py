"""Conservative public-URL availability checks for job listings.

Only repeated 404/410 responses mark a listing as closed. Network failures,
rate limits, access denials and server errors never become a closed verdict.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import ipaddress
import socket
from typing import Callable, Dict, Iterable
from urllib.parse import urljoin, urlsplit

import requests


HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IsBulucuRadari/1.0; +https://github.com/halukcansarioz/is-bulucu)",
    "Accept": "text/html,application/xhtml+xml",
}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
NOT_FOUND_STATUSES = {404, 410}
MAX_REDIRECTS = 5
ALLOWED_PORTS = {None, 80, 443}


class UnsafeJobUrl(ValueError):
    """Raised when a URL is not a public HTTP(S) destination."""


def _validate_public_url(raw_url: str) -> str:
    """Validate scheme, port and resolved addresses before making a request."""
    try:
        parsed = urlsplit(str(raw_url or "").strip())
        port = parsed.port
    except ValueError as exc:
        raise UnsafeJobUrl("invalid_url") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeJobUrl("unsupported_scheme")
    if not parsed.hostname or parsed.username or parsed.password:
        raise UnsafeJobUrl("invalid_host")
    if port not in ALLOWED_PORTS:
        raise UnsafeJobUrl("unsupported_port")

    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise UnsafeJobUrl("local_host")

    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            records = socket.getaddrinfo(host, port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ConnectionError("dns_lookup_failed") from exc
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError:
                continue

    if not addresses:
        raise ConnectionError("dns_lookup_failed")
    if any(not address.is_global for address in addresses):
        raise UnsafeJobUrl("non_public_address")

    return parsed.geturl()


def check_job_url(url: str, timeout: float = 8.0) -> Dict:
    """Check a URL without downloading its body or trusting automatic redirects."""
    current_url = url
    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            current_url = _validate_public_url(current_url)
            response = requests.head(
                current_url,
                headers=HEADERS,
                timeout=timeout,
                allow_redirects=False,
            )

            # Some application portals do not implement HEAD. Retry with a
            # streamed GET so the response body is never downloaded in full.
            if response.status_code in {405, 501}:
                response.close()
                response = requests.get(
                    current_url,
                    headers=HEADERS,
                    timeout=timeout,
                    allow_redirects=False,
                    stream=True,
                )

            status = int(response.status_code)
            location = response.headers.get("Location", "")
            if status in REDIRECT_STATUSES and location:
                response.close()
                if redirect_count >= MAX_REDIRECTS:
                    return {"availability": "unknown", "http_status": status, "reason": "too_many_redirects"}
                current_url = urljoin(current_url, location)
                continue

            response.close()
            if 200 <= status < 400:
                return {"availability": "active", "http_status": status, "reason": ""}
            if status in NOT_FOUND_STATUSES:
                return {"availability": "not_found", "http_status": status, "reason": ""}
            # 401/403/429/5xx and other statuses do not prove a job is closed.
            return {"availability": "unknown", "http_status": status, "reason": "http_status"}
    except UnsafeJobUrl as exc:
        return {"availability": "unknown", "http_status": None, "reason": str(exc)}
    except (requests.Timeout, requests.ConnectionError, TimeoutError, ConnectionError, socket.gaierror):
        return {"availability": "unreachable", "http_status": None, "reason": "network_error"}
    except requests.RequestException:
        return {"availability": "unknown", "http_status": None, "reason": "request_error"}

    return {"availability": "unknown", "http_status": None, "reason": "unknown"}


def verify_job_availability(
    storage,
    limit: int = 15,
    timeout: float = 8.0,
    max_workers: int = 5,
    checker: Callable[[str, float], Dict] = check_job_url,
) -> Dict[str, int]:
    """Verify the oldest due listings and persist aggregate-safe results."""
    safe_limit = max(1, min(int(limit), 100))
    safe_workers = max(1, min(int(max_workers), 8))
    safe_timeout = max(1.0, min(float(timeout), 20.0))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    jobs = storage.list_jobs_needing_availability_check(
        limit=safe_limit,
        checked_before=cutoff.isoformat(),
    )

    summary = {
        "checked": 0,
        "active": 0,
        "suspected_closed": 0,
        "closed": 0,
        "unreachable": 0,
        "unknown": 0,
    }
    if not jobs:
        return summary

    with ThreadPoolExecutor(max_workers=safe_workers) as executor:
        future_jobs = {
            executor.submit(checker, job.get("url", ""), safe_timeout): job
            for job in jobs
        }
        for future in as_completed(future_jobs):
            job = future_jobs[future]
            try:
                result = future.result()
            except Exception:
                result = {"availability": "unknown", "http_status": None, "reason": "checker_error"}
            final_status = storage.record_availability_check(job["job_id"], result)
            summary["checked"] += 1
            summary[final_status if final_status in summary else "unknown"] += 1

    return summary
