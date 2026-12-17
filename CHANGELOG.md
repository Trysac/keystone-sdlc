# Changelog

All notable changes to Keystone SDLC. Versions follow [Semantic Versioning](https://semver.org/). Each release names the private source version it was curated from.

## [1.1.0] — 2026-12-17

Curated from source version 2.7.0. All changes are additive: existing `run-ledger.v2` ledgers and `severity-gate.v1` readers stay valid.

### Added
- `contracts/run-ledger.v2.schema.json`: optional append-only `batch_submissions` (`item_id`, `at`, `provider_batch_id`, `model`, `est_cost_usd`) and optional `calls[].provider_batch_id`. A submission stays open until a `calls` row carries its `provider_batch_id`, so batches that were sent but never ingested become visible.
- New `harness_events` codes `PAUSED` and `HELD_FOR_HAND_FIX`.
- `contracts/severity-gate.json`: `staleness` block. Every audit records the commit it read as `audited_sha`; if that is missing or differs from head at gate time, the verdict is stale: its findings do not count, publish stays blocked, and the item is re-audited.
- Evals `ledger-batch-submissions` and `gate-staleness`; `tests/test_contracts.py` now ships.

## [1.0.1] — 2026-12-17

Curated from source version 2.6.3.

### Added
- `verify.py` checks that `contracts/pricing.json` is fresh: PASS while `verified_on` plus `stale_after_days` has not passed, WARN after (does not fail the gate), FAIL when either field is missing or malformed. Test: `tests/test_pricing_freshness.py`.
- `contracts/pricing.json`: `legacy_prefixes` block with rates for earlier model generations, matched by model-id prefix.
- `contracts/harness-policy.json`: `fix_round_cap_by_lang` (`{"kotlin": 6}`) next to the global `fix_round_cap` of 4; eval `policy-round-cap` checks both.

## [1.0.0] — 2026-12-01

First public release, curated from source version 2.6.1.

### Added
- Phase guide with goal, inputs, outputs and exit criteria for Spec, Build, Review and Close (`docs/PHASES.md`).
- Guardrails guide: token budget, quality gates (lint, types, tests, coverage ≥80%, secret scan, dependency audit) and agent rules (`docs/GUARDRAILS.md`).
- Templates: spec, plan, ADR, handoff, state, feature list, close checklist and process log.
- `core-guardrails` Claude Code plugin: TDD lock, command and file guards, secret prompt guard, spawn budget, context budget warning, compact test runner integration, stop-time test gate and five subagents.
- Eleven stack profiles with rule add-ons and permission deny lists.
- Adapters for Claude Code, Codex, Cursor and Gemini CLI.
- Scripts: project init, settings merge, budget audit, compact test runner, eval prune, status line and the `verify.py` gate.
- Worked example `examples/tip-splitter/` from spec to close, with a process log.
- Quickstart, README and contributing note (issues only).
- Apache License 2.0 (`LICENSE`).
