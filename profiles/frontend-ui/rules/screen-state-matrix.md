---
paths:
  - "**/pages/**"
  - "**/app/**"
  - "**/screens/**"
  - "**/*.stories.tsx"
---
# Screen × state matrix
- Every screen implements 6 states: default, loading, empty, error, success, offline.
- Matrix table in brief: rows = screens, columns = states, cells = component + copy.
- Loading: skeleton matching final layout; no layout shift.
- Empty: explain + primary action. Error: message + retry + never raw exception text.
- Offline: cached read-only view + banner; queue writes.
- Success: confirmation + next action; auto-dismiss only non-critical toasts.
- One story/test per cell; missing cell = incomplete.
- Verify with `playwright-cli` per state; save screenshots under `.claude/tmp/`.
