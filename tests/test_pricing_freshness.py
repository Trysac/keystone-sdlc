import importlib.util
import json
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("keystone_verify", ROOT / "scripts" / "verify.py")
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)


class PricingFreshnessTests(unittest.TestCase):
    def table(self, verified_on="2026-11-29", days=30):
        return {"verified_on": verified_on, "stale_after_days": days}

    def test_fresh_on_last_allowed_day(self):
        status, _ = verify.pricing_status(self.table(), date(2026, 12, 29))
        self.assertEqual(status, "PASS")

    def test_warns_once_stale(self):
        status, detail = verify.pricing_status(self.table(), date(2026, 12, 30))
        self.assertEqual(status, "WARN")
        self.assertIn("2026-11-29", detail)
        self.assertIn("31", detail)

    def test_malformed_table_fails(self):
        for bad in ({}, {"verified_on": "yesterday", "stale_after_days": 30},
                    {"verified_on": "2026-11-29"}):
            self.assertEqual(verify.pricing_status(bad, date(2026, 12, 1))[0], "FAIL", bad)

    def test_repo_table_is_well_formed(self):
        data = json.loads((ROOT / "contracts" / "pricing.json").read_text(encoding="utf-8"))
        today = date.fromisoformat(data["verified_on"]) + timedelta(days=1)
        self.assertEqual(verify.pricing_status(data, today)[0], "PASS")

    def test_warn_does_not_fail_the_gate(self):
        self.assertEqual(verify.exit_code([("a", "PASS", ""), ("b", "WARN", ""), ("c", "SKIP", "")]), 0)
        self.assertEqual(verify.exit_code([("a", "WARN", ""), ("b", "FAIL", "")]), 1)


if __name__ == "__main__":
    unittest.main()
