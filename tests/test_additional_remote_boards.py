from __future__ import annotations

import json
import unittest
from unittest.mock import Mock, patch

from src.scrapers.additional_remote_boards import (
    ArbeitnowApiScraper,
    HimalayasApiScraper,
    WeWorkRemotelyRssScraper,
)


class FakeResponse:
    def __init__(self, payload=None, content=None, error=None):
        self.content = content if content is not None else json.dumps(payload).encode("utf-8")
        self.text = self.content.decode("utf-8", errors="replace")
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise RuntimeError(self.error)

    def json(self):
        return json.loads(self.content.decode("utf-8"))


def himalayas_job(**changes):
    item = {
        "title": "Senior Python Engineer",
        "companyName": "Example Software",
        "companySlug": "example-software",
        "applicationLink": "https://himalayas.app/companies/example-software/jobs/senior-python-engineer?utm_source=api",
        "guid": "https://himalayas.app/companies/example-software/jobs/senior-python-engineer",
        "locationRestrictions": ["Turkey", "Germany"],
        "timezoneRestrictions": [0, 1, 2, 3],
        "categories": ["Engineering", "Backend"],
        "seniority": ["Senior"],
        "employmentType": "Full Time",
        "minSalary": 70000,
        "maxSalary": 90000,
        "currency": "EUR",
        "salaryPeriod": "annual",
        "pubDate": 1798761600,
        "expiryDate": 4102444800,
        "excerpt": "Build reliable Python systems.",
        "description": "<p>Build reliable <strong>Python</strong> systems and APIs.</p>",
    }
    item.update(changes)
    return item


