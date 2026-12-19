# Keystone SDLC

A token-efficient, test-first software delivery process for coding agents. Built for Claude Code; the rules and templates also work with Codex, Cursor and Gemini CLI.

Keystone SDLC gives an agent four things:

1. **Phases** with a clear goal, inputs, outputs and exit criteria: Spec → Build → Review → Close. See [docs/PHASES.md](docs/PHASES.md).
2. **Templates** for each artifact: spec, plan, ADR, close checklist and process log. See [templates/](templates/).
3. **Guardrails** that are enforced, not suggested: a token budget, quality gates and agent rules, backed by deterministic hooks in the `core-guardrails` plugin. See [docs/GUARDRAILS.md](docs/GUARDRAILS.md).
4. **A worked example** from spec to close, with a real-shaped process log. See [examples/tip-splitter/](examples/tip-splitter/).

## Quick start

See [QUICKSTART.md](QUICKSTART.md). The short version for Claude Code:

```bash
claude plugin marketplace add <path-or-url-of-this-repo>
claude plugin install core-guardrails@keystone-sdlc
python scripts/init-project.py --project ../my-app --profile library-cli
```

## What is in the box

| Path | What it is |
|---|---|
| `core/AGENTS.md`, `core/refs/` | Agent rules (≤100 lines) and on-demand references |
| `plugins/core-guardrails/` | Hooks (TDD lock, spawn budget, secret and noise guards) and subagents |
| `profiles/` | Per-stack rule add-ons and permission deny lists |
| `adapters/` | Claude Code shim; Codex, Cursor and Gemini adapters (`init-project.py --agents`) |
| `templates/` | Spec, plan, ADR, handoff, state, close checklist, process log |
| `contracts/` | JSON contracts for multi-session workflows |
| `scripts/` | Init, settings merge, budget audit, compact test runner, verify gate, A/B report, cost per change |
| `evals/` | Static checks that keep the rules within budget |

## Evidence

Keystone measures itself. `just eval-plugins` runs the plugin evals with and without the plugin and prints the score and cost delta per case; `just cost-per-change` shows what each merged branch cost in agent tokens. Current results and their limits: [docs/EVIDENCE.md](docs/EVIDENCE.md).

## Verify

```bash
python scripts/verify.py
```

Python standard library only; CI runs Python 3.12 on Ubuntu and Windows. `pyyaml` is optional and used only to validate YAML.

## Status and license

- Version 1.2.0. See [CHANGELOG.md](CHANGELOG.md).
- License: [Apache License 2.0](LICENSE).
- Contributions: issues only. See [CONTRIBUTING.md](CONTRIBUTING.md).
