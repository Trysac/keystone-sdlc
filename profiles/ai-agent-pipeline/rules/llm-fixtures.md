---
paths:
  - "**/providers/**"
  - "**/llm/**"
  - "**/adapters/**"
  - "**/prompts/**"
  - "**/cassettes/**"
---
# LLM providers and fixtures
- All model calls behind one provider port; one adapter per vendor; tests use the fake/recorded adapter.
- Record once with an explicit flag; commit only redacted cassettes (no keys, no PII).
- Prompt files carry id + version; changing a prompt bumps version and re-records affected fixtures.
- Timeouts, retries with backoff and a hard token cap on every call.
- Structured output validated against a schema; invalid → retry once, then typed error.
- Model ids pinned in config; never `latest` aliases in code.
