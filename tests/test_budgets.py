import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "scripts", "audit-budgets.py")

_spec = importlib.util.spec_from_file_location("audit_budgets", SCRIPT)
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)


def write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def lines(n, prefix="line"):
    return "".join("%s %d\n" % (prefix, i) for i in range(n))


def statuses(results, path_part):
    return [r["status"] for r in results if path_part in r["path"]]


class FrontmatterParser(unittest.TestCase):
    def test_quoted_list(self):
        fm, _ = ab.split_frontmatter('---\npaths:\n  - "**/*.cs"\n  - \'a/b\'\n---\nbody\n')
        data, errors = ab.parse_frontmatter(fm)
        self.assertEqual(errors, [])
        self.assertEqual(data["paths"], ["**/*.cs", "a/b"])

    def test_unquoted_glob_is_yaml_error(self):
        fm, _ = ab.split_frontmatter("---\npaths:\n  - **/*.cs\n---\n")
        _, errors = ab.parse_frontmatter(fm)
        self.assertTrue(errors)

    def test_inline_list(self):
        fm, _ = ab.split_frontmatter('---\npaths: ["a/**", "b/*.md"]\n---\n')
        data, errors = ab.parse_frontmatter(fm)
        self.assertEqual((data["paths"], errors), (["a/**", "b/*.md"], []))

    def test_no_frontmatter(self):
        fm, body = ab.split_frontmatter("# title\n")
        self.assertIsNone(fm)
        self.assertEqual(body, "# title\n")


class SizeBudgets(unittest.TestCase):
    def audit(self, files):
        with tempfile.TemporaryDirectory() as d:
            for rel, text in files.items():
                write(d, rel, text)
            return ab.run_audit(d)

    def test_core_ok(self):
        res = self.audit({"core/AGENTS.md": lines(50)})
        self.assertEqual(statuses(res, "core/AGENTS.md"), ["ok"])

    def test_core_warn_over_target(self):
        res = self.audit({"core/AGENTS.md": lines(120)})
        self.assertIn("warn", statuses(res, "core/AGENTS.md"))
        self.assertNotIn("fail", statuses(res, "core/AGENTS.md"))

    def test_core_fail_over_hard_lines(self):
        res = self.audit({"core/AGENTS.md": lines(151)})
        self.assertIn("fail", statuses(res, "core/AGENTS.md"))

    def test_core_fail_over_hard_bytes(self):
        res = self.audit({"core/AGENTS.md": "x" * (10 * 1024 + 1) + "\n"})
        self.assertIn("fail", statuses(res, "core/AGENTS.md"))

    def test_core_warn_bytes_target(self):
        res = self.audit({"core/AGENTS.md": "x" * 6200 + "\n"})
        self.assertEqual(statuses(res, "core/AGENTS.md"), ["warn"])

    def test_core_import_fails(self):
        res = self.audit({"core/AGENTS.md": "# t\n@other.md\n"})
        self.assertIn("fail", statuses(res, "core/AGENTS.md"))

    def test_ref_limits(self):
        res = self.audit({"core/refs/a.md": lines(160), "core/refs/b.md": lines(201), "core/refs/c.md": lines(10)})
        self.assertEqual(statuses(res, "refs/a.md"), ["warn"])
        self.assertEqual(statuses(res, "refs/b.md"), ["fail"])
        self.assertEqual(statuses(res, "refs/c.md"), ["ok"])

    def test_shim_limits(self):
        res = self.audit({"adapters/claude/CLAUDE.md": lines(30)})
        self.assertEqual(statuses(res, "CLAUDE.md"), ["warn"])
        res = self.audit({"adapters/claude/CLAUDE.md": lines(41)})
        self.assertEqual(statuses(res, "CLAUDE.md"), ["fail"])

    def test_profile_md_fail_at_40(self):
        res = self.audit({"profiles/p/AGENTS.profile.md": lines(39)})
        self.assertEqual(statuses(res, "AGENTS.profile.md"), ["ok"])
        res = self.audit({"profiles/p/AGENTS.profile.md": lines(40)})
        self.assertEqual(statuses(res, "AGENTS.profile.md"), ["fail"])

    def test_handoff_state_templates(self):
        res = self.audit({"templates/HANDOFF.md": lines(61), "templates/STATE.md": lines(51),
                          "templates/ADR.md": lines(41), "templates/SPEC.md": lines(121)})
        self.assertEqual(statuses(res, "HANDOFF.md"), ["warn"])
        self.assertEqual(statuses(res, "STATE.md"), ["fail"])
        self.assertEqual(statuses(res, "ADR.md"), ["warn"])
        self.assertEqual(statuses(res, "SPEC.md"), ["warn"])

    def test_memory_limits(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "MEMORY.md", lines(181))
            res = ab.run_audit(d, memory=["MEMORY.md"])
            self.assertIn("fail", statuses(res, "MEMORY.md"))
            write(d, "MEMORY.md", lines(120))
            res = ab.run_audit(d, memory=["MEMORY.md"])
            self.assertEqual(statuses(res, "MEMORY.md"), ["ok"])


