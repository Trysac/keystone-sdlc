"""Shared stdlib helpers for the keystone-sdlc sync tooling."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

LOCK_NAME = "keystone-sdlc.lock"
MANAGED_MANIFEST = ".keystone-sdlc-managed.json"
MANAGED_MARKER = "# managed-by: keystone-sdlc"

FORBIDDEN_NAMES = {".credentials.json", ".claude.json"}
FORBIDDEN_DIRS = {"projects", "worktrees"}

# Distributable globs, relative to the repo root.
DISTRIBUTABLE = (
    "core/AGENTS.md",
    "core/refs/*.md",
    "adapters/**/*",
    "profiles/**/*",
    "templates/*",
    "contracts/*.json",
    "plugins/core-guardrails/agents/*.md",
)

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent


_SEP = re.compile("[/" + chr(92) * 2 + "]+")  # backslash or forward slash


class KeystoneError(Exception):
    """Refusal or integrity failure; scripts map it to a non-zero exit."""


# --- hashing and IO -------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def file_matches(path, sha: str | None) -> bool:
    """True if the file hashes to sha, raw or with CRLF turned into LF (text files only).

    Windows checkouts with core.autocrlf=true rewrite LF as CRLF without changing content.
    """
    if not sha:
        return False
    data = Path(path).read_bytes()
    if sha256_bytes(data) == sha:
        return True
    return b"\0" not in data and b"\r\n" in data and sha256_bytes(data.replace(b"\r\n", b"\n")) == sha


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def atomic_write_bytes(path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def atomic_write_text(path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def write_json(path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def backup_file(path) -> Path | None:
    """Copy `path` to `<path>.bak.<YYYYmmdd-HHMMSS>`; None if it does not exist."""
    path = Path(path)
    if not path.is_file():
        return None
    dest = path.with_name(f"{path.name}.bak.{timestamp()}")
    n = 1
    while dest.exists():
        dest = path.with_name(f"{path.name}.bak.{timestamp()}-{n}")
        n += 1
    dest.write_bytes(path.read_bytes())
    return dest


# --- path guards ----------------------------------------------------------

def is_link_like(path) -> bool:
    p = str(path)
    if os.path.islink(p):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction and isjunction(p))


def check_forbidden_basename(path) -> None:
    if Path(path).name.lower() in FORBIDDEN_NAMES:
        raise KeystoneError(f"refusing forbidden path: {path}")


def check_forbidden_rel(rel) -> None:
    """Reject a path relative to a sync target that touches credentials/session state."""
    parts = [p.lower() for p in _SEP.split(str(rel)) if p]
    for part in parts:
        if part in FORBIDDEN_NAMES or part in FORBIDDEN_DIRS:
            raise KeystoneError(f"refusing forbidden path: {rel}")


def check_no_symlink(root, dest) -> None:
    """Refuse when `root` or any existing component from root down to `dest` is a link."""
    root = Path(root)
    dest = Path(dest)
    if is_link_like(root):
        raise KeystoneError(f"refusing symlink target: {root}")
    try:
        rel = dest.relative_to(root)
    except ValueError:
        raise KeystoneError(f"destination escapes target: {dest}")
    cur = root
    for part in rel.parts:
        cur = cur / part
        if is_link_like(cur):
            raise KeystoneError(f"refusing symlink in path: {cur}")


def safe_dest(root, rel) -> Path:
    check_forbidden_rel(rel)
    if ".." in _SEP.split(str(rel)):
        raise KeystoneError(f"refusing path traversal: {rel}")
    dest = Path(root) / rel
    check_no_symlink(root, dest)
    return dest


# --- copy classification --------------------------------------------------

def classify(src_sha: str, dest, recorded_sha: str | None) -> str:
    """Return create|update|noop|adopt|drift|skip-unmanaged for one managed file."""
    dest = Path(dest)
    if not dest.exists():
        return "create"
    if file_matches(dest, src_sha):
        return "noop" if recorded_sha == src_sha else "adopt"
    if recorded_sha is None:
        return "skip-unmanaged"
    if file_matches(dest, recorded_sha):
        return "update"
    return "drift"


# --- distributable files and lockfile ------------------------------------

def list_distributable(repo) -> list[str]:
    repo = Path(repo)
    found = set()
    for pattern in DISTRIBUTABLE:
        for p in repo.glob(pattern):
            if p.is_file() and "__pycache__" not in p.parts:
                found.add(p.relative_to(repo).as_posix())
    return sorted(found)


def compute_files(repo) -> dict:
    repo = Path(repo)
    return {rel: sha256_file(repo / rel) for rel in list_distributable(repo)}


def read_version(repo) -> str:
    v = Path(repo) / "VERSION"
    return v.read_text(encoding="utf-8").strip() if v.is_file() else "0.0.0"


def new_lock(repo) -> dict:
    return {"version": read_version(repo), "generated_at": utc_now(), "files": {}, "targets": {}}


def read_lock(path, repo=None) -> dict:
    path = Path(path)
    if not path.is_file():
        return new_lock(repo or path.parent)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise KeystoneError(f"invalid lockfile {path}: {exc}")
    if not isinstance(data, dict):
        raise KeystoneError(f"invalid lockfile {path}: not an object")
    data.setdefault("version", "0.0.0")
    data.setdefault("files", {})
    data.setdefault("targets", {})
    return data


def write_lock(path, data: dict) -> None:
    data["generated_at"] = utc_now()
    write_json(path, data)


def verify_repo_files(repo, lock: dict) -> list[str]:
    """Return human-readable mismatches between the repo files and lock['files']."""
    current = compute_files(repo)
    recorded = lock.get("files", {})
    problems = []
    for rel in sorted(set(current) | set(recorded)):
        if rel not in recorded:
            problems.append(f"untracked: {rel}")
        elif rel not in current:
            problems.append(f"missing: {rel}")
        elif current[rel] != recorded[rel]:
            problems.append(f"modified: {rel}")
    return problems


# --- misc -----------------------------------------------------------------

def load_script(filename: str):
    """Import a sibling hyphenated script (e.g. 'merge-settings.py') as a module."""
    path = SCRIPT_DIR / filename
    name = re.sub(r"\W", "_", path.stem)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "project"


def default_user_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
