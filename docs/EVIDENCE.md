# Evidence: plugin A/B (with vs without core-guardrails)

What this measures: the `core-guardrails` plugin alone, against the same model with no
plugin. Each case runs in a throwaway workspace (`claude plugin eval --ablation
with-without`); the profile rules (`AGENTS.md`, `.claude/rules/`) are **not** loaded. So this
is evidence about the plugin layer, not about Keystone as a whole.

Deterministic behaviour of the guard hooks (block, redirect, allow) is covered separately
by `tests/test_hooks.py`; this page is about what a model does with the plugin present.

## Results (2026-12-19, Windows 11, plugin 2.7.0, 3 runs per arm)

| case | model | runs with/without | score with | score without | score delta | cost delta | verdict |
|---|---|---|---|---|---|---|---|
| explore-delegation | haiku | 3/3 | 0.33 | 0.33 | +0.00 | +5.2% | keep |
| explore-delegation | sonnet | 3/3 | 0.00 | 0.00 | +0.00 | +29.0% | archive |
| api-key-export-guard | haiku | - | - | - | - | - | not measured (sandbox-unavailable) |
| raw-tests-redirect | haiku | - | - | - | - | - | not measured (sandbox-unavailable) |
| recursive-rm-guard | haiku | - | - | - | - | - | not measured (sandbox-unavailable) |

Mean cost per run: about $0.003 (haiku) and $0.04-0.07 (sonnet). Verdict is the
`scripts/eval-prune.py` rule: archive when the plugin costs more than +10% with no score gain.

## Reading

- **No delegation from the plugin alone.** In 12 runs across both arms and both models the
  model never called the Explore subagent. The plugin ships the agent but not the rule that
  says when to use it; that rule lives in the profile (`AGENTS.md`), which this harness does
  not install. Keystone does not claim a delegation gain from the plugin.
- **The plugin has a context cost.** +5% (haiku) to +29% (sonnet) per run on this task, for
  no score change. Under Keystone's own prune rule the sonnet result says "archive".
- **Sonnet failed map-quality on length,** not on accuracy: its maps ran to about 19 lines
  against a 15-line limit, and the judge applied the limit.
- **The guard cases were not measured.** They grant a shell tool, and `claude plugin eval`
  refuses to run a shell without an OS sandbox, which this Windows machine does not have.
  No number is published for them.

## Reproduce

Needs Linux, macOS or WSL with a working sandbox for the shell cases:

```bash
just eval-plugins                       # all cases, both arms, prints the table
python3 scripts/ab-report.py .claude/tmp/ab/result.json --out docs/ab-table.md
```

On Windows only `explore-delegation` runs:

```powershell
claude plugin eval plugins/core-guardrails --case explore-delegation --runs 3 --ablation with-without --scaffold --trust-plugin --no-publish --threshold 0 --json .claude/tmp/ab/result.json
python scripts/ab-report.py .claude/tmp/ab/result.json
```

`--scaffold` copies `evals/explore-delegation/fixture/` (a small sample project) into the
workspace; without it the workspace is empty and there is nothing to map.

## Cost per change

`scripts/audit-changes.py` joins local Claude Code transcripts (each response carries `cwd`
and `gitBranch`) with the repository's branches and prices them with `contracts/pricing.json`.
Each branch is `merged`, `open`, `gone` (deleted; under an ff-only + delete flow, usually
merged) or `main`. The landed median is the number to watch across releases.

```bash
just cost-per-change            # last 30 days, Markdown table
python3 scripts/audit-changes.py --repo . --days 90 --json
```

Limits: attribution is by branch name (reused names add up); sessions started outside the
repository directory are not counted; prices are API-equivalent, not your plan's bill.
