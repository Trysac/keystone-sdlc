---
paths:
  - "**/ledger/**"
  - "**/runs/**"
  - "**/telemetry/**"
  - "**/cost*"
---
# Run ledger and cost
- One ledger row per run: run id, git sha, model, prompt hash, tokens in/out, USD, latency, outcome.
- Append-only; corrections are new rows referencing the old id.
- Cost budget per pipeline in config; exceeding it stops the run with a clear error.
- Never read whole ledgers in main → aggregate with a script or `log-triage`.
- Replays use stored seed + prompt hash; mismatch = new run, not an overwrite.
