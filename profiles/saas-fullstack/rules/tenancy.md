---
paths:
  - "**/db/**"
  - "**/migrations/**"
  - "**/repositories/**"
  - "**/api/**"
  - "**/server/**"
---
# Tenancy and data
- Tenant id comes from the session, never from request body or query.
- Repository layer adds the tenant filter; raw queries without it are rejected in review.
- Isolation test: tenant A cannot read, list, update or delete tenant B rows.
- Migrations forward-only, small, reviewed before apply; backfills as separate jobs.
- Soft-delete user data by default; hard delete only through a documented retention job.
- Seed data per tenant from fixtures; never copy production data locally.
