import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("eval_prune", os.path.join(REPO, "scripts", "eval-prune.py"))
ep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ep)


def case(name, with_cost, without_cost, with_score=1.0, without_score=1.0, error=None):
    run = lambda c, s: {"costUsd": c, "turns": 3, "score": s, "error": error}  # noqa: E731
    return {"name": name, "arms": {"with": [run(with_cost, with_score)],
                                   "without": [run(without_cost, without_score)]}}


class Decide(unittest.TestCase):
    def test_costlier_without_gain_archives(self):
        self.assertEqual(ep.decide(case("a", 0.12, 0.10))["verdict"], "archive")

    def test_costlier_with_gain_keeps(self):
        self.assertEqual(ep.decide(case("a", 0.12, 0.10, 1.0, 0.5))["verdict"], "keep")

    def test_within_ten_percent_keeps(self):
        r = ep.decide(case("a", 0.11, 0.10))
        self.assertEqual(r["verdict"], "keep")
        self.assertEqual(r["cost_delta_pct"], 10.0)

    def test_errors_give_no_data(self):
        self.assertEqual(ep.decide(case("a", 0, 0, error="sandbox"))["verdict"], "no-data")


class Cli(unittest.TestCase):
    def test_apply_moves_only_archive_cases(self):
        with tempfile.TemporaryDirectory() as root:
            ev = os.path.join(root, "plugins", "p", "evals")
            for n in ("costly", "good"):
                os.makedirs(os.path.join(ev, n, "graders"))
            res = os.path.join(ev, "results", "2026-11-27T00-00-00Z")
            os.makedirs(res)
            data = {"startedAt": "2026-11-27T00:00:00Z", "suite": {"ablation": "with-without"},
                    "cases": [case("costly", 0.2, 0.1), case("good", 0.1, 0.1)]}
            with open(os.path.join(res, "aggregate-result.json"), "w", encoding="utf-8") as f:
                json.dump(data, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ep.main(["--root", root]), 0)
            self.assertIn("ARCHIVE  p/costly", out.getvalue())
            self.assertTrue(os.path.isdir(os.path.join(ev, "costly")))  # dry run
            with contextlib.redirect_stdout(io.StringIO()):
                ep.main(["--root", root, "--apply"])
            self.assertTrue(os.path.isdir(os.path.join(ev, "archived", "costly")))
            self.assertFalse(os.path.exists(os.path.join(ev, "costly")))
            self.assertTrue(os.path.isdir(os.path.join(ev, "good")))


if __name__ == "__main__":
    unittest.main()
