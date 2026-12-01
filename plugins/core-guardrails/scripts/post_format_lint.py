#!/usr/bin/env python3
"""PostToolUse Edit|Write: silent per-file format/lint. Fails open."""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

SKIP_DIRS = {"node_modules", "dist", "build", "target", "__pycache__", ".git", ".venv", "venv"}
JS_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".css"}


def plan(path):
    """Return list of (argv, reportable) for tools found on PATH."""
    ext = c.ext_of(path)
    steps = []
    if ext in JS_EXTS:
        if shutil.which("biome"):
            steps.append(([shutil.which("biome"), "check", "--write", path], True))
        elif shutil.which("prettier"):
            steps.append(([shutil.which("prettier"), "--write", path], True))
    elif ext == ".py":
        r = shutil.which("ruff")
        if r:
            steps.append(([r, "check", "--fix", path], True))
            steps.append(([r, "format", path], True))
    elif ext == ".go" and shutil.which("gofmt"):
        steps.append(([shutil.which("gofmt"), "-w", path], True))
    elif ext == ".rs" and shutil.which("rustfmt"):
        steps.append(([shutil.which("rustfmt"), path], True))
    elif ext == ".cs" and shutil.which("dotnet"):
        steps.append(([shutil.which("dotnet"), "format", "--include", path], False))
    elif ext == ".gd" and shutil.which("gdformat"):
        steps.append(([shutil.which("gdformat"), path], True))
    return steps


def main():
    data = c.read_input()
    ti = data.get("tool_input") or {}
    path = ti.get("file_path")
    if not isinstance(path, str) or not path:
        return
    cwd = c.get_cwd(data)
    full = path if os.path.isabs(path) else os.path.join(cwd, path)
    if not os.path.isfile(full):
        return
    if any(p in SKIP_DIRS for p in c.norm_path(full).split("/")):
        return
    failures = []
    for argv, reportable in plan(full):
        r = c.run_cmd(argv, cwd=cwd, timeout=8)
        if r and r[0] != 0 and reportable:
            failures.append(r[1])
    if failures:
        lines = "\n".join(failures).splitlines()[:20]
        sys.stderr.write("\n".join(lines) + "\n")
        sys.exit(2)


if __name__ == "__main__":
    c.run_main(main, False)
