# Codex adapter (stub)
- Codex reads `AGENTS.md` natively from the project root.
- Copy `core/AGENTS.md` to `<project>/AGENTS.md` (real copy, no symlink; `scripts/sync-all.py`).
- Add the profile file: append `profiles/<name>/AGENTS.profile.md` content or keep it alongside.
- Refs (`core/refs/*.md`) stay plain paths; Codex reads them on demand.
- No shim needed. Not implemented in v1.
