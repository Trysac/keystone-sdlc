#!/usr/bin/env python3
"""Run the project test command and print a compact, grep-able summary.

Output: one summary line, then one `ERROR file:line reason` line per failure.
Full output is written to .claude/tmp/last-test.log. Python 3 stdlib only.

Usage: test-compact.py [--fast] [--cmd "<command>"] [--timeout SECONDS] [--max-errors N]
"""
import argparse
import glob
import os
import re
import shlex
import shutil
import subprocess
import sys

LOG_REL = os.path.join(".claude", "tmp", "last-test.log")
SUBSAMPLE = 20
TEST_FILE_RE = re.compile(r"(^test_.*\.py$|.*_test\.py$)")


def git_lines(args, cwd):
    try:
        p = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in p.stdout.splitlines() if x.strip()] if p.returncode == 0 else []


def changed_files(cwd):
    return sorted(set(git_lines(["diff", "--name-only", "HEAD"], cwd)
                      + git_lines(["ls-files", "--others", "--exclude-standard"], cwd)))


def has_pytest():
    return shutil.which("pytest") is not None or subprocess.run(
        [sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0


def python_tests(cwd):
    found = []
    for pat in ("**/test_*.py", "**/*_test.py"):
        found += glob.glob(os.path.join(cwd, pat), recursive=True)
    skip = ("node_modules", ".venv", "venv", ".git")
    rel = sorted({os.path.relpath(f, cwd).replace("\\", "/") for f in found
                  if not any(s in f.replace("\\", "/").split("/") for s in skip)})
    return rel


def subsample(items, n=SUBSAMPLE):
    if len(items) <= n:
        return items
    step = len(items) / float(n)
    return [items[int(i * step)] for i in range(n)]


def map_python_fast(cwd, tests):
    changed = changed_files(cwd)
    picked = set(f for f in changed if f in tests)
    for f in changed:
        if f.endswith(".py") and f not in tests:
            stem = os.path.splitext(os.path.basename(f))[0]
            for t in tests:
                b = os.path.basename(t)
                if b in ("test_%s.py" % stem, "%s_test.py" % stem):
                    picked.add(t)
    return sorted(picked) if picked else subsample(tests)


def detect(cwd, fast):
    """Return (runner_name, argv_or_None)."""
    def has(*names):
        return any(os.path.exists(os.path.join(cwd, n)) for n in names)

    pkg = os.path.join(cwd, "package.json")
    if os.path.isfile(pkg) and '"test"' in open(pkg, encoding="utf-8", errors="replace").read():
        pm = "pnpm" if has("pnpm-lock.yaml") else "yarn" if has("yarn.lock") else "npm"
        exe = shutil.which(pm)
        if exe:
            return "jest", [exe, "test"] if pm != "npm" else [exe, "test", "--silent"]
    if has("Cargo.toml") and shutil.which("cargo"):
        return "cargo", [shutil.which("cargo"), "test", "--color", "never"]
    if has("go.mod") and shutil.which("go"):
        pk = ["./..."]
        if fast:
            dirs = sorted({"./" + os.path.dirname(f) + "/..." if os.path.dirname(f) else "./."
                           for f in changed_files(cwd) if f.endswith(".go")})
            pk = dirs or pk
        return "go", [shutil.which("go"), "test"] + pk
    if (glob.glob(os.path.join(cwd, "*.sln")) or glob.glob(os.path.join(cwd, "*.csproj"))) and shutil.which("dotnet"):
        return "dotnet", [shutil.which("dotnet"), "test", "--nologo"]
    tests = python_tests(cwd)
    if tests or has("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"):
        sel = map_python_fast(cwd, tests) if fast and tests else []
        if has_pytest():
            return "pytest", [sys.executable, "-m", "pytest", "-q", "--tb=line", "-rf",
                              "-p", "no:cacheprovider"] + sel
        mods = [os.path.splitext(t)[0].replace("/", ".") for t in sel]
        if mods:
            return "unittest", [sys.executable, "-m", "unittest"] + mods
        return "unittest", [sys.executable, "-m", "unittest", "discover", "-s", "tests" if os.path.isdir(os.path.join(cwd, "tests")) else "."]
    return None, None


def count(pattern, text, flags=0):
    m = re.search(pattern, text, flags)
    return int(m.group(1)) if m else 0


def summarize(runner, out, rc):
    s = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    if runner == "pytest":
        s["passed"] = count(r"(\d+) passed", out)
        s["failed"] = count(r"(\d+) failed", out)
        s["errors"] = count(r"(\d+) errors?\b", out)
        s["skipped"] = count(r"(\d+) skipped", out)
    elif runner == "unittest":
        ran = count(r"Ran (\d+) tests?", out)
        s["failed"] = count(r"failures=(\d+)", out)
        s["errors"] = count(r"errors=(\d+)", out)
        s["skipped"] = count(r"skipped=(\d+)", out)
        s["passed"] = max(ran - s["failed"] - s["errors"] - s["skipped"], 0)
    elif runner == "go":
        s["passed"] = len(re.findall(r"^ok\s", out, re.M))
        s["failed"] = len(re.findall(r"^--- FAIL", out, re.M))
    elif runner == "cargo":
        for m in re.finditer(r"test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored", out):
            s["passed"] += int(m.group(1))
            s["failed"] += int(m.group(2))
            s["skipped"] += int(m.group(3))
    elif runner == "dotnet":
        s["failed"] = count(r"Failed:\s+(\d+)", out)
        s["passed"] = count(r"Passed:\s+(\d+)", out)
        s["skipped"] = count(r"Skipped:\s+(\d+)", out)
    else:  # jest / vitest / generic
        s["failed"] = count(r"Tests:\s+(?:\d+ \w+, )*?(\d+) failed", out) or count(r"(\d+) failed", out)
        s["passed"] = count(r"Tests:\s+(?:\d+ \w+, )*?(\d+) passed", out) or count(r"(\d+) passed", out)
        s["skipped"] = count(r"(\d+) skipped", out)
    return s


def clip(text, n=160):
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 3] + "..."


def parse_errors(runner, out):
    errs = []
    lines = out.splitlines()
    if runner == "pytest":
        for ln in lines:
            m = re.match(r"^(.+?\.\w+):(\d+): (.+)$", ln)
            if m and not ln.startswith(" "):
                errs.append((m.group(1), m.group(2), m.group(3)))
        if not errs:
            for ln in lines:
                m = re.match(r"^(?:FAILED|ERROR) (\S+?)(?:::\S+)?(?: - (.*))?$", ln)
                if m:
                    errs.append((m.group(1), "0", m.group(2) or "failed"))
    elif runner == "unittest":
        cur = None

        def flush():
            if cur and cur["loc"]:
                errs.append((cur["loc"][0], cur["loc"][1], cur["reason"]))

        for ln in lines:
            m = re.match(r"^(ERROR|FAIL): (\S+) \((.+)\)", ln)
            if m or ln.startswith("Ran "):
                flush()
                cur = {"loc": None, "reason": m.group(2)} if m else None
                continue
            if cur is None:
                continue
            fm = re.match(r'^\s+File "(.+?)", line (\d+)', ln)
            if fm:
                cur["loc"] = (fm.group(1), fm.group(2))
            elif re.match(r"^[\w.]*(Error|Exception|Failure)", ln):
                cur["reason"] = "%s: %s" % (cur["reason"], ln)
    elif runner == "go":
        cur = None
        for ln in lines:
            m = re.match(r"^--- FAIL: (\S+)", ln)
            if m:
                cur = m.group(1)
            m = re.match(r"^\s+(\S+\.go):(\d+): (.*)$", ln)
            if m:
                errs.append((m.group(1), m.group(2), clip("%s %s" % (cur or "", m.group(3)))))
    elif runner == "cargo":
        for idx, ln in enumerate(lines):
            m = re.search(r"panicked at (?:'(.*)', )?(\S+?):(\d+):\d+:?", ln)
            if m:
                msg = m.group(1) or (lines[idx + 1] if idx + 1 < len(lines) else "panic")
                errs.append((m.group(2), m.group(3), msg))
    elif runner == "dotnet":
        for ln in lines:
            m = re.search(r"(\S+\.cs)\((\d+),\d+\): (?:error|warning)? ?(.*)$", ln)
            if m:
                errs.append((m.group(1), m.group(2), m.group(3)))
            m = re.search(r"in (\S+\.cs):line (\d+)", ln)
            if m:
                errs.append((m.group(1), m.group(2), "test failure"))
    else:
        for idx, ln in enumerate(lines):
            m = re.search(r"\(?((?:[\w@.\-/\\]+)\.(?:[jt]sx?|mjs)):(\d+)(?::\d+)?\)?", ln)
            if m and ("at " in ln or "Error" in ln):
                errs.append((m.group(1), m.group(2), "failure"))
    if not errs:
        for ln in lines:
            m = re.search(r"([\w@.\-/\\]+\.\w{1,4}):(\d+)", ln)
            if m and re.search(r"error|fail|panic|assert", ln, re.I):
                errs.append((m.group(1), m.group(2), ln.strip()))
    seen, uniq = set(), []
    for f, l, r in errs:
        key = (f, l)
        if key not in seen:
            seen.add(key)
            uniq.append((f.replace("\\", "/"), l, clip(r)))
    return uniq


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fast", action="store_true", help="affected tests only (git diff mapping) or deterministic subsample")
    ap.add_argument("--cmd", help="explicit test command (overrides auto-detect)")
    ap.add_argument("--timeout", type=int, default=290)
    ap.add_argument("--max-errors", type=int, default=30)
    ap.add_argument("--cwd", default=os.getcwd())
    a = ap.parse_args()
    cwd = os.path.abspath(a.cwd)

    if a.cmd:
        runner, argv, shell = "generic", a.cmd, True
        guess = a.cmd.lower()
        for name, key in (("pytest", "pytest"), ("unittest", "unittest"), ("go", "go test"),
                          ("cargo", "cargo test"), ("dotnet", "dotnet test")):
            if key in guess:
                runner = name
                break
    else:
        runner, argv = detect(cwd, a.fast)
        shell = False
        if runner is None:
            print("TESTS runner=none (no test runner detected; pass --cmd)")
            return 0

    try:
        p = subprocess.run(argv, cwd=cwd, shell=shell, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=a.timeout)
        rc, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        rc, out = 124, "TIMEOUT after %ds\n%s" % (a.timeout, (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
    except OSError as e:
        rc, out = 127, "cannot run test command: %s" % e

    log = os.path.join(cwd, LOG_REL)
    try:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
    except OSError:
        pass

    s = summarize(runner, out, rc)
    errs = parse_errors(runner, out) if rc != 0 else []
    status = "PASS" if rc == 0 else "FAIL"
    print("TESTS %s runner=%s passed=%d failed=%d errors=%d skipped=%d rc=%d log=%s"
          % (status, runner, s["passed"], s["failed"], s["errors"], s["skipped"], rc,
             LOG_REL.replace("\\", "/")))
    for f, l, r in errs[: a.max_errors]:
        print("ERROR %s:%s %s" % (f, l, r))
    if rc != 0 and not errs:
        tail = [x for x in out.splitlines() if x.strip()][-5:]
        for x in tail:
            print("ERROR %s:0 %s" % ("(unparsed)", clip(x)))
    return rc


if __name__ == "__main__":
    sys.exit(main())
