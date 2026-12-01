---
paths:
  - "**/*.gd"
  - "**/*.tscn"
  - "project.godot"
---
# Godot GDScript
- Static typing everywhere: `var hp: int = 10`, `func f(x: int) -> void`.
- Signals up, calls down. Never `get_node` across distant branches → export `NodePath` or use signals.
- Cache nodes with `@onready var x := $Path`.
- Never heavy work in `_process` → timers/signals.
- Never edit `.tscn`/`.tres` by hand beyond trivial property edits → editor.
- Format: `gdformat`; lint: `gdlint`.
- Tests: GUT or gdUnit4, run headless `godot --headless -s addons/gut/gut_cmdln.gd`.
- Never read `.godot/imported/` (denied).
