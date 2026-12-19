# Quickstart

Pick your agent. Every path starts the same way: get the rules into the project root as `AGENTS.md`, then run the phases in [docs/PHASES.md](docs/PHASES.md).

## Claude Code (full support)

1. Add this repo as a plugin marketplace and install the guardrails:

   ```bash
   claude plugin marketplace add <path-or-url-of-this-repo>
   claude plugin install core-guardrails@keystone-sdlc
   ```

2. Scaffold your project with the profile closest to your stack (`ls profiles/`):

   ```bash
   python scripts/init-project.py --project ../my-app --profile library-cli --dry-run
   python scripts/init-project.py --project ../my-app --profile library-cli
   ```

   This copies `AGENTS.md`, the `CLAUDE.md` shim, profile rules and permission deny lists. Real copies, never symlinks. It records what it wrote in a local lockfile so later runs can detect drift.

   Using Codex, Cursor or Gemini CLI too? Add `--agents claude,codex,cursor,gemini` (any subset). See `adapters/<agent>/README.md` for what each one gets.

3. Merge the base settings into your user settings. Precedence is your settings < base < OS overlay, so preview the diff first:

   ```bash
   python scripts/merge-settings.py --live ~/.claude/settings.json \
     --base adapters/claude/settings.base.json \
     --overlay adapters/claude/settings.overlay.wsl.json --dry-run
   ```

   Drop `--dry-run` to write. On native Windows use `settings.overlay.windows.json`.

4. Start Claude **at the project root** and begin Phase 1:

   ```text
   Read AGENTS.md. Phase 1 Spec: write SPEC.md for <feature> using templates/SPEC.md.
   ```

5. Check the setup any time:

   ```bash
   python scripts/verify.py
   ```

## Codex

- Codex reads `AGENTS.md` from the project root. Copy `core/AGENTS.md` there and append your profile's `profiles/<name>/AGENTS.profile.md`.
- The hooks do not run under Codex. Enforce the TDD lock and gates in CI instead (see [docs/GUARDRAILS.md](docs/GUARDRAILS.md)).
- Details: [adapters/codex/README.md](adapters/codex/README.md).

## Cursor

- Copy `core/AGENTS.md` to the project root.
- Convert profile rules with `paths:` frontmatter to `.cursor/rules/*.mdc` with `globs:`.
- Details: [adapters/cursor/README.md](adapters/cursor/README.md).

## Gemini CLI

- Copy `core/AGENTS.md` to the project root and set `context.fileName` to `["AGENTS.md"]` in Gemini's `settings.json`.
- Details: [adapters/gemini/README.md](adapters/gemini/README.md).

## Your first feature

Follow [examples/tip-splitter/](examples/tip-splitter/) end to end. It shows every artifact a feature produces, in order, plus a process log of what went wrong and how it was fixed.
