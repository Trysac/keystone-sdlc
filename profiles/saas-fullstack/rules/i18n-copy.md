---
paths:
  - "**/locales/**"
  - "**/i18n/**"
  - "**/messages/**"
  - "**/*.tsx"
---
# Copy and i18n
- Every user-facing string in EN and ES catalogs; a missing key fails the build.
- Keys by meaning (`billing.limit_reached`), not by text.
- Errors shown to users are catalog messages, never raw exception text.
- Dates, money and numbers formatted with `Intl` and the tenant locale/currency.
- Legal and pricing copy changes need owner review.
