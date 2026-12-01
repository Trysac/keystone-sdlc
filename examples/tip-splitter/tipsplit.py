"""Split a restaurant bill plus tip into per-person shares, in integer cents.

Fictional example for Keystone SDLC. See SPEC.md (R1-R4) and ADR-001.md.
"""
from __future__ import annotations

import sys


def split(total_cents: int, tip_percent: int, people: int) -> list[int]:
    """Return one share per person; shares sum to total + tip exactly (R1, R2)."""
    if people < 1:
        raise ValueError("people must be >= 1")
    if total_cents < 0:
        raise ValueError("total must be >= 0")
    if not 0 <= tip_percent <= 100:
        raise ValueError("tip must be between 0 and 100")
    tip = (total_cents * tip_percent + 50) // 100  # half-up rounding (R3)
    base, extra = divmod(total_cents + tip, people)
    return [base + 1 if i < extra else base for i in range(people)]


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: tipsplit.py <total_cents> <tip_percent> <people>", file=sys.stderr)
        return 2
    try:
        shares = split(*(int(a) for a in argv))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(" ".join(f"{s / 100:.2f}" for s in shares))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
