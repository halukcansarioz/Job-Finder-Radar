import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from src.dashboard import DASHBOARD_HTML
from src.matcher import score_job, tr_lower
from src.models import JobPosting
from src.notifier import build_html_report
from src.profile_matcher import extract_profile_skills, score_profile_match
from src.scrapers.defense import DefenseCompanyScraper
from src.storage import JobStorage


class TestMatcher(unittest.TestCase):
    def test_score_job_prefers_defense_and_keywords(self):
        cfg = {
            "keywords": ["yazılım", "python"],
            "exclude_keywords": ["şoför"],
            "preferred_locations": ["Ankara", "Kocaeli"],
        }
        job = JobPosting(
            title="Gömülü Yazılım Mühendisi",
            company="ASELSAN",
            source="ASELSAN",
            url="aselsan-kariyer",
            location="Ankara",
            category="savunma",
        )
        self.assertGreaterEqual(score_job(job, cfg), 60)

    def test_score_job_excludes_even_defense(self):
        cfg = {"keywords": ["mühendis"], "exclude_keywords": ["şoför"], "preferred_locations": []}
        job = JobPosting(
            title="Şoför",
            company="ASELSAN",
            source="ASELSAN",
            url="test-excluded",
            category="savunma",
        )
        self.assertEqual(score_job(job, cfg), 0)

    def test_tr_lower_handles_dotted_and_dotless_i(self):
        self.assertEqual(tr_lower("İSTANBUL"), "istanbul")
        self.assertEqual(tr_lower("IŞIK"), "ışık")
        cfg = {
            "keywords": ["yazılım"],
            "exclude_keywords": [],
            "preferred_locations": ["İstanbul"],
        }
        job = JobPosting(
            title="YAZILIM Uzmanı",
            company="X",
            source="X",
            url="test-tr",
            location="İSTANBUL",
        )
        self.assertEqual(score_job(job, cfg), 35)

    def test_remote_bonus_requires_geographic_eligibility(self):
        cfg = {
            "keywords": ["python"],
            "exclude_keywords": [],
            "preferred_locations": [
                "Kocaeli", "Gebze", "İstanbul", "Ankara",
                "Uzaktan", "Remote", "Worldwide", "Europe", "Global",
            ],
        }

        def score(location):
            job = JobPosting(
                title="Python Backend Developer",
                company="Example",
                source="Remote Board",
                url=f"https://example.com/jobs/{location.lower().replace(' ', '-')}",
                location=location,
                category="remote",
            )
            return score_job(job, cfg)

        # A generic remote label or a configured broad region receives the bonus.
        self.assertEqual(score("Remote"), 35)
        self.assertEqual(score("Worldwide"), 35)
        self.assertEqual(score("Europe"), 35)

        # Location-restricted remote roles do not get a generic remote bonus.
        self.assertEqual(score("US Only"), 20)
        self.assertEqual(score("Remote - US"), 20)
        self.assertEqual(score("Remote (US Only)"), 20)
        self.assertEqual(score("UK Only"), 20)
        self.assertEqual(score("North America"), 20)

    def test_word_boundary_prevents_false_positive_ai(self):
        cfg = {"keywords": ["ai"], "exclude_keywords": [], "preferred_locations": []}
        false_pos = JobPosting(
            title="Supply Chain & Main Detail Analyst",
            company="X",
            source="X",
            url="test-1",
        )
        true_pos = JobPosting(
            title="AI Engineer",
            company="X",
            source="X",
            url="test-2",
        )
        self.assertEqual(score_job(false_pos, cfg), 0)
        self.assertEqual(score_job(true_pos, cfg), 20)


