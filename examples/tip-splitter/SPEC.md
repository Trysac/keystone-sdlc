# SPEC: tip-splitter
<!-- Fictional example. Phase 1 output, written from templates/SPEC.md. -->

## Goal / Why
- A function and CLI that split a bill plus tip into per-person shares.
- Friends paying separately must cover the bill exactly: no lost or extra cents.

## Out of Scope
- Currencies other than a two-decimal currency; uneven splits; tax handling.

## Interface Contracts
- `split(total_cents: int, tip_percent: int, people: int) -> list[int]` → one share per person / `ValueError` on invalid input.
- `python tipsplit.py <total_cents> <tip_percent> <people>` → shares as `12.34` separated by spaces / exit 2 with `error:` on stderr.

## Requirements
- R1 GIVEN valid input WHEN splitting THEN the shares SHALL sum exactly to total + tip.
- R2 GIVEN a total that does not divide evenly WHEN splitting THEN the leftover cents SHALL go one each to the first people, so no two shares differ by more than 1 cent.
- R3 GIVEN a tip that is not a whole number of cents WHEN computing it THEN it SHALL round half up.
- R4 GIVEN people < 1, total < 0 or tip outside 0..100 WHEN splitting THEN the system MUST raise `ValueError`.

## Task plan
- See `PLAN.md`.

## Open questions
- None. (Resolved in Spec: "Should the tip round half-even?" → No, half up; matches what a waiter computes. See ADR-001.)

## Invariants
- All arithmetic in integer cents; no floats before formatting.
