#!/usr/bin/env python3
"""Forensic audit of Claude Code JSONL transcripts (SPEC-V1 section 16).

Stdlib only, read-only. Prints aggregates only: project slugs, tool names, MCP
server names, model ids and dollar figures. Never prints prompt text.

Usage:
  python scripts/audit_48h.py [--hours 48] [--roots P [P ...]] [--json] [--markdown PATH]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

# --- Pricing: single source is contracts/pricing.json (SPEC-V1 section 12) ---
PRICING_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "contracts", "pricing.json")
RATE_KEYS = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")
LONG_CTX_KEY = "above_100k_input_tokens"
HAIKU_LONG_CTX = 100_000


def load_pricing(path=PRICING_PATH):
    """prefix -> {family, rates (in, out, write_5m, write_1h, read), long_mult}, USD per MTok."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    table = {}
    for group, suffix in (("models", ""), ("legacy_prefixes", "-legacy")):
        for prefix, m in data.get(group, {}).items():
            long_ctx = m.get(LONG_CTX_KEY)
            table[prefix] = {
                "family": prefix.split("-")[1] + suffix,
                "rates": tuple(float(m[k]) for k in RATE_KEYS),
                "long_mult": float(long_ctx["input"]) / float(m["input"]) if long_ctx else None,
            }
    return table


PRICING = load_pricing()
DEFAULT_PREFIX = "claude-opus-5-5"  # unknown model -> Opus 5.5 rate
COLD_GAP_S = 300
COLD_W5M_MIN = 20_000
PEAK_MID = 250_000
PEAK_HIGH = 500_000
COST_TYPES = ("write_1h", "write_5m", "read", "input", "output", "thinking")


def _entry(model):
    """Pricing entry by longest-prefix match; unknown model -> DEFAULT_PREFIX."""
    m = (model or "").lower()
    hits = [p for p in PRICING if m.startswith(p)]
    return PRICING[max(hits, key=len) if hits else DEFAULT_PREFIX]


def rates_for(model):
    """Return (family, rates tuple) using longest-prefix match."""
    e = _entry(model)
    return e["family"], e["rates"]


def price(model, tin, tout, w5, w1, read, think):
    """Cost dict by type for one response. `think` tokens are carved out of output."""
    _, (r_in, r_out, r_w5, r_w1, r_rd) = rates_for(model)
    ctx = tin + w5 + w1 + read
    long_mult = _entry(model)["long_mult"]
    if long_mult and ctx > HAIKU_LONG_CTX:
        r_in, r_out, r_w5, r_w1, r_rd = (x * long_mult for x in (r_in, r_out, r_w5, r_w1, r_rd))
    think = max(0, min(think, tout))
    return {
        "write_1h": w1 * r_w1 / 1e6,
        "write_5m": w5 * r_w5 / 1e6,
        "read": read * r_rd / 1e6,
        "input": tin * r_in / 1e6,
        "output": (tout - think) * r_out / 1e6,
        "thinking": think * r_out / 1e6,
    }


# --- Roots ---------------------------------------------------------------------
def default_roots():
    home = os.path.expanduser("~")
    cands = [
        os.path.join(home, ".claude", "projects"),
        os.path.join(home, ".config", "claude", "projects"),
    ]
    up = os.environ.get("USERPROFILE")
    if up:
        cands.append(os.path.join(up, ".claude", "projects"))
    cands += glob.glob("/mnt/c/Users/*/.claude/projects")
    cands += glob.glob(os.path.join(home, "cc-inbox", "*", "projects"))
    seen, out = set(), []
    for c in cands:
        if os.path.isdir(c):
            key = os.path.normcase(os.path.realpath(c))
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out


# --- Parsing -------------------------------------------------------------------
def parse_ts(s):
    if not isinstance(s, str):
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def iter_files(root, cutoff):
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if not f.endswith(".jsonl") or f == "history.jsonl":
                continue
            p = os.path.join(dirpath, f)
            try:
                if cutoff is not None and datetime.fromtimestamp(os.path.getmtime(p), timezone.utc) < cutoff:
                    continue
            except OSError:
                continue
            yield p


