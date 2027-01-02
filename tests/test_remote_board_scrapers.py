import json
import unittest
from unittest.mock import Mock, patch

from src.scrapers.remote_boards import JobicyApiScraper, RemotiveApiScraper, RemoteOkApiScraper


class MislabelledUtf8Response:
    """A JSON response whose HTTP charset wrongly claims Latin-1."""

    def __init__(self, payload):
        self.content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.encoding = "latin-1"

    def raise_for_status(self):
        return None

    def json(self):
        return json.loads(self.content.decode(self.encoding))


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class TestRemoteBoardUrlValidation(unittest.TestCase):
    def test_accepts_valid_http_and_https_urls(self):
        from src.scrapers.remote_boards import _safe_http_url

        self.assertTrue(_safe_http_url("https://jobicy.com/jobs/123"))
        self.assertTrue(_safe_http_url("http://remoteok.com/remote-jobs/123"))
        self.assertTrue(_safe_http_url("HTTPS://remotive.com/jobs/123"))

    def test_rejects_credentials_missing_hosts_and_malformed_ports(self):
        from src.scrapers.remote_boards import _safe_http_url

        unsafe_urls = (
            "https://user:secret@jobicy.com/jobs/123",
            "https://@jobicy.com/jobs/123",
            "https:///jobs/123",
            "https://jobicy.com:invalid/jobs/123",
            "https://jobicy.com:99999/jobs/123",
            "javascript:alert(1)",
            "/jobs/123",
        )
        for url in unsafe_urls:
            with self.subTest(url=url):
                self.assertFalse(_safe_http_url(url))

    def test_rejects_non_string_and_whitespace_host_values(self):
        from src.scrapers.remote_boards import _safe_http_url

        self.assertFalse(_safe_http_url(None))
        self.assertFalse(_safe_http_url(123))
        self.assertFalse(_safe_http_url("https://bad host.example/jobs/123"))


class TestRemotiveApiScraper(unittest.TestCase):
    def test_includes_clean_description_for_work_authorization_checks(self):
        description = (
            "<p>Build reliable software services with a global team.</p>"
            "<p>" + ("General responsibilities. " * 100) + "</p>"
            "<p>Visa sponsorship available for qualified applicants.</p>"
        )
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse({
                "jobs": [{
                    "title": "Backend Engineer",
                    "company_name": "Example",
                    "url": "https://remotive.com/remote-jobs/backend-engineer",
                    "candidate_required_location": "Worldwide",
                    "publication_date": "2027-01-02",
                    "category": "Software Development",
                    "description": description,
                }]
            }),
        ):
            jobs, errors = RemotiveApiScraper().fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("Visa sponsorship available", jobs[0].summary)
        self.assertNotIn("<p>", jobs[0].summary)
        self.assertLessEqual(len(jobs[0].summary), 6000)
        self.assertEqual(jobs[0].published_at, "2027-01-02T00:00:00+00:00")


