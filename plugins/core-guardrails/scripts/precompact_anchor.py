#!/usr/bin/env python3
"""PreCompact: print a <=15 line anchor to stdout. Fails open."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def first_existing(cwd, names):
    for n in names:
        if os.path.isfile(os.path.join(cwd, n)):
            return n
    return None


def read(cwd, rel):
    try:
        with open(os.path.join(cwd, rel), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def goal_from(text):
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if re.match(r"^#+\s*(goal|objective)", ln, re.I):
            for nxt in lines[i + 1:i + 6]:
                if nxt.strip():
                    return nxt.strip()[:160]
        m = re.match(r"^\s*(goal|objective)\s*:\s*(.+)", ln, re.I)
        if m:
            return m.group(2).strip()[:160]
    return None


def invariants(cwd):
    for name in ("CLAUDE.md", "AGENTS.md"):
        text = read(cwd, name)
        m = re.search(r"^##\s*Compact Instructions\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
        if m:
            return [x.strip() for x in m.group(1).splitlines() if x.strip()][:5]
    return []


def main():
    data = c.read_input()
    cwd = c.get_cwd(data)
    spec = first_existing(cwd, ["SPEC.md", "docs/SPEC.md", "docs/SPEC-V1.md"])
    state = first_existing(cwd, ["STATE.md", ".claude/state/STATE.md"])
    goal = None
    for rel in (state, spec):
        if rel:
            goal = goal_from(read(cwd, rel))
            if goal:
                break
    out = ["COMPACT ANCHOR", "goal: %s" % (goal or "see SPEC/STATE"),
           "spec: %s" % (spec or "none"), "state: %s" % (state or "none")]
    log = read(cwd, ".claude/tmp/last-test.log")
    fails = [x.strip() for x in log.splitlines() if x.startswith("ERROR ")][:3]
    out.append("failing tests: %s" % ("; ".join(fails) if fails else "none recorded"))
    inv = invariants(cwd)
    if inv:
        out.append("invariants:")
        out.extend("- %s" % x.lstrip("-* ")[:140] for x in inv)
    print("\n".join(out[:15]))


if __name__ == "__main__":
    c.run_main(main, False)
