from typing import Dict, List, Tuple
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from .base import BaseScraper
from ..models import JobPosting

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IsBulucuRadari/1.0; +https://github.com/)",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}


class DefenseCompanyScraper(BaseScraper):
    """ASELSAN, HAVELSAN, ROKETSAN, Baykar gibi savunma sanayi kariyer sayfalarını tarar."""

    def __init__(self, companies: List[Dict], live_scan: bool = True, timeout: int = 12) -> None:
        self.companies = [c for c in companies if c.get("enabled", True)]
        self.live_scan = live_scan
        self.timeout = timeout

    def _parse_generic(self, company: Dict, html: str) -> List[JobPosting]:
        soup = BeautifulSoup(html, "html.parser")
        jobs: List[JobPosting] = []
        seen_urls = set()

        keywords = (
            "mühendis", "uzman", "yazılım", "staj", "teknisyen", "tekniker",
            "geliştirici", "engineer", "developer", "analyst", "kariyer", "başvur",
            "pozisyon", "ilan", "job", "operatör",
        )
        for a in soup.find_all("a", href=True):
            text = " ".join(a.get_text(" ", strip=True).split())
            if len(text) < 8 or len(text) > 140:
                continue
            low = text.lower()
            href = urljoin(company["url"], a["href"])
            if not href.startswith("http") or href in seen_urls:
                continue
            if any(k in low for k in keywords) or "/job" in href.lower() or "pozisyon" in href.lower():
                seen_urls.add(href)
                jobs.append(
                    JobPosting(
                        title=text,
                        company=company["name"],
                        source=company["name"],
                        url=href,
                        location="Türkiye",
                        category="savunma",
                        summary=f"{company['name']} resmi kariyer sayfasından algılanan bağlantı.",
                    )
                )
            if len(jobs) >= 20:
                break
        return jobs

    def _parse_baykar(self, company: Dict, html: str) -> List[JobPosting]:
        soup = BeautifulSoup(html, "html.parser")
        jobs: List[JobPosting] = []
        seen = set()
        for card in soup.find_all("a", href=True):
            href = urljoin(company["url"], card["href"])
            text = " ".join(card.get_text(" ", strip=True).split())
            if "open-positions" in href or "position" in href.lower():
                if len(text) >= 6 and href not in seen:
                    seen.add(href)
                    jobs.append(
                        JobPosting(
                            title=text[:120],
                            company="Baykar",
                            source="Baykar Kariyer",
                            url=href,
                            location="İstanbul / Türkiye",
                            category="savunma",
                            summary="Baykar resmi açık pozisyonlar sayfası.",
                        )
                    )
            if len(jobs) >= 30:
                break
        if not jobs:
            return self._parse_generic(company, html)
        return jobs

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        results: List[JobPosting] = []
        errors: List[str] = []

        for company in self.companies:
            # Her şirket için en azından doğrudan resmi kariyer portalı takibi garanti edilir
            fallback = JobPosting(
                title=f"{company['name']} Açık Pozisyonlar Portalı",
                company=company["name"],
                source=company["name"],
                url=company["url"],
                location="Türkiye",
                category="savunma",
                summary=f"{company['name']} resmi kariyer sayfasını doğrudan açıp başvurabilirsiniz.",
            )

            if not self.live_scan:
                results.append(fallback)
                continue

            try:
                resp = requests.get(company["url"], headers=HEADERS, timeout=self.timeout)
                resp.raise_for_status()
                if company.get("parser") == "baykar":
                    parsed = self._parse_baykar(company, resp.text)
                else:
                    parsed = self._parse_generic(company, resp.text)
                if parsed:
                    results.extend(parsed)
                else:
                    results.append(fallback)
            except Exception as exc:
                errors.append(f"{company['name']}: {exc}")
                results.append(fallback)

        return results, errors