class TestStorage(unittest.TestCase):
    def test_existing_legacy_summaries_are_repaired_without_changing_user_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy-mojibake.db"
            storage = JobStorage(db_path)
            legacy_summary = (
                "By " + "\u00e2\u0080\u009c" + "Connecting Convenience"
                + "\u00e2\u0080\u009d" + " and caf\u00c3\u00a9."
            )
            job = JobPosting(
                title="Senior Director of Engineering",
                company="Example",
                source="Remote OK",
                url="https://example.com/jobs/legacy-summary",
                location="Worldwide",
                category="remote",
                summary=legacy_summary,
            )
            storage.upsert_jobs([job])
            storage.update_status(job.job_id, "basvuruldu", "Mülakat notu korunmalı")

            # Opening an existing database applies the safe, idempotent text backfill.
            reopened = JobStorage(db_path)
            saved = reopened.list_jobs()[0]

            self.assertEqual(saved["summary"], "By “Connecting Convenience” and café.")
            self.assertEqual(saved["status"], "basvuruldu")
            self.assertEqual(saved["notes"], "Mülakat notu korunmalı")

    def test_storage_deduplication_status_and_export_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            storage = JobStorage(tmp_path / "test.db")
            j = JobPosting(
                title="Python Geliştirici",
                company="HAVELSAN",
                source="HAVELSAN",
                url="https://example.com/job",
                score=80,
                category="savunma",
            )
            first = storage.upsert_jobs([j])
            second = storage.upsert_jobs([j])
            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 0)

            ok, _ = storage.update_status(j.job_id, "basvuruldu", "Kişisel başvuru notu")
            self.assertTrue(ok)
            listed = storage.list_jobs(status="basvuruldu")
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["notes"], "Kişisel başvuru notu")

            out_json = storage.export_json(tmp_path / "jobs.json")
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["stats"]["total"], 1)
            self.assertEqual(len(data["jobs"]), 1)
            self.assertEqual(data["jobs"][0]["title"], "Python Geliştirici")
            self.assertNotIn("status", data["jobs"][0])
            self.assertNotIn("notes", data["jobs"][0])
            self.assertNotIn("notified", data["jobs"][0])

    def test_unnotified_jobs_are_retried_until_marked(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "test.db")
            job = JobPosting(
                title="Backend Developer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/1",
                score=70,
            )
            storage.upsert_jobs([job])

            self.assertEqual(len(storage.list_unnotified_jobs()), 1)
            storage.mark_notified([job.job_id])
            self.assertEqual(storage.list_unnotified_jobs(), [])

    def test_unnotified_jobs_respect_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "test.db")
            jobs = [
                JobPosting(
                    title=f"Developer {i}",
                    company="Example",
                    source="Example",
                    url=f"https://example.com/jobs/{i}",
                    score=i,
                )
                for i in range(3)
            ]
            storage.upsert_jobs(jobs)
            self.assertEqual(len(storage.list_unnotified_jobs(limit=2)), 2)

    def test_last_seen_uses_scan_time_and_survives_database_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.db"
            storage = JobStorage(path)
            job = JobPosting(
                title="Backend Engineer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/backend",
                discovered_at="2020-01-01T00:00:00+00:00",
            )
            storage.upsert_jobs([job])
            saved = storage.list_jobs()[0]
            observed = datetime.fromisoformat(saved["last_seen_at"])
            self.assertGreater(observed, datetime.now(timezone.utc) - timedelta(minutes=5))
            self.assertNotEqual(saved["last_seen_at"], job.discovered_at)

            # Existing source history must not be reset to the publication date
            # just because the database is opened again.
            with storage._connect() as conn:
                conn.execute(
                    "UPDATE job_sources SET first_seen_at = ?, last_seen_at = ? WHERE job_id = ?",
                    ("2019-01-01T00:00:00+00:00", "2019-01-02T00:00:00+00:00", job.job_id),
                )
                conn.execute(
                    "UPDATE jobs SET last_seen_at = ? WHERE job_id = ?",
                    ("2019-01-02T00:00:00+00:00", job.job_id),
                )
            reopened = JobStorage(path)
            reopened_job = reopened.list_jobs()[0]
            self.assertEqual(reopened_job["last_seen_at"], "2019-01-02T00:00:00+00:00")
            self.assertEqual(
                reopened_job["source_links"][0]["first_seen_at"],
                "2019-01-01T00:00:00+00:00",
            )
            reopened.upsert_jobs([job])
            refreshed = reopened.list_jobs()[0]
            self.assertGreater(
                datetime.fromisoformat(refreshed["last_seen_at"]),
                datetime.now(timezone.utc) - timedelta(minutes=5),
            )
            self.assertEqual(
                refreshed["source_links"][0]["first_seen_at"],
                "2019-01-01T00:00:00+00:00",
            )

    def test_stale_jobs_are_hidden_from_public_and_new_email_lists_but_retained_locally(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            recent = JobPosting(
                title="Current Developer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/current",
                score=80,
            )
            stale = JobPosting(
                title="Older Developer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/older",
                score=90,
            )
            storage.upsert_jobs([recent, stale])
            storage.update_status(stale.job_id, "basvuruldu", "Takip notu korunmalı")
            stale_at = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
            with storage._connect() as conn:
                conn.execute(
                    "UPDATE jobs SET last_seen_at = ? WHERE job_id = ?",
                    (stale_at, stale.job_id),
                )
                conn.execute(
                    "UPDATE job_sources SET last_seen_at = ? WHERE job_id = ?",
                    (stale_at, stale.job_id),
                )

            self.assertEqual(
                [job["job_id"] for job in storage.list_recent_jobs()],
                [recent.job_id],
            )
            self.assertEqual(
                [job["job_id"] for job in storage.list_unnotified_jobs()],
                [recent.job_id],
            )
            out = storage.export_json(Path(tmp) / "jobs.json")
            exported = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual([job["job_id"] for job in exported["jobs"]], [recent.job_id])

            # Local application records remain available and unchanged.
            retained = {job["job_id"]: job for job in storage.list_jobs()}
            self.assertIn(stale.job_id, retained)
            self.assertEqual(retained[stale.job_id]["status"], "basvuruldu")
            self.assertEqual(retained[stale.job_id]["notes"], "Takip notu korunmalı")


class TestDefenseScraper(unittest.TestCase):
    def test_parse_generic_filters_nav_noise_and_duplicate_titles(self):
        html = """
        <html><body>
          <header><a href="/kariyer">Kariyer ve Yaşam</a></header>
          <nav><a href="/fuar">Kariyer Fuarları</a></nav>
          <main>
            <a href="/dergi">HAVELSAN Mühendis Çocuk Dergisi</a>
            <a href="/job-1">Gömülü Yazılım Mühendisi</a>
            <a href="/job-2">Gömülü Yazılım Mühendisi</a>
            <a href="/open">Açık Pozisyonlar</a>
          </main>
          <footer><a href="/kvkk">KVKK Aydınlatma Metni</a></footer>
        </body></html>
        """
        scraper = DefenseCompanyScraper([], live_scan=False)
        base_url = "https" + "://www.havelsan.com/"
        jobs = scraper._parse_generic({"name": "HAVELSAN", "url": base_url}, html)
        titles = [j.title for j in jobs]
        self.assertEqual(titles, ["Gömülü Yazılım Mühendisi"])

    def test_parse_baykar_extracts_positions(self):
        html = """
        <html><body>
          <main>
            <a href="/tr/open-positions/ai-eng">Yapay Zeka Mühendisi</a>
            <a href="/tr/open-positions/ai-eng-2">Yapay Zeka Mühendisi</a>
            <a href="/tr/open-positions/">Açık Pozisyonlar</a>
          </main>
        </body></html>
        """
        scraper = DefenseCompanyScraper([], live_scan=False)
        base_url = "https" + "://kariyer.baykartech.com/tr/open-positions/"
        jobs = scraper._parse_baykar(
            {"name": "Baykar", "url": base_url, "parser": "baykar"},
            html,
        )
        self.assertEqual([j.title for j in jobs], ["Yapay Zeka Mühendisi"])


class TestNotifier(unittest.TestCase):
    def test_build_html_report_escapes_html(self):
        html = build_html_report(
            [
                {
                    "title": "<script>alert(1)</script>",
                    "company": "Test & Co",
                    "source": "X",
                    "location": "Ankara",
                    "score": 50,
                    "category": "savunma",
                    "url": "https://example.com/jobs?a=1&b=2",
                }
            ]
        )
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("Test &amp; Co", html)
        self.assertIn("href=\"https://example.com/jobs?a=1&amp;b=2\"", html)
        self.assertIn('rel="noopener noreferrer"', html)

    def test_build_html_report_rejects_unsafe_link_schemes(self):
        html = build_html_report(
            [
                {
                    "title": "Unsafe",
                    "company": "Example",
                    "source": "X",
                    "location": "Remote",
                    "score": 10,
                    "category": "remote",
                    "url": "javascript:alert(1)",
                }
            ]
        )
        self.assertNotIn("javascript:", html)
        self.assertIn('href="#"', html)



class TestProfileMatcher(unittest.TestCase):
    def test_title_match_has_more_weight_than_summary_match(self):
        profile = {"skills": "Python, Docker"}
        title_match = score_profile_match(
            {"title": "Python Backend Developer", "summary": ""},
            profile,
        )
        summary_match = score_profile_match(
            {"title": "Backend Developer", "summary": "Python and Docker"},
            profile,
        )
        self.assertEqual(title_match["score"], 50)
        self.assertEqual(summary_match["score"], 67)
        self.assertEqual(title_match["matched_skills"], ["Python"])

    def test_turkish_accents_and_case_are_normalised(self):
        result = score_profile_match(
            {"title": "GÖMÜLÜ YAZILIM MÜHENDİSİ", "summary": ""},
            {"skills": "gomulu yazilim"},
        )
        self.assertEqual(result["score"], 100)

    def test_word_boundaries_prevent_false_positive_short_skills(self):
        result = score_profile_match(
            {"title": "Main Detail Analyst", "summary": ""},
            {"skills": "AI"},
        )
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["matched_skills"], [])

    def test_skill_lists_are_supported_and_deduplicated(self):
        profile = {"skills": ["Python", "Python", "C++", ""]}
        self.assertEqual(extract_profile_skills(profile), ["Python", "C++"])
        result = score_profile_match(
            {"title": "C++ Developer", "summary": ""},
            profile,
        )
        self.assertEqual(result["matched_skills"], ["C++"])
        self.assertEqual(result["score"], 50)

    def test_empty_profile_returns_zero_score_without_division_error(self):
        result = score_profile_match({"title": "Developer"}, {"skills": " ; , "})
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["skills_count"], 0)



