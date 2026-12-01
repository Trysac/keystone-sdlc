---
paths:
  - "**/auth/**"
  - "**/billing/**"
  - "**/payments/**"
  - "**/webhooks/**"
  - "**/plans/**"
---
# Billing and auth
- Provider SDKs only inside adapters; domain sees `BillingPort`/`AuthPort`.
- Webhooks: verify signature, idempotency key, replay-safe handlers, tests with recorded payloads.
- Plan limits checked server-side on every write; limit hit → typed error + upgrade path.
- Test mode only: provider test keys and published test cards; never live keys locally.
- Roles and permissions checked in one place; deny by default.
- Session/token handling from the auth library; never roll your own crypto.
