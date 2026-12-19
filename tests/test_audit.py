import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("audit_48h", os.path.join(HERE, "..", "scripts", "audit_48h.py"))
audit = importlib.util.module_from_spec(spec)
sys.modules["audit_48h"] = audit
spec.loader.exec_module(audit)

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)


def ts(minutes_ago):
    return (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def row(mid, rid, minutes_ago, model="claude-opus-5-5", inp=0, out=10, read=0, w5=None, w1=None,
        creation=None, content=None, sidechain=False, agent=None, session="s1"):
    usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read}
    if creation is not None:
        usage["cache_creation_input_tokens"] = creation
    if w5 is not None or w1 is not None:
        usage["cache_creation"] = {"ephemeral_5m_input_tokens": w5 or 0, "ephemeral_1h_input_tokens": w1 or 0}
        usage["cache_creation_input_tokens"] = (w5 or 0) + (w1 or 0)
    d = {"type": "assistant", "timestamp": ts(minutes_ago), "sessionId": session, "requestId": rid,
         "isSidechain": sidechain, "message": {"id": mid, "model": model, "usage": usage,
                                               "content": content or []}}
    if agent:
        d["agentId"] = agent
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="audit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "projects")

    def write(self, rel, rows):
        p = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def run_audit(self, hours=48):
        return audit.analyze([self.root], hours, now=NOW)


class TestDedup(Base):
    def test_duplicate_keeps_max_output(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, out=5), row("m1", "r1", 10, out=100),
                                      row("m1", "r1", 10, out=50)])
        resp, stats = audit.collect([self.root], None)
        self.assertEqual(len(resp), 1)
        self.assertEqual(next(iter(resp.values()))["out"], 100)
        self.assertEqual(stats["dup_rows"], 2)

    def test_same_message_different_request_not_merged(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10), row("m1", "r2", 10)])
        resp, _ = audit.collect([self.root], None)
        self.assertEqual(len(resp), 2)

    def test_tool_use_dedup_by_id(self):
        blk = {"type": "tool_use", "id": "t1", "name": "Bash"}
        blk2 = {"type": "tool_use", "id": "t2", "name": "Read"}
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, content=[blk]),
                                      row("m1", "r1", 10, content=[blk, blk2])])
        resp, _ = audit.collect([self.root], None)
        self.assertEqual(sorted(next(iter(resp.values()))["tools"].values()), ["Bash", "Read"])

    def test_cross_file_duplicate(self):
        r = row("m1", "r1", 10, sidechain=True, agent="a1")
        self.write("projA/s1.jsonl", [r])
        self.write("projA/s1/subagents/agent-a1.jsonl", [r])
        resp, _ = audit.collect([self.root], None)
        self.assertEqual(len(resp), 1)


