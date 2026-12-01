#!/usr/bin/env bash
# Opt-in Code Mode launcher (never set in settings.base.json).
# Requires Claude Code v2.1.323+, native build, interactive terminal, direct Anthropic auth.
# Sessions started here can only be resumed with the same variable set:
#   CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 claude --resume
set -euo pipefail

for v in ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY; do
  if [ -n "${!v:-}" ]; then
    echo "code-mode: refused: $v is set (gateway/cloud provider not supported)" >&2
    exit 2
  fi
done
if [ ! -t 0 ] || [ ! -t 1 ]; then
  echo "code-mode: refused: interactive terminal required" >&2
  exit 2
fi
command -v claude >/dev/null 2>&1 || { echo "code-mode: claude not found" >&2; exit 2; }

echo "code-mode: on for this session only. Resume with CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 claude --resume" >&2
CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 exec claude "$@"