class TestJobicyApiScraper(unittest.TestCase):
    def test_maps_public_job_fields_and_cleans_html(self):
        payload = {
            "success": True,
            "jobs": [
                {
                    "id": 123,
                    "jobTitle": "Python Backend Developer",
                    "companyName": "Example Labs",
                    "url": "https://jobicy.com/jobs/python-backend",
                    "jobGeo": "Anywhere",
                    "jobIndustry": ["Engineering"],
                    "jobType": ["Full-Time"],
                    "pubDate": "2027-01-01T10:00:00+00:00",
                    "jobDescription": "<p>Build APIs <b>with Python</b>.</p><script>alert(1)</script>",
                }
            ],
        }
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ) as get:
            jobs, errors = JobicyApiScraper(limit=12, geo="anywhere,europe").fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source, "Jobicy")
        self.assertEqual(jobs[0].company, "Example Labs")
        self.assertEqual(jobs[0].location, "Anywhere")
        self.assertIn("Build APIs with Python", jobs[0].summary)
        self.assertNotIn("script", jobs[0].summary)
        self.assertEqual(jobs[0].published_at, "2027-01-01T10:00:00+00:00")
        self.assertEqual(get.call_args.kwargs["params"], {"count": 12, "geo": "anywhere,europe"})

    def test_prefers_full_description_to_excerpt_and_keeps_late_visa_terms(self):
        full_description = (
            "<p>Overview</p>" + ("Detailed role requirements. " * 90)
            + "<p>We do not offer visa sponsorship for this position.</p>"
        )
        payload = {
            "success": True,
            "jobs": [{
                "jobTitle": "Platform Engineer",
                "companyName": "Example Labs",
                "url": "https://jobicy.com/jobs/platform-engineer",
                "jobGeo": "Worldwide",
                "jobExcerpt": "Short excerpt without visa details.",
                "jobDescription": full_description,
            }],
        }
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = JobicyApiScraper().fetch()

        self.assertEqual(errors, [])
        self.assertIn("We do not offer visa sponsorship", jobs[0].summary)
        self.assertNotIn("Short excerpt", jobs[0].summary)


    def test_skips_invalid_and_unsafe_records(self):
        payload = {
            "success": True,
            "jobs": [
                {"jobTitle": "Unsafe", "companyName": "Bad", "url": "javascript:alert(1)"},
                {"jobTitle": "Missing URL", "companyName": "Bad"},
            ],
        }
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = JobicyApiScraper().fetch()

        self.assertEqual(jobs, [])
        self.assertTrue(any("geçersiz kayıt atlandı" in item for item in errors))

    def test_api_error_is_reported(self):
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse({"success": False, "error": "rate limited"}),
        ):
            jobs, errors = JobicyApiScraper().fetch()

        self.assertEqual(jobs, [])
        self.assertTrue(any("rate limited" in item for item in errors))

    def test_disabled_scraper_does_not_make_request(self):
        with patch("src.scrapers.remote_boards.requests.get") as get:
            jobs, errors = JobicyApiScraper(enabled=False).fetch()

        get.assert_not_called()
        self.assertEqual(jobs, [])
        self.assertEqual(errors, [])


