# Cursor adapter (stub)
- Cursor reads `AGENTS.md` from the project root.
- Copy `core/AGENTS.md` to `<project>/AGENTS.md` (real copy, no symlink).
- Convert `profiles/<name>/rules/*.md` `paths:` frontmatter to `.cursor/rules/*.mdc` `globs:` if needed.
- Refs stay plain paths read on demand.
- Not implemented in v1.
