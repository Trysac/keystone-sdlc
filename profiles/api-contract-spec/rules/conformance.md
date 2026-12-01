---
paths:
  - "**/conformance/**"
  - "**/tests/**"
  - "**/change-scenarios/**"
  - "**/reference/**"
---
# Conformance suite
- One black-box suite over HTTP/messages, parameterized by implementation base URL.
- Every implementation (Spring, ASP.NET, Go, Rails, reference) must pass it before merge.
- Failures report: implementation, operation id, expected vs actual (short).
- Each spec change adds a change scenario that fails on the old version.
- No sleeps; poll with timeout for async flows.
- Full matrix through `test-runner`, never raw output in main.
