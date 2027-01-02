from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from src.listing_quality import filter_fresh_listings
from src.models import JobPosting


def job(source="Test Feed", *, published_at="", expires_at="", listing_type="job"):
    return JobPosting(
        title="Backend Engineer",
        company="Example",
        source=source,
        url=f"https://jobs.example/{source.lower().replace(' ', '-')}-{published_at or 'undated'}-{expires_at or 'active'}",
        published_at=published_at,
        expires_at=expires_at,
        listing_type=listing_type,
    )


class TestListingFreshnessQuality(unittest.TestCase):
    def test_excludes_old_and_expired_jobs_but_keeps_current_and_undated(self):
        now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
        old = job(published_at=(now - timedelta(days=91)).isoformat())
        expired = job(
            published_at=(now - timedelta(days=4)).isoformat(),
            expires_at=(now - timedelta(hours=1)).isoformat(),
        )
        current = job(published_at=(now - timedelta(days=20)).isoformat())
        undated = job()

        accepted, metrics = filter_fresh_listings(
            [old, expired, current, undated], max_age_days=90, now=now
        )

        self.assertEqual(accepted, [current, undated])
        self.assertEqual(
            metrics["Test Feed"],
            {
                "scanned": 4,
                "kept": 2,
                "stale": 1,
                "expired": 1,
                "missing_publication_date": 1,
                "future_publication_date": 0,
            },
        )

    def test_future_dated_records_are_kept_but_reported(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        future = job(published_at=(now + timedelta(days=5)).isoformat())

        accepted, metrics = filter_fresh_listings([future], now=now)

        self.assertEqual(accepted, [future])
        self.assertEqual(metrics["Test Feed"]["future_publication_date"], 1)

    def test_career_portal_records_bypass_job_posting_freshness_filter(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        portal = job(
            published_at=(now - timedelta(days=500)).isoformat(),
            listing_type="career_portal",
        )

        accepted, metrics = filter_fresh_listings([portal], now=now)

        self.assertEqual(accepted, [portal])
        self.assertEqual(metrics, {})

    def test_invalid_age_configuration_falls_back_to_ninety_days(self):
        now = datetime(2027, 1, 2, tzinfo=timezone.utc)
        old = job(published_at=(now - timedelta(days=91)).isoformat())

        accepted, metrics = filter_fresh_listings([old], max_age_days="invalid", now=now)

        self.assertEqual(accepted, [])
        self.assertEqual(metrics["Test Feed"]["stale"], 1)


if __name__ == "__main__":
    unittest.main()
