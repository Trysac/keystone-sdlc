# PROCESS LOG: tip-splitter
<!-- Fictional and illustrative: the numbers show the shape of a real log, not a measurement. -->

## Timeline
| # | Phase | Start | Minutes | Model / effort | Tokens in / out | Result |
|---|---|---|---|---|---|---|
| 1 | Spec | 09:00 | 14 | Opus / medium (+ Explore on Haiku) | 21K / 3.1K | SPEC.md, PLAN.md, ADR-001 |
| 2 | Build RED | 09:20 | 9 | Sonnet / low | 14K / 1.8K | 4 failing tests, committed; `.claude/.tdd-green` created |
| 3 | Build GREEN | 09:31 | 12 | Sonnet / low | 19K / 1.2K | 5/5 tests pass; marker removed |
| 4 | Review r1 | 09:46 | 4 | Opus / low (`diff-reviewer`) | 8K / 0.6K | BLOCK: 1 High (E3) |
| 5 | Fix | 09:51 | 5 | Sonnet / low | 6K / 0.4K | E3 fixed, tests green |
| 6 | Review r2 | 09:57 | 3 | Opus / low (`diff-reviewer`) | 8K / 0.3K | PASS |
| 7 | Close | 10:02 | 6 | Haiku / low | 7K / 0.9K | CLOSE.md, changelog, v0.1.0 tag |

## Errors
| # | Phase | What failed | Root cause | Fix | Prevented next time by |
|---|---|---|---|---|---|
| E1 | Spec | Float spike: `3 × round(115.00/3, 2)` = 114.99 | Floats and per-share rounding | Integer cents, remainder to first people (R2) | ADR-001; invariant in SPEC |
| E2 | Build RED | `test_r3` passed before any rounding code existed | Test case 1500 × 15% has no half cent, so it proved nothing | Changed case to 1005 × 10% = 100.5 | Rule: a RED test must fail for the stated reason; check the failure message |
| E3 | Review r1 | High: CLI crashed with a traceback on `people=0` | GREEN validated in `split()` but `main()` did not catch `ValueError` | Catch and print `error:`, exit 2; added CLI test | Contract line in SPEC now names the exit code |
| E4 | Build GREEN | Agent tried to edit `test_tipsplit.py` | Wanted to "fix" E2 during GREEN | Hook denied it; went back to RED | `.claude/.tdd-green` lock (working as intended) |

## Totals
- Wall time: 53 minutes
- Tokens: 83K in / 8.3K out (cache reads 88%)
- Sessions: 5; subagents: 3 (Explore, diff-reviewer ×2)
- Review rounds: 2

## Lessons
- Pick test values that hit the edge case on purpose (half cents, remainders).
- Every interface contract line needs at least one test, including error exits.
