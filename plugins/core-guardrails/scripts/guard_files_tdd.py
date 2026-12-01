#!/usr/bin/env python3
"""PreToolUse Edit|Write guard: protected files and TDD test lock. Fails closed."""
import fnmatch
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

LOCKFILES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock",
             "cargo.lock", "go.sum", "composer.lock", "gemfile.lock"}
GENERATED_DIRS = {"node_modules", "dist", "build", ".next", ".nuxt", "target", "__pycache__",
                  "coverage", ".venv", "venv", ".gradle", ".turbo", ".svelte-kit"}
SAFE_ENV = {".env.example", ".env.sample", ".env.template", ".env.dist"}
TEST_GLOBS = ["*.test.*", "*.spec.*", "test_*.py", "*_test.go", "*_test.py"]
TEST_DIRS = {"tests", "__tests__"}


def relativize(path, cwd):
    p = os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd, path))
    try:
        rel = os.path.relpath(p, cwd)
    except ValueError:
        return c.norm_path(p), False
    rel = c.norm_path(rel)
    inside = not (rel == ".." or rel.startswith("../"))
    return (rel if inside else c.norm_path(p)), inside


def main():
    data = c.read_input()
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    if not isinstance(path, str) or not path:
        raise ValueError("missing file_path")
    cwd = c.get_cwd(data)
    rel, inside = relativize(path, cwd)
    parts = rel.split("/")
    base = parts[-1].lower()
    dirs = [x.lower() for x in parts[:-1]]

    if (base == ".env" or base.startswith(".env.")) and base not in SAFE_ENV:
        c.deny("writes to .env files are blocked; ask the user to edit secrets by hand")
    if base in LOCKFILES:
        c.deny("lockfile %s is generated; run the package manager instead of editing it" % parts[-1])
    if ".git" in dirs or (base == ".git"):
        c.deny("writes inside .git/ are blocked; use git commands")
    scan = dirs if inside else [d for d in dirs if d in ("node_modules",)]
    bad = [d for d in scan if d in GENERATED_DIRS]
    if bad:
        c.deny("%s/ is generated or build output; edit the source and rebuild" % bad[0])

    if inside and os.path.exists(os.path.join(cwd, ".claude", ".tdd-green")):
        is_test = (any(fnmatch.fnmatch(base, g) for g in TEST_GLOBS)
                   or any(d in TEST_DIRS for d in dirs))
        if is_test:
            c.deny("TDD lock: .claude/.tdd-green exists, test files are frozen; "
                   "fix the implementation, or delete the lock after green to refactor tests")


if __name__ == "__main__":
    c.run_main(main, True, c.deny)
