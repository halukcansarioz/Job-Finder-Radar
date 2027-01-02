"""Real-browser smoke tests for the Job Finder Radar frontend.

These tests use a local static HTTP server and isolated browser contexts. Third-party
presentation libraries are replaced with tiny stubs so the suite focuses on the
application's own interactions and does not depend on CDN availability.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

import pytest

playwright_api = pytest.importorskip(
    "playwright.sync_api",
    reason="Install requirements-assistant.txt and Chromium to run browser E2E tests.",
)
expect = playwright_api.expect
sync_playwright = playwright_api.sync_playwright

BASE_URL = os.environ.get("JOB_FINDER_BASE_URL", "http://127.0.0.1:8765")


def _fulfil_javascript(body: str):
    def handler(route):
        route.fulfill(
            status=200,
            content_type="application/javascript; charset=utf-8",
            body=body,
        )

    return handler


@pytest.fixture()
def page():
    runtime_errors: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            locale="tr-TR",
        )
        browser_page = context.new_page()
        browser_page.set_default_timeout(15_000)
        browser_page.on("pageerror", lambda error: runtime_errors.append(str(error)))

        # Keep the tests independent of third-party CDN availability. The
        # hidden utility is the only Tailwind rule needed for tab/modal checks.
        browser_page.route(
            "https://cdn.tailwindcss.com/**",
            _fulfil_javascript(
                "const style=document.createElement('style');"
                "style.textContent='.hidden{display:none!important}';"
                "document.head.appendChild(style);"
            ),
        )
        browser_page.route(
            "**/lucide@0.460.0/dist/umd/lucide.min.js",
            _fulfil_javascript("window.lucide={createIcons:function(){}};"),
        )
        browser_page.route(
            "**/chart.js@4.4.1/dist/chart.umd.min.js",
            _fulfil_javascript(
                "window.Chart=class Chart{"
                "constructor(canvas,config){this.canvas=canvas;this.config=config;"
                "this.data=(config&&config.data)||{};}"
                "destroy(){} update(){}"
                "};"
            ),
        )
        browser_page.route(
            "**/mammoth/1.13.1/mammoth.browser.min.js",
            _fulfil_javascript(
                "window.mammoth={extractRawText:async function(){return {value:''};}};"
            ),
        )
        browser_page.route(
            "**/@supabase/supabase-js@2.121.0*",
            _fulfil_javascript("window.supabase={createClient:function(){return {};}};"),
        )
        browser_page.route("https://fonts.googleapis.com/**", lambda route: route.abort())
        browser_page.route("https://fonts.gstatic.com/**", lambda route: route.abort())

        def github_api_stub(route):
            route.fulfill(
                status=200,
                content_type="application/json",
                body='{"workflow_runs":[]}',
            )

        browser_page.route("https://api.github.com/**", github_api_stub)

        browser_page.goto(BASE_URL, wait_until="domcontentloaded", timeout=45_000)
        expect(browser_page.locator("#jobList article").first).to_be_visible(timeout=30_000)

        try:
            yield browser_page
            assert not runtime_errors, "Uncaught browser errors: " + " | ".join(runtime_errors)
        finally:
            context.close()
            browser.close()


def test_radar_renders_and_search_filter_can_be_cleared(page):
    articles = page.locator("#jobList article")
    expect(articles.first).to_be_visible()
    initial_count = articles.count()
    assert initial_count > 0

    search = page.locator("#filterSearch")
    search.fill("e2e-no-such-listing-847263")
    expect(page.locator("#radarCount")).to_contain_text("0 ilan gösteriliyor")
    expect(page.locator("#jobList")).to_contain_text("Filtreye uyan ilan bulunamadı")
    expect(articles).to_have_count(0)

    search.fill("")
    expect(articles.first).to_be_visible()
    assert articles.count() > 0


def test_user_can_add_a_job_and_find_it_after_reload(page):
    title = "E2E Tarayıcı Testi Yazılım Mühendisi"
    company = "E2E Örnek Şirket"

    page.locator("#btnAddJob").click()
    modal = page.locator("#modalAddJob")
    expect(modal).to_be_visible()

    form = page.locator("#formAddJob")
    form.locator('[name="title"]').fill(title)
    form.locator('[name="company"]').fill(company)
    form.locator('[name="location"]').fill("Kocaeli / Gebze")
    form.locator('[name="category"]').select_option("kullanici")
    form.locator('[name="status"]').select_option("yeni")
    form.locator('[name="url"]').fill("https://example.com/careers/e2e-test")
    form.locator('[name="summary"]').fill("Playwright uçtan uca test ilanı.")
    form.locator('button[type="submit"]').click()

    expect(modal).to_be_hidden()
    page.locator("#filterSearch").fill(title)
    result = page.locator("#jobList article")
    expect(result).to_have_count(1)
    expect(result.first).to_contain_text(company)

    page.reload(wait_until="domcontentloaded")
    expect(page.locator("#jobList article").first).to_be_visible(timeout=30_000)
    page.locator("#filterSearch").fill(title)
    result = page.locator("#jobList article")
    expect(result).to_have_count(1)
    expect(result.first).to_contain_text(title)


def test_preparation_item_can_be_completed_and_persisted(page):
    task = "E2E Playwright hazırlık maddesi"

    page.locator('.nav-tab[data-tab="prep"]').click()
    expect(page.locator("#tab-prep")).to_be_visible()

    page.locator("#inputPrepText").fill(task)
    page.locator("#selectPrepCat").select_option("Teknik")
    page.locator("#formAddPrep button[type='submit']").click()

    row = page.locator("#prepList > div").filter(has_text=task)
    expect(row).to_be_visible()
    checkbox = row.locator("input.prep-toggle")
    expect(checkbox).not_to_be_checked()
    checkbox.check()
    expect(checkbox).to_be_checked()
    expect(row.locator("label span")).to_have_class(re.compile(r"line-through"))

    page.reload(wait_until="domcontentloaded")
    expect(page.locator("#jobList article").first).to_be_visible(timeout=30_000)
    page.locator('.nav-tab[data-tab="prep"]').click()

    restored_row = page.locator("#prepList > div").filter(has_text=task)
    expect(restored_row).to_be_visible()
    expect(restored_row.locator("input.prep-toggle")).to_be_checked()


def test_kanban_status_change_is_persisted(page):
    page.locator('.nav-tab[data-tab="kanban"]').click()
    expect(page.locator("#tab-kanban")).to_be_visible()

    first_status = page.locator("#kanbanBoard select.status-select").first
    expect(first_status).to_be_visible()
    job_id = first_status.get_attribute("data-status-id")
    assert job_id

    current_status = first_status.input_value()
    target_status = "basvuruldu" if current_status != "basvuruldu" else "incelendi"
    first_status.select_option(target_status)

    updated_status = page.locator(
        f'#kanbanBoard select.status-select[data-status-id="{job_id}"]'
    )
    expect(updated_status).to_have_value(target_status)

    page.reload(wait_until="domcontentloaded")
    expect(page.locator("#jobList article").first).to_be_visible(timeout=30_000)
    page.locator('.nav-tab[data-tab="kanban"]').click()
    restored_status = page.locator(
        f'#kanbanBoard select.status-select[data-status-id="{job_id}"]'
    )
    expect(restored_status).to_have_value(target_status)


def test_scanned_publication_date_and_freshness_badge_are_visible(page):
    published_at = datetime.now(timezone.utc).isoformat()
    feed = {
        "generated_at": published_at,
        "stats": {"total": 2, "career_portals": 0},
        "jobs": [
            {
                "job_id": "e2e-publication-current",
                "title": "E2E Publication Freshness Python Engineer",
                "company": "E2E Publication Company",
                "source": "Remotive",
                "url": "https://example.com/jobs/e2e-publication-current",
                "location": "Worldwide",
                "category": "remote",
                "listing_type": "job",
                "summary": "Python backend engineer.",
                "score": 80,
                "discovered_at": published_at,
                "published_at": published_at,
                "last_seen_at": published_at,
                "availability": "unknown",
                "source_links": []
            },
            {
                "job_id": "e2e-publication-unknown",
                "title": "E2E Publication Unknown Date QA Engineer",
                "company": "E2E Undated Company",
                "source": "Company careers",
                "url": "https://example.com/jobs/e2e-publication-unknown",
                "location": "Kocaeli",
                "category": "genel",
                "listing_type": "job",
                "summary": "QA engineer with no source date.",
                "score": 70,
                "discovered_at": published_at,
                "last_seen_at": published_at,
                "availability": "unknown",
                "source_links": []
            }
        ]
    }

    await page.evaluate(
        """async (payload) => {
            const originalFetch = window.fetch;
            window.fetch = async function (input, init) {
                if (String(input).includes("data/jobs.json")) {
                    return new Response(JSON.stringify(payload), {
                        status: 200,
                        headers: {"Content-Type": "application/json; charset=utf-8"}
                    });
                }
                return originalFetch.call(this, input, init);
            };
            try {
                await syncFromScannedJson();
            } finally {
                window.fetch = originalFetch;
            }
        }""",
        feed
    )
    expect(page.locator("#jobList")).to_contain_text("E2E Publication Freshness Python Engineer")

    page.locator("#filterSearch").fill("E2E Publication Freshness Python Engineer")
    current = page.locator("#jobList article")
    expect(current).to_have_count(1)
    expect(current.first.locator('[data-publication-freshness="new"]')).to_have_text("Yeni")
    expected_date = page.evaluate(
        "(value) => new Date(value).toLocaleDateString('tr-TR', "
        "{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})",
        published_at
    )
    expect(current.first).to_contain_text("Yayın: " + expected_date)
    expect(current.first).to_contain_text("Eklendi:")

    page.locator("#filterSearch").fill("E2E Publication Unknown Date QA Engineer")
    undated = page.locator("#jobList article")
    expect(undated).to_have_count(1)
    expect(undated.first.locator("[data-publication-freshness]")).to_have_count(0)
    expect(undated.first).not_to_contain_text("Yayın:")
