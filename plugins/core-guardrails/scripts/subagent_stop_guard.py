#!/usr/bin/env python3
"""SubagentStop: spawn budget, depth, return-size contract, dirty artifacts. Fails open."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

TOKEN_LIMITS = {"explore": 1200, "test-runner": 800, "log-triage": 800,
                "diff-reviewer": 1000, "impl-worker": 500}
ARTIFACT_RE = re.compile(r"(\.(orig|rej|bak|tmp|swp)$|~$|(^|/)__pycache__/|(^|/)\.pytest_cache/|"
                         r"(^|/)(nul|scratch[^/]*|tmp_[^/]*)$)", re.I)


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def count_spawn(cwd, session, agent_id=None):
    # SubagentStop fires again on resume or after a block; count each agent_id once.
    d = os.path.join(cwd, ".claude", "tmp")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "subagents-%s.json" % re.sub(r"[^A-Za-z0-9_-]", "_", session or "none"))
    n, agents = 0, []
    try:
        with open(p, encoding="utf-8") as f:
            state = json.load(f)
        n = int(state.get("count", 0))
        agents = [str(a) for a in state.get("agents", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    if agent_id and str(agent_id) in agents:
        return n
    n += 1
    if agent_id:
        agents.append(str(agent_id))
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"count": n, "agents": agents}, f)
    return n


def main():
    data = c.read_input()
    c.exit_if_stop_active(data)
    cwd = c.get_cwd(data)
    # plugin agents may arrive namespaced ("core-guardrails:Explore")
    agent = str(data.get("agent_type") or "").lower().rsplit(":", 1)[-1]
    problems = []

    budget = _int_env("KEYSTONE_MAX_SUBAGENTS", 12)
    depth_max = _int_env("KEYSTONE_MAX_DEPTH", 1)
    try:
        n = count_spawn(cwd, data.get("session_id"), data.get("agent_id"))
    except OSError:  # read-only or locked cwd: skip budget, keep other checks
        n = 0
    if n > budget:
        problems.append("spawn budget exceeded (%d > %d): return your final result now; parent must stop spawning"
                        % (n, budget))
    depth = data.get("agent_depth", data.get("depth"))
    if isinstance(depth, int) and depth > depth_max:
        problems.append("recursion depth %d > %d: subagents must not spawn subagents" % (depth, depth_max))

    msg = data.get("last_assistant_message")
    limit = TOKEN_LIMITS.get(agent)
    if limit and isinstance(msg, str) and len(msg) / 4.0 > limit * 1.25:
        problems.append("return is ~%d tokens, contract for %s is <=%d: resend a compressed result"
                        % (len(msg) // 4, agent, limit))

    out = c.git(["status", "--porcelain", "--untracked-files=all"], cwd)
    if out:
        arts = [ln[3:] for ln in out.splitlines() if ARTIFACT_RE.search(c.norm_path(ln[3:]))]
        if arts:
            problems.append("remove dirty worktree artifacts: %s" % ", ".join(arts[:10]))

    if problems:
        c.block("; ".join(problems))


if __name__ == "__main__":
    c.run_main(main, False)
