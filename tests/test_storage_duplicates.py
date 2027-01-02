import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.models import JobPosting
from src.storage import JobStorage


DESCRIPTION = (
    "Backend platform services development with Python, PostgreSQL, Docker "
    "and Kubernetes. The engineer will maintain APIs, write automated tests, "
    "review code and collaborate with product teams."
)


def posting(
    source, url, *, title="Backend Developer", location="İstanbul",
    summary=DESCRIPTION, score=70, published_at="", expires_at="",
):
    return JobPosting(
        title=title,
        company="Example Teknoloji A.Ş.",
        source=source,
        url=url,
        location=location,
        summary=summary,
        score=score,
        published_at=published_at,
        expires_at=expires_at,
    )


class TestCrossSourceDeduplication(unittest.TestCase):
    def test_same_opening_from_two_sources_is_one_job_with_two_source_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            first = posting("Company Careers", "https://company.example/jobs/123")
            second = posting("Remote Board", "https://board.example/roles/987", score=88)

            inserted_first = storage.upsert_jobs([first])
            inserted_second = storage.upsert_jobs([second])

            self.assertEqual(len(inserted_first), 1)
            self.assertEqual(inserted_second, [])
            jobs = storage.list_jobs()
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0]["job_id"], first.job_id)
            self.assertEqual(jobs[0]["score"], 88)
            self.assertEqual(
                {link["url"] for link in jobs[0]["source_links"]},
                {first.url, second.url},
            )
            self.assertEqual(len(storage.list_unnotified_jobs()), 1)

    def test_different_locations_are_kept_as_separate_openings(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            storage.upsert_jobs([posting("Source A", "https://a.example/1")])
            inserted = storage.upsert_jobs([
                posting("Source B", "https://b.example/2", location="Ankara")
            ])
            self.assertEqual(len(inserted), 1)
            self.assertEqual(len(storage.list_jobs()), 2)

    def test_different_descriptions_are_kept_as_separate_openings(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            storage.upsert_jobs([posting("Source A", "https://a.example/1")])
            other = posting(
                "Source B",
                "https://b.example/2",
                summary=(
                    "We are hiring a database administrator to manage Oracle "
                    "clusters, backup policies, replication and data recovery."
                ),
            )
            self.assertEqual(len(storage.upsert_jobs([other])), 1)
            self.assertEqual(len(storage.list_jobs()), 2)

    def test_public_feed_keeps_all_application_source_links_without_private_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            first = posting("Company Careers", "https://company.example/jobs/123")
            second = posting("Remote Board", "https://board.example/roles/987")
            storage.upsert_jobs([first, second])
            storage.update_status(first.job_id, "basvuruldu", "kişisel not")

            output = storage.export_json(Path(tmp) / "jobs.json")
            payload = json.loads(output.read_text(encoding="utf-8"))
            item = payload["jobs"][0]
            self.assertEqual(len(item["source_links"]), 2)
            self.assertNotIn("status", item)
            self.assertNotIn("notes", item)
            self.assertNotIn("notified", item)
            self.assertNotIn("dedupe_key", item)
            self.assertIn("published_at", item)
            self.assertIn("expires_at", item)

    def test_source_dates_survive_refreshes_that_omit_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            published_at = "2027-01-01T10:00:00+00:00"
            expires_at = "2027-03-01T00:00:00+00:00"
            first = posting(
                "Source A", "https://company.example/jobs/123",
                published_at=published_at, expires_at=expires_at,
            )
            storage.upsert_jobs([first])

            refreshed = posting("Source A", first.url)
            self.assertEqual(refreshed.job_id, first.job_id)
            storage.upsert_jobs([refreshed])

            stored = storage.list_jobs()[0]
            self.assertEqual(stored["published_at"], published_at)
            self.assertEqual(stored["expires_at"], expires_at)

    def test_old_and_expired_dates_are_excluded_from_current_feeds_but_history_remains(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            now = datetime.now(timezone.utc)
            old = posting(
                "Source", "https://jobs.example/old", title="Old Backend Developer",
                published_at=(now - timedelta(days=120)).isoformat(),
            )
            expired = posting(
                "Source", "https://jobs.example/expired", title="Expired Backend Developer",
                published_at=(now - timedelta(days=5)).isoformat(),
                expires_at=(now - timedelta(days=1)).isoformat(),
            )
            fresh = posting(
                "Source", "https://jobs.example/fresh", title="Fresh Backend Developer",
                published_at=(now - timedelta(days=10)).isoformat(),
            )
            undated = posting(
                "Source", "https://jobs.example/undated", title="Undated Backend Developer"
            )
            storage.upsert_jobs([old, expired, fresh, undated])

            active_ids = {item["job_id"] for item in storage.list_recent_jobs()}
            notification_ids = {item["job_id"] for item in storage.list_unnotified_jobs()}
            history_ids = {item["job_id"] for item in storage.list_jobs()}

            self.assertEqual(active_ids, {fresh.job_id, undated.job_id})
            self.assertEqual(notification_ids, {fresh.job_id, undated.job_id})
            self.assertEqual(history_ids, {old.job_id, expired.job_id, fresh.job_id, undated.job_id})

    def test_legacy_database_backfills_primary_source_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE jobs (
                        job_id TEXT PRIMARY KEY, title TEXT NOT NULL,
                        company TEXT NOT NULL, source TEXT NOT NULL,
                        url TEXT NOT NULL, location TEXT, category TEXT,
                        summary TEXT, score INTEGER DEFAULT 0,
                        status TEXT DEFAULT 'yeni', notes TEXT DEFAULT '',
                        notified INTEGER DEFAULT 0, discovered_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO jobs(job_id,title,company,source,url,location,summary,discovered_at)
                    VALUES(?,?,?,?,?,?,?,?)
                    """,
                    (
                        "legacy-1", "Backend Developer", "Example",
                        "Legacy Source", "https://legacy.example/job/1",
                        "İstanbul", DESCRIPTION, "2026-12-01T00:00:00+00:00",
                    ),
                )

            storage = JobStorage(db_path)
            with sqlite3.connect(db_path) as conn:
                migrated_columns = {
                    row[1] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
                }
            self.assertIn("published_at", migrated_columns)
            self.assertIn("expires_at", migrated_columns)
            job = storage.list_jobs()[0]
            self.assertEqual(len(job["source_links"]), 1)
            self.assertEqual(job["source_links"][0]["source"], "Legacy Source")
            self.assertEqual(job["source_links"][0]["url"], "https://legacy.example/job/1")


if __name__ == "__main__":
    unittest.main()
