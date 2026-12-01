# Tools policy

## Hierarchy
1. Native LSP plugins → 2. CLI → 3. Haiku subagents / `mcp2cli` → 4. MCP (project `.mcp.json` only).
- LSP official: typescript, pyright, rust-analyzer, gopls, clangd, csharp, jdtls, kotlin, lua, php, ruby, swift.
- LSP custom `.lsp.json` (optional): GDScript, shader-ls, Zig, Elixir.
- CLI: `rg`, `fd`, `jq`, `ast-grep`, `gh`, `playwright-cli`.
- MCP only for Outer Loop: OAuth services (Sentry, Linear, Figma, Slack, Notion, Drive); live editors (Unity, Godot).

## Minimal surface (plugins, MCP, skills)
Every enabled plugin/MCP/skill injects descriptions or tool schemas into every session. Default OFF; enable only what this repo uses.
- claude.ai account plugins (connectors, skill bundles): toggle in claude.ai/app UI; agent cannot. Keep only the ones used weekly.
- Local plugins: `"enabledPlugins": {"<name>@<marketplace>": false}` in repo `.claude/settings.json`; enable per repo, not globally.
- Duplicates → keep one (e.g. `engram@engram` plugin off when engram MCP is configured).
- `gentle-ai install|sync` re-injects ~78 KB into `~/.claude/CLAUDE.md` and resets settings → run `python scripts/trim-user-claude.py` then `python scripts/sync-all.py apply`.
- Audit each session start: `/context` (skills + MCP tokens), `claude plugin list`, `claude mcp list`. Anything unused → off.
- Restart session after any change.

## Subagent discipline
7-day L1 audit: subagents = 51% of spend, median context 194K, 818 `general-purpose` vs 66 `Explore` spawns.
- Pick the narrowest agent: read-only search → `Explore` (Haiku, ≤90K); tests → `test-runner`; logs → `log-triage`; one task with edits → `impl-worker`; one lookup → inline (Grep/Read).
- Brief = goal + paths + what done looks like. Never paste file contents; the agent reads them.
- `fork` replays the whole parent context on every turn → avoid; `KEYSTONE_ALLOW_FORK=1` to override.
- Fan-out ≤4 concurrent; ≤12 spawns/session (`KEYSTONE_MAX_SUBAGENTS`), ≤3 `general-purpose` (`KEYSTONE_MAX_GENERAL`), brief ≤8000 chars (`KEYSTONE_MAX_BRIEF_CHARS`).
- Budget hit → finish inline or `HANDOFF.md` + new session; do not raise the env to push through.
- Measure: `python scripts/audit_48h.py --hours 168` → subagent share and Opus/Fable subagent cost.

## MCP hygiene
- `"alwaysLoad": false` in `.mcp.json`. 4–8 servers max.
- Restart session after any MCP or LSP plugin change.
- Bug #40314: `ENABLE_TOOL_SEARCH` does not defer HTTP MCP → 120K tokens on turn 1. Check `/context` for each HTTP MCP. Prefer stdio or `gh`/CLI.
- Disable MCP servers unused 14 days; skills unused 30 days.
- Never add/remove MCP mid-session without Tool Search → breaks cache.
- `MAX_MCP_OUTPUT_TOKENS=25000`. Never raise `BASH_MAX_OUTPUT_LENGTH` (default 30,000).

## Prohibited (default) and why
| Tool | Reason |
|---|---|
| RTK / snip | Permission bypass (rtk #260, #886, #2262); +7.6% bill in 425-trial study |
| Caveman | Breaks worktrees and `updatedInput` (caveman#1133); 8.5% real saving vs 65% claimed |
| Headroom | +44% to +52.8% cost |
| Playwright MCP | ~114K tokens vs ~27K for `playwright-cli` → `playwright-cli` |
| Serena MCP where native LSP exists | +42% calls → LSP plugin |
| GitHub MCP | 14,243–26,644 tokens; `gh` is 4–32x cheaper → `gh` |
| Git / Filesystem / Docker MCP | CLI equivalents cheaper → `git`, shell, `docker` |
| Code-graph MCPs (codegraph, codebase-memory-mcp, Graphify) | Context bloat, no measured gain → LSP + `rg` |
| `rtk llm-proxy` | Proxy rewrites traffic; same risks as RTK |
- Serena allowed only where no LSP exists.
- `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`: never. ~7x tokens; PreToolUse does not fire in teammates (#42385).

## Optional (A/B before adopting)
- `tokf`, `repomix --compress`, `ctx7`, `claude-ctags`.
- Code Mode: opt-in only via `adapters/claude/code-mode.ps1|.sh` (v2.1.323+, native build, interactive, no gateway; resume needs same var). Never in settings.
- `tokf` filters: A/B per `adapters/claude/tokf-filters/AB-TEST-RUNBOOK.md`; delete any filter raising turns or cost.

## Output filtering
- Never `.claudeignore` (no effect) → `permissions.deny` `Read(...)`.
- Never PostToolUse `updatedToolOutput` for Bash (ignored, #32105, #65403) → filter at source: `scripts/test-compact.py`, `justfile` wrappers, Haiku subagents.
- Test output → `python scripts/test-compact.py [--fast]`; full trace in `.claude/tmp/last-test.log`.

## Subagents
- Active agents: 3–4 max. Description loads into main context; keep format rules in body.
- Model precedence: Agent-call `model` > frontmatter `model` > `CLAUDE_CODE_SUBAGENT_MODEL` > parent.
- Built-in Explore/Plan inherit session model (v2.1.198+) → override `Explore.md` (Haiku).
- Return contracts: Explore ≤1,200 tokens; test-runner ≤800; log-triage ≤800; diff-reviewer ≤1,000; impl-worker ≤500.
- Explore context <90K tokens total (Haiku bills ×5 above 100K).
