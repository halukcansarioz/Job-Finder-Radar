import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from src.models import JobPosting
from src.notifier import build_html_report
from src.storage import JobStorage


class TestListingTypes(unittest.TestCase):
    def test_generic_career_portal_is_not_emailed_or_counted_as_a_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            portal = JobPosting(
                title="Example Açık Pozisyonlar Portalı",
                company="Example",
                source="Example",
                url="https://example.com/careers",
                category="portal",
                listing_type="career_portal",
                score=0,
            )
            storage.upsert_jobs([portal])

            self.assertEqual(storage.list_unnotified_jobs(), [])
            self.assertEqual(storage.stats()["total"], 0)
            self.assertEqual(storage.stats()["career_portals"], 1)

            output = storage.export_json(Path(tmp) / "jobs.json")
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["stats"]["total"], 0)
            self.assertEqual(payload["stats"]["career_portals"], 1)
            self.assertEqual(payload["jobs"][0]["listing_type"], "career_portal")

            report = build_html_report([{
                "title": portal.title,
                "company": portal.company,
                "source": portal.source,
                "url": portal.url,
                "listing_type": "career_portal",
            }])
            self.assertNotIn("Example Açık Pozisyonlar Portalı", report)

    def test_platform_search_shortcuts_are_not_listed_or_exported_as_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            shortcut = JobPosting(
                title="LinkedIn - Python İlanları",
                company="LinkedIn İş İlanları",
                source="LinkedIn İş İlanları",
                url="https://www.linkedin.com/jobs/search/?keywords=python",
                category="platform",
                listing_type="search_link",
            )
            storage.upsert_jobs([shortcut])

            self.assertEqual(storage.list_jobs(), [])
            self.assertEqual(storage.list_unnotified_jobs(), [])
            output = storage.export_json(Path(tmp) / "jobs.json")
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["jobs"], [])

    def test_repeated_job_refreshes_public_metadata_but_preserves_user_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            original = JobPosting(
                title="Python Backend Developer",
                company="Example",
                source="Example Careers",
                url="https://example.com/jobs/backend",
                location="İstanbul",
                summary="Original summary",
                score=50,
            )
            storage.upsert_jobs([original])
            storage.update_status(original.job_id, "basvuruldu", "Kişisel başvuru notu")

            refreshed = JobPosting(
                title=original.title,
                company=original.company,
                source=original.source,
                url=original.url,
                location="Kocaeli",
                summary="Updated role summary",
                score=85,
            )
            storage.upsert_jobs([refreshed])
            saved = storage.list_jobs()[0]

            self.assertEqual(saved["location"], "Kocaeli")
            self.assertEqual(saved["summary"], "Updated role summary")
            self.assertEqual(saved["score"], 85)
            self.assertEqual(saved["status"], "basvuruldu")
            self.assertEqual(saved["notes"], "Kişisel başvuru notu")

    def test_legacy_platform_and_portal_rows_are_classified_during_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.db"
            with sqlite3.connect(path) as conn:
                conn.execute("""
                    CREATE TABLE jobs (
                        job_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        company TEXT NOT NULL,
                        source TEXT NOT NULL,
                        url TEXT NOT NULL,
                        location TEXT,
                        category TEXT,
                        summary TEXT,
                        score INTEGER DEFAULT 0,
                        status TEXT DEFAULT 'yeni',
                        notes TEXT DEFAULT '',
                        notified INTEGER DEFAULT 0,
                        discovered_at TEXT NOT NULL
                    )
                """)
                rows = [
                    (
                        "platform-1", "LinkedIn - Python İlanları", "LinkedIn",
                        "LinkedIn", "https://linkedin.com/jobs", "Türkiye",
                        "platform", "Search shortcut", 20, "yeni", "", 0,
                        "2026-12-31T00:00:00+00:00",
                    ),
                    (
                        "portal-1", "Example Açık Pozisyonlar Portalı", "Example",
                        "Example", "https://example.com/careers", "Türkiye",
                        "savunma",
                        "Example resmi kariyer sayfasını doğrudan açıp başvurabilirsiniz.",
                        25, "yeni", "", 0, "2026-12-31T00:00:00+00:00",
                    ),
                    (
                        "trendyol-portal", "All Positions", "Trendyol",
                        "Trendyol", "https://jobs.lever.co/trendyol", "İstanbul / Türkiye",
                        "savunma", "Trendyol Lever kariyer panosu", 25, "yeni", "", 0,
                        "2026-12-31T00:00:00+00:00",
                    ),
                ]
                conn.executemany(
                    """
                    INSERT INTO jobs(
                        job_id, title, company, source, url, location, category,
                        summary, score, status, notes, notified, discovered_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )

            JobStorage(path)
            with sqlite3.connect(path) as conn:
                types = dict(conn.execute("SELECT job_id, listing_type FROM jobs"))
                portal = conn.execute(
                    "SELECT category, score FROM jobs WHERE job_id='portal-1'"
                ).fetchone()
                trendyol_portal = conn.execute(
                    "SELECT category, score FROM jobs WHERE job_id='trendyol-portal'"
                ).fetchone()

            self.assertEqual(types["platform-1"], "search_link")
            self.assertEqual(types["portal-1"], "career_portal")
            self.assertEqual(portal, ("portal", 0))
            self.assertEqual(types["trendyol-portal"], "career_portal")
            self.assertEqual(trendyol_portal, ("portal", 0))


    def test_adding_listing_type_preserves_positional_job_id_argument(self):
        job = JobPosting(
            "Python Developer",
            "Example",
            "Example Careers",
            "https://example.com/jobs/1",
            "Kocaeli",
            "genel",
            "Role description",
            75,
            "yeni",
            "2027-01-02T00:00:00+00:00",
            "legacy-explicit-id",
        )

        self.assertEqual(job.job_id, "legacy-explicit-id")
        self.assertEqual(job.listing_type, "job")


if __name__ == "__main__":
    unittest.main()
