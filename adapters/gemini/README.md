# Gemini CLI adapter

Install: `python scripts/init-project.py <repo> --profile <name> --agents gemini`.

- Installs `AGENTS.md` at the project root and `.gemini/keystone-profile.md` (the profile
  index, `AGENTS.profile.md`).
- Merges `.gemini/settings.json` with `context.fileName: ["AGENTS.md",
  ".gemini/keystone-profile.md"]` so Gemini CLI loads both instead of `GEMINI.md`. Other keys
  in an existing settings file are kept.
- The per-path profile rules are not loaded (Gemini CLI has no path-scoped rules); refs stay
  plain paths read on demand.
- Not available on Gemini CLI: hooks, subagents, statusline (Claude Code features).
