import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = ROOT / "contracts"


def load(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


class FixRoundCapTests(unittest.TestCase):
    def setUp(self):
        self.policy = load("harness-policy.json")
        self.bounds = load("item-spec.v1.schema.json")["properties"]["fix_round_cap"]

    def assert_in_bounds(self, value):
        self.assertIsInstance(value, int)
        self.assertGreaterEqual(value, self.bounds["minimum"])
        self.assertLessEqual(value, self.bounds["maximum"])

    def test_default_cap_stays_four(self):
        self.assertEqual(self.policy["fix_round_cap"], 4)

    def test_kotlin_gets_six_rounds(self):
        self.assertEqual(self.policy["fix_round_cap_by_lang"], {"kotlin": 6})

    def test_language_caps_fit_item_spec_bounds(self):
        for lang, cap in self.policy["fix_round_cap_by_lang"].items():
            self.assertEqual(lang, lang.lower())
            self.assert_in_bounds(cap)


V2_CODES = ["CONTRACT_FROZEN", "SPEC_UNCOVERED_RULE", "TEST_LOCK_VIOLATION",
            "INFRA_QUARANTINE", "NO_PROGRESS", "ROUND_CAP", "SEC_SLOPSQUAT"]


class LedgerBatchSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.ledger = load("run-ledger.v2.schema.json")
        self.props = self.ledger["properties"]

    def test_v2_ledgers_stay_valid(self):
        self.assertEqual(self.props["schema"], {"const": "run-ledger.v2"})
        self.assertEqual(self.ledger["required"],
                         ["schema", "run_id", "started_at", "pricing_verified_on", "calls", "harness_events"])

    def test_batch_submissions_are_append_only_rows(self):
        subs = self.props["batch_submissions"]
        self.assertEqual(subs["type"], "array")
        row = subs["items"]
        self.assertFalse(row["additionalProperties"])
        self.assertEqual(row["required"], ["item_id", "at", "provider_batch_id", "model", "est_cost_usd"])
        self.assertEqual(row["properties"]["est_cost_usd"], {"type": "number", "minimum": 0})
        self.assertIn("batch_submissions", self.ledger["description"])

    def test_calls_can_settle_a_submission(self):
        call = self.props["calls"]["items"]
        self.assertEqual(call["properties"]["provider_batch_id"]["type"], "string")
        self.assertNotIn("provider_batch_id", call["required"])

    def test_new_event_codes_keep_old_ones(self):
        codes = self.props["harness_events"]["items"]["properties"]["code"]["enum"]
        self.assertEqual(codes, V2_CODES + ["PAUSED", "HELD_FOR_HAND_FIX"])


class GateStalenessTests(unittest.TestCase):
    def setUp(self):
        self.gate = load("severity-gate.json")

    def test_findings_must_match_audited_head(self):
        self.assertEqual(self.gate["staleness"], {
            "require_audited_sha": True,
            "on_missing_sha": "stale",
            "on_sha_mismatch": "stale",
            "on_stale": "reaudit",
            "stale_findings_count": False,
            "stale_blocks_publish": True,
        })

    def test_block_levels_unchanged(self):
        self.assertEqual(self.gate["schema"], "severity-gate.v1")
        self.assertEqual(self.gate["block_publish"], ["CRIT", "HIGH"])


if __name__ == "__main__":
    unittest.main()
