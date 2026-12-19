#!/usr/bin/env python3
"""Generate committed adapter files from profiles (deterministic, no symlinks).

Cursor: profiles/<p>/rules/*.md (`paths:` frontmatter) ->
adapters/cursor/rules/<p>/<name>.mdc (`globs:` frontmatter), plus
00-profile.mdc (alwaysApply) from AGENTS.profile.md. Generated files are
committed so init-project/sync-all copy them byte for byte and the lockfile
tracks them like any other source.

--check exits 1 if any generated file is missing, stale or orphaned.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystone_lib as lib  # noqa: E402

CURSOR_DIR = "adapters/cursor/rules"


def split_frontmatter(text: str) -> tuple[list[str], str]:
    """Return (globs from `paths:`, body). Only the simple list form is supported."""
    if not text.startswith("---\n"):
        return [], text
    end = text.find("\n---\n", 4)
    if end < 0:
        raise lib.KeystoneError("unterminated frontmatter")
    head, body = text[4:end], text[end + 5:]
    globs, in_paths = [], False
    for line in head.splitlines():
        if line.startswith("paths:"):
            inline = line[6:].strip()
            if inline.startswith("["):
                globs += [g.strip().strip('"').strip("'") for g in inline.strip("[]").split(",") if g.strip()]
            else:
                in_paths = True
            continue
        if in_paths and line.lstrip().startswith("- "):
            globs.append(line.strip()[2:].strip().strip('"').strip("'"))
        elif line and not line.startswith(" "):
            in_paths = False
    return globs, body


def first_heading(body: str, fallback: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def mdc(description: str, globs: list[str], always: bool, body: str) -> str:
    head = ["---", f"description: {description}",
            f"globs: {','.join(globs)}" if globs else "globs:",
            f"alwaysApply: {'true' if always else 'false'}", "---"]
    return "\n".join(head) + "\n" + body.lstrip("\n")


def cursor_outputs(repo: Path) -> dict[str, str]:
    out = {}
    for pdir in sorted((repo / "profiles").iterdir()):
        if not pdir.is_dir():
            continue
        base = f"{CURSOR_DIR}/{pdir.name}"
        idx = pdir / "AGENTS.profile.md"
        if idx.is_file():
            body = idx.read_text(encoding="utf-8")
            out[f"{base}/00-profile.mdc"] = mdc(first_heading(body, pdir.name), [], True, body)
        rules = pdir / "rules"
        for f in sorted(rules.glob("*.md")) if rules.is_dir() else []:
            globs, body = split_frontmatter(f.read_text(encoding="utf-8"))
            out[f"{base}/{f.stem}.mdc"] = mdc(first_heading(body, f.stem), globs, False, body)
    return out


def check(repo: Path, wanted: dict[str, str]) -> list[str]:
    problems = []
    for rel, text in wanted.items():
        p = repo / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
        elif p.read_bytes() != text.encode("utf-8"):
            problems.append(f"stale: {rel}")
    root = repo / CURSOR_DIR
    for p in sorted(root.rglob("*.mdc")) if root.is_dir() else []:
        rel = p.relative_to(repo).as_posix()
        if rel not in wanted:
            problems.append(f"orphan: {rel}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, default=lib.REPO_ROOT)
    ap.add_argument("--check", action="store_true", help="verify only; exit 1 on drift")
    args = ap.parse_args(argv)
    wanted = cursor_outputs(args.repo)
    if args.check:
        problems = check(args.repo, wanted)
        for p in problems:
            print(p)
        print(f"adapters: {len(wanted)} files, {len(problems)} problems")
        return 1 if problems else 0
    for rel in [p.split(": ", 1)[1] for p in check(args.repo, wanted) if p.startswith("orphan")]:
        (args.repo / rel).unlink()
    for rel, text in wanted.items():
        lib.atomic_write_bytes(args.repo / rel, text.encode("utf-8"))
    print(f"adapters: wrote {len(wanted)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
