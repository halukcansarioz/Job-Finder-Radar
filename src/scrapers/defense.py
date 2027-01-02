from typing import Dict, List, Tuple
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from .base import BaseScraper
from ..matcher import tr_lower
from ..models import JobPosting

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IsBulucuRadari/1.0; +https://github.com/)",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}

NOISE_PHRASES = (
    "dergi", "dergisi", "fuar", "fuarları", "kariyer ve yaşam", "yaşam",
    "başvuru sürecimiz", "alım süreci", "açık pozisyonlar", "open positions",
    "iş başvurusu", "hakkımızda", "iletişim", "politikamız", "kvkk",
    "çerez", "gizlilik", "haberler", "blog", "sıkça sorulan", "sss",
)


def _clean_soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["nav", "footer", "header", "script", "style", "aside", "noscript"]):
        tag.decompose()
    return soup


def _is_noise_link(text: str) -> bool:
    low = tr_lower(text).strip()
    if len(low) < 8 or len(low) > 140:
        return True
    return any(phrase in low for phrase in NOISE_PHRASES)


class DefenseCompanyScraper(BaseScraper):
    name = "Şirket kariyer sayfaları"

    """ASELSAN, HAVELSAN, ROKETSAN, Baykar gibi savunma sanayi kariyer sayfalarını tarar."""

    def __init__(self, companies: List[Dict], live_scan: bool = True, timeout: int = 12) -> None:
        self.companies = [c for c in companies if c.get("enabled", True)]
        self.live_scan = live_scan
        self.timeout = timeout

    @staticmethod
    def _category(company: Dict) -> str:
        """Return the explicitly configured employer sector; unknown sources are general."""
        return "savunma" if str(company.get("category", "genel")).strip().lower() == "savunma" else "genel"

    def _parse_generic(self, company: Dict, html: str) -> List[JobPosting]:
        soup = _clean_soup(html)
        jobs: List[JobPosting] = []
        seen_urls = set()
        seen_titles = set()

        keywords = (
            "mühendis", "uzman", "yazılım", "staj", "teknisyen", "tekniker",
            "geliştirici", "engineer", "developer", "analyst", "kariyer", "başvur",
            "pozisyon", "ilan", "job", "operatör",
        )
        for a in soup.find_all("a", href=True):
            text = " ".join(a.get_text(" ", strip=True).split())
            low = tr_lower(text)
            norm_title = " ".join(low.split())
            portal_labels = {"all positions", "open positions", "tüm pozisyonlar", "açık pozisyonlar"}
            is_portal_label = norm_title in portal_labels
            if _is_noise_link(text) and not is_portal_label:
                continue
            href = urljoin(company["url"], a["href"])
            parsed_url = urlparse(href)
            path_parts = [part for part in parsed_url.path.split("/") if part]
            is_ats_board_root = (
                parsed_url.hostname in {"jobs.lever.co", "jobs.eu.lever.co"}
                and len(path_parts) <= 1
            )
            is_portal = is_portal_label or is_ats_board_root
            if not href.startswith("http") or href in seen_urls or norm_title in seen_titles:
                continue
            if is_portal or any(k in low for k in keywords) or "/job" in href.lower() or "pozisyon" in href.lower():
                seen_urls.add(href)
                seen_titles.add(norm_title)
                jobs.append(
                    JobPosting(
                        title=text,
                        company=company["name"],
                        source=company["name"],
                        url=href,
                        location="Türkiye",
                        category="portal" if is_portal else self._category(company),
                        listing_type="career_portal" if is_portal else "job",
                        summary=f"{company['name']} resmi kariyer sayfasından algılanan bağlantı.",
                    )
                )
            if len(jobs) >= 20:
                break
        return jobs

    def _parse_baykar(self, company: Dict, html: str) -> List[JobPosting]:
        soup = _clean_soup(html)
        jobs: List[JobPosting] = []
        seen_urls = set()
        seen_titles = set()
        for card in soup.find_all("a", href=True):
            href = urljoin(company["url"], card["href"])
            text = " ".join(card.get_text(" ", strip=True).split())
            if not href.startswith("http") or _is_noise_link(text):
                continue
            if "open-positions" in href or "position" in href.lower():
                norm_title = tr_lower(text[:120])
                if href not in seen_urls and norm_title not in seen_titles:
                    seen_urls.add(href)
                    seen_titles.add(norm_title)
                    jobs.append(
                        JobPosting(
                            title=text[:120],
                            company="Baykar",
                            source="Baykar Kariyer",
                            url=href,
                            location="İstanbul / Türkiye",
                            category=self._category(company),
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
                category="portal",
                listing_type="career_portal",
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
