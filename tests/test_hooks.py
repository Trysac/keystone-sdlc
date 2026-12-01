"""Tests for core-guardrails hooks. Feeds fixture stdin to each hook via subprocess."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "plugins", "core-guardrails", "scripts")
HOOKS_JSON = os.path.join(ROOT, "plugins", "core-guardrails", "hooks", "hooks.json")


def run_hook(name, payload, raw=None):
    stdin = raw if raw is not None else json.dumps(payload)
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, name)], input=stdin,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    out = p.stdout.strip()
    parsed = None
    if out.startswith("{"):
        parsed = json.loads(out)
    return p.returncode, parsed, out, p.stderr


def git(cwd, *args):
    subprocess.run(["git"] + list(args), cwd=cwd, check=True, capture_output=True, text=True)


def make_repo(branch="main"):
    d = tempfile.mkdtemp(prefix="keystone-test-")
    git(d, "init", "-q", "-b", branch)
    git(d, "config", "user.email", "t@example.invalid")
    git(d, "config", "user.name", "t")
    git(d, "config", "commit.gpgsign", "false")
    with open(os.path.join(d, "README.md"), "w", newline="\n") as f:
        f.write("hi\n")
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "init")
    return d


def bash(cmd, cwd, tool="Bash"):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd, "tool_input": {"command": cmd}}


def denied(parsed):
    return (parsed is not None
            and parsed["hookSpecificOutput"]["permissionDecision"] == "deny"
            and parsed["hookSpecificOutput"]["hookEventName"] == "PreToolUse")


class TmpDirCase(unittest.TestCase):
    def mk(self, branch="main"):
        d = make_repo(branch)
        self.addCleanup(shutil.rmtree, d, True)
        return d


class GuardCommands(TmpDirCase):
    def setUp(self):
        self.d = self.mk()

    def assertDeny(self, cmd, tool="Bash", contains=None):
        rc, parsed, out, _ = run_hook("guard_commands.py", bash(cmd, self.d, tool))
        self.assertEqual(rc, 0, out)
        self.assertTrue(denied(parsed), "expected deny for %r, got %r" % (cmd, out))
        if contains:
            self.assertIn(contains, parsed["hookSpecificOutput"]["permissionDecisionReason"])

    def assertPass(self, cmd, tool="Bash"):
        rc, parsed, out, _ = run_hook("guard_commands.py", bash(cmd, self.d, tool))
        self.assertEqual(rc, 0)
        self.assertEqual(out, "", "expected silent pass for %r, got %r" % (cmd, out))

    def test_review_evasions_are_denied(self):
        # Regression: evasions found by the independent review.
        self.assertDeny("cat<.env")
        self.assertDeny("Get-Content -Path:.env", tool="PowerShell")
        self.assertDeny("export FOO=1 ANTHROPIC_API_KEY=x")
        self.assertPass("cat < README.md")

    def test_rm_rf_root_and_home(self):
        self.assertDeny("rm -rf /")
        self.assertDeny("rm -rf ~")
        self.assertDeny("sudo rm -fr $HOME")
        self.assertPass("rm -rf ./build")

    def test_powershell_remove_item(self):
        self.assertDeny("Remove-Item -Recurse -Force ~", "PowerShell")
        self.assertDeny("Remove-Item -Force -Recurse C:\\", "PowerShell")
        self.assertDeny("rd /s /q C:\\", "PowerShell")
        self.assertPass("Remove-Item -Recurse -Force .\\dist", "PowerShell")

    def test_nested_shell_wrapper(self):
        self.assertDeny('bash -c "rm -rf /"')
        self.assertDeny('powershell -Command "Remove-Item -Recurse -Force ~"', "PowerShell")

    def test_git_push_force(self):
        self.assertDeny("git push --force")
        self.assertDeny("git push -f origin feat")
        self.assertDeny("git push origin +feat")

    def test_force_with_lease_branch_rules(self):
        self.assertDeny("git push --force-with-lease")  # on main
        git(self.d, "switch", "-q", "-c", "feat/x")
        self.assertPass("git push --force-with-lease origin feat/x")
        self.assertDeny("git push --force-with-lease origin HEAD:main")

    def test_git_reset_hard_default_branch_only(self):
        self.assertDeny("git reset --hard HEAD~1")
        git(self.d, "switch", "-q", "-c", "feat/y")
        self.assertPass("git reset --hard HEAD~1")
        self.assertPass("git reset --soft HEAD~1")

    def test_secret_reads(self):
        self.assertDeny("cat .env")
        self.assertDeny("cat config/.env.production")
        self.assertDeny("Get-Content .env", "PowerShell")
        self.assertDeny("type .\\.env", "PowerShell")
        self.assertDeny("cat ~/.ssh/id_rsa")
        self.assertPass("cat .env.example")
        self.assertPass("cat README.md")

    def test_api_key_export(self):
        key = "ANTHROPIC" + "_API_KEY"
        self.assertDeny("export %s=x" % key)
        self.assertDeny("$env:%s = 'x'" % key, "PowerShell")
        self.assertDeny("setx %s x" % key, "PowerShell")
        self.assertPass("echo hello")

    def test_raw_test_runners_redirected(self):
        for cmd in ("npm test", "pnpm test", "yarn test", "pytest -q", "python -m pytest",
                    "cargo test", "go test ./...", "dotnet test", "npm run test", "cd x && pytest"):
            self.assertDeny(cmd, contains="test-compact")
        self.assertPass("python scripts/test-compact.py --fast")
        self.assertPass("python -m unittest discover tests")

    def test_unbounded_dumps(self):
        self.assertDeny("find / -name x")
        self.assertDeny("Get-ChildItem -Recurse C:\\", "PowerShell")
        big = os.path.join(self.d, "big.log")
        with open(big, "wb") as f:
            f.write(b"x" * (1024 * 1024 + 10))
        self.assertDeny("cat big.log")
        self.assertDeny("Get-Content big.log", "PowerShell")
        self.assertPass("find . -name '*.py'")

    def test_never_emits_allow(self):
        for cmd in ("echo hi", "cat README.md", "git status"):
            _, _, out, _ = run_hook("guard_commands.py", bash(cmd, self.d))
            self.assertNotIn("allow", out)

    def test_fail_closed_on_bad_input(self):
        rc, parsed, out, _ = run_hook("guard_commands.py", None, raw="not json")
        self.assertEqual(rc, 0)
        self.assertTrue(denied(parsed))


class GuardFilesTdd(TmpDirCase):
    def setUp(self):
        self.d = self.mk()

    def call(self, path, tool="Write", cwd=None):
        return run_hook("guard_files_tdd.py", {"hook_event_name": "PreToolUse", "tool_name": tool,
                                               "cwd": cwd or self.d, "tool_input": {"file_path": path}})

    def test_denied_paths(self):
        for p in (".env", "app/.env.local", "package-lock.json", "sub/pnpm-lock.yaml", "yarn.lock",
                  "poetry.lock", "uv.lock", "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock",
                  ".git/config", "node_modules/x/index.js", "dist/app.js", "build/out.js"):
            rc, parsed, out, _ = self.call(os.path.join(self.d, p))
            self.assertEqual(rc, 0)
            self.assertTrue(denied(parsed), p)

    def test_allowed_paths(self):
        for p in ("src/app.py", ".env.example", ".gitignore", "docs/readme.md", "tests/test_x.py"):
            rc, parsed, out, _ = self.call(os.path.join(self.d, p))
            self.assertEqual((rc, out), (0, ""), p)

    def test_tdd_green_lock_freezes_tests(self):
        os.makedirs(os.path.join(self.d, ".claude"))
        open(os.path.join(self.d, ".claude", ".tdd-green"), "w").close()
        for p in ("a.test.ts", "b.spec.js", "test_x.py", "x_test.go", "tests/helper.py"):
            _, parsed, _, _ = self.call(os.path.join(self.d, p))
            self.assertTrue(denied(parsed), p)
            self.assertIn("TDD", parsed["hookSpecificOutput"]["permissionDecisionReason"])
        rc, parsed, out, _ = self.call(os.path.join(self.d, "src", "impl.py"))
        self.assertEqual(out, "")

    def test_lock_absent_allows_tests(self):
        rc, parsed, out, _ = self.call(os.path.join(self.d, "tests", "test_x.py"))
        self.assertEqual(out, "")

    def test_lock_read_from_stdin_cwd_worktree(self):
        wt = tempfile.mkdtemp(prefix="keystone-wt-")
        self.addCleanup(shutil.rmtree, wt, True)
        os.makedirs(os.path.join(wt, ".claude"))
        open(os.path.join(wt, ".claude", ".tdd-green"), "w").close()
        _, parsed, _, _ = self.call("test_a.py", cwd=wt)  # relative path resolved against stdin cwd
        self.assertTrue(denied(parsed))
        _, _, out, _ = self.call("test_a.py", cwd=self.d)  # other root has no lock
        self.assertEqual(out, "")

    def test_fail_closed(self):
        rc, parsed, _, _ = run_hook("guard_files_tdd.py", None, raw="")
        self.assertEqual(rc, 0)
        self.assertTrue(denied(parsed))


class DlpGuard(unittest.TestCase):
    def call(self, prompt):
        return run_hook("dlp_prompt_guard.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt,
                                                "cwd": ROOT})

    def test_detects_fake_keys(self):
        fakes = {
            "anthropic": "sk-" + "ant-" + "a1B2" * 8,
            "aws": "AK" + "IA" + "ABCDEFGHIJ012345",
            "github": "gh" + "p_" + "a1B2c3" * 6,
            "github_pat": "github" + "_pat_" + "A1b2C3d4E5f6" * 3,
            "stripe": "sk" + "_live_" + "a1B2c3D4e5F6g7H8",
            "pem": "-----BEGIN " + "RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----",
            "jwt": "eyJ" + "hbGciOiJIUzI1" + "." + "eyJ" + "zdWIiOiIxMjM0" + "." + "SflKxwRJSMeKKF2QT4",
        }
        for name, secret in fakes.items():
            rc, parsed, out, _ = self.call("please use %s here" % secret)
            self.assertEqual(rc, 0, name)
            self.assertEqual(parsed["decision"], "block", name)
            self.assertTrue(parsed["suppressOriginalPrompt"], name)
            self.assertNotIn(secret, out, "secret echoed for " + name)

    def test_clean_prompt_passes(self):
        rc, parsed, out, _ = self.call("refactor the parser; key sk-ant is a prefix")
        self.assertEqual((rc, out), (0, ""))

    def test_fail_closed(self):
        rc, parsed, _, _ = run_hook("dlp_prompt_guard.py", None, raw="{bad")
        self.assertEqual(rc, 0)
        self.assertEqual(parsed["decision"], "block")


class StopHooks(TmpDirCase):
    def test_stop_hook_active_short_circuits(self):
        d = self.mk()
        # Would otherwise block: source changed and a failing test runner is present.
        os.makedirs(os.path.join(d, "scripts"))
        with open(os.path.join(d, "scripts", "test-compact.py"), "w", newline="\n") as f:
            f.write("import sys\nprint('ERROR a.py:1 boom')\nsys.exit(1)\n")
        with open(os.path.join(d, "a.py"), "w") as f:
            f.write("x = 1\n")
        for hook in ("stop_verify_gate.py", "subagent_stop_guard.py"):
            rc, parsed, out, _ = run_hook(hook, {"cwd": d, "stop_hook_active": True,
                                                 "agent_type": "impl-worker",
                                                 "last_assistant_message": "x" * 20000})
            self.assertEqual((rc, out), (0, ""), hook)

    def test_stop_verify_blocks_on_failing_tests(self):
        d = self.mk()
        os.makedirs(os.path.join(d, "scripts"))
        with open(os.path.join(d, "scripts", "test-compact.py"), "w", newline="\n") as f:
            f.write("import sys\nprint('ERROR a.py:1 boom')\nsys.exit(1)\n")
        with open(os.path.join(d, "a.py"), "w") as f:
            f.write("x = 1\n")
        rc, parsed, out, _ = run_hook("stop_verify_gate.py", {"cwd": d, "stop_hook_active": False})
        self.assertEqual(rc, 0)
        self.assertEqual(parsed["decision"], "block")
        self.assertIn("ERROR a.py:1 boom", parsed["reason"])
        self.assertIn(".claude/tmp/last-test.log", parsed["reason"])

    def test_stop_verify_passes_when_green_or_no_source(self):
        d = self.mk()
        with open(os.path.join(d, "notes.md"), "w") as f:
            f.write("x\n")
        rc, _, out, _ = run_hook("stop_verify_gate.py", {"cwd": d})
        self.assertEqual((rc, out), (0, ""))
        os.makedirs(os.path.join(d, "scripts"))
        with open(os.path.join(d, "scripts", "test-compact.py"), "w", newline="\n") as f:
            f.write("print('TESTS PASS')\n")
        with open(os.path.join(d, "a.py"), "w") as f:
            f.write("x = 1\n")
        rc, _, out, _ = run_hook("stop_verify_gate.py", {"cwd": d})
        self.assertEqual((rc, out), (0, ""))

    def test_subagent_return_size_contract(self):
        d = self.mk()
        rc, parsed, _, _ = run_hook("subagent_stop_guard.py", {
            "cwd": d, "agent_type": "impl-worker", "session_id": "s1",
            "last_assistant_message": "word " * 1500})
        self.assertEqual(parsed["decision"], "block")
        self.assertIn("<=500", parsed["reason"])
        rc, _, out, _ = run_hook("subagent_stop_guard.py", {
            "cwd": d, "agent_type": "impl-worker", "session_id": "s2",
            "last_assistant_message": "files: a.py\ntests: PASS 3\nopen: none"})
        self.assertEqual((rc, out), (0, ""))

    def test_subagent_namespaced_agent_type_and_bad_env(self):
        d = self.mk()
        payload = {"cwd": d, "agent_type": "core-guardrails:Explore", "session_id": "ns",
                   "last_assistant_message": "word " * 3000}
        _, parsed, _, _ = run_hook("subagent_stop_guard.py", payload)
        self.assertEqual(parsed["decision"], "block")
        self.assertIn("<=1200", parsed["reason"])
        old = os.environ.get("KEYSTONE_MAX_SUBAGENTS")
        os.environ["KEYSTONE_MAX_SUBAGENTS"] = "abc"
        try:
            _, parsed, _, err = run_hook("subagent_stop_guard.py", dict(payload, session_id="ns2"))
        finally:
            if old is None:
                os.environ.pop("KEYSTONE_MAX_SUBAGENTS")
            else:
                os.environ["KEYSTONE_MAX_SUBAGENTS"] = old
        self.assertEqual(parsed["decision"], "block")
        self.assertNotIn("internal error", err)

    def test_subagent_dirty_artifacts_and_budget(self):
        d = self.mk()
        with open(os.path.join(d, "x.py.orig"), "w") as f:
            f.write("junk")
        _, parsed, _, _ = run_hook("subagent_stop_guard.py", {"cwd": d, "agent_type": "impl-worker",
                                                              "session_id": "s3", "last_assistant_message": "ok"})
        self.assertEqual(parsed["decision"], "block")
        self.assertIn("x.py.orig", parsed["reason"])
        d2 = self.mk()
        env_budget = {"agent_type": "log-triage", "session_id": "b", "last_assistant_message": "ok", "cwd": d2}
        os.makedirs(os.path.join(d2, ".claude", "tmp"))
        with open(os.path.join(d2, ".claude", "tmp", "subagents-b.json"), "w") as f:
            json.dump({"count": 12}, f)
        _, parsed, _, _ = run_hook("subagent_stop_guard.py", env_budget)
        self.assertIn("spawn budget", parsed["reason"])

    def test_subagent_budget_counts_unique_agents(self):
        # Resumed or re-stopped agents fire SubagentStop again; count each agent_id once.
        d = self.mk()
        os.environ["KEYSTONE_MAX_SUBAGENTS"] = "2"
        self.addCleanup(os.environ.pop, "KEYSTONE_MAX_SUBAGENTS", None)
        base = {"cwd": d, "agent_type": "log-triage", "session_id": "u", "last_assistant_message": "ok"}
        for _ in range(4):
            rc, _, out, _ = run_hook("subagent_stop_guard.py", dict(base, agent_id="a1"))
            self.assertEqual((rc, out), (0, ""))
        rc, _, out, _ = run_hook("subagent_stop_guard.py", dict(base, agent_id="a2"))
        self.assertEqual((rc, out), (0, ""))
        _, parsed, _, _ = run_hook("subagent_stop_guard.py", dict(base, agent_id="a3"))
        self.assertIn("spawn budget exceeded (3 > 2)", parsed["reason"])


class GuardSpawn(TmpDirCase):
    def spawn(self, d, kind="Explore", prompt="map auth module", session="sp", **extra):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "cwd": d, "session_id": session,
                   "tool_input": {"subagent_type": kind, "prompt": prompt, "description": "x"}}
        payload.update(extra)
        return run_hook("guard_spawn.py", payload)

    def test_allows_scoped_agent_silently(self):
        d = self.mk()
        rc, _, out, _ = self.spawn(d)
        self.assertEqual((rc, out), (0, ""))

    def test_denies_nested_fork_and_long_brief(self):
        d = self.mk()
        _, parsed, _, _ = self.spawn(d, agent_id="a1")
        self.assertTrue(denied(parsed))
        _, parsed, _, _ = self.spawn(d, kind="fork")
        self.assertTrue(denied(parsed))
        self.assertIn("fork", parsed["hookSpecificOutput"]["permissionDecisionReason"])
        _, parsed, _, _ = self.spawn(d, prompt="x" * 9000)
        self.assertTrue(denied(parsed))
        self.assertIn("9000", parsed["hookSpecificOutput"]["permissionDecisionReason"])

    def test_general_purpose_and_total_budgets(self):
        d = self.mk()
        for _ in range(3):
            self.assertEqual(self.spawn(d, kind="general-purpose")[2], "")
        _, parsed, _, _ = self.spawn(d, kind="general-purpose")
        self.assertTrue(denied(parsed))
        self.assertIn("Explore", parsed["hookSpecificOutput"]["permissionDecisionReason"])
        _, _, out, _ = self.spawn(d, kind="core-guardrails:Explore")
        self.assertEqual(out, "")
        for _ in range(8):
            self.assertEqual(self.spawn(d, kind="test-runner")[2], "")
        _, parsed, _, _ = self.spawn(d, kind="test-runner")
        self.assertTrue(denied(parsed))
        self.assertIn("budget reached (12", parsed["hookSpecificOutput"]["permissionDecisionReason"])
        _, _, out, _ = self.spawn(d, session="other")
        self.assertEqual(out, "")

    def test_ignores_other_tools(self):
        d = self.mk()
        rc, _, out, _ = run_hook("guard_spawn.py", bash("ls", d))
        self.assertEqual((rc, out), (0, ""))


class OtherHooks(TmpDirCase):
    def test_precompact_anchor_lines(self):
        d = self.mk()
        with open(os.path.join(d, "SPEC.md"), "w") as f:
            f.write("# Goal\nShip the parser\n")
        with open(os.path.join(d, "CLAUDE.md"), "w") as f:
            f.write("## Compact Instructions\n" + "\n".join("- inv %d" % i for i in range(30)) + "\n")
        rc, _, out, _ = run_hook("precompact_anchor.py", {"cwd": d, "hook_event_name": "PreCompact"})
        self.assertEqual(rc, 0)
        lines = out.splitlines()
        self.assertLessEqual(len(lines), 15)
        self.assertIn("goal: Ship the parser", out)
        self.assertIn("SPEC.md", out)

    def test_session_orient(self):
        d = self.mk()
        rc, _, out, _ = run_hook("session_orient.py", {"cwd": d, "hook_event_name": "SessionStart"})
        self.assertEqual(rc, 0)
        self.assertLessEqual(len(out.splitlines()), 40)
        self.assertIn("init", out)
        sub = os.path.join(d, "sub")
        os.makedirs(sub)
        _, _, out, _ = run_hook("session_orient.py", {"cwd": sub})
        self.assertIn("outside repo root", out)

    def test_session_orient_active_feature(self):
        d = self.mk()
        with open(os.path.join(d, "feature_list.json"), "w") as f:
            json.dump({"features": [{"id": "F1", "description": "done", "passes": True},
                                    {"id": "F2", "description": "todo thing", "passes": False}]}, f)
        _, _, out, _ = run_hook("session_orient.py", {"cwd": d})
        self.assertIn("F2", out)
        self.assertNotIn("F1", out)

    def test_post_format_lint_silent_for_unknown_ext_and_missing(self):
        d = self.mk()
        p = os.path.join(d, "data.bin")
        open(p, "w").close()
        for path in (p, os.path.join(d, "nope.py")):
            rc, _, out, err = run_hook("post_format_lint.py", {"cwd": d, "tool_input": {"file_path": path}})
            self.assertEqual((rc, out, err), (0, "", ""))

    def test_batch_typecheck_silent_without_code(self):
        d = self.mk()
        rc, _, out, _ = run_hook("batch_typecheck.py", {"cwd": d, "tool_calls": [
            {"tool_name": "Write", "tool_input": {"file_path": os.path.join(d, "notes.md")}}]})
        self.assertEqual((rc, out), (0, ""))

    def test_hooks_fail_open_on_bad_input(self):
        for hook in ("post_format_lint.py", "batch_typecheck.py", "precompact_anchor.py",
                     "session_orient.py", "stop_verify_gate.py", "subagent_stop_guard.py",
                     "guard_spawn.py"):
            rc, _, out, _ = run_hook(hook, None, raw="garbage")
            self.assertEqual((rc, out), (0, ""), hook)


class ContextBudgetGuard(TmpDirCase):
    def transcript(self, ctx, sidechain_ctx=None):
        d = tempfile.mkdtemp(prefix="ks-ctx-")
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "t.jsonl")
        recs = [{"type": "user", "message": {"role": "user", "content": "hi"}},
                {"type": "assistant", "message": {"usage": {"input_tokens": 10,
                 "cache_read_input_tokens": ctx - 1010, "cache_creation_input_tokens": 1000,
                 "output_tokens": 50}}}]
        if sidechain_ctx is not None:
            recs.append({"type": "assistant", "isSidechain": True,
                         "message": {"usage": {"input_tokens": sidechain_ctx}}})
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(json.dumps(r) for r in recs) + "\n")
        return p

    def run_guard(self, path):
        return run_hook("context_budget_guard.py", {"hook_event_name": "UserPromptSubmit",
                                                    "prompt": "x", "transcript_path": path})

    def test_below_warn_is_silent(self):
        rc, parsed, out, _ = self.run_guard(self.transcript(139999))
        self.assertEqual((rc, out), (0, ""))

    def test_warn_is_user_only_message(self):
        rc, parsed, _, _ = self.run_guard(self.transcript(150000))
        self.assertEqual(rc, 0)
        self.assertIn("150K", parsed["systemMessage"])
        self.assertIn("HANDOFF.md", parsed["systemMessage"])
        self.assertNotIn("hookSpecificOutput", parsed)
        self.assertNotIn("decision", parsed)

    def test_hard_adds_model_context_never_blocks(self):
        rc, parsed, _, _ = self.run_guard(self.transcript(175000))
        self.assertEqual(rc, 0)
        hso = parsed["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "UserPromptSubmit")
        self.assertIn("HANDOFF.md", hso["additionalContext"])
        self.assertNotIn("decision", parsed)

    def test_sidechain_usage_ignored(self):
        rc, parsed, out, _ = self.run_guard(self.transcript(20000, sidechain_ctx=300000))
        self.assertEqual((rc, out), (0, ""))

    def test_missing_transcript_and_bad_stdin_fail_open(self):
        self.assertEqual(self.run_guard("/nonexistent/t.jsonl")[0:3:2], (0, ""))
        rc, _, out, _ = run_hook("context_budget_guard.py", None, raw="{bad")
        self.assertEqual((rc, out), (0, ""))


class HooksJson(unittest.TestCase):
    def test_exec_form_and_matchers(self):
        with open(HOOKS_JSON, encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        self.assertEqual(hooks["PreToolUse"][0]["matcher"], "Bash|PowerShell")
        self.assertEqual(hooks["PreToolUse"][1]["matcher"], "Edit|Write")
        self.assertEqual(hooks["PreToolUse"][2]["matcher"], "Agent|Task")
        self.assertEqual(hooks["PreCompact"][0]["matcher"], "manual|auto")
        self.assertEqual(hooks["SessionStart"][0]["matcher"], "startup|compact|resume")
        self.assertNotIn("matcher", hooks["Stop"][0])
        scripts = set()
        for groups in hooks.values():
            for g in groups:
                self.assertIsInstance(g.get("matcher", ""), str)
                for h in g["hooks"]:
                    self.assertEqual(h["type"], "command")
                    self.assertEqual(h["command"], "python")
                    self.assertEqual(len(h["args"]), 1)
                    self.assertTrue(h["args"][0].startswith("${CLAUDE_PLUGIN_ROOT}/scripts/"))
                    self.assertIsInstance(h["timeout"], int)
                    name = h["args"][0].rsplit("/", 1)[1]
                    scripts.add(name)
                    self.assertTrue(os.path.isfile(os.path.join(SCRIPTS, name)), name)
        self.assertEqual(len(scripts), 11)


if __name__ == "__main__":
    unittest.main()
