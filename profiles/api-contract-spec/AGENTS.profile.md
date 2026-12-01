# Profile: api-contract-spec (variant B)
- Always B: SPEC ≤120; the contract (OpenAPI/AsyncAPI/GraphQL/Hurl) is the source of truth.
- Contract first: change spec → contract tests → implementation; never the reverse.
- Contract tests gate every change; the same suite runs against every implementation.
- Semver on the contract: breaking change = major + migration note; additive = minor.
- Validate specs with the repo's validator/linter before commit.
- Reference implementations match the spec; drift = bug in the implementation.
- Examples and seed data generated from the spec, never hand-copied.
- LSP typescript/pyright/gopls/jdtls/csharp; typecheck per repo. `node_modules/` `coverage/` `vendor/` `target/` `bin/` `obj/` denied.
- Rules: `.claude/rules/contract-first.md` `conformance.md`.