class TestPricingSource(unittest.TestCase):
    """Rates come from contracts/pricing.json, not a table inside the script."""

    def setUp(self):
        with open(audit.PRICING_PATH, encoding="utf-8") as fh:
            self.contract = json.load(fh)

    @staticmethod
    def rates(m):
        return (m["input"], m["output"], m["cache_write_5m"], m["cache_write_1h"], m["cache_read"])

    def test_path_is_the_contract(self):
        self.assertEqual(os.path.normpath(audit.PRICING_PATH),
                         os.path.normpath(os.path.join(HERE, "..", "contracts", "pricing.json")))

    def test_current_models_match_contract(self):
        for model, m in self.contract["models"].items():
            self.assertEqual(audit.rates_for(model)[1], self.rates(m), model)

    def test_legacy_prefixes_match_contract(self):
        self.assertTrue(self.contract["legacy_prefixes"])
        for prefix, m in self.contract["legacy_prefixes"].items():
            self.assertEqual(audit.rates_for(prefix + "-x")[1], self.rates(m), prefix)
            self.assertTrue(audit.rates_for(prefix + "-x")[0].endswith("-legacy"), prefix)

    def test_table_is_loaded_not_hardcoded(self):
        self.assertEqual(audit.PRICING, audit.load_pricing(audit.PRICING_PATH))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = json.loads(json.dumps(self.contract))
        data["models"]["claude-opus-5-5"]["input"] = 99.0
        path = os.path.join(tmp.name, "pricing.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        self.assertEqual(audit.load_pricing(path)["claude-opus-5-5"]["rates"][0], 99.0)


class TestPricing(unittest.TestCase):
    def test_haiku_reprice_over_100k(self):
        low = audit.price("claude-haiku-5-5", 50_000, 0, 0, 0, 0, 0)["input"]
        high = audit.price("claude-haiku-5-5", 200_000, 0, 0, 0, 0, 0)["input"]
        self.assertAlmostEqual(low, 50_000 * 0.10 / 1e6)
        self.assertAlmostEqual(high, 200_000 * 0.50 / 1e6)

    def test_haiku_counts_cache_in_ctx(self):
        c = audit.price("claude-haiku-5-5", 0, 0, 0, 0, 150_000, 0)
        self.assertAlmostEqual(c["read"], 150_000 * 0.05 / 1e6)

    def test_no_reprice_for_other_models(self):
        c = audit.price("claude-opus-5-5", 200_000, 0, 0, 0, 0, 0)
        self.assertAlmostEqual(c["input"], 200_000 * 4 / 1e6)

    def test_prefix_and_unknown(self):
        self.assertEqual(audit.rates_for("claude-fable-5-2-20261101")[0], "fable")
        self.assertEqual(audit.rates_for("claude-sonnet-5-5")[0], "sonnet")
        self.assertEqual(audit.rates_for("claude-opus-4-1")[0], "opus-legacy")
        self.assertEqual(audit.rates_for("mystery-model"), audit.rates_for("claude-opus-5-5"))

    def test_thinking_carved_from_output(self):
        c = audit.price("claude-opus-5-5", 0, 1000, 0, 0, 0, 400)
        self.assertAlmostEqual(c["thinking"], 400 * 20 / 1e6)
        self.assertAlmostEqual(c["output"], 600 * 20 / 1e6)


class TestCacheSplit(Base):
    def test_5m_1h_split(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, w5=1000, w1=2000)])
        r = self.run_audit()
        self.assertEqual(r["main_write_tokens"], {"w5m_tokens": 1000, "w1h_tokens": 2000})
        self.assertAlmostEqual(r["main_cost_by_type"]["write_5m"], 0.01, places=2)
        self.assertAlmostEqual(r["main_cost_by_type"]["write_1h"], 0.02, places=2)

    def test_fallback_counts_as_5m(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, creation=5000)])
        r = self.run_audit()
        self.assertEqual(r["main_write_tokens"], {"w5m_tokens": 5000, "w1h_tokens": 0})
        self.assertIn("5m", r["ttl_verdict"])

    def test_1h_verdict(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, w1=50_000)])
        self.assertIn("1h dominates", self.run_audit()["ttl_verdict"])


class TestCold(Base):
    def test_cold_rewrite_detected(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 60, w5=30_000, read=0),
                                      row("m2", "r2", 30, w5=30_000, read=1000)])
        r = self.run_audit()
        self.assertEqual(r["cold_rewrites"]["count"], 1)
        self.assertGreater(r["cold_rewrites"]["cost"], 0)

    def test_no_cold_when_gap_short_or_read_high(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 60, w5=30_000),
                                      row("m2", "r2", 58, w5=30_000, read=1000),
                                      row("m3", "r3", 30, w5=30_000, read=90_000)])
        self.assertEqual(self.run_audit()["cold_rewrites"]["count"], 0)

    def test_context_jump_counted(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, read=1000),
                                      row("m2", "r2", 9, w1=150_000)])
        self.assertEqual(self.run_audit()["metrics"]["jumps_gt100k"], 1)


