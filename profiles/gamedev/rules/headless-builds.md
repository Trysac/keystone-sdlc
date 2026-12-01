---
paths:
  - "**/*.sh"
  - "**/*.ps1"
  - "**/Makefile"
  - "**/*.csproj"
  - "**/*.sln"
---
# Headless builds over SSH
- Windows nodes: OpenSSH port 22 (`win-node-1`, `win-node-2`); WSL nodes port 2222 (`linux-node-1`).
- Session 0 cannot run GUI → editor/GPU tasks need local desktop session.
- Unity: `Unity.exe -batchmode -nographics -quit -projectPath <p> -executeMethod <Class.Method> -logFile -`.
- Always `-logFile <path>`; triage with `log-triage` subagent.
- `msbuild`/`dotnet build`/`cmake` allowed headless.
- Never run builds from `/mnt/c` in WSL → ext4 `~/dev/<repo>`.
- Timeouts: wrap with `timeout 1800` (WSL) or `Start-Process -Wait` + limit (Windows).
