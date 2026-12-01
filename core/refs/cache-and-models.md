# Cache, models, pricing (Nov 2026, USD/MTok)

| Model | In | Out | Write 5m | Write 1h | Read | Batch in/out |
|---|---|---|---|---|---|---|
| Fable 5.2 | 8 | 40 | 10 | 16 | 0.20 | 4/20 [?] |
| Opus 5.5 | 4 | 20 | 5 | 8 | 0.20 | 2/10 |
| Sonnet 5.5 | 2 | 10 | 2.50 | 4 | 0.10 | 1/5 |
| Haiku 5.5 ≤100K | 0.10 | 0.50 | 0.125 | 0.20 | 0.01 | 0.05/0.25 |
| Haiku 5.5 >100K (×5) | 0.50 | 2.50 | 0.625 | 1.00 | 0.05 | 0.25/1.25 |
| Opus 5/4.x legacy | 5 | 25 | 6.25 | 10 | 0.50 | — |
| Sonnet 4 legacy | 3 | 15 | 3.75 | 6 | 0.30 | — |
| Haiku 4.5 legacy | 1 | 5 | 1.25 | 2 | 0.10 | — |
- Verify prices against `/usage` and official pricing; [?] = unverified.
- Write = 1.25x input (5m) or 2x (1h). Read = 0.05x (Opus/Sonnet 5.5), 0.1x (Haiku 5.5). Batch −50% stacks with cache.
- Min cacheable prefix 512 tokens; ≤4 breakpoints; 20-block lookback.
- Unknown model in scripts → Opus 5.5 rate. Tokenizer 4.7+ ≈ +30% tokens vs Sonnet 4.6.
- Quota weights: Fable 2.0, Opus 1.0, Sonnet 0.5, Haiku ~0.025. ≈ $15.60 per 1% weekly cap (#103376).

## TTL and scope
- Subscription main thread = 1h. Subagents, compaction, API-key traffic = 5m.
- Usage Credits → TTL drops silently to 5m (#43566).
- `ANTHROPIC_AUTH_TOKEN` behind gateway → 5m (#84253).
- CLI v2.1.296–2.1.306 regression (#101685, #103673): ephemeral_5m from turn 1.
- Cache scope = machine + cwd + initial git status. Worktrees fork prefix → wait for first terminal's response before starting second in same dir.
- Settings: `promptCacheTtl: 1h`, `subagentPromptCacheTtl: 5m`, `autoCompactWindow: 180000`, env `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` (v2: 9 sessions >500K in baseline).
- Output style change keeps cache (delivered as message). History surgery → `core/refs/cache-surgery.md`.
- Never set `FORCE_PROMPT_CACHING_5M`.

## Keeps cache
- `/effort` on 5.5-family and Fable 5.1+
- Editing files or CLAUDE.md
- `/rewind`, `/output-style`, permission changes
- Skills without `model:`
- Spawning subagents

## Breaks cache
- `/model`, `opusplan`
- `/fast`
- Add/remove MCP without Tool Search; denying whole tool
- `/effort` on Opus 4.x/5
- `claude update` (applies next session)

## Leak top-5
1. Uncapped 1M context + cold resumes
2. Multi-project rotation / concurrent Opus sessions
3. Subagent 5m TTL on long waits; resuming subagents
4. Model or fast-mode switches
5. Over-effort; Fable for routine work
- Raw logs in Opus main: $0.64–0.95 vs Haiku subagent $0.0217 → delegate to `log-triage`.

## Optional settings
- `"idleCompaction": false` (v2.1.290+). Idle compaction fires ~54 min on sessions ≥200K; `CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS` min 100,000.
- Subagent frontmatter `experimental.cacheTtl: 1h` only for subagents waiting >5 min.
- `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS=1` ≡ `includeGitInstructions: false`.
- Keys possibly unknown to installed CLI: `ultracode`, `maxEffortLevel`, `subagentPromptCacheTtl`, `autoCompactWindow`, `idleCompaction` → verify with `claude doctor`.

## Offload credits
- Prepaid API credits only for `/v1/messages`, Batches, Agent SDK, `claude -p --bare` with API key. Not interactive Claude Code.
- Batch priming: 1 request first (1h prefix), then N−1 with byte-identical prefix → 85–95% hit.
