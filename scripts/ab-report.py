#!/usr/bin/env python3
"""Plugin A/B evidence report.

Turns `claude plugin eval --ablation with-without --json <file>` output into a markdown
table: per case, mean score with and without the plugin, score delta, cost delta and the
eval-prune verdict. Runs that errored are excluded from the means and counted; a case with
no successful run in both arms is reported as "not measured" with the error class, never
as a score. Stdlib only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("eval_prune", os.path.join(HERE, "eval-prune.py"))
prune = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prune)

SANDBOX_MARKERS = ("cannot confine", "sandbox required but unavailable")


def classify_error(error):
    if not error:
        return None
    low = str(error).lower()
    if any(m in low for m in SANDBOX_MARKERS):
        return "sandbox-unavailable"
    return "error"


def _errors(runs):
    return [classify_error(r.get("error")) for r in runs or [] if r.get("error")]


def summarize(data):
    rows = []
    override = (data.get("suite") or {}).get("modelOverride")
    for case in data.get("cases") or []:
        arms = case.get("arms") or {}
        d = prune.decide(case)
        w, wo = d["with"], d["without"]
        errs = _errors(arms.get("with")) + _errors(arms.get("without"))
        row = {"name": case.get("name"), "model": override or case.get("model"), "runs": (w["n"], wo["n"]),
               "errors": len(errs), "score_with": w["score"], "score_without": wo["score"],
               "score_delta": d["score_delta"], "cost_delta_pct": d["cost_delta_pct"],
               "cost_with": w["cost"], "cost_without": wo["cost"], "verdict": d["verdict"]}
        if d["verdict"] == "no-data":
            reason = max(set(errs), key=errs.count) if errs else "no-runs"
            row.update(status="not-measured", reason=reason, score_delta=None)
        else:
            row.update(status="measured", reason=d["reason"])
        rows.append(row)
    return rows


def _f(x, fmt):
    return "-" if x is None else fmt % x


def render_markdown(rows):
    out = ["| case | model | runs with/without | score with | score without | score delta | cost delta | verdict |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["status"] != "measured":
            out.append("| %s | %s | - | - | - | - | - | not measured (%s) |"
                       % (r["name"], r["model"] or "-", r["reason"]))
            continue
        note = r["verdict"] + (" (%d errored run(s) excluded)" % r["errors"] if r["errors"] else "")
        out.append("| %s | %s | %d/%d | %s | %s | %s | %s | %s |" % (
            r["name"], r["model"] or "-", r["runs"][0], r["runs"][1],
            _f(r["score_with"], "%.2f"), _f(r["score_without"], "%.2f"),
            _f(r["score_delta"], "%+.2f"), _f(r["cost_delta_pct"], "%+.1f%%"), note))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render plugin A/B eval results as markdown")
    ap.add_argument("result", nargs="+", help="result.json from claude plugin eval --json")
    ap.add_argument("--out", help="write markdown here instead of stdout")
    args = ap.parse_args(argv)
    rows = []
    for path in args.result:
        try:
            with open(path, encoding="utf-8") as f:
                rows += summarize(json.load(f))
        except (OSError, ValueError) as e:
            print("ab-report: cannot read %s: %s" % (path, e), file=sys.stderr)
            return 2
    md = render_markdown(rows)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(md)
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
