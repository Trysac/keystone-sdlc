#!/usr/bin/env python3
"""Initialize a project with the keystone profile (copy-only, no symlinks).

Installs AGENTS.md plus, per --agents: the CLAUDE.md shim and .claude/rules/
(claude), .cursor/rules/*.mdc (cursor), .gemini/settings.json context files
(gemini); codex reads AGENTS.md natively. Also the deny list in
.claude/settings.json, autoMemoryDirectory in .claude/settings.local.json,
.gitignore entries, templates and (with --contracts) the factory contracts
in .claude/contracts/; then registers the project in the lockfile.
Existing files that differ and are not managed are left untouched.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystone_lib as lib  # noqa: E402

GITIGNORE_LINES = [
    "/.claude/*",
    "!/.claude/settings.json",
    "!/.claude/agents/",
    "!/.claude/rules/",
    "!/.claude/contracts/",
    ".claude/worktrees/",
    ".claude/tmp/",
    "HANDOFF.md",
    "CLAUDE.local.md",
    ".claude/settings.local.json",
]


def load_deny(profile_dir: Path) -> list:
    p = profile_dir / "permissions.deny.json"
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if isinstance(data.get("deny"), list):
            return data["deny"]
        perms = data.get("permissions")
        if isinstance(perms, dict) and isinstance(perms.get("deny"), list):
            return perms["deny"]
    raise lib.KeystoneError(f"unrecognized deny format: {p}")


AGENTS = ("claude", "codex", "cursor", "gemini")
GEMINI_CONTEXT = ["AGENTS.md", ".gemini/keystone-profile.md"]


def parse_agents(value: str) -> tuple[str, ...]:
    names = tuple(dict.fromkeys(a.strip() for a in value.split(",") if a.strip()))
    bad = [a for a in names if a not in AGENTS]
    if bad or not names:
        raise lib.KeystoneError(f"unknown agent(s): {','.join(bad) or value!r}; choose from {','.join(AGENTS)}")
    return names


def plan_files(repo: Path, profile: str, contracts: bool = False,
               agents: tuple[str, ...] = ("claude",)) -> list[tuple[str, str]]:
    """(dest_rel, src_rel) pairs for copied files."""
    pairs = []

    def add(dest, src):
        if (repo / src).is_file():
            pairs.append((dest, src))

    pdir = f"profiles/{profile}"
    add("AGENTS.md", "core/AGENTS.md")
    if "claude" in agents:
        add("CLAUDE.md", "adapters/claude/CLAUDE.md")
        add(".claude/rules/00-profile.md", f"{pdir}/AGENTS.profile.md")
        rules = repo / pdir / "rules"
        for f in sorted(rules.glob("*.md")) if rules.is_dir() else []:
            add(f".claude/rules/{f.name}", f"{pdir}/rules/{f.name}")
    if "cursor" in agents:
        crules = repo / "adapters/cursor/rules" / profile
        for f in sorted(crules.glob("*.mdc")) if crules.is_dir() else []:
            add(f".cursor/rules/{f.name}", f"adapters/cursor/rules/{profile}/{f.name}")
    if "gemini" in agents:
        add(".gemini/keystone-profile.md", f"{pdir}/AGENTS.profile.md")
    templates = repo / "templates"
    for f in sorted(templates.glob("*")) if templates.is_dir() else []:
        if f.is_file():
            add(f"docs/templates/{f.name}", f"templates/{f.name}")
    cdir = repo / "contracts"
    for f in sorted(cdir.glob("*.json")) if contracts and cdir.is_dir() else []:
        add(f".claude/contracts/{f.name}", f"contracts/{f.name}")
    return pairs


def run(project: Path, profile: str, repo: Path, lock_path: Path,
        vault: Path | None = None, dry_run: bool = False, out=None,
        contracts: bool = False, agents: tuple[str, ...] = ("claude",)) -> int:
    out = out or sys.stdout
    ms = lib.load_script("merge-settings.py")
    project = project.resolve()
    if not project.is_dir():
        raise lib.KeystoneError(f"project dir not found: {project}")
    if not (repo / "profiles" / profile).is_dir():
        raise lib.KeystoneError(f"unknown profile: {profile}")
    lib.check_no_symlink(project, project)
    lock = lib.read_lock(lock_path, repo)
    key = str(project)
    record = lock["targets"].get(key, {"kind": "project", "profile": profile, "files": {}})
    record.update(kind="project", profile=profile, agents=list(agents))
    say = lambda msg: print(msg, file=out)  # noqa: E731

    for dest_rel, src_rel in plan_files(repo, profile, contracts, agents):
        dest = lib.safe_dest(project, dest_rel)
        src = repo / src_rel
        sha = lib.sha256_file(src)
        prev = record["files"].get(dest_rel, {}).get("sha")
        action = lib.classify(sha, dest, prev)
        say(f"{action:15} {dest_rel}")
        if action == "drift":
            say(f"  local edit detected; left untouched: {dest_rel}")
            continue
        if action == "skip-unmanaged":
            continue
        if action in ("create", "update") and not dry_run:
            lib.atomic_write_bytes(dest, src.read_bytes())
        record["files"][dest_rel] = {"src": src_rel, "sha": sha}

    # deny list -> .claude/settings.json
    deny = load_deny(repo / "profiles" / profile)
    if deny:
        settings = lib.safe_dest(project, ".claude/settings.json")
        ms.merge_file(settings, {"permissions": {"deny": deny}}, [], dry_run, out)

    # gemini context files -> .gemini/settings.json
    if "gemini" in agents:
        gset = lib.safe_dest(project, ".gemini/settings.json")
        names = list(GEMINI_CONTEXT)
        current = ms.load_json(gset, required=False).get("context", {}).get("fileName")
        if isinstance(current, str):  # Gemini allows a single string; keep it first
            names = [current] + [n for n in names if n != current]
        ms.merge_file(gset, {"context": {"fileName": names}}, [], dry_run, out)

    # vault -> .claude/settings.local.json
    if vault is not None:
        mem = str(Path(vault).resolve() / lib.slugify(project.name))
        local = lib.safe_dest(project, ".claude/settings.local.json")
        ms.merge_file(local, {"autoMemoryDirectory": mem}, [], dry_run, out)

    # .gitignore
    gi = lib.safe_dest(project, ".gitignore")
    existing = gi.read_text(encoding="utf-8").splitlines() if gi.is_file() else []
    missing = [ln for ln in GITIGNORE_LINES if ln not in existing]
    if missing:
        say(f"{'append':15} .gitignore (+{len(missing)} lines)")
        if not dry_run:
            text = "\n".join(existing + (["# keystone-sdlc"] if existing else []) + missing) + "\n"
            lib.atomic_write_text(gi, text)
    else:
        say(f"{'noop':15} .gitignore")

    if dry_run:
        say("dry-run: nothing written, project not registered")
        return 0
    lock["targets"][key] = record
    lib.write_lock(lock_path, lock)
    say(f"registered: {key} (profile {profile})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", required=True, type=Path)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--vault", type=Path, help="memory vault clone (e.g. ~/dev/claude-memory-vault)")
    ap.add_argument("--repo", type=Path, default=lib.REPO_ROOT)
    ap.add_argument("--lock", type=Path, help="lockfile path (default <repo>/keystone-sdlc.lock)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--contracts", action="store_true",
                    help="also install contracts/*.json into .claude/contracts/ (factory repos)")
    ap.add_argument("--agents", default="claude",
                    help="comma list of agents to install for: claude,codex,cursor,gemini (default claude)")
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    try:
        return run(args.project, args.profile, repo, args.lock or repo / lib.LOCK_NAME,
                   args.vault, args.dry_run, contracts=args.contracts,
                   agents=parse_agents(args.agents))
    except lib.KeystoneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
