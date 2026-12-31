import json
from pathlib import Path
import tempfile
import unittest

from src.matcher import score_job, tr_lower
from src.models import JobPosting
from src.notifier import build_html_report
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
    def test_storage_deduplication_status_and_export_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            storage = JobStorage(tmp_path / "test.db")
            j = JobPosting(
                title="Python Geliştirici",
                company="HAVELSAN",
                source="HAVELSAN",
                url="havelsan-alim",
                score=80,
                category="savunma",
            )
            first = storage.upsert_jobs([j])
            second = storage.upsert_jobs([j])
            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 0)

            ok, _ = storage.update_status(j.job_id, "basvuruldu", "Kariyer sayfasından başvuruldu")
            self.assertTrue(ok)
            listed = storage.list_jobs(status="basvuruldu")
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["notes"], "Kariyer sayfasından başvuruldu")

            out_json = storage.export_json(tmp_path / "jobs.json")
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["stats"]["total"], 1)
            self.assertEqual(len(data["jobs"]), 1)
            self.assertEqual(data["jobs"][0]["title"], "Python Geliştirici")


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
                    "url": "test-url?a=1&b=2",
                }
            ]
        )
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("Test &amp; Co", html)


if __name__ == "__main__":
    unittest.main()
