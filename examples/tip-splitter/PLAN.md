# PLAN: tip-splitter
<!-- Fictional example. Phase 1 output, ticked during Phase 2. -->

- Spec: `SPEC.md`
- Branch: `feat/tip-splitter`
- Session budget: Spec 30K, Build 60K, Review 15K, Close 10K tokens

## Tasks
| ID | Covers | Task (test first) | Verify | Status |
|---|---|---|---|---|
| T1 | R1, R2 | Shares sum to total + tip; remainder to first people | `python -m unittest test_tipsplit` | done |
| T2 | R3 | Tip rounds half up (100.5 → 101) | same | done |
| T3 | R4 | Invalid input raises `ValueError` | same | done |
| T4 | Contract | CLI prints shares, exit 2 on bad input | same | done |

## Order and dependencies
- T1 → T2 (rounding is only observable once totals are correct) → T3 → T4.

## Risks
- Float rounding drift → integer cents only (ADR-001).

## Gates for this feature
- [x] Lint · [x] Types · [x] Tests · [x] Coverage ≥80% of changed code · [x] Secret scan · [x] Dependency audit (no dependencies)
