import xml.etree.ElementTree as ET
from typing import List, Tuple

import requests

from .base import BaseScraper
from ..models import JobPosting

RSS_URL = "https://news.google.com/rss/search"


class NewsAlertScraper(BaseScraper):
    """Kariyer sayfası taranamayan şirketlerin alım duyurularını Google Haberler RSS'inden izler."""

    def __init__(self, companies: List[str], per_company: int = 3, live_scan: bool = True) -> None:
        self.companies = companies
        self.per_company = per_company
        self.live_scan = live_scan

    def parse(self, company: str, xml_text: str) -> List[JobPosting]:
        jobs: List[JobPosting] = []
        for item in ET.fromstring(xml_text).iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            # Şirket adı başlıkta geçmeyen haberleri alma
            if not link or company.lower() not in title.lower():
                continue
            jobs.append(
                JobPosting(
                    title=title,
                    company=company,
                    source="Alım haberi",
                    url=link,
                    location="Türkiye",
                    category="duyuru",
                )
            )
            if len(jobs) >= self.per_company:
                break
        return jobs

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        jobs: List[JobPosting] = []
        errors: List[str] = []
        if not self.live_scan:
            return jobs, errors
        for company in self.companies:
            try:
                resp = requests.get(
                    RSS_URL,
                    params={"q": f'"{company}" (iş ilanı OR "personel alımı" OR staj) when:7d',
                            "hl": "tr", "gl": "TR", "ceid": "TR:tr"},
                    timeout=20,
                )
                resp.raise_for_status()
                jobs.extend(self.parse(company, resp.text))
            except Exception as exc:
                errors.append(f"{company} haber araması: {exc}")
        return jobs, errors
