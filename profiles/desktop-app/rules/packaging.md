---
paths:
  - "**/*.spec"
  - "**/packaging/**"
  - "**/pyproject.toml"
  - "**/uv.lock"
  - "**/tauri.conf.json"
  - "**/electron-builder.*"
  - "**/package.json"
---
# Packaging
- Version lives in one place (`pyproject.toml` / `package.json`); exe, installer, About dialog read it.
- Build only from the lockfile: `uv sync --frozen` / `pnpm install --frozen-lockfile`; never edit lockfiles by hand.
- One build command per target, documented in README; same command in CI.
- Artifacts → `dist/`, never committed; release = tag + checksum (SHA-256) next to the installer.
- Models/weights downloaded at first run or by a script into a cache dir; never bundled unless the size budget allows it, never in git.
- Changing bundled files, hidden imports or data paths → rebuild and launch the packaged exe, not only the dev run.
- Installer must not need admin unless the feature does; per-user install by default.
- Uninstall leaves user data unless the user asks to delete it.
