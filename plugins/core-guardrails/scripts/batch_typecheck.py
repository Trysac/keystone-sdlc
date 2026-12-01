#!/usr/bin/env python3
"""PostToolBatch: one typecheck if code files were touched. Fails open."""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def collect_paths(obj, out):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("file_path", "notebook_path") and isinstance(v, str):
                out.add(v)
            else:
                collect_paths(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_paths(v, out)


def main():
    data = c.read_input()
    cwd = c.get_cwd(data)
    paths = set()
    collect_paths(data, paths)
    if not paths:
        paths = set(c.changed_files(cwd))
    code = [p for p in paths if c.ext_of(p) in c.CODE_EXTS]
    if not code:
        return
    exts = {c.ext_of(p) for p in code}
    runs = []
    if exts & {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"} and os.path.isfile(os.path.join(cwd, "tsconfig.json")):
        tsc = shutil.which("tsc")
        if tsc:
            runs.append([tsc, "--noEmit"])
    if ".py" in exts:
        pys = [p for p in code if c.ext_of(p) == ".py"]
        tool = shutil.which("pyright") or shutil.which("mypy")
        if tool:
            runs.append([tool] + pys)
    if ".rs" in exts and os.path.isfile(os.path.join(cwd, "Cargo.toml")) and shutil.which("cargo"):
        runs.append([shutil.which("cargo"), "check", "--message-format=short"])
    if ".go" in exts and os.path.isfile(os.path.join(cwd, "go.mod")) and shutil.which("go"):
        runs.append([shutil.which("go"), "vet", "./..."])
    errors = []
    for argv in runs:
        r = c.run_cmd(argv, cwd=cwd, timeout=15)
        if r and r[0] != 0 and r[1].strip():
            errors.extend(r[1].splitlines())
        if errors:
            break
    if errors:
        c.block("Typecheck failed. Fix before continuing:\n" + "\n".join(errors[:25]))


if __name__ == "__main__":
    c.run_main(main, False)
