from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch

from src.models import JobPosting
from src.scrapers.freshness import (
    is_stale_publication,
    normalize_max_age_days,
    normalize_publication_date,
    parse_publication_date,
)
from src.scrapers.remote_boards import (
    JobicyApiScraper,
    RemotiveApiScraper,
    RemoteOkApiScraper,
)
from src.scrapers.additional_remote_boards import (
    ArbeitnowApiScraper,
    HimalayasApiScraper,
    WeWorkRemotelyRssScraper,
)
from src.storage import JobStorage


class FakeResponse:
    def __init__(self, payload=None, content=None):
        self.content = content if content is not None else json.dumps(payload).encode("utf-8")
        self.text = self.content.decode("utf-8", errors="replace")

    def raise_for_status(self):
        return None

    def json(self):
        return json.loads(self.content.decode("utf-8"))


class TestPublicationDateHelpers(unittest.TestCase):
    def test_parses_iso_rfc_and_unix_dates_as_utc(self):
        expected = datetime(2027, 1, 1, 12, 30, tzinfo=timezone.utc)
        rfc = format_datetime(expected, usegmt=True)

        for value in (
            "2027-01-01T12:30:00Z",
            "2027-01-01T12:30:00+00:00",
            rfc,
            expected.timestamp(),
        ):
            with self.subTest(value=value):
                self.assertEqual(parse_publication_date(value), expected)

    def test_unknown_malformed_and_future_dates_are_not_marked_stale(self):
        now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
        self.assertFalse(is_stale_publication(None, 60, now=now))
        self.assertFalse(is_stale_publication("", 60, now=now))
        self.assertFalse(is_stale_publication("not-a-date", 60, now=now))
        self.assertFalse(
            is_stale_publication(now + timedelta(days=3), 60, now=now)
        )

    def test_age_boundary_and_setting_are_bounded(self):
        now = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
        self.assertFalse(
            is_stale_publication(now - timedelta(days=60), 60, now=now)
        )
        self.assertTrue(
            is_stale_publication(now - timedelta(days=60, seconds=1), 60, now=now)
        )
        self.assertEqual(normalize_max_age_days(0), 1)
        self.assertEqual(normalize_max_age_days(99999), 3650)
        self.assertEqual(normalize_max_age_days("invalid"), 60)
        self.assertEqual(
            normalize_publication_date("2027-01-01"),
            "2027-01-01T00:00:00+00:00",
        )


