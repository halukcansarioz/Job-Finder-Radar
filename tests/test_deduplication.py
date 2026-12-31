import unittest

from src.deduplication import (
    are_duplicate_postings,
    build_duplicate_key,
    descriptions_match,
    normalize_company,
    normalize_text,
)


DESCRIPTION = (
    "Backend platform services development with Python, PostgreSQL, Docker "
    "and Kubernetes. The engineer will maintain APIs, write automated tests, "
    "review code and collaborate with product teams."
)


class TestDuplicateNormalization(unittest.TestCase):
    def test_turkish_characters_and_company_legal_suffixes_are_normalized(self):
        self.assertEqual(normalize_text("GÖMÜLÜ Yazılım İŞİ"), "gomulu yazilim isi")
        self.assertEqual(normalize_company("ASELSAN A.Ş."), "aselsan")
        self.assertEqual(normalize_company("ACME Teknoloji Ltd. Şti."), "acme teknoloji")

    def test_missing_location_does_not_create_duplicate_key(self):
        self.assertIsNone(build_duplicate_key({
            "company": "Example", "title": "Backend Developer",
            "location": "Belirtilmemiş",
        }))

    def test_same_company_title_location_and_similar_description_match(self):
        first = {
            "company": "Example Teknoloji A.Ş.",
            "title": "Backend Developer",
            "location": "İstanbul",
            "summary": DESCRIPTION,
        }
        second = {
            "company": "EXAMPLE Teknoloji",
            "title": "Backend Developer",
            "location": "ISTANBUL",
            "summary": DESCRIPTION + " Candidates should communicate clearly.",
        }
        self.assertTrue(are_duplicate_postings(first, second))

    def test_different_location_does_not_match(self):
        first = {
            "company": "Example", "title": "Backend Developer",
            "location": "İstanbul", "summary": DESCRIPTION,
        }
        second = dict(first, location="Ankara")
        self.assertFalse(are_duplicate_postings(first, second))

    def test_different_title_does_not_match(self):
        first = {
            "company": "Example", "title": "Backend Developer",
            "location": "İstanbul", "summary": DESCRIPTION,
        }
        second = dict(first, title="Senior Backend Developer")
        self.assertFalse(are_duplicate_postings(first, second))

    def test_distinct_descriptions_are_not_merged_even_when_metadata_matches(self):
        first = {
            "company": "Example", "title": "Backend Developer",
            "location": "İstanbul", "summary": DESCRIPTION,
        }
        second = dict(first, summary=(
            "We are hiring a database administrator to manage Oracle clusters, "
            "backup policies, replication, query performance and data recovery."
        ))
        self.assertFalse(are_duplicate_postings(first, second))

    def test_empty_or_short_descriptions_are_not_enough_for_cross_source_merge(self):
        self.assertFalse(descriptions_match("", ""))
        self.assertFalse(descriptions_match("Python developer", "Python developer"))


if __name__ == "__main__":
    unittest.main()
