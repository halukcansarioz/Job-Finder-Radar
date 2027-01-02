import socket
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.availability import (
    ResolvedJobUrl,
    UnsafeJobUrl,
    _PinnedIPAdapter,
    _resolve_public_url,
    check_job_url,
    verify_job_availability,
)
from src.models import JobPosting
from src.storage import JobStorage


def target(url="https://jobs.example.com/role", address="93.184.216.34"):
    return ResolvedJobUrl(
        url=url,
        scheme="https",
        host="jobs.example.com",
        port=443,
        address=address,
        host_header="jobs.example.com",
    )


def fake_response(status, headers=None):
    response = Mock()
    response.status_code = status
    response.headers = headers or {}
    response.close = Mock()
    return response


def mocked_session():
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    return session


class TestAvailabilityHttpChecks(unittest.TestCase):
    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_successful_response_is_active(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.return_value = fake_response(200)

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "active")
        self.assertEqual(result["http_status"], 200)
        session.head.assert_called_once()
        self.assertFalse(session.trust_env)
        self.assertEqual(session.head.call_args.kwargs["headers"]["Host"], "jobs.example.com")
        self.assertIsInstance(session.mount.call_args.args[1], _PinnedIPAdapter)

    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_404_is_only_a_not_found_signal_not_an_immediate_closed_verdict(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.return_value = fake_response(404)

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "not_found")
        self.assertEqual(result["http_status"], 404)

    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_access_denied_and_rate_limit_are_not_closed(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        for status in (401, 403, 429, 500, 503):
            with self.subTest(status=status):
                session.head.return_value = fake_response(status)
                result = check_job_url("https://jobs.example.com/role")
                self.assertEqual(result["availability"], "unknown")
                self.assertEqual(result["http_status"], status)

    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_get_fallback_is_streamed_and_reuses_the_pinned_target(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.return_value = fake_response(405)
        session.get.return_value = fake_response(200)

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "active")
        session.get.assert_called_once()
        self.assertTrue(session.get.call_args.kwargs["stream"])
        self.assertEqual(session.get.call_args.args[0], "https://jobs.example.com/role")
        self.assertEqual(session.mount.call_args.args[1].target.address, "93.184.216.34")

    @patch("src.availability.requests.Session")
    @patch(
        "src.availability._resolve_public_url",
        side_effect=[target(), target("https://careers.example.net/open-role", "1.1.1.1")],
    )
    def test_redirect_is_re_resolved_and_pinned(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.side_effect = [
            fake_response(302, {"Location": "https://careers.example.net/open-role"}),
            fake_response(200),
        ]

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "active")
        self.assertEqual(session.head.call_count, 2)
        self.assertEqual(session.head.call_args_list[1].args[0], "https://careers.example.net/open-role")

    @patch("src.availability.requests.Session")
    @patch(
        "src.availability._resolve_public_url",
        side_effect=[target(), UnsafeJobUrl("non_public_address")],
    )
    def test_redirect_to_private_destination_is_rejected_before_second_request(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.return_value = fake_response(302, {"Location": "http://127.0.0.1/admin"})

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "unknown")
        self.assertEqual(result["reason"], "non_public_address")
        session.head.assert_called_once()

    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_timeout_is_reported_as_unreachable_not_closed(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.side_effect = TimeoutError("test timeout")

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "unreachable")

    @patch("src.availability.requests.Session")
    @patch("src.availability.socket.getaddrinfo")
    def test_dns_answers_are_checked_and_the_selected_ip_is_pinned(self, getaddrinfo, session_factory):
        getaddrinfo.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443)),
        ]
        resolved = _resolve_public_url("https://jobs.example.com/role")
        self.assertEqual(resolved.address, "93.184.216.34")

        adapter = _PinnedIPAdapter(resolved)
        request = Mock(url=resolved.url)
        pool = adapter.get_connection_with_tls_context(request, verify=True, proxies=None, cert=None)

        self.assertEqual(pool.host, "93.184.216.34")
        self.assertEqual(pool.assert_hostname, "jobs.example.com")
        self.assertEqual(pool.conn_kw["server_hostname"], "jobs.example.com")
        adapter.close()

    @patch("src.availability.socket.getaddrinfo")
    def test_mixed_public_and_private_dns_answers_are_rejected(self, getaddrinfo):
        getaddrinfo.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 443)),
        ]
        with self.assertRaises(UnsafeJobUrl):
            _resolve_public_url("https://jobs.example.com/role")

    @patch("src.availability.requests.Session")
    def test_private_ip_local_host_non_http_and_nonstandard_ports_are_rejected(self, session_factory):
        urls = (
            "http://127.0.0.1/admin",
            "http://localhost/jobs",
            "http://printer.local/status",
            "file:///etc/passwd",
            "https://jobs.example.com:8443/role",
            "https://user:pass@jobs.example.com/role",
        )
        for url in urls:
            with self.subTest(url=url):
                result = check_job_url(url)
                self.assertEqual(result["availability"], "unknown")
                self.assertIsNone(result["http_status"])
        session_factory.assert_not_called()

    @patch("src.availability.requests.Session")
    @patch("src.availability._resolve_public_url", return_value=target())
    def test_too_many_redirects_return_unknown(self, _resolve, session_factory):
        session = mocked_session()
        session_factory.return_value = session
        session.head.side_effect = [
            fake_response(302, {"Location": "/next-1"}),
            fake_response(302, {"Location": "/next-2"}),
            fake_response(302, {"Location": "/next-3"}),
            fake_response(302, {"Location": "/next-4"}),
            fake_response(302, {"Location": "/next-5"}),
            fake_response(302, {"Location": "/next-6"}),
        ]

        result = check_job_url("https://jobs.example.com/role")

        self.assertEqual(result["availability"], "unknown")
        self.assertEqual(result["reason"], "too_many_redirects")
        self.assertEqual(session.head.call_count, 6)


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

    def test_rescan_does_not_reset_a_first_not_found_signal(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            first = storage.record_availability_check(
                job.job_id, {"availability": "not_found", "http_status": 404}
            )
            self.assertEqual(first, "suspected_closed")

            # A source reappearance is not proof that the target URL is healthy.
            storage.upsert_jobs([job])
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["availability"], "suspected_closed")
            self.assertEqual(saved["availability_not_found_count"], 1)
            self.assertIsNotNone(saved["availability_checked_at"])

            second = storage.record_availability_check(
                job.job_id, {"availability": "not_found", "http_status": 410}
            )
            self.assertEqual(second, "closed")
            self.assertEqual(storage.list_jobs()[0]["availability_not_found_count"], 2)

    def test_rescan_does_not_reopen_a_confirmed_closed_listing(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = JobStorage(Path(tmp) / "jobs.db")
            job = self._add_job(storage)
            storage.record_availability_check(
                job.job_id, {"availability": "not_found", "http_status": 404}
            )
            storage.record_availability_check(
                job.job_id, {"availability": "not_found", "http_status": 410}
            )
            storage.upsert_jobs([job])
            saved = storage.list_jobs()[0]
            self.assertEqual(saved["availability"], "closed")
            self.assertEqual(saved["availability_not_found_count"], 2)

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
