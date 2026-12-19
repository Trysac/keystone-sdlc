# Codex adapter

Install: `python scripts/init-project.py <repo> --profile <name> --agents codex`
(combine with others, e.g. `--agents claude,codex`).

- Installs `AGENTS.md` (from `core/AGENTS.md`) at the project root. Codex reads it natively.
- Nothing else is installed: Codex has no per-project rule files, so the profile rules
  (`profiles/<name>/rules/*.md`) are not loaded. Refs (`core/refs/*.md`) stay plain paths
  that Codex reads on demand.
- Not available on Codex: hooks (guards, test redirect, spawn budget), subagents, statusline.
  Those are Claude Code features; Keystone does not emulate them.
