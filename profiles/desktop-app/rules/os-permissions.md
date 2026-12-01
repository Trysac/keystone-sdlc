---
paths:
  - "**/audio/**"
  - "**/capture/**"
  - "**/devices/**"
  - "**/config/**"
  - "**/settings/**"
---
# OS permissions and local data
- Each OS resource (mic, loopback, screen, files, network) behind one adapter; ask once, remember the choice.
- Denied or missing device → clear message + way to retry; never crash, never silent failure.
- Enumerate devices at runtime; never hard-code device indexes or names.
- Network optional: core features work offline; online calls behind a toggle and a timeout.
- Config and user data in the per-user app-data dir (`%APPDATA%`, `~/.config`), never next to the exe.
- Secrets from env or OS keyring; `config.example.*` committed, real config git-ignored.
- GPU detection best-effort; fall back to CPU and log which backend runs.
