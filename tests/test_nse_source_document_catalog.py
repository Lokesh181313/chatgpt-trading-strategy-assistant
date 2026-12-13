import json
import re
import unittest
from pathlib import Path


class Nse2026SourceDocumentCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = (Path(__file__).resolve().parents[1] / "calendar_data" /
                "nse_2026_source_documents.json")
        cls.catalog = json.loads(path.read_text(encoding="utf-8"))

    def test_catalog_has_four_official_segment_sources(self):
        self.assertEqual(self.catalog["schema_version"], 1)
        self.assertEqual(self.catalog["exchange"], "NSE")
        self.assertEqual(self.catalog["calendar_year"], 2026)
        documents = self.catalog["source_documents"]
        self.assertEqual(len(documents), 4)
        self.assertEqual(
            {item["source_reference"] for item in documents},
            {"NSE/CMTR/71775", "NSE/FAOP/71777",
             "NSE/CMTR/72260", "NSE/FAOP/72262"},
        )
        for item in documents:
            self.assertTrue(item["source_url"].startswith("https://nsearchives.nseindia.com/"))
            self.assertRegex(item["sha256"], re.compile(r"^[0-9a-f]{64}$"))
            self.assertIs(item["verified_from_uploaded_original"], True)

    def test_source_catalog_cannot_authorize_signals_or_claim_full_coverage(self):
        scope = self.catalog["evidence_scope"]
        self.assertIs(scope["signal_authorization"], False)
        self.assertIn("A complete per-date trading calendar",
                      scope["not_established"])
        self.assertIn("Intraday session windows or candle schedules",
                      scope["not_established"])


if __name__ == "__main__":
    unittest.main()