class TestHimalayasApiScraper(unittest.TestCase):
    def test_keeps_application_link_unchanged_and_maps_attribution_details(self):
        item = himalayas_job()
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse({"jobs": [item]}),
        ) as get:
            jobs, errors = HimalayasApiScraper(
                limit=1, queries=["python engineer"]
            ).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.source, "Himalayas")
        self.assertEqual(job.category, "remote")
        self.assertEqual(job.url, item["applicationLink"])
        self.assertEqual(job.source_url, item["guid"])
        self.assertEqual(job.published_at, "2027-01-01T00:00:00+00:00")
        self.assertEqual(job.expires_at, "2100-01-01T00:00:00+00:00")
        self.assertIn("Turkey, Germany", job.location)
        self.assertIn("EUR 70000–90000", job.summary)
        self.assertIn("Build reliable Python systems and APIs", job.summary)
        self.assertEqual(job.job_id, jobs[0].job_id)
        self.assertEqual(get.call_args.kwargs["params"], {"q": "python engineer", "page": 1})

    def test_worldwide_empty_restrictions_are_not_inferred_as_country_restricted(self):
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse({"jobs": [himalayas_job(locationRestrictions=[])]}),
        ):
            jobs, errors = HimalayasApiScraper(limit=1, queries=["software engineer"]).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(jobs[0].location, "Worldwide")

    def test_deduplicates_same_guid_returned_by_multiple_search_queries(self):
        item = himalayas_job()
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[
                FakeResponse({"jobs": [item]}),
                FakeResponse({"jobs": [item]}),
            ],
        ) as get:
            jobs, errors = HimalayasApiScraper(
                limit=1, queries=["python", "backend"]
            ).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(get.call_count, 2)

    def test_skips_expired_jobs_and_non_himalayas_apply_links(self):
        payload = {
            "jobs": [
                himalayas_job(guid="expired", expiryDate=1),
                himalayas_job(
                    guid="unsafe",
                    applicationLink="https://jobs.example.com/apply/123",
                ),
            ]
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[
                FakeResponse(payload),
                FakeResponse({"jobs": []}),
            ],
        ):
            jobs, errors = HimalayasApiScraper(queries=["python"]).fetch()

        self.assertEqual(jobs, [])
        self.assertTrue(any("geçersiz veya süresi dolmuş" in error for error in errors))

    def test_queries_are_interleaved_instead_of_first_query_filling_the_limit(self):
        query_one = [
            himalayas_job(
                guid="https://himalayas.app/companies/example/jobs/python-one",
                applicationLink="https://himalayas.app/companies/example/jobs/python-one",
            ),
            himalayas_job(
                guid="https://himalayas.app/companies/example/jobs/python-two",
                applicationLink="https://himalayas.app/companies/example/jobs/python-two",
            ),
        ]
        query_two = [
            himalayas_job(
                guid="https://himalayas.app/companies/example/jobs/qa-one",
                applicationLink="https://himalayas.app/companies/example/jobs/qa-one",
                title="QA Automation Engineer",
            ),
            himalayas_job(
                guid="https://himalayas.app/companies/example/jobs/qa-two",
                applicationLink="https://himalayas.app/companies/example/jobs/qa-two",
                title="Senior QA Engineer",
            ),
        ]
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[
                FakeResponse({"jobs": query_one}),
                FakeResponse({"jobs": query_two}),
            ],
        ) as get:
            jobs, errors = HimalayasApiScraper(
                limit=4, queries=["python", "QA"]
            ).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 4)
        self.assertEqual(
            [job.title for job in jobs],
            [
                "Senior Python Engineer",
                "QA Automation Engineer",
                "Senior Python Engineer",
                "Senior QA Engineer",
            ],
        )
        self.assertEqual(get.call_count, 2)

    def test_search_paginates_short_nonempty_pages_and_deduplicates_across_queries(self):
        shared = himalayas_job()
        second = himalayas_job(
            guid="https://himalayas.app/companies/example/jobs/second",
            applicationLink="https://himalayas.app/companies/example/jobs/second",
            title="Second Python Engineer",
        )
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[
                FakeResponse({"jobs": [shared]}),
                FakeResponse({"jobs": [shared]}),
                FakeResponse({"jobs": [second]}),
                FakeResponse({"jobs": []}),
            ],
        ) as get:
            jobs, errors = HimalayasApiScraper(
                limit=2, queries=["python", "backend"], max_pages_per_query=2
            ).fetch()

        self.assertEqual(errors, [])
        self.assertEqual([job.title for job in jobs], ["Senior Python Engineer", "Second Python Engineer"])
        self.assertEqual(get.call_count, 4)
        self.assertEqual(
            [call.kwargs["params"] for call in get.call_args_list],
            [
                {"q": "python", "page": 1},
                {"q": "backend", "page": 1},
                {"q": "python", "page": 2},
                {"q": "backend", "page": 2},
            ],
        )

    def test_failure_for_one_query_does_not_stop_other_queries(self):
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[
                RuntimeError("HTTP 503"),
                FakeResponse({"jobs": [himalayas_job()]}),
            ],
        ):
            jobs, errors = HimalayasApiScraper(
                limit=1, queries=["python", "QA engineer"]
            ).fetch()

        self.assertEqual(len(jobs), 1)
        self.assertTrue(any("HTTP 503" in error for error in errors))


