#!/usr/bin/env python3
"""UserPromptSubmit: warn when the session context crosses the handoff budget.

Reads the last assistant `usage` from the transcript tail (input + cache read +
cache creation = context size). >= WARN: user-visible systemMessage (0 model
tokens). >= HARD: also one-line additionalContext so the model proposes
HANDOFF.md + /clear. Never blocks. Fails open. Stdlib only.
Env: KEYSTONE_CTX_WARN (default 140000), KEYSTONE_CTX_HARD (default 170000).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

TAIL_BYTES = 512 * 1024


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def context_tokens(transcript_path):
    """Context size from the newest assistant usage record, or None."""
    try:
        size = os.path.getsize(transcript_path)
        with open(transcript_path, "rb") as f:
            f.seek(max(0, size - TAIL_BYTES))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError, ValueError):
        return None
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("isSidechain"):
            continue
        msg = rec.get("message") if isinstance(rec, dict) else None
        usage = msg.get("usage") if isinstance(msg, dict) else None
        if isinstance(usage, dict):
            return sum(int(usage.get(k) or 0) for k in
                       ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    return None


def main():
    data = c.read_input()
    tokens = context_tokens(data.get("transcript_path"))
    warn, hard = _int_env("KEYSTONE_CTX_WARN", 140000), _int_env("KEYSTONE_CTX_HARD", 170000)
    if tokens is None or tokens < warn:
        c.allow_silent()
    k = tokens // 1000
    out = {"systemMessage": "context %dK >= %dK budget: write HANDOFF.md then /clear" % (k, warn // 1000)}
    if tokens >= hard:
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "Context %dK: finish current step, write HANDOFF.md, tell user to /clear." % k,
        }
    sys.stdout.write(json.dumps(out))
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # fail open
        c.note("context_budget_guard: %s" % e)
        sys.exit(0)
