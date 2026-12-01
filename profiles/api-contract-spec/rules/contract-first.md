---
paths:
  - "**/openapi/**"
  - "**/asyncapi/**"
  - "**/graphql/**"
  - "**/*.hurl"
  - "**/collections/**"
---
# Contract first
- Edit the spec first; regenerate types/clients from it; never hand-edit generated code.
- Every operation: id, summary, request/response schemas, error model, examples.
- Breaking changes (removed field, narrowed type, new required input) need a major bump and a CHANGELOG migration note.
- Run the validator (`validate` script) after each spec edit.
- Version the contract in one place; implementations report which version they satisfy.
