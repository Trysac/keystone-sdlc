# Profile: ai-agent-pipeline (variant B)
- Always B: SPEC ≤120, TDD lock; evals are tests and gate merges.
- Tests never call a live LLM → recorded fixtures/cassettes; live runs only via an explicit `eval` recipe.
- Every run logs model, tokens in/out, USD cost and latency to a run ledger.
- Prompts versioned as files (`prompts/`), referenced by id + hash; never inline long prompts in code.
- Provider keys only from env/keyring; never in config, fixtures or logs.
- Deterministic replay: seed, model id, temperature and prompt hash stored per run.
- Ledgers, runs and eval datasets are append-only; never delete or rewrite history.
- LSP pyright/typescript; typecheck `uv run mypy src`. `.venv/` `runs/` `ledger/` `cassettes/` `datasets/` denied.
- Rules: `.claude/rules/evals-as-tests.md` `llm-fixtures.md` `run-ledger.md`.
