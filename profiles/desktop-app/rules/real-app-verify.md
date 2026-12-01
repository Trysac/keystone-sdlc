---
paths:
  - "**/src/**"
  - "**/app/**"
  - "**/ui/**"
  - "**/*.bat"
  - "**/*.ps1"
---
# Real-app verify
- Unit tests first via `python scripts/test-compact.py --fast`; then launch the real app.
- Smoke path per change: start → reach the changed screen/feature → one action → expected result.
- One screenshot → `.claude/tmp/<feature>.png`, view once; no screenshot loops.
- Close the app cleanly; a process left running = failed verify.
- Audio/mic features: use a recorded sample file as input; never require a live speaker.
- Long runs (soak, benchmarks) marked `slow`; skip locally, run before release.
- Logs → file; triage with `log-triage`, never read full logs in main.
- Report: command used, smoke steps, screenshot path, exit status.