class TestSubagents(Base):
    def test_detection_variants(self):
        self.write("projA/s1.jsonl", [
            row("m1", "r1", 10),                          # main
            row("m2", "r2", 10, sidechain=True),          # isSidechain
            row("m3", "r3", 10, agent="abc"),             # #78171: top-level, isSidechain false
        ])
        self.write("projA/s1/subagents/agent-x.jsonl", [row("m4", "r4", 10)])  # path
        resp, _ = audit.collect([self.root], None)
        flags = {k[0]: v["sub"] for k, v in resp.items()}
        self.assertEqual(flags, {"m1": False, "m2": True, "m3": True, "m4": True})

    def test_leak_share_and_rule(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, out=1000),
                                      row("m2", "r2", 9, out=100_000, sidechain=True)])
        r = self.run_audit()
        self.assertGreater(r["metrics"]["subagent_opus_fable_share"], 0.25)
        self.assertTrue(any("Explore" in x for x in r["decision_rules"]))

    def test_history_skipped(self):
        self.write("history.jsonl", [row("m1", "r1", 10)])
        self.assertEqual(self.run_audit()["responses"], 0)


class TestSessionsAndPareto(Base):
    def test_heavy_sessions(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, read=300_000, session="big")])
        self.write("projA/s2.jsonl", [row("m2", "r2", 10, read=600_000, session="huge")])
        self.write("projA/s3.jsonl", [row("m3", "r3", 10, read=1000, session="small")])
        r = self.run_audit()
        self.assertEqual(r["n_sessions_ge_250k"], 2)
        self.assertEqual(r["n_sessions_ge_500k"], 1)
        self.assertEqual(r["sessions_ge_500k"][0]["session"], "huge")

    def test_pareto_tool_project_mcp(self):
        tools = [{"type": "tool_use", "id": "a", "name": "mcp__github__list_prs"},
                 {"type": "tool_use", "id": "b", "name": "Bash"}]
        self.write("projA/s1.jsonl", [row("m1", "r1", 10, out=100_000, content=tools)])
        self.write("projB/s2.jsonl", [row("m2", "r2", 10, out=1000)])
        r = self.run_audit()
        self.assertEqual(r["pareto_project"][0]["name"], "projA")
        self.assertEqual(r["pareto_mcp"][0]["name"], "github")
        self.assertIn("Bash", [x["name"] for x in r["pareto_tool"]])
        self.assertIn("github", r["http_mcp_hint"])
        self.assertIn("#40314", r["http_mcp_hint"])

    def test_pareto_function(self):
        rows = audit.pareto({"a": 90, "b": 5, "c": 5})
        self.assertEqual([x["name"] for x in rows], ["a"])


class TestWindowAndOutput(Base):
    def test_window_filters_old(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 60 * 100, out=100), row("m2", "r2", 10, out=100)])
        self.assertEqual(self.run_audit(48)["responses"], 1)
        self.assertEqual(self.run_audit(24 * 7)["responses"], 2)

    def test_output_rules_and_no_prompt_text(self):
        secret = "SUPERSECRETPROMPT"
        r0 = row("m1", "r1", 10, out=100_000, content=[{"type": "text", "text": secret}])
        r0["message"]["content"].append({"type": "thinking", "thinking": "x" * 4000})
        self.write("projA/s1.jsonl", [r0])
        r = self.run_audit()
        self.assertGreater(r["cost_by_type"]["thinking"], 0)
        self.assertTrue(any("effort" in x for x in r["decision_rules"]))
        self.assertNotIn(secret, audit.render_markdown(r) + json.dumps(r))

    def test_cli_markdown_and_json(self):
        self.write("projA/s1.jsonl", [row("m1", "r1", 10)])
        out = os.path.join(self.tmp, "r.md")
        rc = audit.main(["--roots", self.root, "--hours", "100000", "--markdown", out])
        self.assertEqual(rc, 0)
        with open(out, encoding="utf-8") as f:
            self.assertIn("Cost by type", f.read())


if __name__ == "__main__":
    unittest.main()