def collect(roots, cutoff):
    """Deduplicated response records keyed by (message.id, requestId)."""
    resp = {}
    stats = {"files": 0, "rows": 0, "dup_rows": 0, "bad_lines": 0}
    for root in roots:
        for path in iter_files(root, cutoff):
            stats["files"] += 1
            rel = os.path.relpath(path, root).replace("\\", "/").split("/")
            project = rel[0] if len(rel) > 1 else "(root)"
            in_sub_path = "subagents" in rel[:-1]
            stem = os.path.splitext(rel[-1])[0]
            try:
                fh = open(path, "r", encoding="utf-8", errors="replace")
            except OSError:
                continue
            with fh:
                for line in fh:
                    if '"usage"' not in line:
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        stats["bad_lines"] += 1
                        continue
                    msg = row.get("message") if isinstance(row, dict) else None
                    if not isinstance(msg, dict) or row.get("type") != "assistant":
                        continue
                    usage = msg.get("usage")
                    if not isinstance(usage, dict):
                        continue
                    stats["rows"] += 1
                    mid, rid = msg.get("id"), row.get("requestId")
                    key = (mid, rid) if mid else ("uuid", row.get("uuid") or (path, stats["rows"]))
                    ts = parse_ts(row.get("timestamp"))
                    # #78171: SDK subagents sit top-level with isSidechain false;
                    # agentId and the subagents/ path still identify them.
                    sub = bool(row.get("isSidechain")) or bool(row.get("agentId")) or in_sub_path
                    out_t = _int(usage.get("output_tokens"))
                    cc = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
                    w5 = _int(cc.get("ephemeral_5m_input_tokens"))
                    w1 = _int(cc.get("ephemeral_1h_input_tokens"))
                    total_cc = _int(usage.get("cache_creation_input_tokens"))
                    if w5 == 0 and w1 == 0 and total_cc > 0:
                        w5 = total_cc  # fallback: unsplit creation counts as 5m
                    tools, think = {}, {}
                    content = msg.get("content")
                    if isinstance(content, list):
                        for b in content:
                            if not isinstance(b, dict):
                                continue
                            if b.get("type") == "tool_use" and b.get("id"):
                                tools[b["id"]] = b.get("name") or "(unknown)"
                            elif b.get("type") == "thinking":
                                txt = b.get("thinking")
                                if isinstance(txt, str) and txt:
                                    h = hashlib.md5(txt.encode("utf-8", "replace")).hexdigest()
                                    think[h] = len(txt)
                    rec = resp.get(key)
                    if rec is None:
                        resp[key] = rec = {
                            "ts": ts, "model": msg.get("model") or "", "in": 0, "out": -1,
                            "r": 0, "w5": 0, "w1": 0, "tools": {}, "think": {}, "sub": False,
                            "project": project, "session": row.get("sessionId") or stem,
                            "cwd": "", "branch": "",
                        }
                    else:
                        stats["dup_rows"] += 1
                    if out_t > rec["out"]:  # keep usage of the row with max output
                        rec.update({
                            "out": out_t, "in": _int(usage.get("input_tokens")),
                            "r": _int(usage.get("cache_read_input_tokens")),
                            "w5": w5, "w1": w1,
                        })
                        if msg.get("model"):
                            rec["model"] = msg["model"]
                    if ts is not None and (rec["ts"] is None or ts < rec["ts"]):
                        rec["ts"] = ts
                    rec["sub"] = rec["sub"] or sub
                    if not rec["cwd"] and isinstance(row.get("cwd"), str):
                        rec["cwd"] = row["cwd"]
                    if not rec["branch"] and isinstance(row.get("gitBranch"), str):
                        rec["branch"] = row["gitBranch"]
                    rec["tools"].update(tools)  # tool_use dedup by id
                    rec["think"].update(think)
    return resp, stats


# --- Analysis ------------------------------------------------------------------
def pareto(costs, share=0.8):
    total = sum(costs.values())
    rows, acc = [], 0.0
    for k, v in sorted(costs.items(), key=lambda kv: -kv[1]):
        if total and acc / total >= share:
            break
        acc += v
        rows.append({"name": k, "cost": round(v, 4), "share": round(v / total, 4) if total else 0.0})
    return rows


def mcp_server(tool):
    if tool.startswith("mcp__"):
        parts = tool.split("__")
        if len(parts) >= 3:
            return parts[1]
    return None


