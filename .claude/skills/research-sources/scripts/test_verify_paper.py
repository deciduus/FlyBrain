from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest
from urllib.error import URLError


MODULE_PATH = Path(__file__).with_name("verify_paper.py")
SPEC = importlib.util.spec_from_file_location("verify_paper", MODULE_PATH)
verify_paper = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(verify_paper)

TITLE = "Functional connectivity and selective odor responses of excitatory local interneurons in Drosophila antennal lobe."
CORRECT_DOI = "10.1016/j.neuron.2010.08.025"
WRONG_DOI = "10.1016/j.neuron.2010.08.040"


def record(*, title=TITLE.rstrip("."), doi=CORRECT_DOI, year=2010,
           journal="Neuron", page="1021-1033", authors=None):
    # Synthetic fixture shape; live evidence below this test suite is the
    # bibliographic authority.
    families = authors or ["Huang", "Zhang", "Qiao", "Hu", "Wang"]
    return {
        "title": [title],
        "DOI": doi,
        "author": [{"family": family} for family in families],
        "published-print": {"date-parts": [[year, 9]]},
        "container-title": [journal],
        "volume": "67",
        "issue": "6",
        "page": page,
        "URL": f"https://doi.org/{doi}",
    }


def expectation(**changes):
    value = {"title": TITLE, "doi": CORRECT_DOI, "authors": ["Huang", "Zhang", "Qiao", "Hu", "Wang"],
             "year": 2010, "journal": "Neuron", "pages": "1021–1033"}
    value.update(changes)
    return value


class VerifyPaperTests(unittest.TestCase):
    def test_wrong_resolving_doi_is_rejected_without_title_fallback(self):
        mri = record(
            title="Structural MRI of pediatric brain development: what have we learned and where are we going?",
            doi=WRONG_DOI,
            authors=["Giedd", "Rapoport"],
        )
        result = verify_paper.verify(expectation(doi=WRONG_DOI), lambda _: {"message": mri})
        self.assertEqual(result["status"], "metadata_mismatch")
        self.assertEqual(result["canonical_metadata"]["doi"], WRONG_DOI)
        self.assertFalse(next(item for item in result["fields_checked"] if item["field"] == "title")["match"])

    def test_close_title_punctuation_and_page_dash_match(self):
        result = verify_paper.verify(expectation(doi=None), lambda _: {"message": {"items": [record()]}})
        self.assertEqual(result["status"], "metadata_match")
        self.assertTrue(all(item["match"] for item in result["fields_checked"]))
        self.assertEqual(result["scope"], "fulltext_unread")
        self.assertNotEqual(verify_paper.normalized("red ox"), verify_paper.normalized("redox"))

    def test_title_search_without_canonical_doi_is_unresolved(self):
        missing_doi = record(doi=None)
        result = verify_paper.verify(expectation(doi=None), lambda _: {"message": {"items": [missing_doi]}})
        self.assertEqual(result["status"], "unresolved")
        self.assertIn("no canonical DOI", result["error"])

    def test_title_search_with_two_matching_dois_is_unresolved(self):
        other = record(doi="10.9999/synthetic-neighbor")
        result = verify_paper.verify(
            expectation(doi=None),
            lambda _: {"message": {"items": [record(), other]}},
        )
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["candidate_dois"], [CORRECT_DOI, "10.9999/synthetic-neighbor"])

    def test_missing_required_metadata_fails_closed(self):
        missing = record()
        missing.pop("title")
        result = verify_paper.verify(expectation(), lambda _: {"message": missing})
        self.assertEqual(result["status"], "metadata_mismatch")
        self.assertIsNone(result["canonical_metadata"]["title"])

    def test_supplied_author_year_and_pages_each_must_match(self):
        for field, wrong in (("authors", ["Huang", "NotAnAuthor"]), ("year", 2011), ("pages", "1-2")):
            with self.subTest(field=field):
                result = verify_paper.verify(expectation(**{field: wrong}), lambda _: {"message": record()})
                self.assertEqual(result["status"], "metadata_mismatch")
                self.assertFalse(next(item for item in result["fields_checked"] if item["field"] == field)["match"])

    def test_http_failure_is_unresolved(self):
        def fail(_):
            raise URLError("offline")

        result = verify_paper.verify(expectation(), fail)
        self.assertEqual(result["status"], "unresolved")
        self.assertIn("offline", result["error"])


if __name__ == "__main__":
    unittest.main()