class TestRemoteBoardPublicationFiltering(unittest.TestCase):
    def setUp(self):
        self.fresh = datetime.now(timezone.utc).date().isoformat()
        self.stale = (datetime.now(timezone.utc) - timedelta(days=120)).date().isoformat()

    @staticmethod
    def _remotive_item(title, published):
        item = {
            "title": title,
            "company_name": "Example",
            "url": f"https://example.com/jobs/{title.lower().replace(' ', '-')}",
            "candidate_required_location": "Worldwide",
            "category": "Software",
            "description": "Build reliable software.",
        }
        if published is not None:
            item["publication_date"] = published
        return item

    def test_remotive_filters_old_dates_but_keeps_unknown_dates(self):
        payload = {
            "jobs": [
                self._remotive_item("Fresh Engineer", self.fresh),
                self._remotive_item("Old Engineer", self.stale),
                self._remotive_item("Undated Engineer", None),
            ]
        }
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemotiveApiScraper(limit=10, max_age_days=60).fetch()

        self.assertEqual({job.title for job in jobs}, {"Fresh Engineer", "Undated Engineer"})
        self.assertTrue(next(job for job in jobs if job.title == "Fresh Engineer").published_at)
        self.assertEqual(next(job for job in jobs if job.title == "Undated Engineer").published_at, "")
        self.assertTrue(any("1 ilan" in error and "yayın tarihi sınırını" in error for error in errors))

    def test_jobicy_filters_old_dates_and_retains_normalized_published_at(self):
        payload = {
            "jobs": [
                {
                    "jobTitle": "Current Jobicy Engineer",
                    "companyName": "Example",
                    "url": "https://jobicy.com/jobs/current",
                    "pubDate": f"{self.fresh}T08:15:00Z",
                    "jobGeo": "Europe",
                },
                {
                    "jobTitle": "Old Jobicy Engineer",
                    "companyName": "Example",
                    "url": "https://jobicy.com/jobs/old",
                    "pubDate": self.stale,
                },
            ]
        }
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = JobicyApiScraper(limit=10, max_age_days=60).fetch()

        self.assertEqual([job.title for job in jobs], ["Current Jobicy Engineer"])
        self.assertTrue(jobs[0].published_at.startswith(self.fresh))
        self.assertTrue(any("1 ilan" in error for error in errors))

    def test_remote_ok_filters_old_dates(self):
        payload = [
            {
                "position": "Current Remote OK Engineer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/current",
                "date": self.fresh,
                "tags": ["python"],
                "location": "Worldwide",
            },
            {
                "position": "Old Remote OK Engineer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/old",
                "date": self.stale,
                "tags": ["python"],
            },
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(limit=10, tags=[], max_age_days=60).fetch()

        self.assertEqual([job.title for job in jobs], ["Current Remote OK Engineer"])
        self.assertTrue(jobs[0].published_at.startswith(self.fresh))
        self.assertTrue(any("1 ilan" in error for error in errors))


class TestAdditionalSourcePublicationFiltering(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.fresh = self.now - timedelta(days=1)
        self.stale = self.now - timedelta(days=120)
        self.expiry = datetime(2099, 1, 1, tzinfo=timezone.utc).timestamp()

    @staticmethod
    def _himalayas_job(title, published, identity):
        return {
            "title": title,
            "companyName": "Example",
            "applicationLink": f"https://himalayas.app/companies/example/jobs/{identity}",
            "guid": f"https://himalayas.app/companies/example/jobs/{identity}",
            "locationRestrictions": [],
            "pubDate": published,
            "expiryDate": datetime(2099, 1, 1, tzinfo=timezone.utc).timestamp(),
            "description": "Build software.",
        }

    def test_himalayas_filters_stale_publication_dates(self):
        payload = {
            "jobs": [
                self._himalayas_job("Current Himalayas Engineer", self.fresh.timestamp(), "current"),
                self._himalayas_job("Old Himalayas Engineer", self.stale.timestamp(), "old"),
            ]
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = HimalayasApiScraper(
                limit=10, queries=["python"], max_pages_per_query=1, max_age_days=60
            ).fetch()

        self.assertEqual([job.title for job in jobs], ["Current Himalayas Engineer"])
        self.assertTrue(jobs[0].published_at.startswith(self.fresh.date().isoformat()))
        self.assertTrue(any("1 ilan" in error for error in errors))

    def test_we_work_remotely_filters_stale_publication_dates(self):
        def rss_item(title, link, published):
            pub_date = format_datetime(published, usegmt=True)
            return (
                "<item>"
                f"<title>Example Company: {title}</title>"
                f"<link>https://weworkremotely.com/remote-jobs/{link}</link>"
                f"<guid>https://weworkremotely.com/remote-jobs/{link}</guid>"
                "<region>Anywhere</region>"
                f"<pubDate>{pub_date}</pubDate>"
                "<expires_at>Fri, 01 Jan 2099 00:00:00 +0000</expires_at>"
                "<description>Build software.</description>"
                "</item>"
            )

        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<rss version='2.0'><channel>"
            + rss_item("Current WWR Engineer", "current", self.fresh)
            + rss_item("Old WWR Engineer", "old", self.stale)
            + "</channel></rss>"
        ).encode("utf-8")
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(content=xml),
        ):
            jobs, errors = WeWorkRemotelyRssScraper(max_age_days=60).fetch()

        self.assertEqual([job.title for job in jobs], ["Current WWR Engineer"])
        self.assertTrue(jobs[0].published_at.startswith(self.fresh.date().isoformat()))
        self.assertTrue(any("1 ilan" in error for error in errors))

    def test_arbeitnow_filters_stale_created_at_values(self):
        fresh = self.fresh.isoformat()
        stale = self.stale.isoformat()

        def row(slug, title, created_at):
            return {
                "slug": slug,
                "company_name": "Example",
                "title": title,
                "description": "Build software.",
                "remote": True,
                "url": f"https://www.arbeitnow.com/jobs/companies/example/{slug}",
                "tags": ["Python"],
                "job_types": ["Full-time"],
                "location": "Worldwide",
                "created_at": created_at,
            }

        payload = {
            "data": [
                row("current", "Current Arbeitnow Engineer", fresh),
                row("old", "Old Arbeitnow Engineer", stale),
            ],
            "links": {"next": None},
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = ArbeitnowApiScraper(limit=10, max_age_days=60).fetch()

        self.assertEqual([job.title for job in jobs], ["Current Arbeitnow Engineer"])
        self.assertTrue(jobs[0].published_at.startswith(self.fresh.date().isoformat()))
        self.assertTrue(any("1 ilan" in error for error in errors))


class TestPublishedAtStorage(unittest.TestCase):
    def test_publication_date_is_persisted_exported_and_not_erased_by_undated_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = JobPosting(
                title="Backend Engineer",
                company="Example",
                source="Remote Board",
                url="https://example.com/jobs/backend",
                published_at="2027-01-01T10:00:00+00:00",
            )
            storage.upsert_jobs([job])

            saved = storage.list_jobs()[0]
            self.assertEqual(saved["published_at"], job.published_at)

            # A later source response with no publication timestamp must not erase
            # a previously known date for the same stable record.
            refresh = JobPosting(
                title=job.title,
                company=job.company,
                source=job.source,
                url=job.url,
                job_id=job.job_id,
                published_at="",
            )
            storage.upsert_jobs([refresh])
            self.assertEqual(storage.list_jobs()[0]["published_at"], job.published_at)

            output = storage.export_json(Path(tmp) / "jobs.json")
            exported = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(exported["jobs"][0]["published_at"], job.published_at)


if __name__ == "__main__":
    unittest.main()
