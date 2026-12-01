---
paths:
  - "**/evals/**"
  - "**/tests/**"
  - "**/benchmark/**"
---
# Evals as tests
- Each agent behavior change ships with an eval case: input, expected property, scorer.
- Scorers deterministic first (exact, schema, regex); LLM-judge only with a recorded verdict fixture.
- Eval suite runs offline on fixtures in CI; threshold regressions fail the build.
- Live eval runs are opt-in, budgeted (max USD per run) and write results to the ledger.
- Never tune a prompt against the test split; keep a held-out set.
- Report: cases passed/failed, score delta vs main, cost of the run.
