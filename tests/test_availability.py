import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.availability import check_job_url, verify_job_availability
from src.models import JobPosting
from src.storage import JobStorage


def fake_response(status, headers=None):
    response = Mock()
    response.status_code = status
    response.headers = headers or {}
    response.close = Mock()
    return response


class TestAvailabilityHttpChecks(unittest.TestCase):
    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.head")
    def test_successful_response_is_active(self, head, _validate):
        head.return_value = fake_response(200)
        result = check_job_url("https://jobs.example.com/role")
        self.assertEqual(result["availability"], "active")
        self.assertEqual(result["http_status"], 200)
        head.assert_called_once()

    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.head")
    def test_404_is_only_a_not_found_signal_not_an_immediate_closed_verdict(self, head, _validate):
        head.return_value = fake_response(404)
        result = check_job_url("https://jobs.example.com/role")
        self.assertEqual(result["availability"], "not_found")
        self.assertEqual(result["http_status"], 404)

    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.head")
    def test_access_denied_and_rate_limit_are_not_closed(self, head, _validate):
        for status in (401, 403, 429, 500, 503):
            with self.subTest(status=status):
                head.return_value = fake_response(status)
                result = check_job_url("https://jobs.example.com/role")
                self.assertEqual(result["availability"], "unknown")
                self.assertEqual(result["http_status"], status)

    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.get")
    @patch("src.availability.requests.head")
    def test_get_fallback_is_used_when_head_is_not_supported(self, head, get, _validate):
        head.return_value = fake_response(405)
        get.return_value = fake_response(200)
        result = check_job_url("https://jobs.example.com/role")
        self.assertEqual(result["availability"], "active")
        get.assert_called_once()
        self.assertTrue(get.call_args.kwargs["stream"])

    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.head")
    def test_redirects_are_followed_with_explicit_validation(self, head, _validate):
        head.side_effect = [
            fake_response(302, {"Location": "/open-role"}),
            fake_response(200),
        ]
        result = check_job_url("https://jobs.example.com/role")
        self.assertEqual(result["availability"], "active")
        self.assertEqual(head.call_count, 2)
        self.assertEqual(head.call_args_list[1].args[0], "https://jobs.example.com/open-role")

    def test_private_and_non_http_urls_are_rejected_without_request(self):
        for url in ("http://127.0.0.1/admin", "file:///etc/passwd", "http://localhost/jobs"):
            with self.subTest(url=url):
                result = check_job_url(url)
                self.assertEqual(result["availability"], "unknown")
                self.assertIsNone(result["http_status"])

    @patch("src.availability._validate_public_url", side_effect=lambda url: url)
    @patch("src.availability.requests.head", side_effect=TimeoutError("test timeout"))
    def test_timeout_is_reported_as_unreachable_not_closed(self, head, _validate):
        result = check_job_url("https://jobs.example.com/role")
        self.assertEqual(result["availability"], "unreachable")


class TestAvailabilityStorage(unittest.TestCase):
    def _add_job(self, storage):
        job = JobPosting(
            title="Software Engineer",
            company="Example",
            source="Example",
            url="https://jobs.example.com/role",
            score=80,
        )
        storage.upsert_jobs([job])
        return job

    def test_old_database_is_migrated_without_losing_jobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.db"
            with sqlite3.connect(path) as conn:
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
                    INSERT INTO jobs(job_id,title,company,source,url,discovered_at)
                    VALUES('legacy-1','Engineer','Example','Example',
                           'https://jobs.example.com/legacy','2026-01-01T00:00:00+00:00')
                    """
                )
            storage = JobStorage(path)
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["job_id"], "legacy-1")
            self.assertEqual(saved["availability"], "unknown")
            self.assertIn("availability_not_found_count", saved)

    def test_two_separate_not_found_checks_are_required_to_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            first = storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 404})
            self.assertEqual(first, "suspected_closed")
            second = storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 410})
            self.assertEqual(second, "closed")
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["availability_not_found_count"], 2)
            self.assertEqual(saved["availability_http_status"], 410)

    def test_access_errors_do_not_confirm_or_increment_closed_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 404})
            status = storage.record_availability_check(job.job_id, {"availability": "unknown", "http_status": 403})
            self.assertEqual(status, "suspected_closed")
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["availability_not_found_count"], 1)
            self.assertEqual(saved["availability_http_status"], 403)

    def test_active_check_resets_prior_not_found_signals(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 404})
            status = storage.record_availability_check(job.job_id, {"availability": "active", "http_status": 200})
            self.assertEqual(status, "active")
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["availability_not_found_count"], 0)

    def test_closed_jobs_are_excluded_from_next_check_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 404})
            storage.record_availability_check(job.job_id, {"availability": "not_found", "http_status": 404})
            self.assertEqual(storage.list_jobs_needing_availability_check(), [])

    def test_export_contains_only_public_availability_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            storage.record_availability_check(job.job_id, {"availability": "active", "http_status": 200})
            out = storage.export_json(Path(tmp) / "jobs.json")
            import json
            row = json.loads(out.read_text(encoding="utf-8"))["jobs"][0]
            self.assertEqual(row["availability"], "active")
            self.assertEqual(row["availability_http_status"], 200)
            self.assertNotIn("availability_not_found_count", row)
            self.assertNotIn("notes", row)
            self.assertNotIn("notified", row)

    def test_verification_batch_respects_limit_and_persists_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            jobs = []
            for index in range(4):
                job = JobPosting(
                    title=f"Engineer {index}",
                    company="Example",
                    source="Example",
                    url=f"https://jobs.example.com/{index}",
                    score=80-index,
                )
                storage.upsert_jobs([job])
                jobs.append(job)

            def checker(url, timeout):
                return {"availability": "active", "http_status": 200}

            summary = verify_job_availability(storage, limit=2, checker=checker)
            self.assertEqual(summary["checked"], 2)
            self.assertEqual(summary["active"], 2)
            self.assertEqual(sum(summary.values()), 4)  # checked + three other summary counters
            active_count = sum(1 for job in storage.list_jobs() if job["availability"] == "active")
            self.assertEqual(active_count, 2)


if __import__("sys").modules.get("__main__") is not None and __name__ == "__main__":
    unittest.main()
