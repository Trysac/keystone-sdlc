# Anti-patterns: Don't X → Use Y

## Context
- Don't `@SPEC.md` or `@`-import files → reference plain paths.
- Don't put lint/format rules, security blocks, repo trees in AGENTS.md → hooks, deny lists, linters.
- Don't let LLM write AGENTS.md → human-written, minimal (+20–23% cost, no gain, arXiv 2602.11988).
- Don't chain `/compact` → `HANDOFF.md` + `/clear`.
- Don't `/compact` after >1h idle → `HANDOFF.md` + `/clear`.
- Don't `--add-dir` for multi-repo → one session per repo.
- Don't dump raw logs into main thread → `log-triage` subagent.
- Don't `find /` or `cat` big files → `rg`, `fd`, line ranges.

## Models and cache
- Don't `/model`, `/fast`, `opusplan` mid-session → new session with model set before turn 1.
- Don't `max` effort → `high`; `xhigh` after failed `high`.
- Don't Fable for routine work → Opus/Sonnet.
- Don't resume finished subagents (rewrites 243K–399K tokens) → spawn new with summary.
- Don't leave Explore on session model → Haiku override.
- Don't set `FORCE_PROMPT_CACHING_5M`, `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` globally → per-child injection via offload scripts.
- Don't start second terminal in same dir before first responds → wait for first response.

## Tools
- Don't GitHub/Git/Filesystem/Docker MCP → `gh`, `git`, shell, `docker`.
- Don't Playwright MCP → `playwright-cli`.
- Don't Serena where LSP exists → LSP plugin.
- Don't RTK, snip, Caveman, Headroom, `rtk llm-proxy` → see `core/refs/tools.md`.
- Don't `.claudeignore` → `permissions.deny` `Read(...)`.
- Don't PostToolUse Bash output rewrite → `scripts/test-compact.py`, `justfile`.
- Don't `permissionDecision: "allow"` from rewriter hooks → emit nothing.
- Don't raise `BASH_MAX_OUTPUT_LENGTH` → keep 30,000.
- Don't enable `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` → single-session + subagents.
- Don't `npm test`, `pytest`, `cargo test`, `go test`, `dotnet test` raw → `just test`, `scripts/test-compact.py`.

## Process
- Don't edit tests in GREEN → fix code; lock with `.claude/.tdd-green`.
- Don't run multi-slice sessions → one vertical slice per session.
- Don't edit `feature_list.json` steps → mutate only `passes` after `verification_cmd`.
- Don't append to `STATE.md` → overwrite (≤40 lines).
- Don't `git push --force` → `--force-with-lease` on non-default branches.
- Don't commit secrets or `.env` → DLP hook + deny list.
- Don't skip verification → run test, read output, then report.

## Infra
- Don't symlink `settings.json` → merge script.
- Don't sync credentials or `projects/*.jsonl` between laptops/OSes → separate logins.
- Don't work from `/mnt/c` → WSL ext4 `~/dev`.
- Don't Tailscale inside WSL or Exit Node → Tailscale on Windows, direct.
- Don't ≥5 concurrent flows or unattended 24/7 loops → ≤4, staggered, residential IP.
- Don't spend credits on interactive Claude Code → batch, Agent SDK, `claude -p --bare` only.
