# CLOSE: tip-splitter
<!-- Fictional example. Phase 4 output, from templates/CLOSE-CHECKLIST.md. -->

## Gates
- [x] Lint — `ruff check .` → All checks passed
- [x] Types — `pyright tipsplit.py` → 0 errors
- [x] Tests — `python -m unittest test_tipsplit` → 5/5 OK
- [x] Coverage ≥80% of changed code — `coverage run -m unittest test_tipsplit && coverage report --fail-under=80` → 94%
- [x] Secret scan — `gitleaks detect --no-banner` → no leaks found
- [x] Dependency audit — no third-party dependencies

## Review
- [x] `diff-reviewer` verdict: PASS (round 2)
- [x] Every Critical/High finding fixed: E3 (CLI traceback)

## Records
- [x] `feature_list.json`: `tip-splitter.passes = true` after `python -m unittest test_tipsplit`
- [x] `STATE.md` updated: shipped split + CLI; next is fractional tips (needs ADR)
- [x] Changelog entry under 0.1.0
- [x] Version bumped
- [x] ADR-001 accepted
- [x] Process log finished

## Release
- [x] Working tree clean; no lingering subagents
- [x] Commits: `test(split): ...`, `feat(split): ...`, `fix(cli): ...`, `chore(release): 0.1.0`
- [x] Tag `v0.1.0` created and pushed
