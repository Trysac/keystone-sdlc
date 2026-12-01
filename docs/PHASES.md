# Phases

One feature = one vertical slice = four phases. Each phase runs in its own session so the context stays small and the model matches the work. Never skip a phase; a phase is done only when its exit criteria are met and verified.

| Phase | Model / effort | Main output |
|---|---|---|
| 1 Spec | Opus, medium (Haiku `Explore` for the map) | `SPEC.md`, optional ADR, `PLAN.md` |
| 2 Build | Sonnet, low/medium, new session | Red test commit, then green code |
| 3 Review | Opus, low, fresh `diff-reviewer` | PASS or BLOCK with Critical/High findings |
| 4 Close | Haiku, low | Close checklist, state, changelog, version, tag |

## 1. Spec

- **Goal:** decide exactly what to build and how it will be verified, before any code.
- **Inputs:** the request; a repo map from the `Explore` subagent (≤1,200 tokens); existing ADRs.
- **Outputs:**
  - `SPEC.md` (≤120 lines, [templates/SPEC.md](../templates/SPEC.md)): goal, out of scope, interface contracts, GIVEN/WHEN/THEN requirements with SHALL/MUST, open questions.
  - `PLAN.md` ([templates/PLAN.md](../templates/PLAN.md)): atomic tasks, each with the requirement it covers and its verify command.
  - ADR (≤40 lines, [templates/ADR.md](../templates/ADR.md)) only when the architecture changes.
  - A process log started from [templates/PROCESS-LOG.md](../templates/PROCESS-LOG.md).
- **Exit criteria:**
  - Every requirement is testable and maps to at least one task.
  - No `[NEEDS CLARIFICATION]` left open, or the human answered it.
  - The session ends with `/clear`; Build starts fresh.

## 2. Build

- **Goal:** make the spec true, test first.
- **Inputs:** `SPEC.md`, `PLAN.md`, the repo map. Nothing else from the Spec session.
- **Outputs:**
  - **RED:** tests for the task, failing for the right reason, committed on their own. Then create `.claude/.tdd-green`; the hook now denies edits to test files.
  - **GREEN:** the smallest code that passes. Zero test edits. Delete `.claude/.tdd-green`, then refactor with tests still green.
- **Exit criteria:**
  - Focused tests and the full suite pass; output is reported, not assumed.
  - Quality gates pass (see [GUARDRAILS.md](GUARDRAILS.md)).
  - Two failures on the same case → raise effort once. A third failure or an architecture bug → write it in `STATE.md` and open a new Opus session.

## 3. Review

- **Goal:** an independent check of the diff against the spec.
- **Inputs:** `git diff main...HEAD` and `SPEC.md`, read by the `diff-reviewer` subagent in a fresh context.
- **Outputs:** PASS, or BLOCK with Critical/High findings only (≤1,000 tokens).
- **Exit criteria:**
  - PASS, or every Critical/High finding fixed in a Build session and reviewed again.
  - After two remediation rounds the decision goes to a human.

## 4. Close

- **Goal:** leave the repo releasable and the next session oriented.
- **Inputs:** the reviewed branch, the plan, the process log.
- **Outputs:** the completed [templates/CLOSE-CHECKLIST.md](../templates/CLOSE-CHECKLIST.md): `STATE.md`, `feature_list.json` (`passes` only, after its `verification_cmd`), changelog entry, version bump, tag, finished process log.
- **Exit criteria:**
  - Every checklist item is checked with evidence (command + result).
  - The working tree is clean and no subagents are left running.

## Between phases

- Hand off at 100K–140K tokens or at any phase boundary: write `HANDOFF.md` ([templates/HANDOFF.md](../templates/HANDOFF.md)) and `/clear`. Never chain `/compact`.
- Pick model and effort before the first turn; never switch mid-session.
