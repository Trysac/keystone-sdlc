# Cache and history surgery

## Decision matrix
| Situation | Use | Why |
|---|---|---|
| Subtask needs active history (decisions, files read) | `/fork` | Copies conversation into new session/forked subagent; reuses parent's warm prefix. Cold subagent re-pays 12.4K–40.8K cache-write tokens |
| Subtask is self-contained (map, test run, log read) | Haiku subagent (`Explore`, `test-runner`, `log-triage`) | Small fresh context; Haiku price |
| Skill must run isolated but with skill prompt only | skill frontmatter `context: fork` | Runs skill in subagent; not a subagent field |
| Noisy block (build/debug output) after a good prefix | `/rewind` → *Summarize from here* | Keeps cached prefix before point; compresses noise after it |
| Long preamble, recent turns matter | `/rewind` → *Summarize up to here* | Compresses before point; keeps later messages verbatim |
| Session hot (<5 min since last turn), mid-phase, >100K | `/compact` | Hot cache → summary written from cached reads |
| Cold (>1h idle) or phase boundary or 100K–140K | `HANDOFF.md` + `/clear` | Cold compact = full uncached re-read; handoff costs ≤60 lines |
| Wrong direction 2× | `/rewind` → *Restore conversation* | Drops failed branch; prefix stays cached |

## Rules
- Never chain `/compact`. Never `/compact` cold.
- `/fork` before risky exploration; abandon fork, keep parent clean.
- Disable subagent forking only if it misbehaves: `CLAUDE_CODE_FORK_SUBAGENT=0`.
- `/rewind` (Esc Esc) restores code+conversation, conversation, or code; checkpoints don't cover bash side effects.
- Context hook (`context_budget_guard.py`): 140K user warning, 170K model reminder; never blocks.
- `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` caps 1M-default models at 200K; `autoCompactWindow: 180000`.

## Sources
- code.claude.com/docs/en/checkpointing.md, agent-view.md, sub-agents.md, env-vars.md (verified 2026-11-27).