class RuleFrontmatter(unittest.TestCase):
    def audit(self, text):
        with tempfile.TemporaryDirectory() as d:
            write(d, "profiles/p/rules/r.md", text)
            return ab.run_audit(d)

    def test_valid_rule(self):
        res = self.audit('---\npaths:\n  - "src/**"\n---\n' + lines(10))
        self.assertNotIn("fail", statuses(res, "r.md"))

    def test_missing_frontmatter_fails(self):
        self.assertIn("fail", statuses(self.audit(lines(10)), "r.md"))

    def test_missing_paths_fails(self):
        self.assertIn("fail", statuses(self.audit("---\nname: x\n---\n" + lines(5)), "r.md"))

    def test_empty_paths_fails(self):
        self.assertIn("fail", statuses(self.audit("---\npaths:\n---\n" + lines(5)), "r.md"))

    def test_yaml_error_fails(self):
        self.assertIn("fail", statuses(self.audit("---\npaths:\n  - **/*.py\n---\n" + lines(5)), "r.md"))

    def test_rule_line_limits(self):
        fm = '---\npaths:\n  - "a"\n---\n'
        self.assertIn("warn", statuses(self.audit(fm + lines(62)), "r.md"))
        self.assertIn("fail", statuses(self.audit(fm + lines(80)), "r.md"))


