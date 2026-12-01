# Example: tip-splitter

A fictional feature taken through all four phases. Read the files in this order:

1. `SPEC.md` — Phase 1: what to build and how it is verified.
2. `ADR-001.md` — Phase 1: the one architecture decision.
3. `PLAN.md` — Phase 1 plan, ticked during Phase 2.
4. `test_tipsplit.py`, then `tipsplit.py` — Phase 2: tests first, then code.
5. `PROCESS-LOG.md` — every phase with time, tokens, errors, causes and fixes.
6. `CLOSE.md` — Phase 4 checklist with evidence.

Run it:

```bash
cd examples/tip-splitter
python -m unittest test_tipsplit
python tipsplit.py 10000 15 3   # 38.34 38.33 38.33
```

The code and tests are real and pass. The process log and close record are illustrative.
