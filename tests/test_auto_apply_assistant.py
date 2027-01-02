import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock, patch

from auto_apply_assistant import (
    guard_browser_route,
    mark_status,
    try_autofill,
    validate_job_navigation_url,
)
from src.availability import UnsafeJobUrl
from src.models import JobPosting
from src.storage import JobStorage


class TestAutoApplySafety:
    def test_local_and_non_http_destinations_are_rejected(self):
        for url in (
            "http://127.0.0.1/admin",
            "http://localhost/login",
            "file:///etc/passwd",
            "https://user:password@example.com/job",
            "https://example.com:8443/job",
        ):
            try:
                validate_job_navigation_url(url)
            except (UnsafeJobUrl, ValueError):
                pass
            else:
                raise AssertionError(f"Unsafe URL unexpectedly accepted: {url}")

    def test_public_url_uses_the_shared_public_destination_validator(self):
        target = SimpleNamespace(url="https://jobs.example.com/role")
        with patch("auto_apply_assistant._resolve_public_url", return_value=target) as resolve:
            result = validate_job_navigation_url("https://jobs.example.com/role")
        assert result == target.url
        resolve.assert_called_once_with("https://jobs.example.com/role")

    def test_browser_route_aborts_when_destination_is_not_public(self):
        route = SimpleNamespace(
            request=SimpleNamespace(url="http://127.0.0.1/admin"),
            abort=Mock(),
            continue_=Mock(),
        )
        with patch("auto_apply_assistant.validate_job_navigation_url", side_effect=ValueError("private")):
            guard_browser_route(route)
        route.abort.assert_called_once()
        route.continue_.assert_not_called()

    def test_browser_route_continues_after_destination_validation(self):
        route = SimpleNamespace(
            request=SimpleNamespace(url="https://jobs.example.com/role"),
            abort=Mock(),
            continue_=Mock(),
        )
        with patch("auto_apply_assistant.validate_job_navigation_url", return_value=route.request.url):
            guard_browser_route(route)
        route.continue_.assert_called_once()
        route.abort.assert_not_called()

    def test_autofill_is_disabled_without_explicit_consent(self):
        page = Mock()
        result = try_autofill(
            page,
            {"first_name": "Ada", "email": "ada@example.com", "cv_pdf_path": "cv.pdf"},
            "Cover letter",
        )
        assert result == []
        page.locator.assert_not_called()

    def test_cv_upload_requires_separate_explicit_consent(self, tmp_path):
        page = Mock()
        page.locator.return_value.first.count.return_value = 0
        with patch("auto_apply_assistant.Path.exists", return_value=True):
            try_autofill(
                page,
                {"cv_pdf_path": "cv.pdf"},
                "Cover letter",
                allow_autofill=True,
                allow_cv_upload=False,
            )
        assert all("type='file'" not in str(call.args[0]) for call in page.locator.call_args_list)

    def test_status_update_preserves_existing_personal_notes(self, tmp_path):
        db_path = tmp_path / "jobs.db"
        storage = JobStorage(db_path)
        job = JobPosting(
            title="Backend Developer",
            company="Example",
            source="Example",
            url="https://jobs.example.com/role",
        )
        storage.upsert_jobs([job])
        storage.update_status(job.job_id, "yeni", "Kişisel notum silinmemeli")

        mark_status(db_path, job.job_id, "basvuruldu")

        saved = storage.list_jobs()[0]
        assert saved["status"] == "basvuruldu"
        assert saved["notes"] == "Kişisel notum silinmemeli"
