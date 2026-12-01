# Opt-in Code Mode launcher (never set in settings.base.json).
# Requires Claude Code v2.1.323+, native build, interactive terminal, direct Anthropic auth.
# Sessions started here can only be resumed with the same variable set:
#   $env:CLAUDE_CODE_EXPERIMENTAL_CODE_MODE = '1'; claude --resume
$ErrorActionPreference = 'Stop'

foreach ($v in 'ANTHROPIC_BASE_URL', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY') {
    if ([Environment]::GetEnvironmentVariable($v)) {
        [Console]::Error.WriteLine("code-mode: refused: $v is set (gateway/cloud provider not supported)")
        exit 2
    }
}
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
    [Console]::Error.WriteLine('code-mode: refused: interactive terminal required')
    exit 2
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine('code-mode: claude not found')
    exit 2
}

[Console]::Error.WriteLine("code-mode: on for this session only. Resume with `$env:CLAUDE_CODE_EXPERIMENTAL_CODE_MODE='1'; claude --resume")
$prev = $env:CLAUDE_CODE_EXPERIMENTAL_CODE_MODE
$env:CLAUDE_CODE_EXPERIMENTAL_CODE_MODE = '1'
try {
    & claude @args
    exit $LASTEXITCODE
} finally {
    $env:CLAUDE_CODE_EXPERIMENTAL_CODE_MODE = $prev
}
