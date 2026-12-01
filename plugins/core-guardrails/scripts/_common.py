"""Shared helpers for core-guardrails hooks. Python 3 stdlib only."""
import json
import os
import re
import subprocess
import sys

CODE_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".rs", ".go", ".cs", ".gd"}
SOURCE_EXTS = {".ts", ".tsx", ".js", ".py", ".rs", ".go", ".cs", ".gd"}
DEFAULT_BRANCHES = {"main", "master"}


def read_input():
    """Parse stdin JSON. Raises ValueError on empty/invalid input."""
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("empty stdin")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("stdin JSON is not an object")
    return data


def get_cwd(data):
    """Working root: stdin .cwd (correct in worktrees), else process cwd."""
    cwd = data.get("cwd") if isinstance(data, dict) else None
    return cwd if isinstance(cwd, str) and cwd and os.path.isdir(cwd) else os.getcwd()


def _emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


def deny(reason):
    """PreToolUse deny (exit 0 + JSON). Never emits 'allow'."""
    _emit({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                  "permissionDecision": "deny",
                                  "permissionDecisionReason": reason}})
    sys.exit(0)


def block(reason, **extra):
    """Block for Stop/SubagentStop/PostToolBatch/UserPromptSubmit/PreCompact."""
    out = {"decision": "block", "reason": reason}
    out.update(extra)
    _emit(out)
    sys.exit(0)


def allow_silent():
    sys.exit(0)


def exit_if_stop_active(data):
    if data.get("stop_hook_active") is True:
        sys.exit(0)


def note(msg):
    sys.stderr.write("[core-guardrails] %s\n" % msg)


def run_cmd(args, cwd=None, timeout=10, env=None):
    """Run a process; returns (rc, combined_output) or None on missing/timeout."""
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return None


def git(args, cwd, timeout=5):
    r = run_cmd(["git"] + list(args), cwd=cwd, timeout=timeout)
    if r is None or r[0] != 0:
        return None
    return r[1]


def current_branch(cwd):
    out = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
    return out.strip() if out else None


def changed_files(cwd):
    """Tracked diff vs HEAD plus untracked files (repo-relative, posix)."""
    files = set()
    for args in (["diff", "--name-only", "HEAD"], ["ls-files", "--others", "--exclude-standard"]):
        out = git(args, cwd)
        if out:
            files.update(x.strip() for x in out.splitlines() if x.strip())
    if not files:
        out = git(["diff", "--name-only"], cwd)
        if out:
            files.update(x.strip() for x in out.splitlines() if x.strip())
    return sorted(files)


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def norm_path(path):
    return path.replace("\\", "/")


def run_main(main, fail_closed, closed_handler=None):
    """Run main(); SystemExit passes through. On internal error: fail closed or open."""
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        note("internal error: %r" % (exc,))
        if fail_closed and closed_handler is not None:
            closed_handler("core-guardrails: internal error, failing closed (%s)" % type(exc).__name__)
        sys.exit(0)


# ---------------------------------------------------------------------------
# Command parsing for Bash and PowerShell
# ---------------------------------------------------------------------------

_SEPS = (";", "\n", "|", "&")


def split_segments(cmd):
    """Split a command line on ; && || | & newline outside quotes."""
    segs, cur, quote, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch in _SEPS:
            segs.append("".join(cur))
            cur = []
            while i + 1 < len(cmd) and cmd[i + 1] in _SEPS:
                i += 1
        else:
            cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return [s.strip() for s in segs if s.strip()]


def tokenize(seg):
    """Whitespace tokenizer that honours quotes and keeps backslashes (Windows paths)."""
    toks, cur, quote, started = [], [], None, False
    for ch in seg:
        if quote:
            if ch == quote:
                quote = None
            else:
                cur.append(ch)
        elif ch in ("'", '"'):
            quote = ch
            started = True
        elif ch.isspace():
            if started or cur:
                toks.append("".join(cur))
                cur, started = [], False
        elif ch in "<>" and cur and not all(c in "0123456789<>&" for c in cur):
            # Unquoted redirection glued to a word (`cat<.env`) starts a new token.
            toks.append("".join(cur))
            cur, started = [ch], False
        else:
            cur.append(ch)
    if started or cur:
        toks.append("".join(cur))
    return toks


_WRAPPERS = {"sudo", "env", "command", "time", "nohup", "nice", "exec", "builtin", "call"}
_RUNNERS = [("uv", "run"), ("poetry", "run"), ("pipenv", "run"), ("pnpm", "exec"),
            ("pnpm", "dlx"), ("npm", "exec"), ("bunx",), ("npx",), ("uvx",)]


def cmd_word(tok):
    base = norm_path(tok).rsplit("/", 1)[-1].lower()
    for suf in (".exe", ".cmd", ".bat", ".ps1"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base


def command_of(tokens):
    """Strip env assignments/wrappers; return (command, args) with lowercase command."""
    toks = list(tokens)
    changed = True
    while toks and changed:
        changed = False
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]):
            toks.pop(0)
            changed = True
            continue
        if cmd_word(toks[0]) in _WRAPPERS:
            toks.pop(0)
            while toks and toks[0].startswith("-"):
                toks.pop(0)
            changed = True
            continue
        for r in _RUNNERS:
            if [cmd_word(t) for t in toks[: len(r)]] == list(r):
                toks = toks[len(r):]
                changed = True
                break
    if not toks:
        return "", []
    word = cmd_word(toks[0])
    args = toks[1:]
    if word in ("python", "python3", "py") and len(args) >= 2 and args[0] == "-m":
        return cmd_word(args[1]), args[2:]
    return word, args


def iter_commands(cmd, depth=0):
    """Yield (command, args) for every simple command, recursing into -c/-Command bodies
    and $(...) / backtick substitutions."""
    if depth > 4:
        return
    for seg in split_segments(cmd):
        toks = tokenize(seg)
        word, args = command_of(toks)
        if not word:
            continue
        yield word, args
        low = [a.lower() for a in args]
        if word in ("bash", "sh", "zsh", "dash"):
            for i, a in enumerate(low):
                if a.startswith("-") and not a.startswith("--") and "c" in a and i + 1 < len(args):
                    yield from iter_commands(args[i + 1], depth + 1)
        elif word in ("pwsh", "powershell"):
            for i, a in enumerate(low):
                if a in ("-command", "-c") and i + 1 < len(args):
                    yield from iter_commands(" ".join(args[i + 1:]), depth + 1)
        elif word == "cmd":
            for i, a in enumerate(low):
                if a in ("/c", "/k") and i + 1 < len(args):
                    yield from iter_commands(" ".join(args[i + 1:]), depth + 1)
        for m in re.finditer(r"\$\(([^()]*)\)|`([^`]*)`", seg):
            yield from iter_commands(m.group(1) or m.group(2), depth + 1)
