# Factory subflow (on demand)

The software factory is a subflow inside keystone, not a parallel framework.
Load this ref only when working on the factory or its contracts.

## Terms
- Context budget: tokens per agent call.
- Cost budget: USD per item or run.

## Contracts (`contracts/`, installed to `.claude/contracts/`)
- `item-spec.v1.schema.json`: one work item; acceptance, optional `rules`, test lock.
- `run-ledger.v2.schema.json`: per-run `calls`, `harness_events` and optional
  `batch_submissions`, all append-only.
- `pricing.json`: USD per MTok with `source` and `verified_on`.
- `severity-gate.json`: CRIT/HIGH block publish; findings must match the audited sha.
- `harness-policy.json`: fix-round cap (4) and shared test-lock globs.

## Item flow
1. Spec → validate against item-spec.v1 → emit `CONTRACT_FROZEN`.
2. Tests first. Each `rules[].id` needs a test tagged `# covers: R-n`.
   A missing tag emits `SPEC_UNCOVERED_RULE` and blocks impl.
3. Impl and fix rounds. A fixer edit under a test-lock glob emits
   `TEST_LOCK_VIOLATION` and is reverted.
4. A round with no test delta emits `NO_PROGRESS`. Reaching the cap emits `ROUND_CAP`
   and stops the item for the owner.
5. A flaky runner or tool outage emits `INFRA_QUARANTINE`; the round does not count.
6. Review → severity gate. Any CRIT/HIGH finding blocks publish.
   An audit without `audited_sha`, or one that differs from head, is stale:
   findings don't count, publish stays blocked, re-audit.
7. A pause stops before the next paid call and emits `PAUSED`. An item held for a
   hand fix emits `HELD_FOR_HAND_FIX`.

## Supply chain
- `SEC-SLOPSQUAT` (HIGH): a new dependency one edit away from a popular package,
  or one the registry says does not exist. Emits `SEC_SLOPSQUAT`; blocks publish.
- No CWE mapping until M02.

## Harness events
- Row: `{item_id, at, code, round, detail}`; `round` is an int or null.
- `detail` is redacted and ≤2,000 chars: no secrets, tokens, user paths or prompt bodies.

## Batches
- Submitting a provider batch appends a `batch_submissions` row with `est_cost_usd`.
- The `calls` row that ingests it carries the same `provider_batch_id`.
- The factory flags submissions still open after 24 h.

## Pricing
- Price calls only from `pricing.json`. Refuse when `verified_on` is older
  than `stale_after_days`; recheck `source` first.
- Batch is −50% except where `batch_unverified` is set.

## Evidence back to keystone
- The factory sends aggregates only: `evidence/factory/aggregates.<date>.json`.
- The owner copies it in by hand. Raw ledgers and transcripts stay in the factory repo.
- L2/L3 evidence goes in separate files.

## Open question
- Fresh fixer context vs continued transcript: the factory measures both first.