class TestStatusNotePreservation(unittest.TestCase):
    def test_status_only_update_preserves_existing_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "status-notes.db")
            job = JobPosting(
                title="Python Engineer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/notes",
            )
            storage.upsert_jobs([job])
            ok, _ = storage.update_status(job.job_id, "basvuruldu", "Görüşme için notlar")
            self.assertTrue(ok)

            ok, _ = storage.update_status(job.job_id, "mulakat")
            self.assertTrue(ok)
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["status"], "mulakat")
            self.assertEqual(saved["notes"], "Görüşme için notlar")

            ok, _ = storage.update_status(job.job_id, "teklif", "")
            self.assertTrue(ok)
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["notes"], "")


class TestApplicationStatuses(unittest.TestCase):
    def test_offer_and_accepted_statuses_are_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "statuses.db")
            job = JobPosting(
                title="Software Engineer",
                company="Example",
                source="Example",
                url="https://example.com/jobs/status-test",
            )
            storage.upsert_jobs([job])

            for status in ("teklif", "kabul"):
                ok, message = storage.update_status(job.job_id, status)
                self.assertTrue(ok, message)
                saved = storage.list_jobs()[0]
                self.assertEqual(saved["status"], status)

    def test_local_dashboard_lists_and_labels_offer_and_accepted_statuses(self):
        self.assertIn('<option value="teklif">Teklif</option>', DASHBOARD_HTML)
        self.assertIn('<option value="kabul">Kabul</option>', DASHBOARD_HTML)
        self.assertIn("'teklif','kabul','red'", DASHBOARD_HTML)
        self.assertIn("teklif:'Teklif',kabul:'Kabul'", DASHBOARD_HTML)


if __name__ == "__main__":
    unittest.main()
