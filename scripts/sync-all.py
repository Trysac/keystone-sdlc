#!/usr/bin/env python3
"""Sync distributable keystone files into ~/.claude and registered projects.

Modes: plan | apply | verify | lock (SPEC section 5). Real copies only;
symlink targets and credential/session paths are refused; local edits
(drift) stop the run instead of being overwritten.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystone_lib as lib  # noqa: E402

AGENTS_SRC = "plugins/core-guardrails/agents"
STYLES_SRC = "adapters/claude/output-styles"
USER_SOURCES = ((AGENTS_SRC, "agents"), (STYLES_SRC, "output-styles"))


def load_manifest(user_dir: Path) -> dict:
    p = user_dir / lib.MANAGED_MANIFEST
    if not p.is_file():
        return {"managed_by": "keystone-sdlc", "files": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise lib.KeystoneError(f"invalid manifest {p}: {exc}")
    data.setdefault("files", {})
    return data


def _entry(target, root, rel, dest, src: Path, recorded) -> dict:
    e = {"target": target, "root": root, "rel": rel, "dest": dest, "src": src,
         "recorded": recorded, "src_sha": None, "action": "missing-src"}
    if src.is_file():
        e["src_sha"] = lib.sha256_file(src)
        e["action"] = lib.classify(e["src_sha"], dest, recorded)
    return e


def user_entries(repo: Path, user_dir: Path, manifest: dict) -> list[dict]:
    entries = []
    lib.check_no_symlink(user_dir, user_dir)
    for src_dir, dest_dir in USER_SOURCES:
        base = repo / src_dir
        for src in sorted(base.glob("*.md")) if base.is_dir() else []:
            rel = f"{dest_dir}/{src.name}"
            dest = lib.safe_dest(user_dir, rel)
            entries.append(_entry("user", user_dir, rel, dest, src, manifest["files"].get(rel)))
    return entries


def project_entries(repo: Path, root: Path, record: dict) -> list[dict]:
    entries = []
    lib.check_no_symlink(root, root)
    for rel, meta in sorted(record.get("files", {}).items()):
        dest = lib.safe_dest(root, rel)
        entries.append(_entry(str(root), root, rel, dest, repo / meta["src"], meta.get("sha")))
    return entries


def collect(args, repo: Path, lock: dict):
    entries, manifest = [], None
    if not args.no_user:
        manifest = load_manifest(args.user_dir)
        entries += user_entries(repo, args.user_dir, manifest)
    registered = {k: v for k, v in lock["targets"].items() if v.get("kind") == "project"}
    wanted = [str(Path(p).resolve()) for p in args.project] if args.project else list(registered)
    for key in wanted:
        if key not in registered:
            raise lib.KeystoneError(f"project not registered in lock (run init-project.py): {key}")
        entries += project_entries(repo, Path(key), registered[key])
    return entries, manifest


def print_plan(entries) -> None:
    for e in entries:
        print(f"{e['action']:15} {e['target']}: {e['rel']}")
    if not entries:
        print("nothing to sync")


def cmd_lock(args, repo, lock_path) -> int:
    lock = lib.read_lock(lock_path, repo)
    lock["version"] = lib.read_version(repo)
    lock["files"] = lib.compute_files(repo)
    lib.write_lock(lock_path, lock)
    print(f"lock written: {lock_path} ({len(lock['files'])} files)")
    return 0


def cmd_plan(args, repo, lock_path) -> int:
    lock = lib.read_lock(lock_path, repo)
    problems = lib.verify_repo_files(repo, lock)
    for p in problems:
        print(f"lock: {p}")
    entries, _ = collect(args, repo, lock)
    print_plan(entries)
    bad = [e for e in entries if e["action"] in ("drift", "missing-src")]
    return 2 if (bad or problems) else 0


def _record(e, manifest, lock) -> None:
    if e["target"] == "user":
        manifest["files"][e["rel"]] = e["src_sha"]
    else:
        lock["targets"][e["target"]]["files"][e["rel"]]["sha"] = e["src_sha"]


def cmd_apply(args, repo, lock_path) -> int:
    lock = lib.read_lock(lock_path, repo)
    problems = lib.verify_repo_files(repo, lock)
    if problems:
        for p in problems:
            print(f"lock: {p}", file=sys.stderr)
        print("error: repo differs from lockfile; run `sync-all.py lock` first", file=sys.stderr)
        return 2
    entries, manifest = collect(args, repo, lock)
    bad = [e for e in entries if e["action"] in ("drift", "missing-src")]
    if bad:
        for e in bad:
            print(f"{e['action'].upper()}: {e['target']}: {e['rel']}", file=sys.stderr)
        print("error: stopping, nothing written (resolve drift manually)", file=sys.stderr)
        return 2
    print_plan(entries)
    if args.dry_run:
        return 0
    for e in entries:
        if e["action"] in ("create", "update"):
            lib.atomic_write_bytes(e["dest"], e["src"].read_bytes())
        if e["action"] in ("create", "update", "adopt", "noop"):
            _record(e, manifest, lock)
    if manifest is not None:
        manifest["managed_by"] = "keystone-sdlc"
        lib.write_json(args.user_dir / lib.MANAGED_MANIFEST, manifest)
        lock["targets"][f"user:{args.user_dir}"] = {
            "kind": "user", "path": str(args.user_dir), "files": dict(manifest["files"])}
    lib.write_lock(lock_path, lock)
    return 0


def cmd_verify(args, repo, lock_path) -> int:
    lock = lib.read_lock(lock_path, repo)
    bad = [f"lock: {p}" for p in lib.verify_repo_files(repo, lock)]
    checks = []
    if not args.no_user:
        manifest = load_manifest(args.user_dir)
        lib.check_no_symlink(args.user_dir, args.user_dir)
        checks += [("user", args.user_dir, rel, sha) for rel, sha in manifest["files"].items()]
    wanted = [str(Path(p).resolve()) for p in args.project]
    for key, rec in lock["targets"].items():
        if rec.get("kind") != "project" or (wanted and key not in wanted):
            continue
        lib.check_no_symlink(key, key)
        checks += [(key, Path(key), rel, m.get("sha")) for rel, m in rec.get("files", {}).items()]
    for target, root, rel, sha in checks:
        dest = lib.safe_dest(root, rel)
        if not dest.is_file():
            bad.append(f"missing: {target}: {rel}")
        elif not lib.file_matches(dest, sha):
            bad.append(f"drift: {target}: {rel}")
    for line in bad:
        print(line)
    print("verify: FAIL" if bad else "verify: OK")
    return 2 if bad else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["plan", "apply", "verify", "lock"])
    ap.add_argument("--repo", type=Path, default=lib.REPO_ROOT)
    ap.add_argument("--lock", type=Path, help="lockfile path (default <repo>/keystone-sdlc.lock)")
    ap.add_argument("--user-dir", type=Path, default=lib.default_user_dir(),
                    help="Claude config dir (default ~/.claude)")
    ap.add_argument("--no-user", action="store_true", help="skip the user-level target")
    ap.add_argument("--project", action="append", default=[],
                    help="limit to this registered project (repeatable)")
    ap.add_argument("--dry-run", action="store_true", help="apply: print the plan only")
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    lock_path = args.lock or repo / lib.LOCK_NAME
    handler = {"plan": cmd_plan, "apply": cmd_apply, "verify": cmd_verify, "lock": cmd_lock}[args.mode]
    try:
        return handler(args, repo, lock_path)
    except lib.KeystoneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
