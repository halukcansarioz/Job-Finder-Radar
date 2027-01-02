from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib


@dataclass
class JobPosting:
    title: str
    company: str
    source: str
    url: str
    location: str = "Belirtilmemiş"
    category: str = "genel"
    summary: str = ""
    score: int = 0
    status: str = "yeni"
    discovered_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    job_id: str = ""
    listing_type: str = "job"
    source_url: str = ""
    published_at: str = ""
    expires_at: str = ""

    def __post_init__(self) -> None:
        if not self.job_id:
            raw = f"{self.company.strip().lower()}|{self.title.strip().lower()}|{self.url.strip()}"
            self.job_id = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
