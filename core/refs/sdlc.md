# SDLC routing

## Phase-isolated routing
1. **Map + spec** (Opus medium; Explore on Haiku)
   - Output `SPEC.md` ≤120 lines: Goal/Why, Out of Scope, Interface Contracts, GIVEN/WHEN/THEN with SHALL/MUST, atomic task plan, `[NEEDS CLARIFICATION]` markers, ≤5 closed questions.
   - ADR (≤40 lines) when architecture changes. Then `/clear spec-<slug>`.
2. **Implement** (Sonnet low/medium; new session `claude --model sonnet` or `claude -w <feature> --model sonnet`; start ~20K tokens)
   - RED: read only SPEC + map. Write tests. Confirm real failure via `test-runner`. Commit red tests separately. Create `.claude/.tdd-green` (locks test files).
   - GREEN: 2-attempt brake. 2 failures same case → `/effort high`. 3rd failure or concurrency/arch bug → log in STATE.md → new surgical Opus high session.
   - Green → delete `.claude/.tdd-green` → refactor.
3. **Review** (Opus low via `diff-reviewer`, fresh context; input `git diff main...HEAD` + `SPEC.md`)
   - Fix CRITICAL/HIGH in Sonnet. After 2 remediation rounds → human.
4. **Close** (Haiku low): update `STATE.md`, `feature_list.json` (only `passes`, after `verification_cmd`), changelog. Escalate to Sonnet low only if Haiku output fails verification.

## Other phases
- Deep debug: Opus high, clean session, filtered trace, logs via `log-triage`.
- Boilerplate/mass edits: Sonnet low or headless `claude -p --bare`.
- Migrations 50–500 files: `/batch` in isolated worktree. Pre-scan once (Haiku Explore + Opus design) → `.claude/state/REPO_MAP.md` + disjoint `SPEC-1..N.md` with file ownership.

## Rules
- Handoff at 100K–140K tokens and each phase boundary: `HANDOFF.md` + `/clear`.
- Never `/model`, `/fast`, `opusplan` mid warm session (switch at 200K ≈ $0.82 cold, ~20 turns to recoup).
- `/advisor opus`: ≤1–2 uses, only in sessions <150K.
- `max` effort avoided; `xhigh` only after failed `high`; Fable only after Opus xhigh fails.
- `/clear` costs $0; recover with `/resume`.
- Never chain `/compact` → `HANDOFF.md` + `/clear`.
- `/btw` for side questions.

## TDD lock
- `.claude/.tdd-green` exists → hook denies edits to `*.test.*`, `*.spec.*`, `test_*.py`, `*_test.go`, `tests/**`.
- Zero test edits in GREEN.

## HANDOFF.md (≤60 lines, gitignored, low effort)
1. Final goal
2. Verified state
3. Decisions and rationale
4. Active files (`path: purpose`)
5. Failed attempts and why
6. Next steps with verify commands
- Resume prompt: `Read HANDOFF.md, check git status, run step 1`.

## feature_list.json
- Top: `schema_version`, `rules`. Rule: NEVER delete/edit steps/descriptions; mutate ONLY `passes` after running `verification_cmd`.
- `features[]`: `id`, `category`, `description`, `spec_ref`, `verification_cmd`, `steps[]`, `passes:false`.

## Variants
- (prototype): 20–40 line brief + screen×state matrix in Plan Mode; visual/playtest verification.
- B (production): SPEC ≤120, interface contract, ADR ≤40, hook-locked TDD, PostToolBatch typecheck, Stop gate, diff-reviewer, one vertical slice per session, sequential merges.

## Daily routine
1. Morning (<3K tokens): start at repo root; read STATE.md + active feature; run `templates/init.sh` baseline; fix red baseline first.
2. Day: one chat = one slice; 45–60 min work blocks per project.
3. Before `/compact`, `/clear`, escalate: STATE.md checkpoint.
4. Close: Haiku updates state files; git tree clean; `/tasks` shows no lingering subagents.
- Weekly: `/usage` audit (flag >10%; healthy cache read 85–94%). Monthly: `/doctor prompt-audit`.
