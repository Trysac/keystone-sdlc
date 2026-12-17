# Case study: Keystone SDLC (process framework for coding agents)

Status: figures marked `PROVISIONAL (no id)` until `figures.json` (E1) assigns an `id`. The internal measurement below is from an analysis dated 2026-12-01 and has not been rerun.

## 1. Problem and baseline

Coding agents re-read their rule files every turn, and rules grow. Before 2026-11-27 the measured fixed per-session overhead (tokens loaded before any work) was 78,282 for Mirador and 76,707 for Sublingua (internal probe, see section 4). The claim under test is narrow: does a shared, budgeted rule set reduce that overhead, and does it reduce cost per delivered item. Cost per item before keystone exists for part of the Aforo family only; after, it was not recorded (tokens null).

## 2. Success measure (defined before building)

- Rules within a hard budget, enforced by a static check (`scripts/audit-budgets.py`, baseline `scripts/budgets-baseline.v1.0.0.json`).
- Phases with exit criteria (Spec, Build, Review, Close) and hooks that enforce them (TDD lock, spawn budget, secret guard).
- Cost: lower fixed overhead per session. Cost per item was named as the thing to measure afterwards, not promised.

## 3. First deliverable and why

Agent rules (at most 100 lines) plus on-demand references, then the `core-guardrails` plugin with deterministic hooks: a rule that only a prompt enforces is a suggestion, so the hooks came before more rules.

## 4. Measured result

| Figure | Value | Where measured | id |
|---|---|---|---|
| Fixed per-session overhead, Mirador | 78,282 to 74,429 tokens (-3,853, -4.9 %) | internal analysis 2026-12-01 (`costo-keystone-antes-despues.md`, private planning repo) | PROVISIONAL (no id) |
| Fixed per-session overhead, Sublingua | 76,707 to 75,110 tokens (-1,597, -2.1 %) | same | PROVISIONAL (no id) |
| Estimated value of that drop | about USD 0.03-0.08 per session (about 100 turns, cache read USD 0.20 per M) | same, an estimate, not billing | PROVISIONAL (no id) |
| Verify gate on the public repo | budgets 96 ok, 0 warn, 0 fail; evals 51 passed, 0 failed; lock verify OK | `python scripts/verify.py`, 2026-12-13 | PROVISIONAL (no id) |

Verdict of the internal analysis: inconclusive, with a tendency to "cost per delivery did not go down". The drop above mixes keystone with removing 12 plugins on 2026-11-27 and cannot be separated. No tokens or USD per item were recorded after the change.

## 5. How to verify

```
git clone https://github.com/Trysac/keystone-sdlc
cd keystone-sdlc
python scripts/verify.py
```

Standard library only. A worked example from spec to close is in `examples/tip-splitter/`. The overhead measurement itself is not reproducible from this repo: its raw data is in a private planning repo ("repo a pedido").

## 6. Known limits

- Overhead reduction is real and small; a saving per delivered item is not shown.
- Keystone adds work by design (SPEC, RED, GREEN, review, locks); more cost per item with more verified quality is the expected direction, not less.
- Before/after covers two repos for the overhead and the Aforo family for time (about 2 h to v1.0.0 in both groups, one session group each), which is too small to separate causes.
- Needed: the same probe over 5 to 10 repos, separating plugins from keystone contracts.

## 7. Short version (CV / LinkedIn)

Built Keystone SDLC, an open framework of phases, budgeted agent rules and enforced hooks for coding agents. Measured honestly: fixed session overhead fell 2 to 5 % (provisional figures), but I could not show a saving per delivery, so I report it as inconclusive.
