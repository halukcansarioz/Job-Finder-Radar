import re
from typing import Dict, List, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .base import BaseScraper
from ..models import JobPosting

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IsBulucuRadari/1.0; +https://github.com/halukcansarioz/is-bulucu)",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}
GENERIC_TEXTS = {"", "başvur", "basvur", "detay", "incele", "devamı", "detaylı bilgi"}


class DefenseCompanyScraper(BaseScraper):
    """Kariyer sayfalarında, config.yaml'daki link_pattern'e uyan bağlantıları ilan sayar.

    link_pattern tanımlı olmayan şirketler (sayfası JavaScript ile açılanlar) taranamaz;
    e-postanın altında doğrudan bağlantı olarak listelenir.
    """

    def __init__(self, companies: List[Dict], live_scan: bool = True, timeout: int = 20) -> None:
        self.companies = [c for c in companies if c.get("enabled", True)]
        self.live_scan = live_scan
        self.timeout = timeout

    @staticmethod
    def _title(anchor, href: str) -> str:
        text = " ".join(anchor.get_text(" ", strip=True).split())
        if text.lower() not in GENERIC_TEXTS:
            return text[:140]
        # Bağlantı yazısı "Başvur" ise pozisyon adını URL'den çıkar
        slug = urlparse(href).path.rstrip("/").split("/")[-1]
        return slug.replace("-", " ").title()

    def parse(self, company: Dict, html: str) -> List[JobPosting]:
        soup = BeautifulSoup(html, "html.parser")
        pattern = re.compile(company["link_pattern"])
        jobs: Dict[str, JobPosting] = {}
        for a in soup.find_all("a", href=True):
            href = urljoin(company["url"], a["href"])
            if href in jobs or not href.startswith("http") or not pattern.search(href):
                continue
            jobs[href] = JobPosting(
                title=self._title(a, href),
                company=company["name"],
                source=f"{company['name']} Kariyer",
                url=href,
                location=company.get("location", "Türkiye"),
                category="savunma" if company.get("sector") == "Savunma" else "sirket",
            )
        return list(jobs.values())

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        results: List[JobPosting] = []
        errors: List[str] = []
        if not self.live_scan:
            return results, errors

        for company in self.companies:
            if not company.get("link_pattern"):
                continue
            try:
                resp = requests.get(company["url"], headers=HEADERS, timeout=self.timeout)
                resp.raise_for_status()
                parsed = self.parse(company, resp.text)
                if not parsed:
                    errors.append(f"{company['name']}: sayfada ilan bulunamadı (site yapısı değişmiş olabilir)")
                results.extend(parsed)
            except Exception as exc:
                errors.append(f"{company['name']}: {exc}")
        return results, errors
