#!/usr/bin/env python3
"""PreToolUse Bash|PowerShell guard. Security guard: fails closed."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

TEST_ALT = "use `just test`, `python scripts/test-compact.py --fast` or @agent-test-runner"
ROOTISH = {"/", "/*", "~", "~/", "~/*", "$home", "$home/", "${home}", "${home}/", "$env:userprofile",
           "$env:homedrive", "%userprofile%", "c:", "c:/", "c:\\", "c:/*", "c:\\*", "d:/", "d:\\"}
READERS = {"cat", "type", "get-content", "gc", "less", "more", "head", "tail", "bat", "nl", "od",
           "xxd", "strings", "grep", "rg", "sed", "awk", "select-string", "sls", "base64"}
DUMPERS = {"cat", "type", "get-content", "gc"}
RM_CMDS = {"rm", "rmdir", "remove-item", "ri", "del", "erase", "rd"}
LS_CMDS = {"get-childitem", "gci", "ls", "dir"}
SENSITIVE_NAMES = {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".credentials.json", ".netrc", ".pgpass"}
SAFE_ENV = {".env.example", ".env.sample", ".env.template", ".env.dist"}
MAX_CAT_BYTES = 1024 * 1024


NORM_ROOTISH = {c.norm_path(x) for x in ROOTISH}


def is_rootish(tok):
    return c.norm_path(tok).lower().strip() in NORM_ROOTISH


def sensitive_path(tok):
    # Strip redirection prefixes (`<.env`, `2>.env`) and PowerShell `-Path:.env` forms.
    tok = re.sub(r"^\d*[<>]+&?", "", tok)
    if tok.startswith("-") and ":" in tok:
        tok = tok.split(":", 1)[1]
    t = c.norm_path(tok)
    base = t.rsplit("/", 1)[-1].lower()
    if base in SAFE_ENV:
        return False
    if base == ".env" or base.startswith(".env."):
        return True
    if base in SENSITIVE_NAMES or base.endswith((".pem", ".key", ".p12", ".pfx")):
        return True
    return "/.ssh/" in "/" + t.lower() or t.lower().endswith("/.aws/credentials")


def ps_flag(args, name, min_len=1):
    """True if PowerShell-style -Flag (allowing unique abbreviations) present."""
    for a in args:
        if a.startswith("-") and len(a) - 1 >= min_len:
            f = a[1:].lower().split(":")[0]
            if name.startswith(f):
                return True
    return False


def check_rm(word, args):
    nonflags = [a for a in args if not a.startswith("-")]
    if word == "rm" or word == "rmdir":
        flags = "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--"))
        longs = [a.lower() for a in args if a.startswith("--")]
        recursive = "r" in flags.lower() or "--recursive" in longs
        if recursive and any(is_rootish(t) for t in nonflags):
            return "recursive delete of / or ~ is blocked; delete specific paths inside the project"
    else:
        nonflags = [a for a in args if not a.startswith("-") and not a.startswith("/")] +             [a for a in args if a.startswith("/") and (len(a) > 2 or a == "/")]
        recursive = ps_flag(args, "recurse") or any(a.lower() == "/s" for a in args)
        force = ps_flag(args, "force", 2) or any(a.lower() == "/q" for a in args)
        if recursive and force and any(is_rootish(t) for t in nonflags):
            return "recursive forced delete of a drive/home root is blocked; delete specific paths inside the project"
    return None


def check_git(args, cwd):
    if not args:
        return None
    sub = None
    rest = []
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a in ("-C", "-c", "--git-dir", "--work-tree"):
            skip = True
            continue
        if a.startswith("-") and sub is None:
            continue
        if sub is None:
            sub = a.lower()
        else:
            rest.append(a)
    branch = c.current_branch(cwd)
    if sub == "push":
        low = [a.lower() for a in rest]
        force = any(a == "--force" or a == "-f" or (a.startswith("-") and not a.startswith("--") and "f" in a[1:])
                    for a in low)
        lease = any(a.startswith("--force-with-lease") or a.startswith("--force-if-includes") for a in low)
        plus = any(re.match(r"^\+\S", a) for a in rest)
        if force or plus:
            return "git push --force/-f is blocked; use `git push --force-with-lease` on a feature branch"
        if lease:
            if branch is None or branch in c.DEFAULT_BRANCHES:
                return "--force-with-lease is allowed only on non-default branches; switch to a feature branch"
            if any(a.split(":")[-1] in c.DEFAULT_BRANCHES for a in rest if not a.startswith("-")):
                return "--force-with-lease targeting the default branch is blocked"
    elif sub == "reset" and any(a.lower() == "--hard" for a in rest):
        if branch is None or branch in c.DEFAULT_BRANCHES:
            return "git reset --hard on the default branch is blocked; use a feature branch or `git revert`"
    return None


def check_test_runner(word, args):
    low = [a.lower() for a in args]
    first = next((a for a in low if not a.startswith("-")), "")
    if word in ("npm", "pnpm", "yarn", "bun"):
        if first in ("test", "t", "tst") or (first == "run" and "test" in low[low.index("run") + 1:][:1]):
            return "raw `%s test` is blocked; %s" % (word, TEST_ALT)
    elif word in ("pytest", "py.test"):
        return "raw `pytest` is blocked; %s" % TEST_ALT
    elif word == "cargo" and first == "test":
        return "raw `cargo test` is blocked; %s" % TEST_ALT
    elif word == "go" and first == "test":
        return "raw `go test` is blocked; %s" % TEST_ALT
    elif word == "dotnet" and first == "test":
        return "raw `dotnet test` is blocked; %s" % TEST_ALT
    return None


def check_reads(word, args, cwd):
    if word in READERS:
        for a in args:
            if (not a.startswith("-") or ":" in a) and sensitive_path(a):
                return "reading secret files (.env, keys) is blocked; ask the user for the specific non-secret value needed"
    if word in DUMPERS:
        for a in args:
            if a.startswith("-"):
                continue
            p = a if os.path.isabs(a) else os.path.join(cwd, a)
            try:
                if os.path.isfile(p) and os.path.getsize(p) > MAX_CAT_BYTES:
                    return ("dumping a file >1 MB is blocked; use Grep with head_limit, "
                            "`head -n 100`, or the log-triage agent")
            except OSError:
                pass
    return None


def check_unbounded(word, args):
    if word == "find":
        first = next((a for a in args if not a.startswith("-")), "")
        if first in ("/", "~", "c:\\", "c:/"):
            return "`find /` is an unbounded dump; scope it to a project subdirectory or use Glob"
    if word in LS_CMDS:
        rec = ps_flag(args, "recurse", 1) or any(a == "-R" for a in args)
        if rec and any(is_rootish(a) for a in args if not a.startswith("-")):
            return "recursive listing of a drive/root is an unbounded dump; scope it to a project subdirectory or use Glob"
    return None


def check_env_export(cmd):
    pats = [r"\bexport\b[^;&|\n]*\bANTHROPIC_API_KEY\b", r"\bsetx\s+ANTHROPIC_API_KEY\b",
            r"\$env:ANTHROPIC_API_KEY\s*=", r"\bset\s+\"?ANTHROPIC_API_KEY=",
            r"SetEnvironmentVariable\(\s*['\"]ANTHROPIC_API_KEY['\"]",
            r"\bdeclare\s+-x\s+ANTHROPIC_API_KEY\b"]
    for p in pats:
        if re.search(p, cmd, re.IGNORECASE):
            return "exporting ANTHROPIC_API_KEY globally is blocked; inject keys per child process only (SPEC section 14)"
    return None


def main():
    data = c.read_input()
    if data.get("tool_name") not in (None, "Bash", "PowerShell"):
        return
    cmd = (data.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str):
        raise ValueError("missing command")
    cwd = c.get_cwd(data)
    reason = check_env_export(cmd)
    if reason:
        c.deny(reason)
    for word, args in c.iter_commands(cmd):
        for r in (check_rm(word, args) if word in RM_CMDS else None,
                  check_git(args, cwd) if word == "git" else None,
                  check_test_runner(word, args),
                  check_reads(word, args, cwd),
                  check_unbounded(word, args)):
            if r:
                c.deny(r)


if __name__ == "__main__":
    c.run_main(main, True, c.deny)
