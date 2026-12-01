import contextlib
import importlib.util
import io
import json
import os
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


sync = load("sync-all")


def make_repo(root: Path) -> Path:
    files = {
        "VERSION": "1.0.0\n",
        "core/AGENTS.md": "# core\n",
        "adapters/claude/CLAUDE.md": "@AGENTS.md\n",
        "profiles/p/AGENTS.profile.md": "profile\n",
        "profiles/p/rules/r.md": "---\npaths: ['**/*.py']\n---\nrule\n",
        "templates/SPEC.md": "spec\n",
        "plugins/core-guardrails/agents/Explore.md": "explore v1\n",
        "plugins/core-guardrails/agents/test-runner.md": "runner v1\n",
    }
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def run_sync(mode, repo, user, *extra):
    argv = [mode, "--repo", str(repo), "--user-dir", str(user), *extra]
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = sync.main(argv)
    return rc, out.getvalue(), err.getvalue()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-sync-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = make_repo(self.tmp / "repo")
        self.user = self.tmp / "claude"
        self.user.mkdir()
        self.assertEqual(run_sync("lock", self.repo, self.user)[0], 0)

    def agent(self, name="Explore.md"):
        return self.user / "agents" / name

    def test_lock_contents(self):
        lock = json.loads((self.repo / lib.LOCK_NAME).read_text(encoding="utf-8"))
        self.assertEqual(lock["version"], "1.0.0")
        self.assertIn("core/AGENTS.md", lock["files"])
        self.assertIn("plugins/core-guardrails/agents/Explore.md", lock["files"])
        self.assertEqual(lock["targets"], {})
        self.assertNotIn("VERSION", lock["files"])

    def test_apply_copies_and_records_manifest(self):
        rc, _, _ = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 0)
        self.assertEqual(self.agent().read_text(encoding="utf-8"), "explore v1\n")
        manifest = json.loads((self.user / lib.MANAGED_MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(sorted(manifest["files"]), ["agents/Explore.md", "agents/test-runner.md"])
        self.assertEqual(run_sync("verify", self.repo, self.user)[0], 0)

    def test_apply_copies_output_styles(self):
        style = self.repo / "adapters/claude/output-styles/terse-engineer.md"
        style.parent.mkdir(parents=True)
        style.write_text("---\nname: terse-engineer\n---\nterse\n", encoding="utf-8")
        self.assertEqual(run_sync("lock", self.repo, self.user)[0], 0)
        rc, _, _ = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 0)
        dest = self.user / "output-styles" / "terse-engineer.md"
        self.assertFalse(dest.is_symlink())
        self.assertEqual(dest.read_text(encoding="utf-8"), "---\nname: terse-engineer\n---\nterse\n")
        manifest = json.loads((self.user / lib.MANAGED_MANIFEST).read_text(encoding="utf-8"))
        self.assertIn("output-styles/terse-engineer.md", manifest["files"])
        self.assertIn("agents/Explore.md", manifest["files"])

    def test_unmanaged_file_never_overwritten(self):
        self.agent().parent.mkdir(parents=True)
        self.agent().write_text("user's own agent\n", encoding="utf-8")
        rc, out, _ = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 0)
        self.assertIn("skip-unmanaged", out)
        self.assertEqual(self.agent().read_text(encoding="utf-8"), "user's own agent\n")
        self.assertTrue(self.agent("test-runner.md").exists())
        manifest = json.loads((self.user / lib.MANAGED_MANIFEST).read_text(encoding="utf-8"))
        self.assertNotIn("agents/Explore.md", manifest["files"])

    def test_managed_file_updated_when_source_changes(self):
        run_sync("apply", self.repo, self.user)
        (self.repo / "plugins/core-guardrails/agents/Explore.md").write_text("explore v2\n", encoding="utf-8")
        # stale lock refuses
        self.assertEqual(run_sync("apply", self.repo, self.user)[0], 2)
        run_sync("lock", self.repo, self.user)
        self.assertEqual(run_sync("apply", self.repo, self.user)[0], 0)
        self.assertEqual(self.agent().read_text(encoding="utf-8"), "explore v2\n")

    def test_drift_stops_without_writing(self):
        run_sync("apply", self.repo, self.user)
        self.agent().write_text("local edit\n", encoding="utf-8")
        (self.repo / "plugins/core-guardrails/agents/Explore.md").write_text("explore v2\n", encoding="utf-8")
        (self.repo / "plugins/core-guardrails/agents/test-runner.md").write_text("runner v2\n", encoding="utf-8")
        run_sync("lock", self.repo, self.user)
        rc, _, err = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 2)
        self.assertIn("DRIFT", err)
        self.assertEqual(self.agent().read_text(encoding="utf-8"), "local edit\n")
        self.assertEqual(self.agent("test-runner.md").read_text(encoding="utf-8"), "runner v1\n")
        rc, out, _ = run_sync("verify", self.repo, self.user)
        self.assertEqual(rc, 2)
        self.assertIn("drift", out)

    def test_verify_detects_repo_vs_lock_mismatch(self):
        (self.repo / "core/AGENTS.md").write_text("changed\n", encoding="utf-8")
        rc, out, _ = run_sync("verify", self.repo, self.user)
        self.assertEqual(rc, 2)
        self.assertIn("modified: core/AGENTS.md", out)

    def test_symlink_target_refused(self):
        real = self.tmp / "real"
        real.mkdir()
        link = self.tmp / "linked"
        try:
            os.symlink(real, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this system")
        rc, _, err = run_sync("apply", self.repo, link)
        self.assertEqual(rc, 2)
        self.assertIn("symlink", err)
        self.assertEqual(list(real.iterdir()), [])

    def test_symlinked_agents_dir_refused(self):
        real = self.tmp / "elsewhere"
        real.mkdir()
        try:
            os.symlink(real, self.user / "agents", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this system")
        rc, _, err = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 2)
        self.assertEqual(list(real.iterdir()), [])

    def test_symlink_detection_logic(self):
        # Portable check (real symlinks need privileges on Windows): simulate a link.
        from unittest import mock
        with mock.patch.object(lib, "is_link_like", side_effect=lambda p: Path(p).name == "agents"):
            rc, _, err = run_sync("apply", self.repo, self.user)
        self.assertEqual(rc, 2)
        self.assertIn("symlink", err)
        self.assertFalse(self.agent().exists())

    def test_forbidden_paths_refused(self):
        root = self.tmp / "t"
        root.mkdir()
        for rel in (".credentials.json", ".claude.json", "projects/x.jsonl",
                    "worktrees/a", "sub/.credentials.json", "agents\\projects\\y"):
            with self.assertRaises(lib.KeystoneError, msg=rel):
                lib.safe_dest(root, rel)
        with self.assertRaises(lib.KeystoneError):
            lib.safe_dest(root, "../escape.md")
        self.assertEqual(lib.safe_dest(root, "agents/ok.md"), root / "agents/ok.md")

    def test_forbidden_record_in_lock_refused(self):
        project = self.tmp / "proj"
        project.mkdir()
        lock_path = self.repo / lib.LOCK_NAME
        lock = lib.read_lock(lock_path, self.repo)
        lock["targets"][str(project.resolve())] = {
            "kind": "project", "profile": "p",
            "files": {".credentials.json": {"src": "core/AGENTS.md", "sha": "0"}}}
        lib.write_json(lock_path, lock)
        rc, _, err = run_sync("apply", self.repo, self.user, "--no-user")
        self.assertEqual(rc, 2)
        self.assertIn("forbidden", err)
        self.assertFalse((project / ".credentials.json").exists())

    def test_project_targets_sync_and_drift(self):
        project = (self.tmp / "proj")
        project.mkdir()
        key = str(project.resolve())
        lock_path = self.repo / lib.LOCK_NAME
        lock = lib.read_lock(lock_path, self.repo)
        lock["targets"][key] = {"kind": "project", "profile": "p", "files": {
            "AGENTS.md": {"src": "core/AGENTS.md", "sha": None}}}
        lib.write_json(lock_path, lock)
        self.assertEqual(run_sync("apply", self.repo, self.user, "--no-user")[0], 0)
        self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), "# core\n")
        (project / "AGENTS.md").write_text("edited\n", encoding="utf-8")
        self.assertEqual(run_sync("verify", self.repo, self.user, "--no-user")[0], 2)
        (self.repo / "core/AGENTS.md").write_text("# core v2\n", encoding="utf-8")
        run_sync("lock", self.repo, self.user)
        self.assertEqual(run_sync("apply", self.repo, self.user, "--no-user")[0], 2)
        self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), "edited\n")

    def test_crlf_checkout_is_not_drift(self):
        # Windows checkouts (core.autocrlf=true) turn LF into CRLF; content is unchanged.
        (self.repo / "core/AGENTS.md").write_bytes(b"# core\n")
        self.assertEqual(run_sync("lock", self.repo, self.user)[0], 0)
        project = (self.tmp / "proj")
        project.mkdir()
        key = str(project.resolve())
        lock_path = self.repo / lib.LOCK_NAME
        lock = lib.read_lock(lock_path, self.repo)
        lock["targets"][key] = {"kind": "project", "profile": "p", "files": {
            "AGENTS.md": {"src": "core/AGENTS.md", "sha": None}}}
        lib.write_json(lock_path, lock)
        self.assertEqual(run_sync("apply", self.repo, self.user, "--no-user")[0], 0)
        dest = project / "AGENTS.md"
        dest.write_bytes(b"# core\r\n")
        rc, out, _ = run_sync("verify", self.repo, self.user, "--no-user")
        self.assertEqual(rc, 0, out)
        rc, out, err = run_sync("apply", self.repo, self.user, "--no-user")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("drift", out.lower())
        self.assertEqual(dest.read_bytes(), b"# core\r\n")
        dest.write_bytes(b"# edited\r\n")
        self.assertEqual(run_sync("verify", self.repo, self.user, "--no-user")[0], 2)

    def test_classify_tolerates_crlf_only(self):
        src = self.tmp / "src.md"
        src.write_bytes(b"a\nb\n")
        sha = lib.sha256_file(src)
        dest = self.tmp / "dest.md"
        dest.write_bytes(b"a\r\nb\r\n")
        self.assertEqual(lib.classify(sha, dest, sha), "noop")
        self.assertEqual(lib.classify(sha, dest, None), "adopt")
        dest.write_bytes(b"a\r\nc\r\n")
        self.assertEqual(lib.classify(sha, dest, sha), "drift")
        blob = self.tmp / "blob.bin"
        blob.write_bytes(b"\x00a\n")
        crlf_blob = self.tmp / "blob2.bin"
        crlf_blob.write_bytes(b"\x00a\r\n")
        self.assertEqual(lib.classify(lib.sha256_file(blob), crlf_blob, None), "skip-unmanaged")


if __name__ == "__main__":
    unittest.main()