def analyze(roots, hours=48, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    resp, stats = collect(roots, cutoff - timedelta(hours=1))
    recs = [r for r in resp.values() if r["ts"] is not None and r["ts"] >= cutoff]
    recs.sort(key=lambda r: r["ts"])

    by_type = dict.fromkeys(COST_TYPES, 0.0)
    main_type = dict.fromkeys(COST_TYPES, 0.0)
    main_w = {"w5m_tokens": 0, "w1h_tokens": 0}
    sub_cost = sub_leak_cost = total = main_total = 0.0
    by_project, by_tool, by_server, by_model = {}, {}, {}, {}
    sessions, cold = {}, {"count": 0, "cost": 0.0}
    jumps = 0
    last_main = {}
    mcp_seen = set()
    for r in recs:
        think_tok = int(sum(r["think"].values()) / 4)
        c = price(r["model"], r["in"], max(r["out"], 0), r["w5"], r["w1"], r["r"], think_tok)
        cost = sum(c.values())
        ctx = r["in"] + r["w5"] + r["w1"] + r["r"]
        fam, _ = rates_for(r["model"])
        total += cost
        for k in COST_TYPES:
            by_type[k] += c[k]
        by_project[r["project"]] = by_project.get(r["project"], 0.0) + cost
        by_model[r["model"] or "(none)"] = by_model.get(r["model"] or "(none)", 0.0) + cost
        names = list(r["tools"].values()) or ["(no tool)"]
        for n in names:
            by_tool[n] = by_tool.get(n, 0.0) + cost / len(names)
            s = mcp_server(n)
            if s:
                mcp_seen.add(s)
                by_server[s] = by_server.get(s, 0.0) + cost / len(names)
        skey = (r["project"], r["session"])
        s = sessions.setdefault(skey, {"peak": 0, "cost": 0.0})
        s["peak"] = max(s["peak"], ctx)
        s["cost"] += cost
        if r["sub"]:
            sub_cost += cost
            if fam in ("opus", "fable", "opus-legacy"):
                sub_leak_cost += cost
        else:
            main_total += cost
            for k in COST_TYPES:
                main_type[k] += c[k]
            main_w["w5m_tokens"] += r["w5"]
            main_w["w1h_tokens"] += r["w1"]
            prev = last_main.get(skey)
            if prev is not None:
                gap = (r["ts"] - prev["ts"]).total_seconds()
                if gap > COLD_GAP_S and r["w5"] > COLD_W5M_MIN and r["r"] < r["w5"]:
                    cold["count"] += 1
                    cold["cost"] += c["write_5m"]
                if gap < COLD_GAP_S and ctx - prev["ctx"] > 100_000:
                    jumps += 1
            last_main[skey] = {"ts": r["ts"], "ctx": ctx}

    ranked = sorted(((v["peak"], k, v["cost"]) for k, v in sessions.items()), reverse=True)
    heavy = lambda lo: [{"project": k[0], "session": k[1][:8], "peak_ctx": p, "cost": round(c, 2)}
                        for p, k, c in ranked if p >= lo][:10]
    mid_cost = sum(v["cost"] for v in sessions.values() if PEAK_MID <= v["peak"] < PEAK_HIGH)
    mcp_cost = sum(by_server.values())

    def share(x, d):
        return (x / d) if d else 0.0

    out_think = by_type["output"] + by_type["thinking"]
    w5_share = share(main_type["write_5m"], main_total)
    w1_share = share(main_type["write_1h"], main_total)
    metrics = {
        "w5m_share_main": w5_share, "w1h_share_main": w1_share, "jumps_gt100k": jumps,
        "subagent_opus_fable_share": share(sub_leak_cost, total),
        "cold_rewrite_share": share(cold["cost"], total),
        "mid_sessions_share": share(mid_cost, total),
        "output_thinking_share": share(out_think, total),
        "mcp_share": share(mcp_cost, total),
    }
    rules = []
    if w5_share > 0.25 or (w1_share > 0.35 and jumps > 0):
        rules.append("Cache TTL: set promptCacheTtl to 1h and unset FORCE_PROMPT_CACHING_5M.")
    if metrics["subagent_opus_fable_share"] > 0.25 or metrics["cold_rewrite_share"] > 0.15:
        rules.append("Subagent/cold-rewrite leak: add the Explore override (Haiku/Sonnet subagents).")
    if metrics["mid_sessions_share"] > 0.50:
        rules.append("Sessions of 250-500K hold >50% of cost: enforce handoff discipline.")
    if metrics["output_thinking_share"] > 0.20:
        rules.append("Output+thinking >20% of cost: lower effort.")
    if metrics["mcp_share"] > 0.20:
        rules.append("MCP tool turns >20% of cost (proxy for prefix share): trim MCP servers / CLAUDE.md.")

    main_wt = main_w["w5m_tokens"] + main_w["w1h_tokens"]
    verdict = "no main-thread cache writes in window"
    if main_wt:
        verdict = ("5m dominates main thread: TTL is effectively 5m"
                   if w5_share > w1_share else "1h dominates main thread: TTL is effectively 1h")
    return {
        "generated": now.isoformat(timespec="seconds"), "hours": hours,
        "roots": [str(r) for r in roots], "stats": stats, "responses": len(recs),
        "total_cost": round(total, 2), "main_cost": round(main_total, 2),
        "cost_by_type": {k: round(v, 2) for k, v in by_type.items()},
        "main_cost_by_type": {k: round(v, 2) for k, v in main_type.items()},
        "main_write_tokens": main_w, "ttl_verdict": verdict,
        "subagent_cost": round(sub_cost, 2), "subagent_opus_fable_cost": round(sub_leak_cost, 2),
        "cold_rewrites": {"count": cold["count"], "cost": round(cold["cost"], 2)},
        "sessions_ge_250k": heavy(PEAK_MID), "sessions_ge_500k": heavy(PEAK_HIGH),
        "n_sessions_ge_250k": sum(1 for v in sessions.values() if v["peak"] >= PEAK_MID),
        "n_sessions_ge_500k": sum(1 for v in sessions.values() if v["peak"] >= PEAK_HIGH),
        "pareto_project": pareto(by_project), "pareto_tool": pareto(by_tool),
        "pareto_mcp": pareto(by_server),
        "cost_by_model": {k: round(v, 2) for k, v in sorted(by_model.items(), key=lambda kv: -kv[1])},
        "mcp_servers_seen": sorted(mcp_seen),
        "http_mcp_hint": ("MCP servers seen: " + ", ".join(sorted(mcp_seen)) +
                          ". Check whether any is type http/sse; #40314 reports HTTP MCP servers "
                          "can break prompt-cache prefix stability.") if mcp_seen else
                         "No MCP tool use seen in window.",
        "metrics": {k: round(v, 4) for k, v in metrics.items()},
        "decision_rules": rules,
        "caveat": "JSONL undercounts ~5.8% of consumption and input/output counts can be placeholders; "
                  "cross-check with /usage (v2.1.251+).",
    }


# --- Rendering -----------------------------------------------------------------
def _table(rows, cols):
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return lines


def render_markdown(res):
    L = [f"# Audit window: last {res['hours']}h (generated {res['generated']})", ""]
    L += [f"- Roots scanned: {len(res['roots'])}"] + [f"  - `{r}`" for r in res["roots"]]
    s = res["stats"]
    L += [f"- Files {s['files']}, assistant rows {s['rows']}, duplicate rows merged {s['dup_rows']}, "
          f"unique responses in window {res['responses']}",
          f"- Total API-equivalent cost: ${res['total_cost']:.2f} (main ${res['main_cost']:.2f}, "
          f"subagents ${res['subagent_cost']:.2f})", "", "## Cost by type", ""]
    L += _table([{"type": k, "all": f"${v:.2f}", "main": f"${res['main_cost_by_type'][k]:.2f}"}
                 for k, v in res["cost_by_type"].items()], ["type", "all", "main"])
    m = res["metrics"]
    L += ["", "## TTL verdict (main thread)", "", f"- {res['ttl_verdict']}",
          f"- w5m share of main cost {m['w5m_share_main']:.1%}, w1h {m['w1h_share_main']:.1%}, "
          f"context jumps >100K in <5 min: {m['jumps_gt100k']}",
          "", "## Subagent leak", "",
          f"- Subagents ${res['subagent_cost']:.2f}; on Opus/Fable ${res['subagent_opus_fable_cost']:.2f} "
          f"({m['subagent_opus_fable_share']:.1%} of total)",
          "", "## Cold rewrites (gap >300 s, w5m >20K, read < w5m)", "",
          f"- {res['cold_rewrites']['count']} events, ${res['cold_rewrites']['cost']:.2f} "
          f"({m['cold_rewrite_share']:.1%} of total)", "", "## Heavy sessions", "",
          f"- Sessions peaking >=250K: {res['n_sessions_ge_250k']}; >=500K: {res['n_sessions_ge_500k']}; "
          f"250-500K hold {m['mid_sessions_share']:.1%} of cost", ""]
    if res["sessions_ge_250k"]:
        L += _table(res["sessions_ge_250k"], ["project", "session", "peak_ctx", "cost"]) + [""]
    for title, k in (("project", "pareto_project"), ("tool", "pareto_tool"), ("MCP server", "pareto_mcp")):
        L += [f"## Pareto top 80% by {title}", ""]
        L += _table([{"name": f"`{r['name']}`", "cost": f"${r['cost']:.2f}", "share": f"{r['share']:.1%}"}
                     for r in res[k]], ["name", "cost", "share"]) + [""]
    L += ["## Cost by model", ""]
    L += [f"- `{k}`: ${v:.2f}" for k, v in res["cost_by_model"].items()]
    L += ["", "## HTTP MCP hint (#40314)", "", f"- {res['http_mcp_hint']}", "", "## Decision rules triggered", ""]
    L += [f"- {r}" for r in res["decision_rules"]] or ["- none"]
    L += ["", f"> {res['caveat']}", ""]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Claude Code transcript cost audit (read-only).")
    ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--roots", nargs="+", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--markdown", metavar="PATH")
    a = ap.parse_args(argv)
    roots = [os.path.expanduser(r) for r in a.roots] if a.roots else default_roots()
    roots = [r for r in roots if os.path.isdir(r)]
    if not roots:
        print("No transcript roots found.", file=sys.stderr)
        return 1
    res = analyze(roots, a.hours)
    if a.markdown:
        with open(a.markdown, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_markdown(res))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(render_markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
