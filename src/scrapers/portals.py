from typing import Dict, List, Tuple
from urllib.parse import quote_plus
from .base import BaseScraper
from ..models import JobPosting


class PlatformWatchlistGenerator(BaseScraper):
    """LinkedIn, Kariyer.net, Indeed, Youthall için hızlı tek tık arama ve başvuru bağlantıları üretir."""

    name = "Platform Watchlist"

    def __init__(self, watchlists: List[Dict], keywords: List[str]) -> None:
        self.watchlists = watchlists
        self.keywords = keywords[:5]  # E-postayı kalabalıklaştırmamak için ilk 5 ana kelime

    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        jobs: List[JobPosting] = []
        for platform in self.watchlists:
            for kw in self.keywords:
                url = platform["query_template"].format(keyword=quote_plus(kw))
                jobs.append(
                    JobPosting(
                        title=f"{platform['name']} - '{kw}' İlanları",
                        company=platform["name"],
                        source=platform["name"],
                        url=url,
                        location="Türkiye / Uzaktan",
                        category="platform",
                        listing_type="search_link",
                        summary=f"{platform['name']} üzerinde '{kw}' anahtar kelimesi ile güncel ilanları aç.",
                    )
                )
        return jobs, []