class TestWeWorkRemotelyRssScraper(unittest.TestCase):
    @staticmethod
    def rss(items):
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<rss version='2.0'><channel><title>We Work Remotely</title>"
            + "".join(items)
            + "</channel></rss>"
        ).encode("utf-8")

    @staticmethod
    def item(
        title="Example Company: Senior DevOps Engineer: Platform",
        link="https://weworkremotely.com/remote-jobs/example-senior-devops",
        guid="https://weworkremotely.com/remote-jobs/example-senior-devops",
        expires="Tue, 06 Oct 2099 18:48:42 +0000",
    ):
        return (
            "<item>"
            f"<title>{title}</title>"
            f"<link>{link}</link>"
            f"<guid>{guid}</guid>"
            "<region>Anywhere in the World</region>"
            "<country>🇨🇦 Canada</country>"
            "<state>Ontario</state>"
            "<skills>Python, Kubernetes</skills>"
            "<category>DevOps and System Admin</category>"
            "<type>Full-Time</type>"
            "<pubDate>Mon, 04 Jan 2027 09:00:00 +0000</pubDate>"
            f"<expires_at>{expires}</expires_at>"
            "<description>&lt;p&gt;Operate &lt;strong&gt;Python&lt;/strong&gt; infrastructure.&lt;/p&gt;</description>"
            "</item>"
        )

    def test_parses_company_title_and_keeps_original_wwr_link(self):
        xml = self.rss([self.item()])
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(content=xml),
        ):
            jobs, errors = WeWorkRemotelyRssScraper().fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.company, "Example Company")
        self.assertEqual(job.title, "Senior DevOps Engineer: Platform")
        self.assertEqual(job.source, "We Work Remotely")
        self.assertEqual(job.url, "https://weworkremotely.com/remote-jobs/example-senior-devops")
        self.assertEqual(job.location, "🇨🇦 Canada")
        self.assertEqual(job.published_at, "2027-01-04T09:00:00+00:00")
        self.assertEqual(job.expires_at, "2099-10-06T18:48:42+00:00")
        self.assertIn("Operate Python infrastructure", job.summary)

    def test_skips_expired_unsafe_and_duplicate_feed_items(self):
        xml = self.rss([
            self.item(),
            self.item(),
            self.item(
                title="Expired Co: Engineer",
                link="https://weworkremotely.com/remote-jobs/expired",
                expires="Tue, 06 Oct 2020 18:48:42 +0000",
            ),
            self.item(
                title="Bad Co: Engineer",
                link="https://evil.example/remote-jobs/fake",
                guid="https://evil.example/remote-jobs/fake",
            ),
        ])
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(content=xml),
        ):
            jobs, errors = WeWorkRemotelyRssScraper().fetch()

        self.assertEqual(len(jobs), 1)
        self.assertTrue(any("geçersiz veya süresi dolmuş" in error for error in errors))

    def test_empty_valid_feed_is_not_reported_as_a_source_failure(self):
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(content=self.rss([])),
        ):
            jobs, errors = WeWorkRemotelyRssScraper().fetch()

        self.assertEqual(jobs, [])
        self.assertEqual(errors, [])

    def test_rejects_untrusted_custom_feed_url_before_network_request(self):
        with patch("src.scrapers.additional_remote_boards.requests.get") as get:
            jobs, errors = WeWorkRemotelyRssScraper(
                feed_url="https://evil.example/jobs.rss"
            ).fetch()

        get.assert_not_called()
        self.assertEqual(jobs, [])
        self.assertTrue(any("Güvenilmeyen" in error for error in errors))


