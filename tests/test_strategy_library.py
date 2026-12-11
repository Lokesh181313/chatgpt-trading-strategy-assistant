import unittest
from strategy_library import list_research_playbooks


class StrategyLibraryTests(unittest.TestCase):
    def test_library_is_nonempty_and_nothing_is_live_approved(self):
        result = list_research_playbooks()
        self.assertGreaterEqual(result["count"], 4)
        self.assertFalse(result["all_live_approved"])
        self.assertTrue(all(x["evidence_status"] in {
            "UNTESTED_HYPOTHESIS", "UNVALIDATED_HYPOTHESIS"
        } for x in result["playbooks"]))

    def test_playbook_ids_are_unique_and_sources_are_traceable(self):
        items = list_research_playbooks()["playbooks"]
        ids = [x["strategy_id"] for x in items]
        self.assertEqual(len(ids), len(set(ids)))
        for item in items:
            if item["evidence_status"] == "UNTESTED_HYPOTHESIS":
                self.assertTrue(item["source_references"])
                for source in item["source_references"]:
                    self.assertTrue(source["url"].startswith("https://"))

    def test_smc_hypothesis_is_not_misrepresented_as_sourced_evidence(self):
        items = list_research_playbooks()["playbooks"]
        smc = next(x for x in items if x["strategy_id"].startswith("smc_"))
        self.assertEqual(smc["evidence_status"], "UNVALIDATED_HYPOTHESIS")
        self.assertEqual(smc["source_references"], [])

    def test_returns_defensive_copy(self):
        first = list_research_playbooks()
        first["playbooks"][0]["name"] = "changed"
        second = list_research_playbooks()
        self.assertNotEqual(second["playbooks"][0]["name"], "changed")


if __name__ == "__main__":
    unittest.main()
