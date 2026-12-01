---
paths:
  - "**/.github/workflows/**"
  - "**/ci/**"
---
# CI cost
- Every workflow: `timeout-minutes`, `concurrency` with cancel-in-progress, path filters.
- Cache dependencies by lockfile hash; never cache secrets.
- Matrix only where it adds signal; default to the smallest runner.
- Secrets via repository/environment secrets with least privilege; OIDC over long-lived keys.
- Pin third-party actions to a commit SHA.
- A new workflow states its expected monthly minutes.
