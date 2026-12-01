#!/usr/bin/env python3
"""PreToolUse Agent|Task: deny costly subagent spawns before they run. Fails open.

Rules (env overrides):
- nested spawn from inside a subagent          -> deny
- `fork` (copies full parent context)           -> deny unless KEYSTONE_ALLOW_FORK=1
- brief > KEYSTONE_MAX_BRIEF_CHARS (8000)       -> deny; pass paths, not contents
- spawns > KEYSTONE_MAX_SUBAGENTS (12)/session  -> deny
- general-purpose > KEYSTONE_MAX_GENERAL (3)    -> deny; route to Explore / impl-worker / inline
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

GENERAL = {"", "general-purpose", "general", "claude"}


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _state_path(cwd, session):
    d = os.path.join(cwd, ".claude", "tmp")
    return d, os.path.join(d, "spawns-%s.json" % re.sub(r"[^A-Za-z0-9_-]", "_", session or "none"))


def load(cwd, session):
    _, p = _state_path(cwd, session)
    try:
        with open(p, encoding="utf-8") as f:
            s = json.load(f)
        return {"total": int(s.get("total", 0)), "general": int(s.get("general", 0))}
    except (OSError, ValueError, AttributeError, TypeError):
        return {"total": 0, "general": 0}


def save(cwd, session, state):
    d, p = _state_path(cwd, session)
    os.makedirs(d, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f)


def main():
    data = c.read_input()
    if data.get("tool_name") not in ("Agent", "Task"):
        return
    ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    kind = str(ti.get("subagent_type") or "").lower().rsplit(":", 1)[-1]
    prompt = ti.get("prompt") if isinstance(ti.get("prompt"), str) else ""

    if data.get("agent_id"):
        c.deny("subagents must not spawn subagents: return your result to the parent instead")
    if kind == "fork" and os.environ.get("KEYSTONE_ALLOW_FORK") != "1":
        c.deny("fork copies the full parent context into every turn: use a fresh agent "
               "(Explore / impl-worker) with a short brief, or do it inline")
    max_brief = _int_env("KEYSTONE_MAX_BRIEF_CHARS", 8000)
    if len(prompt) > max_brief:
        c.deny("brief is %d chars (> %d): pass file paths and the question, not file contents"
               % (len(prompt), max_brief))

    cwd = c.get_cwd(data)
    session = data.get("session_id")
    state = load(cwd, session)
    if state["total"] >= _int_env("KEYSTONE_MAX_SUBAGENTS", 12):
        c.deny("subagent budget reached (%d this session): finish inline or write HANDOFF.md "
               "and start a new session" % state["total"])
    general = kind in GENERAL
    if general and state["general"] >= _int_env("KEYSTONE_MAX_GENERAL", 3):
        c.deny("general-purpose budget reached (%d): read-only search -> Explore (Haiku), "
               "edits -> impl-worker, single lookup -> do it inline" % state["general"])
    state["total"] += 1
    state["general"] += 1 if general else 0
    try:
        save(cwd, session, state)
    except OSError:  # read-only cwd: allow, budget not tracked
        pass


if __name__ == "__main__":
    c.run_main(main, False)
