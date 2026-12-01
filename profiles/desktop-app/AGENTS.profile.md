# Profile: desktop-app (variant A)
- Default A: 20–40 line brief; B (SPEC ≤120, TDD lock) for audio/inference pipeline and packaging.
- Done = real app launched: start, smoke path, one screenshot → file, close. Tests alone ≠ done.
- Packaging is the contract: versioned installer/exe (PyInstaller/Tauri/Electron), reproducible from lockfile, version in one place.
- Models, weights, binaries, installers never in git; download/cache path documented.
- OS permissions (mic, screen, files, network) explicit: ask once, degrade gracefully when denied.
- CPU-only must work; GPU optional, never required.
- UI thread never blocked: audio/inference on worker thread/process with cancel.
- Config + user data outside install dir; secrets never in committed config.
- `dist/` `build/` `models/` `.venv/` `*.onnx` `*.bin` denied. Rules: `.claude/rules/packaging.md` `real-app-verify.md` `os-permissions.md`.
