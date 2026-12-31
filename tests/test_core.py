from pathlib import Path
from src.matcher import score_job
from src.models import JobPosting
from src.scrapers.defense import DefenseCompanyScraper
from src.scrapers.news import NewsAlertScraper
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


def test_short_keyword_needs_whole_word():
    cfg = {"keywords": ["ai"]}
    assert score_job(JobPosting(title="Daire Sorumlusu", company="X", source="X", url="u"), cfg) == 0
    assert score_job(JobPosting(title="AI Engineer", company="X", source="X", url="u"), cfg) == 20


def test_company_parser_only_takes_matching_links():
    company = {"name": "Baykar", "url": "https://kariyer.baykartech.com/tr/open-positions/",
               "link_pattern": "/acik-pozisyonlar/detay/"}
    html = """<a href="/tr/open-positions/">BAYKAR</a>
    <a href="/tr/acik-pozisyonlar/detay/arka-uc-yazilim-uzmani">Başvur</a>"""
    jobs = DefenseCompanyScraper([company]).parse(company, html)
    assert [j.title for j in jobs] == ["Arka Uc Yazilim Uzmani"]


def test_news_parser_requires_company_in_title():
    xml = """<rss><channel>
    <item><title>ASELSAN personel alımı</title><link>https://example.com/1</link></item>
    <item><title>Başka haber</title><link>https://example.com/2</link></item>
    </channel></rss>"""
    assert len(NewsAlertScraper([]).parse("ASELSAN", xml)) == 1


def test_unsent_jobs_stay_pending(tmp_path: Path):
    storage = JobStorage(tmp_path / "test.db")
    job = JobPosting(title="Python", company="X", source="X", url="u")
    storage.upsert_jobs([job])
    assert job.job_id in storage.pending_ids()
    storage.mark_notified([job.job_id])
    assert job.job_id not in storage.pending_ids()
