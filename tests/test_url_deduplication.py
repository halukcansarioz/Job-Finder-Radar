from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.deduplication import build_url_key
from src.models import JobPosting
from src.storage import JobStorage


LONG_DESCRIPTION = (
    "The engineering team builds dependable backend services with Python, "
    "PostgreSQL, Docker and Kubernetes. The role maintains APIs, reviews code, "
    "improves observability, writes automated tests and works with product "
    "teams to deliver reliable software to customers around the world."
)


class TestCanonicalUrlKeys(unittest.TestCase):
    def test_tracking_parameters_and_fragments_do_not_change_url_identity(self):
        first = "https://jobs.example.com/roles/python-engineer?utm_source=linkedin&team=platform#details"
        second = "https://jobs.example.com/roles/python-engineer?team=platform&fbclid=abc123"
        self.assertEqual(build_url_key(first), build_url_key(second))

    def test_real_query_parameters_are_not_discarded(self):
        first = "https://jobs.example.com/search?job=123"
        second = "https://jobs.example.com/search?job=456"
        self.assertNotEqual(build_url_key(first), build_url_key(second))

    def test_non_http_or_invalid_urls_have_no_key(self):
        for value in ("", "javascript:alert(1)", "mailto:jobs@example.com", "https:///missing-host"):
            with self.subTest(value=value):
                self.assertIsNone(build_url_key(value))

    def test_tracking_parameter_variants_merge_and_keep_both_source_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            first = JobPosting(
                title="Senior Python Engineer",
                company="Example Systems Inc.",
                source="Source One",
                url="https://jobs.example.com/roles/python-engineer?utm_source=feed-a",
                location="Remote",
                summary=LONG_DESCRIPTION,
                job_id="source-one-job",
            )
            second = JobPosting(
                title="Senior Python Engineer",
                company="Example Systems",
                source="Source Two",
                url="https://jobs.example.com/roles/python-engineer?fbclid=tracking-456",
                location="Remote",
                summary="Different shortened description from the second source.",
                job_id="source-two-job",
            )

            first_new = storage.upsert_jobs([first])
            second_new = storage.upsert_jobs([second])
            rows = storage.list_jobs(limit=10)

        self.assertEqual(first_new, [first])
        self.assertEqual(second_new, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            {link["url"] for link in rows[0]["source_links"]},
            {first.url, second.url},
        )
        # The canonical Apply URL is deliberately not rewritten.
        self.assertEqual(rows[0]["url"], first.url)

    def test_reused_url_with_a_different_company_is_not_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            first = JobPosting(
                title="Backend Engineer",
                company="Company One",
                source="Source One",
                url="https://jobs.example.com/role/shared",
                location="Remote",
                summary=LONG_DESCRIPTION,
                job_id="company-one",
            )
            second = JobPosting(
                title="Backend Engineer",
                company="Company Two",
                source="Source Two",
                url="https://jobs.example.com/role/shared?utm_source=second",
                location="Remote",
                summary=LONG_DESCRIPTION,
                job_id="company-two",
            )
            storage.upsert_jobs([first])
            added = storage.upsert_jobs([second])
            rows = storage.list_jobs(limit=10)

        self.assertEqual(added, [second])
        self.assertEqual(len(rows), 2)

    def test_legacy_database_is_migrated_and_url_keys_are_backfilled(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.db"
            connection = sqlite3.connect(path)
            connection.execute(
                """
                CREATE TABLE jobs (
                    job_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    source TEXT NOT NULL,
                    url TEXT NOT NULL,
                    location TEXT,
                    category TEXT,
                    listing_type TEXT NOT NULL DEFAULT 'job',
                    summary TEXT,
                    score INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'yeni',
                    notes TEXT DEFAULT '',
                    notified INTEGER DEFAULT 0,
                    availability TEXT NOT NULL DEFAULT 'unknown',
                    availability_checked_at TEXT,
                    availability_http_status INTEGER,
                    availability_not_found_count INTEGER NOT NULL DEFAULT 0,
                    dedupe_key TEXT,
                    last_seen_at TEXT NOT NULL DEFAULT '',
                    discovered_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO jobs (
                    job_id, title, company, source, url, location, category,
                    listing_type, summary, score, status, notes, notified,
                    availability, availability_not_found_count, last_seen_at,
                    discovered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "legacy-job", "QA Engineer", "Legacy Co", "Legacy Source",
                    "https://legacy.example/jobs/qa?utm_source=old",
                    "Remote", "remote", "job", LONG_DESCRIPTION, 30, "yeni",
                    "", 0, "unknown", 0, "", "2027-01-01T00:00:00+00:00",
                ),
            )
            connection.commit()
            connection.close()

            JobStorage(path)
            connection = sqlite3.connect(path)
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            stored_key = connection.execute(
                "SELECT url_key FROM jobs WHERE job_id = 'legacy-job'"
            ).fetchone()[0]
            connection.close()

        self.assertIn("url_key", columns)
        self.assertEqual(
            stored_key,
            build_url_key("https://legacy.example/jobs/qa?utm_source=old"),
        )


class TestSeparateSourceAttribution(unittest.TestCase):
    def test_himalayas_apply_url_and_source_page_are_both_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            apply_url = "https://apply.example.com/role/123"
            source_url = "https://himalayas.app/companies/example/jobs/backend-engineer"
            job = JobPosting(
                title="Backend Engineer",
                company="Example",
                source="Himalayas",
                url=apply_url,
                location="Worldwide",
                summary=LONG_DESCRIPTION,
                job_id="himalayas-attribution-test",
                source_url=source_url,
            )

            storage.upsert_jobs([job])
            rows = storage.list_jobs(limit=10)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], apply_url)
        self.assertEqual(
            {link["url"] for link in rows[0]["source_links"]},
            {apply_url, source_url},
        )
        source_only = [
            link for link in rows[0]["source_links"]
            if link["url"] != apply_url
        ]
        self.assertEqual(source_only[0]["source"], "Himalayas")


    def test_himalayas_apply_url_becomes_primary_when_cross_source_duplicates_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            first = JobPosting(
                title="Senior Backend Engineer",
                company="Example Systems",
                source="Other Source",
                url="https://jobs.example.com/roles/backend-engineer",
                location="Worldwide",
                summary=LONG_DESCRIPTION,
                job_id="other-source-posting",
            )
            apply_url = "https://apply.example.com/jobs/backend-engineer"
            source_url = "https://himalayas.app/companies/example/jobs/backend-engineer"
            from_himalayas = JobPosting(
                title="Senior Backend Engineer",
                company="Example Systems",
                source="Himalayas",
                url=apply_url,
                location="Worldwide",
                summary=LONG_DESCRIPTION,
                job_id="himalayas-posting",
                source_url=source_url,
            )

            storage.upsert_jobs([first])
            added = storage.upsert_jobs([from_himalayas])
            rows = storage.list_jobs(limit=10)

        self.assertEqual(added, [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], apply_url)
        self.assertEqual(rows[0]["source"], "Himalayas")
        self.assertEqual(
            {link["url"] for link in rows[0]["source_links"]},
            {first.url, apply_url, source_url},
        )


if __name__ == "__main__":
    unittest.main()
