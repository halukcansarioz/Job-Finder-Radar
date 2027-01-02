from unittest.mock import patch

import yaml

from src.models import JobPosting
from src.scrapers.defense import DefenseCompanyScraper
from src.storage import JobStorage


def test_generic_company_parser_uses_configured_general_category():
    scraper = DefenseCompanyScraper(
        [{"name": "Hepsiburada", "url": "https://example.com/jobs", "category": "genel"}]
    )
    jobs = scraper._parse_generic(
        {"name": "Hepsiburada", "url": "https://example.com/jobs", "category": "genel"},
        '<a href="/jobs/python">Kıdemli Yazılım Mühendisi</a>',
    )

    assert len(jobs) == 1
    assert jobs[0].category == "genel"


def test_generic_parser_defaults_unknown_employer_to_general():
    scraper = DefenseCompanyScraper(
        [{"name": "Yeni İşveren", "url": "https://example.com/jobs"}]
    )
    jobs = scraper._parse_generic(
        {"name": "Yeni İşveren", "url": "https://example.com/jobs"},
        '<a href="/jobs/python">Backend Developer Engineer</a>',
    )

    assert jobs
    assert all(job.category == "genel" for job in jobs)


def test_baykar_parser_uses_configured_sector_instead_of_hard_coding():
    scraper = DefenseCompanyScraper(
        [{"name": "Baykar", "url": "https://example.com", "category": "genel"}]
    )
    jobs = scraper._parse_baykar(
        {"name": "Baykar", "url": "https://example.com", "category": "genel"},
        '<a href="/tr/open-positions/position/123">Gömülü Yazılım Mühendisi</a>',
    )

    assert len(jobs) == 1
    assert jobs[0].category == "genel"


def test_fallback_portal_is_not_misclassified_as_a_vacancy():
    with patch("src.scrapers.defense.requests.get", side_effect=RuntimeError("offline")):
        jobs, errors = DefenseCompanyScraper(
            [{"name": "Trendyol", "url": "https://example.com/careers", "category": "genel"}]
        ).fetch()

    assert len(jobs) == 1
    assert jobs[0].category == "portal"
    assert jobs[0].listing_type == "career_portal"
    assert any("offline" in error for error in errors)


def test_generic_parser_marks_lever_all_positions_board_as_career_portal():
    scraper = DefenseCompanyScraper(
        [{"name": "Trendyol", "url": "https://careers.trendyol.com", "category": "genel"}]
    )
    jobs = scraper._parse_generic(
        {"name": "Trendyol", "url": "https://careers.trendyol.com", "category": "genel"},
        '<a href="https://jobs.lever.co/trendyol">All Positions</a>',
    )

    assert len(jobs) == 1
    assert jobs[0].title == "All Positions"
    assert jobs[0].category == "portal"
    assert jobs[0].listing_type == "career_portal"


def test_config_distinguishes_defense_and_general_employers():
    with open("config.yaml", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    categories = {
        item["name"]: item.get("category", "genel")
        for item in config["sources"]["defense_companies"]
    }

    assert categories["ASELSAN"] == "savunma"
    assert categories["ROKETSAN"] == "savunma"
    assert categories["Baykar"] == "savunma"
    assert categories["Ford Otosan"] == "genel"
    assert categories["Togg"] == "genel"
    assert categories["Trendyol"] == "genel"
    assert categories["Hepsiburada"] == "genel"


def test_existing_job_category_is_refreshed_on_rescan(tmp_path):
    storage = JobStorage(tmp_path / "jobs.db")
    first = JobPosting(
        title="Backend Developer",
        company="Example Labs",
        source="Example Labs",
        url="https://example.com/jobs/backend",
        location="İstanbul",
        category="savunma",
        score=60,
    )
    storage.upsert_jobs([first])

    corrected = JobPosting(
        title="Backend Developer",
        company="Example Labs",
        source="Example Labs",
        url="https://example.com/jobs/backend",
        location="İstanbul",
        category="genel",
        score=35,
    )
    storage.upsert_jobs([corrected])

    rows = storage.list_jobs(limit=10)
    assert len(rows) == 1
    assert rows[0]["category"] == "genel"
    assert rows[0]["score"] == 35
