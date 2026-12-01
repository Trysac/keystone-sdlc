---
paths:
  - "**/e2e/**"
  - "**/*.spec.ts"
  - "playwright.config.*"
---
# playwright-cli
- Use `playwright-cli`; never Playwright MCP.
- Prefer role/label locators: `getByRole`, `getByLabel`. Never brittle CSS chains.
- Never `waitForTimeout` → `expect(...).toBeVisible()` auto-wait.
- One scenario per test; isolated state; no order dependence.
- Capture trace/screenshot on failure only; write to `.claude/tmp/`.
- Snapshot text (accessibility tree) over images when verifying content.
- Mock network at boundary (`route`); never hit prod.
- Run focused: `playwright-cli test <file> --project=chromium`.
