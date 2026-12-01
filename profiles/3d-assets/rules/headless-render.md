---
paths:
  - "**/scripts/**"
  - "**/tools/**"
  - "**/Makefile"
  - "**/engines/**"
---
# Headless render verify
- Render with `blender -b -P <script> -- <args>`; output → `.claude/tmp/<asset>.png`.
- One preview per changed asset; compare against the stored thumb when available.
- Engine smoke (Godot/WebXR) runs headless where possible; logs to file, triage with `log-triage`.
- GPU optional; renders must work on CPU (Eevee/Cycles CPU, low samples).
- Report: assets changed, budgets vs limits, preview paths, export hashes.
