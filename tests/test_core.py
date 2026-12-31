from pathlib import Path
from src.matcher import score_job
from src.models import JobPosting
from src.storage import JobStorage


def test_score_job_prefers_defense_and_keywords():
    cfg = {
        "keywords": ["yazılım", "python"],
        "exclude_keywords": ["şoför"],
        "preferred_locations": ["Ankara", "Kocaeli"],
    }
    job = JobPosting(
        title="Gömülü Yazılım Mühendisi",
        company="ASELSAN",
        source="ASELSAN",
        url="https://www.aselsan.com/tr/kariyer",
        location="Ankara",
        category="savunma",
    )
    assert score_job(job, cfg) >= 60


def test_score_job_excludes():
    cfg = {"keywords": ["mühendis"], "exclude_keywords": ["şoför"], "preferred_locations": []}
    job = JobPosting(title="Şoför", company="X", source="X", url="https://example.com")
    assert score_job(job, cfg) == 0


def test_storage_deduplication_and_status(tmp_path: Path):
    storage = JobStorage(tmp_path / "test.db")
    j = JobPosting(
        title="Python Geliştirici",
        company="HAVELSAN",
        source="HAVELSAN",
        url="https://www.havelsan.com/tr/alim-sureci",
        score=80,
        category="savunma",
    )
    first = storage.upsert_jobs([j])
    second = storage.upsert_jobs([j])
    assert len(first) == 1
    assert len(second) == 0

    ok, _ = storage.update_status(j.job_id, "basvuruldu", "Kariyer sayfasından başvuruldu")
    assert ok is True
    listed = storage.list_jobs(status="basvuruldu")
    assert len(listed) == 1
    assert listed[0]["notes"] == "Kariyer sayfasından başvuruldu"
