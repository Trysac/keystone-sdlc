import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "statusline.py"
spec = importlib.util.spec_from_file_location("statusline", SCRIPT)
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

FULL = {
    "model": {"display_name": "Opus"},
    "context_window": {"used_percentage": 42.4},
    "cost": {"total_cost_usd": 1.234},
    "cache": {"last_miss_cause": "ttl_expired", "expires_in_seconds": 192},
    "rate_limits": {"seven_day": {"used_percentage": 31}},
}


class StatuslineTests(unittest.TestCase):
    def test_full_line(self):
        self.assertEqual(sl.format_line(FULL, now=0),
                         "Opus | ctx 42% | $1.23 | cache miss:ttl_expired | cache 3m12s | 7d 31%")

    def test_missing_fields_tolerated(self):
        self.assertEqual(sl.format_line({}), "")
        self.assertEqual(sl.format_line({"model": {"display_name": "Haiku"}}), "Haiku")
        self.assertEqual(sl.format_line({"cost": {"total_cost_usd": 0}}), "$0.00")
        self.assertEqual(sl.format_line({"cache": {}, "model": None}), "")

    def test_garbage_types_tolerated(self):
        self.assertEqual(sl.format_line(None), "")
        self.assertEqual(sl.format_line({"context_window": "x", "cost": [], "cache": 5,
                                         "rate_limits": {"seven_day": None}}), "")

    def test_expiry_timestamp_forms(self):
        self.assertIn("cache 1m00s", sl.format_line({"cache": {"expires_at": 160}}, now=100))
        self.assertIn("cache 30s", sl.format_line({"cache": {"expires_at": 1_700_000_030_000}}, now=1_700_000_000))
        self.assertIn("cache 2m00s", sl.format_line(
            {"cache": {"expires_at": "1970-01-01T00:03:20Z"}}, now=80))
        self.assertIn("cache expired", sl.format_line({"cache": {"expires_in_seconds": -5}}))

    def run_cli(self, stdin):
        return subprocess.run([sys.executable, str(SCRIPT)], input=stdin, capture_output=True,
                              text=True, timeout=30)

    def test_cli_valid_and_invalid_stdin(self):
        r = self.run_cli(json.dumps(FULL))
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.startswith("Opus | ctx 42%"))
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)
        for bad in ("", "not json", "[]"):
            r = self.run_cli(bad)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
