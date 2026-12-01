import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import keystone_lib as lib  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


init = load("init-project")


def make_repo(root: Path) -> Path:
    files = {
        "VERSION": "1.0.0\n",
        "core/AGENTS.md": "# core\n",
        "adapters/claude/CLAUDE.md": "@AGENTS.md\n",
        "profiles/p/AGENTS.profile.md": "profile\n",
        "profiles/p/rules/r.md": "---\npaths: ['**/*.py']\n---\nrule\n",
        "profiles/p/permissions.deny.json": json.dumps({"permissions": {"deny": ["Read(./x)"]}}),
        "templates/SPEC.md": "spec\n",
        "contracts/x.json": "{}\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


class InitProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-init-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = make_repo(self.tmp / "repo")
        self.project = self.tmp / "My App"
        self.project.mkdir()
        self.vault = self.tmp / "vault"
        self.lock = self.repo / lib.LOCK_NAME

    def run_init(self, *extra, profile="p"):
        argv = ["--project", str(self.project), "--profile", profile, "--repo", str(self.repo), *extra]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = init.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_contracts_opt_in(self):
        rc, _, _ = self.run_init()
        self.assertEqual(rc, 0)
        self.assertFalse((self.project / ".claude/contracts/x.json").exists())
        rc, _, _ = self.run_init("--contracts")
        self.assertEqual(rc, 0)
        self.assertEqual((self.project / ".claude/contracts/x.json").read_text(encoding="utf-8"), "{}\n")
        lock = json.loads(self.lock.read_text(encoding="utf-8"))
        files = lock["targets"][str(self.project.resolve())]["files"]
        self.assertEqual(files[".claude/contracts/x.json"]["src"], "contracts/x.json")
        self.assertIn("!/.claude/contracts/", (self.project / ".gitignore").read_text(encoding="utf-8"))

    def test_full_init(self):
        rc, _, err = self.run_init("--vault", str(self.vault))
        self.assertEqual(rc, 0, err)
        p = self.project
        self.assertEqual((p / "CLAUDE.md").read_text(encoding="utf-8"), "@AGENTS.md\n")
        self.assertEqual((p / "AGENTS.md").read_text(encoding="utf-8"), "# core\n")
        self.assertTrue((p / ".claude/rules/r.md").is_file())
        self.assertTrue((p / "docs/templates/SPEC.md").is_file())
        settings = json.loads((p / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["permissions"]["deny"], ["Read(./x)"])
        local = json.loads((p / ".claude/settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(local["autoMemoryDirectory"], str(self.vault.resolve() / "my-app"))
        gi = (p / ".gitignore").read_text(encoding="utf-8").splitlines()
        for line in ("/.claude/*", "!/.claude/settings.json", "HANDOFF.md", ".claude/settings.local.json"):
            self.assertIn(line, gi)
        for f in p.rglob("*"):
            self.assertFalse(f.is_symlink())
        lock = json.loads(self.lock.read_text(encoding="utf-8"))
        rec = lock["targets"][str(p.resolve())]
        self.assertEqual(rec["kind"], "project")
        self.assertEqual(rec["profile"], "p")
        self.assertEqual(rec["files"]["AGENTS.md"]["src"], "core/AGENTS.md")

    def test_idempotent_and_merges_existing_settings(self):
        (self.project / ".claude").mkdir()
        (self.project / ".claude/settings.json").write_text(
            json.dumps({"permissions": {"deny": ["Read(./mine)"]}, "theme": "x"}), encoding="utf-8")
        (self.project / ".gitignore").write_text("node_modules\n", encoding="utf-8")
        self.assertEqual(self.run_init()[0], 0)
        first = {f.relative_to(self.project).as_posix(): f.read_bytes()
                 for f in self.project.rglob("*") if f.is_file()}
        self.assertEqual(self.run_init()[0], 0)
        second = {f.relative_to(self.project).as_posix(): f.read_bytes()
                  for f in self.project.rglob("*") if f.is_file() and ".bak." not in f.name}
        first = {k: v for k, v in first.items() if ".bak." not in k}
        self.assertEqual(first, second)
        settings = json.loads((self.project / ".claude/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["permissions"]["deny"], ["Read(./mine)", "Read(./x)"])
        self.assertEqual(settings["theme"], "x")
        gi = (self.project / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(gi.startswith("node_modules\n"))
        self.assertEqual(gi.count("HANDOFF.md"), 1)

    def test_existing_unmanaged_claude_md_kept(self):
        (self.project / "CLAUDE.md").write_text("mine\n", encoding="utf-8")
        rc, out, _ = self.run_init()
        self.assertEqual(rc, 0)
        self.assertIn("skip-unmanaged", out)
        self.assertEqual((self.project / "CLAUDE.md").read_text(encoding="utf-8"), "mine\n")
        lock = json.loads(self.lock.read_text(encoding="utf-8"))
        self.assertNotIn("CLAUDE.md", lock["targets"][str(self.project.resolve())]["files"])

    def test_dry_run_writes_nothing(self):
        rc, out, _ = self.run_init("--vault", str(self.vault), "--dry-run")
        self.assertEqual(rc, 0)
        self.assertEqual(list(self.project.iterdir()), [])
        self.assertFalse(self.lock.exists())
        self.assertIn("dry-run", out)

    def test_unknown_profile_fails(self):
        rc, _, err = self.run_init(profile="nope")
        self.assertEqual(rc, 2)
        self.assertIn("unknown profile", err)

    def test_synced_project_flow(self):
        # init registers the project; sync-all then verifies it after a lock refresh.
        self.assertEqual(self.run_init()[0], 0)
        sync = load("sync-all")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sync.main(["lock", "--repo", str(self.repo)]), 0)
            rc = sync.main(["verify", "--repo", str(self.repo), "--no-user"])
        self.assertEqual(rc, 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
