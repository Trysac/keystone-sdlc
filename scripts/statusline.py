#!/usr/bin/env python3
"""Claude Code status line: reads the statusline JSON on stdin, prints one line.

Format: model | ctx 42% | $1.23 | cache miss:ttl_expired / cache 3m12s | 7d 31%
Every field is optional; missing data is skipped, never an error.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime


def _get(d, *path):
    for key in path:
        if not isinstance(d, dict) or key not in d:
            return None
        d = d[key]
    return d


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


def _first(d, paths):
    for p in paths:
        v = _get(d, *p)
        if v is not None:
            return v
    return None


def _expires_seconds(cache: dict, now: float):
    """Seconds until the prompt cache expires, or None when unknown."""
    rel = _num(_first(cache, [("expires_in_seconds",), ("ttl_remaining_seconds",), ("ttl_remaining",)]))
    if rel is not None:
        return rel
    at = _first(cache, [("expires_at",), ("expiry",), ("expires",)])
    if at is None:
        return None
    n = _num(at)
    if n is not None:
        ts = n / 1000.0 if n > 1e11 else n
        return ts - now
    try:
        return datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp() - now
    except ValueError:
        return None


def _fmt_remaining(sec: float) -> str:
    if sec <= 0:
        return "expired"
    m, s = divmod(int(sec), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def format_line(data, now=None) -> str:
    if not isinstance(data, dict):
        return ""
    now = time.time() if now is None else now
    parts = []

    model = _first(data, [("model", "display_name"), ("model", "id")])
    if model is None and isinstance(data.get("model"), str):
        model = data["model"]
    if model:
        parts.append(str(model))

    ctx = _num(_first(data, [("context_window", "used_percentage"), ("context", "used_percentage")]))
    if ctx is not None:
        parts.append(f"ctx {ctx:.0f}%")

    cost = _num(_first(data, [("cost", "total_cost_usd"), ("cost", "usd")]))
    if cost is not None:
        parts.append(f"${cost:.2f}")

    cache = data.get("cache")
    if isinstance(cache, dict):
        miss = _first(cache, [("last_miss_cause",), ("last_miss", "cause")])
        if miss:
            parts.append(f"cache miss:{miss}")
        left = _expires_seconds(cache, now)
        if left is not None:
            parts.append(f"cache {_fmt_remaining(left)}")

    week = _num(_first(data, [("rate_limits", "seven_day", "used_percentage"),
                              ("rate_limits", "seven_day_used_percentage")]))
    if week is not None:
        parts.append(f"7d {week:.0f}%")

    return " | ".join(parts)


def main() -> int:
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except (ValueError, OSError):
        data = {}
    try:
        line = format_line(data)
    except Exception:  # a status line must never crash the UI
        line = ""
    sys.stdout.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
