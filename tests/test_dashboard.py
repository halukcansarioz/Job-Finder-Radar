import json
from http.server import HTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.dashboard import MAX_STATUS_BODY_BYTES, create_dashboard_handler
from src.models import JobPosting
from src.storage import JobStorage


class TestLocalDashboardStatusApi(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = JobStorage(Path(self.temp_dir.name) / "dashboard.db")
        self.job = JobPosting(
            title="Python Engineer",
            company="Example",
            source="Example",
            url="https://example.com/jobs/dashboard",
        )
        self.storage.upsert_jobs([self.job])
        self.storage.update_status(self.job.job_id, "incelendi", "Önceden kaydedilmiş özel not")
        self.server = HTTPServer(("127.0.0.1", 0), create_dashboard_handler(self.storage))
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/status"
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def post(self, body, *, content_type="application/json", origin=None, host=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": content_type}
        if origin is not None:
            headers["Origin"] = origin
        if host is not None:
            headers["Host"] = host
        request = Request(self.url, data=data, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_status_change_without_notes_keeps_existing_notes(self):
        code, payload = self.post({"job_id": self.job.job_id, "status": "mulakat"}, origin=self.origin)
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        saved = self.storage.list_jobs()[0]
        self.assertEqual(saved["status"], "mulakat")
        self.assertEqual(saved["notes"], "Önceden kaydedilmiş özel not")

    def test_explicit_empty_notes_can_clear_existing_notes(self):
        code, payload = self.post(
            {"job_id": self.job.job_id, "status": "basvuruldu", "notes": ""},
            origin=self.origin,
        )
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(self.storage.list_jobs()[0]["notes"], "")

    def test_untrusted_host_header_is_rejected(self):
        code, payload = self.post(
            {"job_id": self.job.job_id, "status": "basvuruldu"},
            origin=self.origin,
            host="attacker.example",
        )
        self.assertEqual(code, 403)
        self.assertFalse(payload["ok"])
        self.assertEqual(self.storage.list_jobs()[0]["status"], "incelendi")

    def test_notes_must_be_bounded_text(self):
        code, payload = self.post(
            {"job_id": self.job.job_id, "status": "basvuruldu", "notes": "x" * 5001},
            origin=self.origin,
        )
        self.assertEqual(code, 400)
        self.assertFalse(payload["ok"])
        self.assertEqual(self.storage.list_jobs()[0]["status"], "incelendi")

    def test_cross_origin_post_is_rejected(self):
        code, payload = self.post(
            {"job_id": self.job.job_id, "status": "basvuruldu"},
            origin="http://attacker.example",
        )
        self.assertEqual(code, 403)
        self.assertFalse(payload["ok"])
        self.assertEqual(self.storage.list_jobs()[0]["status"], "incelendi")

    def test_non_json_post_is_rejected(self):
        code, payload = self.post(
            b'job_id=123&status=basvuruldu',
            content_type="application/x-www-form-urlencoded",
            origin=self.origin,
        )
        self.assertEqual(code, 415)
        self.assertFalse(payload["ok"])

    def test_oversized_post_is_rejected_before_json_parsing(self):
        code, payload = self.post(
            b" " * (MAX_STATUS_BODY_BYTES + 1),
            origin=self.origin,
        )
        self.assertEqual(code, 413)
        self.assertFalse(payload["ok"])

    def test_non_object_json_is_rejected(self):
        code, payload = self.post([], origin=self.origin)
        self.assertEqual(code, 400)
        self.assertFalse(payload["ok"])

    def test_malformed_json_is_rejected(self):
        code, payload = self.post(b"{not-json", origin=self.origin)
        self.assertEqual(code, 400)
        self.assertFalse(payload["ok"])


if __name__ == "__main__":
    unittest.main()