class AgentsAndSkills(unittest.TestCase):
    def test_agents_absent_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            res = ab.run_audit(d)
            self.assertNotIn("fail", [r["status"] for r in res])

    def test_agent_description_chars_and_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "plugins/core-guardrails/agents/a.md", "---\nname: a\ndescription: " + "x" * 151 + "\n---\nbody\n")
            write(d, "plugins/core-guardrails/agents/b.md", "---\nname: b\ndescription: ok\n---\nbody\n")
            res = ab.run_audit(d)
            self.assertEqual(statuses(res, "agents/a.md")[0], "warn")
            self.assertEqual(statuses(res, "agents/b.md")[0], "ok")
            tot = [r for r in res if r["path"] == "agents"][0]
            self.assertEqual(tot["metric"]["tokens"], (len("x" * 151) + 3) // 4 + 1)
            self.assertEqual(tot["status"], "ok")

    def test_agent_body_limit(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "plugins/core-guardrails/agents/a.md", "---\ndescription: ok\n---\n" + lines(121))
            res = ab.run_audit(d)
            self.assertIn("warn", statuses(res, "agents/a.md"))

    def skill(self, d, name, desc, body_lines=160, manual="true"):
        write(d, "plugins/personal-skills-bridge/skills/%s/SKILL.md" % name,
              "---\nname: %s\ndescription: %s\ndisable-model-invocation: %s\n---\n%s" % (name, desc, manual, lines(body_lines)))

    def test_skill_description_limit(self):
        with tempfile.TemporaryDirectory() as d:
            self.skill(d, "a", "y" * 201)
            res = ab.run_audit(d)
            self.assertIn("warn", statuses(res, "skills/a/SKILL.md"))

    def test_skill_jaccard_overlap_fails(self):
        with tempfile.TemporaryDirectory() as d:
            self.skill(d, "a", "deploy the release pipeline to staging now")
            self.skill(d, "b", "deploy the release pipeline to staging today")
            res = ab.run_audit(d)
            self.assertIn("fail", statuses(res, "skills/a/SKILL.md"))

    def test_skill_distinct_ok(self):
        with tempfile.TemporaryDirectory() as d:
            self.skill(d, "a", "rotate database credentials quarterly")
            self.skill(d, "b", "generate changelog from commits")
            res = ab.run_audit(d)
            self.assertNotIn("fail", [r["status"] for r in res])

    def test_skill_token_hard_fail(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(3):
                # 3 x ~4001 tokens would exceed 3000; description char limit only warns
                self.skill(d, "s%d" % i, ("w%d " % i) * 2000)
            res = ab.run_audit(d)
            tot = [r for r in res if r["path"] == "skills"][0]
            self.assertEqual(tot["status"], "fail")

    def test_skill_body_range_and_manual_flag(self):
        with tempfile.TemporaryDirectory() as d:
            self.skill(d, "a", "short desc", body_lines=100, manual="false")
            res = ab.run_audit(d)
            msgs = " ".join(r["message"] for r in res if "skills/a" in r["path"])
            self.assertIn("150-250", msgs)
            self.assertIn("disable-model-invocation", msgs)


class Cli(unittest.TestCase):
    def run_cli(self, root, *extra):
        return subprocess.run([sys.executable, SCRIPT, "--root", root] + list(extra),
                              capture_output=True, text=True)

    def test_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "core/AGENTS.md", lines(10))
            write(d, "adapters/claude/CLAUDE.md", "@AGENTS.md\n")
            p = self.run_cli(d, "--json")
            self.assertEqual(p.returncode, 0, p.stderr)
            data = json.loads(p.stdout)
            self.assertEqual(data["summary"]["fail"], 0)
            write(d, "core/AGENTS.md", lines(200))
            p = self.run_cli(d, "--json")
            self.assertEqual(p.returncode, 1)
            self.assertGreaterEqual(json.loads(p.stdout)["summary"]["fail"], 1)

    def test_missing_core_fails_when_required(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_cli(d).returncode, 1)
            res = ab.run_audit(d, required=True)
            self.assertIn("fail", statuses(res, "core/AGENTS.md"))
            self.assertNotIn("fail", [r["status"] for r in ab.run_audit(d)])

    def test_text_output(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "core/AGENTS.md", lines(200))
            p = self.run_cli(d)
            self.assertEqual(p.returncode, 1)
            self.assertIn("FAIL core/AGENTS.md", p.stdout)

    def test_repo_itself_passes(self):
        p = self.run_cli(REPO)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


class TokenDelta(unittest.TestCase):
    def repo(self, d, core_text):
        write(d, "core/AGENTS.md", core_text)
        write(d, "adapters/claude/CLAUDE.md", "@AGENTS.md\n")
        write(d, "adapters/claude/output-styles/s.md", "---\nname: s\n---\nterse\n")
        write(d, "profiles/a/AGENTS.profile.md", "a\n" * 4)
        write(d, "profiles/b/AGENTS.profile.md", "b\n" * 8)
        write(d, "plugins/core-guardrails/agents/x.md", "---\ndescription: maps repo\n---\nbody\n")

    def run_cli(self, root, *extra):
        return subprocess.run([sys.executable, SCRIPT, "--root", root] + list(extra),
                              capture_output=True, text=True)

    def test_measure_counts_style_agents_and_mean_profile(self):
        with tempfile.TemporaryDirectory() as d:
            self.repo(d, "# core\n")
            m = ab.measure(d)
            self.assertIn("adapters/claude/output-styles/s.md", m)
            self.assertEqual(m[ab.AGENT_DESCRIPTIONS]["lines"], 1)
            tot = ab.startup_total(m)
            self.assertEqual(tot["lines"], 1 + 1 + 4 + 1 + 6)  # core+shim+style+agents+mean(4,8)

    def test_growth_over_baseline_fails_cli(self):
        with tempfile.TemporaryDirectory() as d:
            self.repo(d, "# core\n")
            base = os.path.join(d, "base.json")
            self.assertEqual(self.run_cli(d, "--write-baseline", base).returncode, 0)
            self.assertEqual(self.run_cli(d, "--baseline", base).returncode, 0)
            write(d, "core/AGENTS.md", "# core\n" + "more words here\n" * 20)
            p = self.run_cli(d, "--baseline", base, "--delta")
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("STARTUP TOTAL", p.stdout)
            self.assertIn("FAIL delta", p.stdout)

    def test_shrink_passes_and_missing_baseline_fails(self):
        with tempfile.TemporaryDirectory() as d:
            self.repo(d, "# core\n" + "x\n" * 20)
            base = os.path.join(d, "base.json")
            self.run_cli(d, "--write-baseline", base)
            write(d, "core/AGENTS.md", "# core\n")
            self.assertEqual(self.run_cli(d, "--baseline", base).returncode, 0)
            p = self.run_cli(d, "--baseline", os.path.join(d, "nope.json"))
            self.assertEqual(p.returncode, 1)
            self.assertIn("baseline not found", p.stdout)


if __name__ == "__main__":
    unittest.main()
