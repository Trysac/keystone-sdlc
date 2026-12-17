---
paths:
  - "**/contracts/**"
  - "**/.claude/contracts/**"
  - "**/items/**"
  - "**/ledger/**"
---
# Factory contracts
- Contracts are owned by keystone; never edit `.claude/contracts/*.json` in place. Propose changes upstream.
- Validate every item spec against `item-spec.v1` before writing tests.
- Every `rules[].id` needs a test tagged `# covers: R-n`; otherwise emit `SPEC_UNCOVERED_RULE`.
- Fixers never touch `harness-policy.json` `test_lock_globs`; a hit emits `TEST_LOCK_VIOLATION`.
- Fix-round cap from `harness-policy.json` (default 4); at the cap emit `ROUND_CAP` and stop.
- Ledger `calls`, `harness_events` and `batch_submissions` are append-only; `detail` redacted, ≤2,000 chars.
- Log every provider batch in `batch_submissions`; settle it with a `calls` row carrying its `provider_batch_id`.
- Price only from `pricing.json`; refuse when `verified_on` is stale.
- CRIT/HIGH from `severity-gate.json` block publish, including `SEC-SLOPSQUAT`.
- Record `audited_sha` on every audit; a missing or non-head sha is stale and needs a re-audit.
- Context budget = tokens; cost budget = USD. Don't mix the terms.
- Details: `core/refs/factory.md` (load on demand).
