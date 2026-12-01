# Windows + WSL2

## Paths
- Keep repos on the WSL ext4 filesystem (`~/dev/<repo>`). Never work from `/mnt/c` (9P is ~5x slower).
- Start Claude at the repo root; a subdirectory start skips repo hooks and rules.
- `%USERPROFILE%\.claude\settings.json` is rewritten by Claude Code → never symlink; merge with `scripts/merge-settings.py`.

## Hooks interpreter
- Exec form only; no `.cmd`/`.bat`. Matcher string `"Bash|PowerShell"`.
- `python3` may not resolve on Windows → `python` or `py -3`. Verify per OS before shipping.
- Hook stdin `.cwd` = working root (worktree-safe); `CLAUDE_PROJECT_DIR` stays at the original root.
- Exit 1 is non-blocking. Block: exit 0 + JSON, or exit 2 + stderr.

## Credentials
- Each OS environment runs its own `claude auth login` (Windows and WSL are 2 separate logins).
- Never copy `.credentials.json`, `~/.claude.json`, `projects/*.jsonl` or `worktrees/` between OSes or machines (OAuth refresh race → HTTP 404).
- Audit `~/.bashrc`, `~/.zshrc`, `~/.profile`, `$PROFILE`: remove global `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `FORCE_PROMPT_CACHING_5M=1`. Back up as `.bak.<ts>`; never print values.
- Check: `claude auth status --text` → Login method = claude.ai.
- Settings `env` does not expand shell vars → render literal values.

## Remote nodes (optional)
- Prefer the WSL `ssh` client with `ControlMaster`; Windows `ssh.exe` lacks AF_UNIX ControlMaster.
- Docker CE native in WSL2 beats Docker Desktop integration for remote contexts (`docker context create --docker host=ssh://<host>`).
- Bind mounts resolve on the remote node → use `docker compose watch` or `rsync -az --exclude .git --exclude node_modules`.

## .wslconfig
- `[wsl2]`: `networkingMode=mirrored`, `dnsTunneling=true`, `autoProxy=true`, `firewall=true`.
- `[experimental]`: `hostAddressLoopback=true`, `autoMemoryReclaim=gradual` (must be under `[experimental]`).
- Apply: `wsl --shutdown`, wait 8 s.
- `/etc/wsl.conf`: `[boot] systemd=true`; `[interop] enabled=true`, `appendWindowsPath=true`.

## Firewall
- Open only the ports you need, scoped to the Hyper-V VM creator for WSL. Never a global allow.

## GPU/GUI exception
- Windows GUI/GPU work only (game editors, Win32 UI automation, DirectX/Vulkan). OpenSSH Session 0 cannot run GUI.
- Headless Windows builds over ssh: `msbuild`, `dotnet build`, `cmake`, editor batch mode.
- Close GUI sessions with `/handoff` → STATE.md.
