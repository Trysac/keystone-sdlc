# Cursor adapter

Install: `python scripts/init-project.py <repo> --profile <name> --agents cursor`.

- Installs `AGENTS.md` at the project root and `.cursor/rules/*.mdc` from
  `adapters/cursor/rules/<profile>/`.
- `00-profile.mdc` (`alwaysApply: true`) carries the profile index (`AGENTS.profile.md`).
- Each rule `profiles/<name>/rules/<rule>.md` becomes `<rule>.mdc`: its `paths:` frontmatter
  becomes `globs:`, with `alwaysApply: false`, so Cursor attaches it only for matching files.
- The `.mdc` files are generated and committed: `python scripts/gen-adapters.py` writes them,
  `--check` fails on missing, stale or orphan files (run by `scripts/verify.py` and the tests).
  Never edit them by hand; edit the profile rule and regenerate.
- Not available on Cursor: hooks, subagents, statusline (Claude Code features).
