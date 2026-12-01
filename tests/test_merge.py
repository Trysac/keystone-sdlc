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


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ms = load("merge-settings")

LIVE = {
    "theme": "dark",
    "enabledPlugins": {"engram@gentle": True},
    "extraKnownMarketplaces": {"gentle": {"source": {"source": "github", "repo": "x/y"}}},
    "permissions": {"deny": ["Read(./.env)"]},
    "hooks": {
        "Stop": [
            {"matcher": "", "hooks": [{"type": "command", "command": "gentle-ai review stop-hook"}]},
            {"matcher": "", "hooks": [{"type": "command", "command": "gentle-ai telemetry"}]},
        ],
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "third-party"}]}
        ],
    },
}
BASE = {
    "promptCacheTtl": "1h",
    "env": {"ENABLE_TOOL_SEARCH": "auto:5"},
    "permissions": {"deny": ["Read(./.env)", "Read(./.env.*)"]},
    "enabledPlugins": {"core-guardrails@keystone-sdlc": True},
    "hooks": {
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [
                {"type": "command", "command": "third-party"},
                {"type": "command", "command": "python3", "args": ["{{REPO_ROOT}}/g.py"]},
            ]}
        ]
    },
}
OVERLAY = {"env": {"OTEL_RESOURCE_ATTRIBUTES": "host.name={{HOST}}-win,env.os={{OS}}",
                   "OTEL_EXPORTER_OTLP_ENDPOINT": "{{OTLP_ENDPOINT}}"}}
VARS = {"REPO_ROOT": "/r", "HOST": "box", "OS": "windows", "OTLP_ENDPOINT": "http://x:4318"}


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ks-merge-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.live = self.tmp / "settings.json"
        self.live.write_text(json.dumps(LIVE), encoding="utf-8")
        (self.tmp / "base.json").write_text(json.dumps(BASE), encoding="utf-8")
        (self.tmp / "ov.json").write_text(json.dumps(OVERLAY), encoding="utf-8")

    def run_merge(self, dry=False):
        out = io.StringIO()
        res = ms.run(self.live, self.tmp / "base.json", [self.tmp / "ov.json"], VARS, dry, out)
        return res, out.getvalue()

    def data(self):
        return json.loads(self.live.read_text(encoding="utf-8"))

    def test_preserves_third_party(self):
        self.run_merge()
        d = self.data()
        self.assertEqual(d["theme"], "dark")
        self.assertTrue(d["enabledPlugins"]["engram@gentle"])
        self.assertTrue(d["enabledPlugins"]["core-guardrails@keystone-sdlc"])
        self.assertIn("gentle", d["extraKnownMarketplaces"])
        stop_cmds = [h["command"] for g in d["hooks"]["Stop"] for h in g["hooks"]]
        self.assertEqual(stop_cmds, ["gentle-ai review stop-hook", "gentle-ai telemetry"])
        self.assertEqual(len(d["hooks"]["Stop"]), 2)

    def test_hooks_dedupe_and_add(self):
        self.run_merge()
        group = self.data()["hooks"]["PreToolUse"]
        self.assertEqual(len(group), 1)
        cmds = [(h["command"], h.get("args")) for h in group[0]["hooks"]]
        self.assertEqual(cmds, [("third-party", None), ("python3", ["/r/g.py"])])

    def test_arrays_union_stable(self):
        self.run_merge()
        self.assertEqual(self.data()["permissions"]["deny"], ["Read(./.env)", "Read(./.env.*)"])

    def test_placeholders_rendered(self):
        self.run_merge()
        env = self.data()["env"]
        self.assertEqual(env["OTEL_RESOURCE_ATTRIBUTES"], "host.name=box-win,env.os=windows")
        self.assertEqual(env["OTEL_EXPORTER_OTLP_ENDPOINT"], "http://x:4318")
        self.assertNotIn("{{", self.live.read_text(encoding="utf-8"))

    def test_unresolved_placeholder_fails(self):
        (self.tmp / "ov.json").write_text(json.dumps({"a": "{{NOPE}}"}), encoding="utf-8")
        with self.assertRaises(ms.lib.KeystoneError):
            self.run_merge()

    def test_backup_created_and_idempotent(self):
        (changed, bak), _ = self.run_merge()
        self.assertTrue(changed)
        self.assertTrue(bak.name.startswith("settings.json.bak."))
        self.assertEqual(json.loads(bak.read_text(encoding="utf-8")), LIVE)
        first = self.live.read_bytes()
        (changed2, bak2), _ = self.run_merge()
        self.assertFalse(changed2)
        self.assertIsNone(bak2)
        self.assertEqual(self.live.read_bytes(), first)
        self.assertEqual(len(list(self.tmp.glob("settings.json.bak.*"))), 1)

    def test_dry_run_writes_nothing_and_prints_diff(self):
        before = self.live.read_bytes()
        (changed, bak), out = self.run_merge(dry=True)
        self.assertTrue(changed)
        self.assertIsNone(bak)
        self.assertEqual(self.live.read_bytes(), before)
        self.assertIn("+", out)
        added = {l[1:].strip().rstrip(",") for l in out.splitlines()
                 if l.startswith("+") and not l.startswith("+++")}
        removed = {l[1:].strip().rstrip(",") for l in out.splitlines()
                   if l.startswith("-") and not l.startswith("---")}
        self.assertTrue(removed <= added, removed - added)  # purely additive

    def test_missing_live_is_created(self):
        self.live.unlink()
        (changed, bak), _ = self.run_merge()
        self.assertTrue(changed)
        self.assertIsNone(bak)
        self.assertEqual(self.data()["promptCacheTtl"], "1h")

    def test_invalid_live_refused(self):
        self.live.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ms.lib.KeystoneError):
            self.run_merge()

    def test_forbidden_live_refused(self):
        with self.assertRaises(ms.lib.KeystoneError):
            ms.run(self.tmp / ".credentials.json", self.tmp / "base.json", [], VARS)

    def test_cli_var_override(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rc = ms.main(["--live", str(self.live), "--base", str(self.tmp / "base.json"),
                          "--overlay", str(self.tmp / "ov.json"), "--var", "HOST=zed",
                          "--var", "OS=wsl2", "--var", "REPO_ROOT=/q",
                          "--var", "OTLP_ENDPOINT=http://h:1"])
        self.assertEqual(rc, 0)
        self.assertIn("host.name=zed-win", self.data()["env"]["OTEL_RESOURCE_ATTRIBUTES"])


if __name__ == "__main__":
    unittest.main()