class TestArbeitnowApiScraper(unittest.TestCase):
    @staticmethod
    def row(**changes):
        item = {
            "slug": "python-engineer-gebze-123",
            "company_name": "Example Systems",
            "title": "Remote Python Engineer",
            "description": "<p>Build <strong>Python</strong> APIs.</p>",
            "remote": True,
            "url": "https://www.arbeitnow.com/jobs/companies/example-systems/python-engineer-gebze-123",
            "tags": ["Python", "Backend"],
            "job_types": ["Full-time"],
            "location": "Turkey",
            "created_at": 4102444800,
        }
        item.update(changes)
        return item

    def test_maps_only_remote_jobs_and_preserves_arbeitnow_job_url(self):
        payload = {
            "data": [
                self.row(),
                self.row(slug="onsite-1", remote=False, title="On-site Engineer"),
                self.row(slug="unsafe-1", url="javascript:alert(1)"),
            ],
            "links": {"next": None},
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ) as get:
            jobs, errors = ArbeitnowApiScraper(remote_only=True).fetch()

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].source, "Arbeitnow")
        self.assertEqual(jobs[0].url, payload["data"][0]["url"])
        self.assertEqual(jobs[0].location, "Turkey")
        self.assertEqual(jobs[0].published_at, "2100-01-01T00:00:00+00:00")
        self.assertIn("Build Python APIs", jobs[0].summary)
        self.assertTrue(any("filtre veya veri doğrulaması" in error for error in errors))
        self.assertEqual(get.call_args.kwargs["params"], {"page": 1})

    def test_remote_only_can_be_disabled_explicitly(self):
        payload = {
            "data": [
                self.row(remote=False, slug="onsite", title="On-site Engineer"),
            ]
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ):
            jobs, errors = ArbeitnowApiScraper(remote_only=False).fetch()

        self.assertEqual(errors, [])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].category, "genel")

    def test_follows_valid_next_page_until_limit_is_reached(self):
        first = {
            "data": [
                self.row(),
                self.row(slug="onsite-1", remote=False, title="On-site Engineer"),
            ],
            "links": {
                "next": "https://www.arbeitnow.com/api/job-board-api?page=2",
            },
        }
        second = {
            "data": [
                self.row(slug="python-two", title="Second Remote Python Engineer"),
                self.row(slug="python-three", title="Third Remote Python Engineer"),
            ],
            "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=3"},
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[FakeResponse(first), FakeResponse(second)],
        ) as get:
            jobs, errors = ArbeitnowApiScraper(limit=3, max_pages=5).fetch()

        self.assertEqual(len(errors), 1)
        self.assertIn("filtre veya veri doğrulamasından geçemedi", errors[0])
        self.assertEqual(len(jobs), 3)
        self.assertEqual(
            [job.title for job in jobs],
            [
                "Remote Python Engineer",
                "Second Remote Python Engineer",
                "Third Remote Python Engineer",
            ],
        )
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"], {"page": 1})
        self.assertEqual(
            get.call_args_list[1].args[0],
            "https://www.arbeitnow.com/api/job-board-api?page=2",
        )
        self.assertIsNone(get.call_args_list[1].kwargs["params"])

    def test_rejects_untrusted_next_page_without_following_it(self):
        payload = {
            "data": [self.row()],
            "links": {"next": "https://evil.example/api/job-board-api?page=2"},
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(payload),
        ) as get:
            jobs, errors = ArbeitnowApiScraper(limit=50).fetch()

        self.assertEqual(len(jobs), 1)
        self.assertTrue(any("güvenilmeyen" in error.lower() for error in errors))
        self.assertEqual(get.call_count, 1)

    def test_stops_when_next_page_link_cycles_to_an_already_seen_page(self):
        page_two = {
            "data": [self.row(slug="python-two")],
            "links": {
                "next": "https://www.arbeitnow.com/api/job-board-api",
            },
        }
        page_one = {
            "data": [self.row()],
            "links": {
                "next": "https://www.arbeitnow.com/api/job-board-api?page=2",
            },
        }
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            side_effect=[FakeResponse(page_one), FakeResponse(page_two)],
        ) as get:
            jobs, errors = ArbeitnowApiScraper(limit=50).fetch()

        self.assertEqual(len(jobs), 2)
        self.assertTrue(any("döngü" in error for error in errors))
        self.assertEqual(get.call_count, 2)

    def test_invalid_response_and_http_errors_are_reported_without_fake_jobs(self):
        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse({"unexpected": []}),
        ):
            jobs, errors = ArbeitnowApiScraper().fetch()
        self.assertEqual(jobs, [])
        self.assertTrue(any("data alanı liste değil" in error for error in errors))

        with patch(
            "src.scrapers.additional_remote_boards.requests.get",
            return_value=FakeResponse(error="HTTP 503"),
        ):
            jobs, errors = ArbeitnowApiScraper().fetch()
        self.assertEqual(jobs, [])
        self.assertTrue(any("HTTP 503" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
