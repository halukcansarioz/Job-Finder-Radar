from typing import List, Tuple
import requests
from .base import BaseScraper
from ..models import JobPosting


class RemotiveApiScraper(BaseScraper):
    name = "Remotive API"

    def __init__(self, enabled: bool = True, limit: int = 20, live_scan: bool = True) -> None:
        self.enabled = enabled
        self.limit = limit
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
                timeout=12,
            )
            resp.raise_for_status()
            data = resp.json().get("jobs", [])[: self.limit]
            for item in data:
                jobs.append(
                    JobPosting(
                        title=item.get("title", "Pozisyon"),
                        company=item.get("company_name", "Remotive"),
                        source="Remotive",
                        url=item.get("url", ""),
                        location=item.get("candidate_required_location", "Remote"),
                        category="remote",
                        summary=f"Yayın: {item.get('publication_date', '')[:10]} | Kategori: {item.get('category', '')}",
                    )
                )
        except Exception as exc:
            errors.append(f"Remotive API: {exc}")
        return jobs, errors
