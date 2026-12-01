# Guardrails

A guardrail either blocks the agent (a hook or a CI gate) or is a rule the agent must follow and report on. Each item below says which.

## Token budget

| Rule | Enforced by |
|---|---|
| Hand off at 100K–140K tokens: `HANDOFF.md` + `/clear` | `context_budget_guard.py` warns on prompt submit |
| `core/AGENTS.md` ≤100 lines and ≤6 KB; refs and profiles within their line budgets | `scripts/audit-budgets.py` and `evals/` in `verify.py` |
| ≤12 subagent spawns per session, ≤3 `general-purpose`, briefs ≤8,000 chars, no nesting | `guard_spawn.py` (before) and `subagent_stop_guard.py` (after) |
| Subagent return contracts: Explore ≤1,200 tokens, test-runner ≤800, log-triage ≤800, diff-reviewer ≤1,000, impl-worker ≤500 | `subagent_stop_guard.py` asks for a compressed resend |
| Raw test runner output never enters the context | `guard_commands.py`; use `scripts/test-compact.py` |
| Model and effort fixed per phase ([PHASES.md](PHASES.md)); `xhigh` only after `high` fails | Agent rule |

Limits are environment variables (`KEYSTONE_MAX_SUBAGENTS`, `KEYSTONE_MAX_DEPTH`, `KEYSTONE_MAX_BRIEF_CHARS`, `KEYSTONE_MAX_GENERAL`) so a project can tighten them.

## Quality gates

Every gate must pass before Review and again at Close. Run them in CI as well; hooks only run under Claude Code.

| Gate | Default command (adapt per stack) | Enforced by |
|---|---|---|
| Lint / format | `ruff check .`, `eslint .`, `gofmt -l .` | `post_format_lint.py` per edit; CI |
| Types | `pyright`, `tsc -b`, `go vet ./...` | `batch_typecheck.py` once per tool batch; CI |
| Tests | project suite via `scripts/test-compact.py` | `stop_verify_gate.py` blocks stop on failures; CI |
| Coverage ≥80% of changed code | `coverage run -m pytest && coverage report --fail-under=80`, `vitest --coverage` | CI; listed in the close checklist |
| Secret scan | `gitleaks detect --no-banner` or equivalent | `dlp_prompt_guard.py` blocks secrets in prompts; `guard_files_tdd.py` blocks agent writes to `.env` files; CI scan |
| Dependency audit | `pip-audit`, `npm audit --audit-level=high`, `govulncheck ./...` | CI; listed in the close checklist |

A failing gate is fixed in code. Lowering a threshold or skipping a gate needs an ADR.

## Agent rules

- Verify before claiming: run the command, read the output, report it.
- One chat = one vertical slice, started at the repo root.
- A failing test means fix the code, never the test. During GREEN, test files are locked by `.claude/.tdd-green`.
- Never read `.env`, keys or credential files; ask the human.
- Use `--force-with-lease`, never `--force`.
- Same structural edit on ≥5 files → write a codemod, not N edits.
- Three tool failures with the same approach → stop, switch approach, tell the human.
- A repeated mistake becomes a rule: "Don't X → use Y", then a deny entry, hook or linter.

Full rule text: [core/AGENTS.md](../core/AGENTS.md). Destructive shell patterns and protected paths are blocked by `guard_commands.py` and `guard_files_tdd.py`, which fail closed.
