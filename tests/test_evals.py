import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(REPO, "evals", "run_evals.py")

_spec = importlib.util.spec_from_file_location("run_evals", RUNNER)
re_ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(re_)


def write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


class CaseTypes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "a.md", "@AGENTS.md\nhello world\n")
        write(self.root, "s.json", json.dumps({"k": 1, "env": {"X": "1"}, "deny": ["a", "b"]}))

    def tearDown(self):
        self.tmp.cleanup()

    def ok(self, case):
        return re_.run_case(self.root, case)[0]

    def test_file_exists(self):
        self.assertTrue(self.ok({"type": "file_exists", "paths": ["a.md"]}))
        self.assertFalse(self.ok({"type": "file_exists", "paths": ["nope.md"]}))

    def test_contains(self):
        self.assertTrue(self.ok({"type": "contains", "path": "a.md", "all": ["hello"]}))
        self.assertFalse(self.ok({"type": "contains", "path": "a.md", "all": ["absent"]}))

    def test_line_equals(self):
        self.assertTrue(self.ok({"type": "line_equals", "path": "a.md", "line": 1, "text": "@AGENTS.md"}))
        self.assertFalse(self.ok({"type": "line_equals", "path": "a.md", "line": 2, "text": "@AGENTS.md"}))
        self.assertFalse(self.ok({"type": "line_equals", "path": "a.md", "line": 99, "text": "x"}))

    def test_max_size(self):
        self.assertTrue(self.ok({"type": "max_size", "path": "a.md", "max_lines": 2}))
        self.assertFalse(self.ok({"type": "max_size", "path": "a.md", "max_lines": 1}))
        self.assertFalse(self.ok({"type": "max_size", "path": "a.md", "max_bytes": 5}))

    def test_skip_unless_path_missing(self):
        # Public edition ships without some plugins; their cases skip instead of failing.
        case = {"type": "contains", "path": "gone/x.md", "all": ["y"], "skip_unless": "gone"}
        self.assertEqual(re_.run_case(self.root, case), (True, "skipped: gone missing"))
        write(self.root, "gone/x.md", "z\n")
        self.assertFalse(self.ok(case))

    def test_json_values(self):
        self.assertTrue(self.ok({"type": "json_values", "path": "s.json", "values": {"k": 1, "env/X": "1"}}))
        self.assertTrue(self.ok({"type": "json_values", "path": "s.json", "values": {"env": "__exists__"}}))
        self.assertFalse(self.ok({"type": "json_values", "path": "s.json", "values": {"k": 2}}))
        self.assertFalse(self.ok({"type": "json_values", "path": "s.json", "values": {"missing": "__exists__"}}))

    def test_json_list_has(self):
        self.assertTrue(self.ok({"type": "json_list_has", "path": "s.json", "key": "deny", "values": ["a"]}))
        self.assertFalse(self.ok({"type": "json_list_has", "path": "s.json", "key": "deny", "values": ["z"]}))

    def test_not_matches_and_imports(self):
        self.assertFalse(self.ok({"type": "not_matches", "path": "a.md", "patterns": ["hello"]}))
        self.assertTrue(self.ok({"type": "not_matches", "path": "a.md", "patterns": ["zzz"]}))
        self.assertFalse(self.ok({"type": "no_at_imports", "paths": ["a.md"]}))

    def test_unknown_type(self):
        self.assertFalse(self.ok({"type": "bogus"}))

    def test_malformed_case(self):
        self.assertFalse(self.ok({"type": "contains", "path": "a.md"}))

    def test_profile_complete(self):
        write(self.root, "profiles/p/profile.json", json.dumps({
            "name": "p", "variant": "A", "lsp_plugins": [], "cli": [], "test_cmd": "t",
            "typecheck_cmd": "c", "format_cmds": {}}))
        write(self.root, "profiles/p/AGENTS.profile.md", "x\n")
        write(self.root, "profiles/p/permissions.deny.json", json.dumps({"permissions": {"deny": ["Read(a/**)"]}}))
        self.assertFalse(self.ok({"type": "profile_complete", "profiles": ["p"]}))  # no rules yet
        for n in ("r1", "r2"):
            write(self.root, "profiles/p/rules/%s.md" % n, '---\npaths:\n  - "a"\n---\nx\n')
        self.assertTrue(self.ok({"type": "profile_complete", "profiles": ["p"]}))
        write(self.root, "profiles/p/permissions.deny.json", json.dumps({"permissions": {"deny": ["bad"]}}))
        self.assertFalse(self.ok({"type": "profile_complete", "profiles": ["p"]}))


class Runner(unittest.TestCase):
    def test_exit_code_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "cases/x.json", json.dumps({"suite": "x", "cases": [
                {"id": "bad", "type": "file_exists", "paths": ["missing"]}]}))
            p = subprocess.run([sys.executable, RUNNER, "--root", d, "--cases", os.path.join(d, "cases")],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("FAIL x/bad", p.stdout)

    def test_exit_zero_on_pass_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "f", "x")
            write(d, "cases/x.json", json.dumps({"suite": "x", "cases": [
                {"id": "good", "type": "file_exists", "paths": ["f"]}]}))
            p = subprocess.run([sys.executable, RUNNER, "--root", d, "--cases", os.path.join(d, "cases"), "--json"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout)["failed"], 0)

    def test_no_cases_is_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, RUNNER, "--root", d, "--cases", os.path.join(d, "none")],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)

    def test_repo_evals_pass(self):
        p = subprocess.run([sys.executable, RUNNER], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_case_files_are_valid(self):
        for f in os.listdir(os.path.join(REPO, "evals", "cases")):
            with open(os.path.join(REPO, "evals", "cases", f), encoding="utf-8") as fh:
                data = json.load(fh)
            ids = [c["id"] for c in data["cases"]]
            self.assertEqual(len(ids), len(set(ids)), f)
            for c in data["cases"]:
                self.assertIn(c["type"], re_.TYPES)


if __name__ == "__main__":
    unittest.main()
