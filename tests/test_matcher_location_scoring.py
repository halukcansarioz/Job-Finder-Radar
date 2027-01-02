from src.matcher import score_job
from src.models import JobPosting


def test_description_city_does_not_create_location_match():
    job = JobPosting(
        title="Python Backend Developer",
        company="Example Remote Inc.",
        source="Jobicy",
        url="https://jobicy.com/jobs/example",
        location="United States",
        category="remote",
        summary="The team works with customers in Kocaeli.",
    )

    score = score_job(
        job,
        {
            "keywords": ["Python"],
            "exclude_keywords": [],
            "preferred_locations": ["Kocaeli"],
        },
    )

    # Python in title earns 20 points; Kocaeli in the description earns none.
    assert score == 20


def test_remote_category_matches_explicit_remote_preference():
    job = JobPosting(
        title="Python Backend Developer",
        company="Example Labs",
        source="Jobicy",
        url="https://jobicy.com/jobs/example-remote",
        location="Anywhere",
        category="remote",
        summary="Build APIs with Python.",
    )

    score = score_job(
        job,
        {
            "keywords": ["Python"],
            "exclude_keywords": [],
            "preferred_locations": ["Kocaeli", "Remote"],
        },
    )

    assert score == 35


def test_actual_location_field_still_gets_preferred_location_bonus():
    job = JobPosting(
        title="Backend Developer",
        company="Example Labs",
        source="Company",
        url="https://example.com/careers/backend",
        location="Kocaeli, Türkiye",
        category="genel",
    )

    score = score_job(
        job,
        {
            "keywords": [],
            "exclude_keywords": [],
            "preferred_locations": ["Kocaeli"],
        },
    )

    assert score == 15
