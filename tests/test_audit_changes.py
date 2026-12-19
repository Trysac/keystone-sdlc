import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("audit_changes", ROOT / "scripts" / "audit-changes.py")
ac = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ac)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def ts(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z")


def row(mid, hours_ago, cwd, branch, out=1000, sidechain=False, session="s1"):
    d = {"type": "assistant", "timestamp": ts(hours_ago), "sessionId": session, "requestId": "r" + mid,
         "isSidechain": sidechain, "cwd": cwd,
         "message": {"id": mid, "model": "claude-sonnet-5-5",
                     "usage": {"input_tokens": 100, "output_tokens": out, "cache_read_input_tokens": 0}}}
    if branch is not None:
        d["gitBranch"] = branch
    return d


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


@unittest.skipUnless(shutil.which("git"), "git not available")
class CostPerChangeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-cost-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        git(self.repo, "branch", "feat/merged")
        git(self.repo, "checkout", "-q", "-b", "feat/open")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "wip")
        git(self.repo, "checkout", "-q", "main")
        self.root = self.tmp / "projects"
        r, sub = str(self.repo), str(self.repo / "src")
        rows = [
            row("m1", 2, r, "feat/merged"),
            row("m2", 3, sub, "feat/merged", sidechain=True, session="s2"),
            row("m3", 4, r, "feat/open"),
            row("m4", 5, r, "feat/deleted"),
            row("m5", 6, r, "main"),
            row("m6", 7, r, None),
            row("m9", 9, r, "HEAD"),  # detached HEAD
            row("m7", 8, str(self.tmp / "other"), "feat/merged"),  # outside the repo
            row("m8", 24 * 40, r, "feat/merged"),  # outside the window
        ]
        p = self.root / "proj" / "s.jsonl"
        p.parent.mkdir(parents=True)
        p.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")

    def analyze(self):
        return ac.analyze(self.repo, [str(self.root)], days=30, now=NOW)

    def by_branch(self, res):
        return {x["branch"]: x for x in res["branches"]}

    def test_collect_records_cwd_and_branch(self):
        resp, _ = ac.audit.collect([str(self.root)], None)
        rec = next(r for r in resp.values() if r["session"] == "s2")
        self.assertEqual(rec["cwd"], str(self.repo / "src"))
        self.assertEqual(rec["branch"], "feat/merged")

    def test_status_per_branch(self):
        b = self.by_branch(self.analyze())
        self.assertEqual(b["feat/merged"]["status"], "merged")
        self.assertEqual(b["feat/open"]["status"], "open")
        self.assertEqual(b["feat/deleted"]["status"], "gone")
        self.assertEqual(b["main"]["status"], "main")
        self.assertEqual(b["(no branch)"]["status"], "unknown")
        self.assertEqual(b["(no branch)"]["responses"], 2)  # missing + detached HEAD
        self.assertNotIn("HEAD", b)

    def test_filters_repo_and_window(self):
        b = self.by_branch(self.analyze())
        self.assertEqual(b["feat/merged"]["responses"], 2)  # m1 + m2 (subdir); m7, m8 excluded
        self.assertEqual(b["feat/merged"]["sessions"], 2)
        self.assertAlmostEqual(b["feat/merged"]["subagent_share"], 0.5)

    def test_landed_aggregates(self):
        res = self.analyze()
        b = self.by_branch(res)
        self.assertEqual(res["landed"]["count"], 2)  # merged + gone
        self.assertAlmostEqual(res["landed"]["total_usd"],
                               b["feat/merged"]["cost_usd"] + b["feat/deleted"]["cost_usd"], places=4)
        self.assertAlmostEqual(res["open_usd"], b["feat/open"]["cost_usd"], places=4)
        self.assertGreater(res["main_usd"], 0)
        self.assertGreater(res["total_usd"], res["landed"]["total_usd"])

    def test_inside_is_prefix_safe(self):
        self.assertTrue(ac.inside(os.path.join("x", "repo", "a"), os.path.join("x", "repo")))
        self.assertFalse(ac.inside(os.path.join("x", "repo2"), os.path.join("x", "repo")))

    def test_markdown_and_cli(self):
        md = ac.render_markdown(self.analyze())
        self.assertIn("| feat/merged | merged |", md)
        self.assertIn("landed changes: 2", md)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            rc = ac.main(["--repo", str(self.tmp / "nope"), "--roots", str(self.root)])
        self.assertIn("no main or master", err.getvalue())
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
