from abc import ABC, abstractmethod
from typing import List, Tuple
from ..models import JobPosting


class BaseScraper(ABC):
    name: str = "base"

    @abstractmethod
    def fetch(self) -> Tuple[List[JobPosting], List[str]]:
        """(bulunan_ilanlar, hata_mesajlari) döndürür."""
        raise NotImplementedError
