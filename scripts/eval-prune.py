#!/usr/bin/env python3
"""Quarterly plugin-eval prune (SPEC-V2 S13).

Reads `claude plugin eval --ablation with-without` results
(<plugin>/evals/results/<ts>/aggregate-result.json), keeps the newest result per case and
applies the rule: archive any case whose plugin arm costs > +10% vs the no-plugin arm
without a verified quality gain (score delta <= 0). Dry run by default; --apply moves the
case dir to <plugin>/evals/archived/<case>/. Stdlib only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import shutil
import sys

COST_LIMIT_PCT = 10.0
STALE_DAYS = 92  # one quarter


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def arm_stats(runs):
    ok = [r for r in runs or [] if not r.get("error")]
    return {"n": len(ok), "errors": len(runs or []) - len(ok),
            "cost": _mean([float(r.get("costUsd") or 0) for r in ok]),
            "turns": _mean([float(r.get("turns") or 0) for r in ok]),
            "score": _mean([float(r.get("score") or 0) for r in ok])}


def decide(case, limit=COST_LIMIT_PCT):
    """Return dict(name, verdict, reason, cost_delta_pct, score_delta)."""
    arms = case.get("arms") or {}
    w, wo = arm_stats(arms.get("with")), arm_stats(arms.get("without"))
    out = {"name": case.get("name"), "with": w, "without": wo,
           "cost_delta_pct": None, "score_delta": None}
    if not w["n"] or not wo["n"]:
        return dict(out, verdict="no-data", reason="no successful runs in both arms (errors: %d/%d)"
                    % (w["errors"], wo["errors"]))
    score_delta = w["score"] - wo["score"]
    out["score_delta"] = round(score_delta, 4)
    if not wo["cost"]:
        return dict(out, verdict="keep", reason="baseline cost is 0; cost delta undefined")
    pct = 100.0 * (w["cost"] - wo["cost"]) / wo["cost"]
    out["cost_delta_pct"] = round(pct, 1)
    if pct > limit and score_delta <= 0:
        return dict(out, verdict="archive",
                    reason="cost %+.1f%% > +%g%% with no quality gain (score delta %+.2f)" % (pct, limit, score_delta))
    return dict(out, verdict="keep", reason="cost %+.1f%%, score delta %+.2f" % (pct, score_delta))


def newest_results(root):
    """{(plugin_dir, case): (startedAt, case_dict)} keeping the newest per case."""
    best = {}
    pattern = os.path.join(root, "plugins", "*", "evals", "results", "*", "aggregate-result.json")
    for path in glob.glob(pattern):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if (data.get("suite") or {}).get("ablation") != "with-without":
            continue
        plugin_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(path))))
        started = data.get("startedAt") or ""
        for case in data.get("cases") or []:
            key = (plugin_dir, case.get("name"))
            if key not in best or started > best[key][0]:
                best[key] = (started, case)
    return best


def age_days(started, now):
    try:
        t = dt.datetime.fromisoformat(started.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - t).days


def main(argv=None):
    root_default = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Archive plugin evals that cost >+10% without quality gain")
    ap.add_argument("--root", default=root_default)
    ap.add_argument("--limit-pct", type=float, default=COST_LIMIT_PCT)
    ap.add_argument("--apply", action="store_true", help="move archive verdicts to evals/archived/")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    now = dt.datetime.now(dt.timezone.utc)
    best = newest_results(args.root)
    rows = []
    for (plugin_dir, name), (started, case) in sorted(best.items()):
        r = decide(case, args.limit_pct)
        r["plugin"] = os.path.basename(plugin_dir)
        r["age_days"] = age_days(started, now)
        r["stale"] = r["age_days"] is not None and r["age_days"] > STALE_DAYS
        if r["verdict"] == "archive" and args.apply:
            src = os.path.join(plugin_dir, "evals", name)
            dst = os.path.join(plugin_dir, "evals", "archived", name)
            if os.path.isdir(src) and not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src, dst)
                r["moved_to"] = os.path.relpath(dst, args.root)
        rows.append(r)

    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        if not rows:
            print("eval-prune: no with-without results found; run `claude plugin eval <plugin> --ablation with-without` first")
        for r in rows:
            flag = " [stale >%dd: re-run]" % STALE_DAYS if r["stale"] else ""
            moved = " -> %s" % r["moved_to"] if r.get("moved_to") else ""
            print("%-8s %s/%s: %s%s%s" % (r["verdict"].upper(), r["plugin"], r["name"], r["reason"], flag, moved))
        n = sum(1 for r in rows if r["verdict"] == "archive")
        if n and not args.apply:
            print("eval-prune: %d case(s) to archive; re-run with --apply" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
