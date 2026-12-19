import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import keystone_lib as lib  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen = load("gen-adapters")
init = load("init-project")

RULE = '---\npaths:\n  - "**/*.py"\n  - "src/**"\n---\n# Py rule\n- body\n'


def make_repo(root: Path) -> Path:
    files = {
        "VERSION": "1.0.0\n",
        "core/AGENTS.md": "# core\n",
        "adapters/claude/CLAUDE.md": "@AGENTS.md\n",
        "profiles/p/AGENTS.profile.md": "# Profile: p\n- x\n",
        "profiles/p/rules/r.md": RULE,
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def quiet(fn, *a, **k):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = fn(*a, **k)
    return rc, out.getvalue(), err.getvalue()


class GenAdaptersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-adapt-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = make_repo(self.tmp / "repo")

    def test_rule_becomes_mdc_with_globs(self):
        out = gen.cursor_outputs(self.repo)
        mdc = out["adapters/cursor/rules/p/r.mdc"]
        self.assertTrue(mdc.startswith("---\ndescription: Py rule\nglobs: **/*.py,src/**\nalwaysApply: false\n---\n"))
        self.assertIn("- body", mdc)
        self.assertNotIn("paths:", mdc)

    def test_profile_index_always_applies(self):
        mdc = gen.cursor_outputs(self.repo)["adapters/cursor/rules/p/00-profile.mdc"]
        self.assertIn("alwaysApply: true", mdc)
        self.assertIn("description: Profile: p", mdc)

    def test_inline_paths_list(self):
        globs, body = gen.split_frontmatter("---\npaths: ['a/**', \"b.md\"]\n---\nx\n")
        self.assertEqual(globs, ["a/**", "b.md"])
        self.assertEqual(body, "x\n")

    def test_check_detects_missing_stale_orphan(self):
        self.assertEqual(quiet(gen.main, ["--repo", str(self.repo), "--check"])[0], 1)
        self.assertEqual(quiet(gen.main, ["--repo", str(self.repo)])[0], 0)
        self.assertEqual(quiet(gen.main, ["--repo", str(self.repo), "--check"])[0], 0)
        (self.repo / "profiles/p/rules/r.md").write_text(RULE + "- more\n", encoding="utf-8")
        orphan = self.repo / "adapters/cursor/rules/p/gone.mdc"
        orphan.write_text("x", encoding="utf-8")
        rc, out, _ = quiet(gen.main, ["--repo", str(self.repo), "--check"])
        self.assertEqual(rc, 1)
        self.assertIn("stale: adapters/cursor/rules/p/r.mdc", out)
        self.assertIn("orphan: adapters/cursor/rules/p/gone.mdc", out)
        quiet(gen.main, ["--repo", str(self.repo)])
        self.assertFalse(orphan.exists())

    def test_committed_adapters_are_current(self):
        rc, out, _ = quiet(gen.main, ["--repo", str(ROOT), "--check"])
        self.assertEqual(rc, 0, out)


class InitAgentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-agents-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = make_repo(self.tmp / "repo")
        quiet(gen.main, ["--repo", str(self.repo)])
        self.project = self.tmp / "app"
        self.project.mkdir()

    def run_init(self, *extra):
        argv = ["--project", str(self.project), "--profile", "p", "--repo", str(self.repo), *extra]
        return quiet(init.main, argv)

    def test_default_is_claude_only(self):
        rc, _, err = self.run_init()
        self.assertEqual(rc, 0, err)
        self.assertTrue((self.project / "CLAUDE.md").is_file())
        self.assertFalse((self.project / ".cursor").exists())
        self.assertFalse((self.project / ".gemini").exists())

    def test_cursor_and_gemini_without_claude(self):
        rc, _, err = self.run_init("--agents", "cursor,gemini,codex")
        self.assertEqual(rc, 0, err)
        p = self.project
        self.assertTrue((p / "AGENTS.md").is_file())
        self.assertFalse((p / "CLAUDE.md").exists())
        self.assertFalse((p / ".claude/rules").exists())
        self.assertIn("globs: **/*.py,src/**", (p / ".cursor/rules/r.mdc").read_text(encoding="utf-8"))
        self.assertTrue((p / ".cursor/rules/00-profile.mdc").is_file())
        self.assertEqual((p / ".gemini/keystone-profile.md").read_text(encoding="utf-8"), "# Profile: p\n- x\n")
        gset = json.loads((p / ".gemini/settings.json").read_text(encoding="utf-8"))
        self.assertEqual(gset["context"]["fileName"], ["AGENTS.md", ".gemini/keystone-profile.md"])
        lock = json.loads((self.repo / lib.LOCK_NAME).read_text(encoding="utf-8"))
        rec = lock["targets"][str(p.resolve())]
        self.assertEqual(rec["agents"], ["cursor", "gemini", "codex"])
        self.assertEqual(rec["files"][".cursor/rules/r.mdc"]["src"], "adapters/cursor/rules/p/r.mdc")

    def test_gemini_keeps_existing_string_filename(self):
        gdir = self.project / ".gemini"
        gdir.mkdir()
        (gdir / "settings.json").write_text('{"context": {"fileName": "GEMINI.md"}}', encoding="utf-8")
        rc, _, err = self.run_init("--agents", "gemini")
        self.assertEqual(rc, 0, err)
        gset = json.loads((gdir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(gset["context"]["fileName"], ["GEMINI.md", "AGENTS.md", ".gemini/keystone-profile.md"])

    def test_unknown_agent_rejected(self):
        rc, _, err = self.run_init("--agents", "claude,vim")
        self.assertEqual(rc, 2)
        self.assertIn("vim", err)


if __name__ == "__main__":
    unittest.main()
