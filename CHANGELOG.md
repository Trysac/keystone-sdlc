# Changelog

All notable changes to Keystone SDLC. Versions follow [Semantic Versioning](https://semver.org/). Each release names the private source version it was curated from.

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
