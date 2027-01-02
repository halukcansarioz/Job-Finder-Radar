import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import urlunparse

from src.scrapers.ats import GreenhouseApiScraper, LeverApiScraper
from src.scrapers.ats import _safe_http_url


def _sample_url(host: str, path: str) -> str:
    return urlunparse(("https", host, path, "", "", ""))


class TestLeverApiScraper(unittest.TestCase):
    def test_disabled_or_offline_returns_empty(self):
        s = LeverApiScraper([{"name": "Trendyol", "slug": "trendyol", "enabled": True}], live_scan=False)
        self.assertEqual(s.fetch(), ([], []))

    def test_parse_postings_valid_and_skips_invalid_url(self):
        sample = [
            {
                "text": "Senior Backend Engineer",
                "hostedUrl": _sample_url("jobs.lever.co", "/trendyol/abc"),
                "categories": {"location": "İstanbul", "team": "Core Commerce", "commitment": "Full-time"},
            },
            {
                "text": "Bad Link Role",
                "hostedUrl": "not-a-valid-url",
                "categories": {},
            },
        ]
        s = LeverApiScraper([{"name": "Trendyol", "slug": "trendyol", "limit": 5}])
        jobs = s._parse_postings({"name": "Trendyol", "category": "genel", "limit": 5}, sample)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Senior Backend Engineer")
        self.assertEqual(jobs[0].company, "Trendyol")
        self.assertEqual(jobs[0].location, "İstanbul")
        self.assertIn("Core Commerce", jobs[0].summary)
        self.assertEqual(jobs[0].category, "genel")

    @patch("src.scrapers.ats.requests.get")
    def test_fetch_isolates_errors(self, mock_get):
        ok_resp = MagicMock()
        ok_resp.raise_for_status.return_value = None
        ok_resp.json.return_value = [
            {"text": "Data Engineer", "hostedUrl": _sample_url("jobs.lever.co", "/ok/1"), "categories": {"location": "Remote"}}
        ]
        mock_get.side_effect = [RuntimeError("boom"), ok_resp]
        s = LeverApiScraper(
            [
                {"name": "Broken", "slug": "broken"},
                {"name": "GoodCo", "slug": "goodco"},
            ],
            live_scan=True,
        )
        jobs, errs = s.fetch()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company, "GoodCo")
        self.assertEqual(len(errs), 1)


class TestGreenhouseApiScraper(unittest.TestCase):
    def test_parse_jobs_respects_limit(self):
        payload = {
            "jobs": [
                {
                    "title": f"Engineer {i}",
                    "absolute_url": _sample_url("boards.greenhouse.io", f"/acme/jobs/{i}"),
                    "location": {"name": "Remote - Europe"},
                    "updated_at": "2027-01-02T10:00:00Z",
                }
                for i in range(5)
            ]
        }
        s = GreenhouseApiScraper([])
        jobs = s._parse_jobs({"name": "Acme", "category": "remote", "limit": 2}, payload)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0].source, "Acme (Greenhouse)")
        self.assertEqual(jobs[0].location, "Remote - Europe")


    def test_missing_employer_category_defaults_to_general(self):
        lever_payload = [
            {
                "text": "Software Engineer",
                "hostedUrl": _sample_url("jobs.lever.co", "/example/123"),
                "categories": {"location": "İstanbul"},
            }
        ]
        greenhouse_payload = {
            "jobs": [
                {
                    "title": "Backend Engineer",
                    "absolute_url": _sample_url("boards.greenhouse.io", "/example/jobs/1"),
                    "location": {"name": "İstanbul"},
                }
            ]
        }

        lever_jobs = LeverApiScraper([])._parse_postings(
            {"name": "Example", "slug": "example"}, lever_payload
        )
        greenhouse_jobs = GreenhouseApiScraper([])._parse_jobs(
            {"name": "Example", "board_token": "example"}, greenhouse_payload
        )

        self.assertEqual(lever_jobs[0].category, "genel")
        self.assertEqual(greenhouse_jobs[0].category, "genel")


class TestSafeHttpUrl(unittest.TestCase):
    def test_rejects_credentials_and_unsupported_schemes(self):
        self.assertEqual(_safe_http_url("https://user:secret@jobs.lever.co/acme/1"), "")
        self.assertEqual(_safe_http_url("https://@jobs.lever.co/acme/1"), "")
        self.assertEqual(_safe_http_url("javascript:alert(1)"), "")

    def test_rejects_missing_hosts_invalid_ports_and_whitespace_hosts(self):
        unsafe_urls = (
            "https:///acme/1",
            "https://jobs.lever.co:invalid/acme/1",
            "https://jobs.lever.co:99999/acme/1",
            "https://bad host.example/acme/1",
        )
        for url in unsafe_urls:
            with self.subTest(url=url):
                self.assertEqual(_safe_http_url(url), "")

    def test_accepts_http_and_https_urls_case_insensitively(self):
        self.assertEqual(_safe_http_url("HTTPS://jobs.lever.co/acme/1"), "HTTPS://jobs.lever.co/acme/1")
        self.assertEqual(_safe_http_url("http://boards.greenhouse.io/acme/jobs/1"), "http://boards.greenhouse.io/acme/jobs/1")




if __name__ == "__main__":
    unittest.main()
