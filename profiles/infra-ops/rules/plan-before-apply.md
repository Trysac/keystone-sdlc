---
paths:
  - "**/*.tf"
  - "**/*.hcl"
  - "**/infra/**"
  - "**/opentofu/**"
  - "**/terraform/**"
---
# Plan before apply
- `tofu fmt -check`, `tofu validate`, then `tofu plan -out` and show the summary (adds/changes/destroys).
- Destroy or replace of stateful resources (DB, buckets, DNS) → stop and ask the owner.
- Apply only the saved plan file the owner approved; never `-auto-approve`.
- Pin provider and module versions; commit `.terraform.lock.hcl`.
- Tag every resource with project, env, owner, cost-center.
- Imports and state moves documented in an ADR before running.