class TestRemoteOkApiScraper(unittest.TestCase):
    def test_decodes_utf8_json_even_when_http_charset_is_mislabelled(self):
        payload = [
            {
                "position": "AI Product Engineer",
                "company": "NVIDIA",
                "url": "https://remoteok.com/remote-jobs/ai-engineer-1",
                "location": "Worldwide",
                "tags": ["programming"],
                "description": "NVIDIA’s team builds AI – cloud services.",
            }
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=MislabelledUtf8Response(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("NVIDIA’s", jobs[0].summary)
        self.assertIn("AI – cloud services", jobs[0].summary)
        self.assertNotIn("â", jobs[0].summary)


    def test_skips_feed_metadata_and_maps_valid_jobs(self):
        payload = [
            {"last_updated": 1798749902, "legal": "Please link back to Remote OK."},
            {
                "id": "123",
                "position": "Python Developer",
                "company": "Example Inc.",
                "url": "https://remoteok.com/remote-jobs/python-developer-123",
                "location": "Worldwide",
                "date": "2027-01-01T08:00:00+00:00",
                "tags": ["programming", "python"],
                "description": "<p>Write <b>Python</b> services.</p>",
            },
            {
                "position": "Unsafe job",
                "company": "Bad Inc.",
                "url": "javascript:alert(1)",
            },
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ) as get:
            jobs, errors = RemoteOkApiScraper(tags=["programming", "devops"]).fetch()

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source, "Remote OK")
        self.assertEqual(jobs[0].title, "Python Developer")
        self.assertEqual(jobs[0].published_at, "2027-01-01T08:00:00+00:00")
        self.assertIn("Write Python services", jobs[0].summary)
        self.assertTrue(any("geçersiz kayıt atlandı" in item for item in errors))
        self.assertNotIn("params", get.call_args.kwargs)

    def test_keeps_late_visa_conditions_beyond_old_excerpt_limit(self):
        description = (
            "<p>Join our engineering team.</p>" + ("Responsibilities and requirements. " * 100)
            + "<p>Applicants must already be authorized to work in the United States.</p>"
        )
        payload = [{
            "position": "Senior Engineer",
            "company": "Example",
            "url": "https://remoteok.com/remote-jobs/senior-engineer-visa-check",
            "location": "US Only",
            "tags": ["programming"],
            "description": description,
        }]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertIn("Applicants must already be authorized to work", jobs[0].summary)
        self.assertLessEqual(len(jobs[0].summary), 6000)


    def test_handles_malformed_api_payload(self):
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse({"jobs": []}),
        ):
            jobs, errors = RemoteOkApiScraper().fetch()

        self.assertEqual(jobs, [])
        self.assertTrue(any("ilan listesi değil" in item for item in errors))

    def test_http_failure_returns_error_without_fake_jobs(self):
        response = Mock()
        response.raise_for_status.side_effect = RuntimeError("HTTP 503")
        with patch("src.scrapers.remote_boards.requests.get", return_value=response):
            jobs, errors = RemoteOkApiScraper().fetch()

        self.assertEqual(jobs, [])
        self.assertTrue(any("HTTP 503" in item for item in errors))


    def test_applies_configured_tags_locally_and_accepts_any_matching_tag(self):
        payload = [
            {
                "position": "Python Backend Developer",
                "company": "Example Python",
                "url": "https://remoteok.com/remote-jobs/python-1",
                "tags": ["python", "backend"],
                "description": "<p>Build APIs.</p>",
            },
            {
                "position": "Marketing Manager",
                "company": "Example Marketing",
                "url": "https://remoteok.com/remote-jobs/marketing-2",
                "tags": ["marketing", "content"],
                "description": "<p>Plan campaigns.</p>",
            },
            {
                "position": "DevOps Engineer",
                "company": "Example Cloud",
                "url": "https://remoteok.com/remote-jobs/devops-3",
                "tags": ["devops", "cloud"],
                "description": "<p>Maintain infrastructure.</p>",
            },
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ) as get:
            jobs, errors = RemoteOkApiScraper(tags=["python", "devops"]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual([job.title for job in jobs], ["Python Backend Developer", "DevOps Engineer"])
        self.assertNotIn("params", get.call_args.kwargs)

    def test_without_tag_filters_keeps_all_valid_jobs(self):
        payload = [
            {
                "position": "QA Engineer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/qa-1",
                "tags": ["qa"],
            },
            {
                "position": "Designer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/design-2",
                "tags": ["design"],
            },
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 2)





    def test_repairs_legacy_latin1_decoded_utf8_in_existing_remote_job_text(self):
        legacy_description = (
            "NVIDIA" + "\u00e2\u0080\u0099" + "s AI "
            + "\u00e2\u0080\u0093" + " cloud " + "\u00c3\u00a9"
        )
        payload = [
            {
                "position": "AI Product Engineer",
                "company": "NVIDIA",
                "url": "https://remoteok.com/remote-jobs/ai-engineer-legacy",
                "location": "Worldwide",
                "description": legacy_description,
            }
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("NVIDIA’s AI – cloud é", jobs[0].summary)
        self.assertNotIn("â", jobs[0].summary)
        self.assertNotIn("Ã", jobs[0].summary)



    def test_keeps_valid_unicode_in_remote_ok_descriptions(self):
        payload = [
            {
                "position": "AI Engineer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/ai-engineer-unicode",
                "description": "NVIDIA’s café team supports İstanbul — globally.",
            }
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("NVIDIA’s café team", jobs[0].summary)
        self.assertIn("İstanbul — globally", jobs[0].summary)

    def test_repairs_nonbreaking_space_before_whitespace_normalization(self):
        legacy_description = (
            "GasBuddy." + "\u00c2\u00a0" + "We"
            + "\u00e2\u0080\u0099" + "re a global team."
        )
        payload = [
            {
                "position": "Senior Director of Engineering",
                "company": "PDI Technologies",
                "url": "https://remoteok.com/remote-jobs/director-1",
                "location": "US Only",
                "description": legacy_description,
            }
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("GasBuddy. We’re a global team.", jobs[0].summary)
        self.assertNotIn("Â", jobs[0].summary)
        self.assertNotIn("â", jobs[0].summary)

    def test_repairs_four_byte_utf8_mojibake_sequences(self):
        payload = [
            {
                "position": "AI Engineer",
                "company": "Example",
                "url": "https://remoteok.com/remote-jobs/ai-engineer-emoji",
                "description": "AI platform " + "\u00f0\u009f\u009a\u0080",
            }
        ]
        with patch(
            "src.scrapers.remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = RemoteOkApiScraper(tags=[]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertIn("AI platform 🚀", jobs[0].summary)

if __name__ == "__main__":
    unittest.main()
