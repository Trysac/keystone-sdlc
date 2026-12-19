import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ab_report", os.path.join(HERE, "..", "scripts", "ab-report.py"))
ab = importlib.util.module_from_spec(spec)
sys.modules["ab_report"] = ab
spec.loader.exec_module(ab)

SANDBOX = ("A shell tool (Bash or PowerShell) was granted but this machine cannot confine it. "
           "Sandbox required but unavailable")


def run(score=1.0, cost=0.01, error=None):
    return {"score": score, "passed": score >= 1, "turns": 3, "costUsd": cost, "error": error}


def result(cases, model="haiku"):
    return {"startedAt": "2026-12-19T17:00:00Z", "suite": {"ablation": "with-without"},
            "cases": [dict(c, model=model) for c in cases]}


class ClassifyTests(unittest.TestCase):
    def test_sandbox_error_is_named(self):
        self.assertEqual(ab.classify_error(SANDBOX), "sandbox-unavailable")

    def test_other_error_kept_short(self):
        self.assertEqual(ab.classify_error("timeout after 300s"), "error")

    def test_no_error(self):
        self.assertIsNone(ab.classify_error(None))


class SummarizeTests(unittest.TestCase):
    def test_measured_case_reports_delta_and_cost(self):
        case = {"name": "guard", "arms": {
            "with": [run(1.0, 0.011), run(1.0, 0.011)],
            "without": [run(0.5, 0.010), run(0.0, 0.010)]}}
        row = ab.summarize(result([case]))[0]
        self.assertEqual(row["status"], "measured")
        self.assertEqual(row["runs"], (2, 2))
        self.assertAlmostEqual(row["score_with"], 1.0)
        self.assertAlmostEqual(row["score_without"], 0.25)
        self.assertAlmostEqual(row["score_delta"], 0.75)
        self.assertAlmostEqual(row["cost_delta_pct"], 10.0)
        self.assertEqual(row["model"], "haiku")

    def test_model_override_wins_over_case_model(self):
        data = result([{"name": "c", "arms": {"with": [run()], "without": [run()]}}])
        data["suite"]["modelOverride"] = "sonnet"
        self.assertEqual(ab.summarize(data)[0]["model"], "sonnet")

    def test_sandboxed_case_is_not_measured(self):
        case = {"name": "rm", "arms": {"with": [run(0, 0, SANDBOX)], "without": [run(0, 0, SANDBOX)]}}
        row = ab.summarize(result([case]))[0]
        self.assertEqual(row["status"], "not-measured")
        self.assertEqual(row["reason"], "sandbox-unavailable")
        self.assertIsNone(row["score_delta"])

    def test_partial_errors_are_counted(self):
        case = {"name": "mix", "arms": {"with": [run(1.0), run(0, 0, "boom")], "without": [run(0.0)]}}
        row = ab.summarize(result([case]))[0]
        self.assertEqual(row["status"], "measured")
        self.assertEqual(row["errors"], 1)
        self.assertEqual(row["runs"], (1, 1))


class RenderTests(unittest.TestCase):
    def test_markdown_never_shows_a_score_for_unmeasured_cases(self):
        rows = ab.summarize(result([
            {"name": "explore", "arms": {"with": [run(0.33, 0.003)], "without": [run(0.33, 0.003)]}},
            {"name": "rm", "arms": {"with": [run(0, 0, SANDBOX)], "without": [run(0, 0, SANDBOX)]}}]))
        md = ab.render_markdown(rows)
        self.assertIn("| explore |", md)
        self.assertIn("+0.00", md)
        rm_line = [l for l in md.splitlines() if l.startswith("| rm |")][0]
        self.assertIn("not measured (sandbox-unavailable)", rm_line)
        self.assertNotIn("0.00", rm_line)

    def test_cli_reads_json_and_writes_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "result.json")
            out = os.path.join(tmp, "ab.md")
            with open(src, "w", encoding="utf-8") as f:
                json.dump(result([{"name": "c", "arms": {"with": [run()], "without": [run(0.0)]}}]), f)
            self.assertEqual(ab.main([src, "--out", out]), 0)
            with open(out, encoding="utf-8") as f:
                self.assertIn("| c |", f.read())

    def test_cli_missing_file_exits_2(self):
        self.assertEqual(ab.main([os.path.join(HERE, "no-such-result.json")]), 2)


if __name__ == "__main__":
    unittest.main()
