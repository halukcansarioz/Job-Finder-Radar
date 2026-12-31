"""Conservative public-URL availability checks for job listings.

Every DNS answer is validated and the HTTP connection is pinned to one of the
validated public IP addresses. Redirects are validated independently. This
prevents a DNS change between validation and connection from reaching private
or local network resources.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import ipaddress
import socket
from typing import Callable, Dict, Sequence
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3 import HTTPConnectionPool, HTTPSConnectionPool


HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IsBulucuRadari/1.0; +https://github.com/halukcansarioz/Job-Finder-Radar)",
    "Accept": "text/html,application/xhtml+xml",
}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
NOT_FOUND_STATUSES = {404, 410}
MAX_REDIRECTS = 5
MAX_URL_LENGTH = 2048


class UnsafeJobUrl(ValueError):
    """Raised when a URL is not a public HTTP(S) destination."""


@dataclass(frozen=True)
class ResolvedJobUrl:
    """A validated URL plus the exact public IP used for the connection."""

    url: str
    scheme: str
    host: str
    port: int
    address: str
    host_header: str


def _resolve_public_url(raw_url: str) -> ResolvedJobUrl:
    """Validate a URL and resolve it once to a public IP address.

    All DNS answers must be globally routable. The returned address is then
    used by _PinnedIPAdapter, so the HTTP client does not resolve the hostname
    again after validation.
    """
    value = str(raw_url or "").strip()
    if not value or len(value) > MAX_URL_LENGTH:
        raise UnsafeJobUrl("invalid_url")

    try:
        parsed = urlsplit(value)
        explicit_port = parsed.port
    except ValueError as exc:
        raise UnsafeJobUrl("invalid_url") from exc

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise UnsafeJobUrl("unsupported_scheme")
    if not parsed.hostname or parsed.username or parsed.password:
        raise UnsafeJobUrl("invalid_host")

    default_port = 443 if scheme == "https" else 80
    if explicit_port is not None and explicit_port != default_port:
        raise UnsafeJobUrl("unsupported_port")
    port = default_port

    try:
        host = parsed.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise UnsafeJobUrl("invalid_host") from exc

    if (
        host in {"localhost", "localhost.localdomain"}
        or host.endswith(".localhost")
        or host.endswith(".local")
    ):
        raise UnsafeJobUrl("local_host")

    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            records = socket.getaddrinfo(
                host,
                port,
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise ConnectionError("dns_lookup_failed") from exc

        addresses = []
        for record in records:
            try:
                raw_address = record[4][0].split("%", 1)[0]
                address = ipaddress.ip_address(raw_address)
            except (IndexError, TypeError, ValueError):
                continue
            if address not in addresses:
                addresses.append(address)

    if not addresses:
        raise ConnectionError("dns_lookup_failed")
    if any(not address.is_global for address in addresses):
        raise UnsafeJobUrl("non_public_address")

    address = addresses[0].compressed
    host_for_header = f"[{host}]" if ":" in host else host
    host_header = host_for_header
    if explicit_port is not None:
        host_header = f"{host_for_header}:{explicit_port}"

    return ResolvedJobUrl(
        url=parsed.geturl(),
        scheme=scheme,
        host=host,
        port=port,
        address=address,
        host_header=host_header,
    )


class _PinnedIPAdapter(HTTPAdapter):
    """Requests adapter that connects only to the already-validated IP."""

    def __init__(self, target: ResolvedJobUrl) -> None:
        super().__init__(max_retries=0)
        self.target = target
        self._pinned_pool = None

    def _validate_request(self, url: str) -> None:
        try:
            parsed = urlsplit(url)
            host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
            port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        except (AttributeError, UnicodeError, ValueError) as exc:
            raise requests.exceptions.InvalidURL("invalid request URL") from exc

        if (
            parsed.scheme.lower() != self.target.scheme
            or host != self.target.host
            or port != self.target.port
        ):
            raise requests.exceptions.InvalidURL("request URL differs from validated destination")

    def _pool(self, url: str):
        self._validate_request(url)
        if self._pinned_pool is None:
            if self.target.scheme == "https":
                self._pinned_pool = HTTPSConnectionPool(
                    host=self.target.address,
                    port=self.target.port,
                    assert_hostname=self.target.host,
                    server_hostname=self.target.host,
                    maxsize=1,
                    block=True,
                )
            else:
                self._pinned_pool = HTTPConnectionPool(
                    host=self.target.address,
                    port=self.target.port,
                    maxsize=1,
                    block=True,
                )
        return self._pinned_pool

    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):
        # Environment and explicit proxy settings are intentionally not used:
        # a proxy would resolve/connect to the destination outside our pinning.
        if proxies and any(proxies.values()):
            raise requests.exceptions.InvalidProxyURL("proxies are disabled for URL verification")
        return self._pool(request.url)

    def get_connection(self, url, proxies=None):
        # Compatibility with Requests versions before 2.32.2.
        if proxies and any(proxies.values()):
            raise requests.exceptions.InvalidProxyURL("proxies are disabled for URL verification")
        return self._pool(url)

    def close(self) -> None:
        if self._pinned_pool is not None:
            self._pinned_pool.close()
            self._pinned_pool = None
        super().close()


def _request_target(target: ResolvedJobUrl, timeout: float) -> tuple[int, str]:
    """Perform HEAD, falling back to a streamed GET, against the pinned IP."""
    with requests.Session() as session:
        # Ignore HTTP_PROXY/HTTPS_PROXY/ALL_PROXY and netrc environment settings.
        session.trust_env = False
        adapter = _PinnedIPAdapter(target)
        session.mount(target.scheme + "://", adapter)
        headers = dict(HEADERS)
        headers["Host"] = target.host_header

        response = session.head(
            target.url,
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
        )
        if response.status_code in {405, 501}:
            response.close()
            response = session.get(
                target.url,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )

        try:
            return int(response.status_code), str(response.headers.get("Location", ""))
        finally:
            response.close()


def check_job_url(url: str, timeout: float = 8.0) -> Dict:
    """Check a public URL without downloading its body or trusting redirects."""
    current_url = url
    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            target = _resolve_public_url(current_url)
            status, location = _request_target(target, timeout)

            if status in REDIRECT_STATUSES and location:
                if redirect_count >= MAX_REDIRECTS:
                    return {
                        "availability": "unknown",
                        "http_status": status,
                        "reason": "too_many_redirects",
                    }
                current_url = urljoin(target.url, location)
                # The next loop resolves and validates the redirect destination
                # independently before opening a new pinned connection.
                continue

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
