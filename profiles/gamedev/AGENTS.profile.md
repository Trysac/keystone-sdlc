# Profile: gamedev (variant A)
- Default A: 20–40 line brief + screen×state matrix in Plan Mode; verify by playtest.
- B (SPEC ≤120, TDD lock, diff-reviewer) for combat, save, net code.
- LSP: csharp (Unity), clangd (Unreal); GDScript via optional `.lsp.json`.
- `Library/` `Temp/` `Logs/` `obj/` `DerivedDataCache/` `Intermediate/` `Saved/` `.godot/imported/` binary `*.asset` denied.
- `*.meta` `*.unity` `*.prefab` → editor or MCP bridge (project `.mcp.json`), never by hand.
- Headless over ssh :22: `Unity.exe -batchmode -nographics -quit`; Godot `--headless`.
- Editor/GPU → Windows GUI session only; ≤1 secondary, bursts <45–60 min.
- Logs → `log-triage`. Tests → `python scripts/test-compact.py --fast`, never raw `dotnet test`.
- Rules: `.claude/rules/unity-csharp.md` `godot-gdscript.md` `unreal-cpp.md` `headless-builds.md`.
