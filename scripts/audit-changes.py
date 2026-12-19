#!/usr/bin/env python3
"""Cost per change: Claude Code transcript spend grouped by git branch (read-only).

Every response whose `cwd` is inside --repo is priced with audit_48h.price and
grouped by its `gitBranch`. Each branch is then classified against the main
branch: merged (exists, ancestor of main), open (exists, not merged), gone
(deleted, which under an ff-only + delete flow usually means merged) or main
(work done on main itself, e.g. releases). Attribution is by branch name only:
reused branch names add up, and sessions run outside the repo are not counted.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystone_lib as lib  # noqa: E402

audit = lib.load_script("audit_48h.py")

LANDED = ("merged", "gone")


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(path)).rstrip("\\/")


def inside(cwd: str, repo: str) -> bool:
    c, r = _norm(cwd), _norm(repo)
    return c == r or c.startswith(r + os.sep)


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def main_branch(repo: Path) -> str:
    for name in ("main", "master"):
        if git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}").returncode == 0:
            return name
    raise lib.KeystoneError(f"no main or master branch in {repo}")


def branch_status(repo: Path, branch: str, main: str) -> str:
    if branch == main:
        return "main"
    if git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode:
        return "gone"
    r = git(repo, "merge-base", "--is-ancestor", f"refs/heads/{branch}", f"refs/heads/{main}")
    return "merged" if r.returncode == 0 else "open"


def record_cost(r: dict) -> float:
    think = int(sum(r["think"].values()) / 4)
    return sum(audit.price(r["model"], r["in"], max(r["out"], 0), r["w5"], r["w1"], r["r"], think).values())


def analyze(repo: Path, roots, days: float = 30, now=None, main: str | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    main = main or main_branch(repo)
    resp, stats = audit.collect(roots, cutoff - timedelta(hours=1))
    groups: dict[str, dict] = {}
    for r in resp.values():
        if r["ts"] is None or r["ts"] < cutoff or not r["cwd"] or not inside(r["cwd"], str(repo)):
            continue
        name = r["branch"] if r["branch"] not in ("", "HEAD") else "(no branch)"  # HEAD = detached
        g = groups.setdefault(name, {"branch": name, "cost": 0.0, "sub_cost": 0.0, "tokens": 0,
                                     "responses": 0, "sessions": set(), "first": r["ts"], "last": r["ts"]})
        cost = record_cost(r)
        g["cost"] += cost
        g["sub_cost"] += cost if r["sub"] else 0.0
        g["tokens"] += r["in"] + max(r["out"], 0) + r["w5"] + r["w1"] + r["r"]
        g["responses"] += 1
        g["sessions"].add(r["session"])
        g["first"], g["last"] = min(g["first"], r["ts"]), max(g["last"], r["ts"])
    rows = []
    for g in groups.values():
        status = "unknown" if g["branch"] == "(no branch)" else branch_status(repo, g["branch"], main)
        rows.append({"branch": g["branch"], "status": status, "cost_usd": round(g["cost"], 4),
                     "subagent_share": round(g["sub_cost"] / g["cost"], 3) if g["cost"] else 0.0,
                     "tokens": g["tokens"], "responses": g["responses"], "sessions": len(g["sessions"]),
                     "first": g["first"].isoformat(), "last": g["last"].isoformat()})
    rows.sort(key=lambda x: -x["cost_usd"])
    landed = [x["cost_usd"] for x in rows if x["status"] in LANDED]
    total = sum(x["cost_usd"] for x in rows)
    return {
        "repo": str(repo), "main": main, "days": days, "stats": stats,
        "total_usd": round(total, 4),
        "landed": {"count": len(landed), "total_usd": round(sum(landed), 4),
                   "median_usd": round(statistics.median(landed), 4) if landed else None,
                   "mean_usd": round(sum(landed) / len(landed), 4) if landed else None},
        "main_usd": round(sum(x["cost_usd"] for x in rows if x["status"] == "main"), 4),
        "open_usd": round(sum(x["cost_usd"] for x in rows if x["status"] == "open"), 4),
        "branches": rows,
    }


def render_markdown(res: dict) -> str:
    ld = res["landed"]
    lines = [f"# Cost per change: {res['repo']} (last {res['days']:g} days, main={res['main']})", "",
             f"- Total: ${res['total_usd']:.2f} | landed changes: {ld['count']}"
             + (f" | median ${ld['median_usd']:.2f} | mean ${ld['mean_usd']:.2f}" if ld["count"] else ""),
             f"- On main: ${res['main_usd']:.2f} | open branches: ${res['open_usd']:.2f}", "",
             "| Branch | Status | USD | Subagent share | Tokens | Sessions |",
             "|---|---|---|---|---|---|"]
    for x in res["branches"]:
        lines.append(f"| {x['branch']} | {x['status']} | {x['cost_usd']:.2f} | {x['subagent_share']:.0%} "
                     f"| {x['tokens']:,} | {x['sessions']} |")
    lines.append("")
    lines.append("API-equivalent prices from contracts/pricing.json; 'gone' = deleted branch (usually merged).")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--days", type=float, default=30)
    ap.add_argument("--roots", nargs="+", default=None)
    ap.add_argument("--main", help="main branch name (default: main, else master)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        repo = args.repo.resolve()
        res = analyze(repo, args.roots or audit.default_roots(), args.days, main=args.main)
    except lib.KeystoneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2) if args.json else render_markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
