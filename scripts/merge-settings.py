#!/usr/bin/env python3
"""Merge Claude Code settings: live < base < overlay (SPEC section 4).

Objects merge recursively, arrays are unioned (stable order, deduped), hooks
are deduped by (event, matcher, command+args). Placeholders {{KEY}} in the
base/overlay are rendered from --var values and defaults.
"""
from __future__ import annotations

import argparse
import copy
import difflib
import json
import os
import re
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystone_lib as lib  # noqa: E402

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")


def _key(item) -> str:
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def union_lists(a: list, b: list) -> list:
    out, seen = [], set()
    for item in list(a) + list(b):
        k = _key(item)
        if k not in seen:
            seen.add(k)
            out.append(copy.deepcopy(item))
    return out


def _hook_key(hook) -> str:
    if isinstance(hook, dict) and "command" in hook:
        args = hook.get("args")
        cmd = hook["command"] if not args else [hook["command"], *args]
        return _key([hook.get("type", "command"), cmd])
    return _key(hook)


def merge_hooks(live: dict, incoming: dict) -> dict:
    result = copy.deepcopy(live)
    for event, groups in incoming.items():
        if not isinstance(groups, list) or not isinstance(result.get(event, []), list):
            result[event] = copy.deepcopy(groups)
            continue
        target = result.setdefault(event, [])
        for group in groups:
            matcher = group.get("matcher", "") if isinstance(group, dict) else None
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                if _key(group) not in {_key(g) for g in target}:
                    target.append(copy.deepcopy(group))
                continue
            same = [g for g in target if isinstance(g, dict) and g.get("matcher", "") == matcher
                    and isinstance(g.get("hooks"), list)]
            seen = {_hook_key(h) for g in same for h in g["hooks"]}
            new_hooks = []
            for h in group["hooks"]:
                k = _hook_key(h)
                if k not in seen:
                    seen.add(k)
                    new_hooks.append(copy.deepcopy(h))
            if not new_hooks:
                continue
            if same:
                same[0]["hooks"].extend(new_hooks)
            else:
                g2 = copy.deepcopy(group)
                g2["hooks"] = new_hooks
                target.append(g2)
    return result


def deep_merge(base, incoming, path=()):
    """Merge `incoming` over `base`; returns a new object."""
    if path == ("hooks",) and isinstance(base, dict) and isinstance(incoming, dict):
        return merge_hooks(base, incoming)
    if isinstance(base, dict) and isinstance(incoming, dict):
        out = copy.deepcopy(base)
        for k, v in incoming.items():
            out[k] = deep_merge(out[k], v, path + (k,)) if k in out else copy.deepcopy(v)
        return out
    if isinstance(base, list) and isinstance(incoming, list):
        return union_lists(base, incoming)
    return copy.deepcopy(incoming)


def merge_settings(live: dict, base: dict, overlays=()) -> dict:
    result = deep_merge(live, base)
    for ov in overlays:
        result = deep_merge(result, ov)
    return result


def render(obj, variables: dict):
    if isinstance(obj, str):
        def sub(m):
            if m.group(1) not in variables:
                raise lib.KeystoneError(f"unresolved placeholder {{{{{m.group(1)}}}}}")
            return str(variables[m.group(1)])
        return PLACEHOLDER.sub(sub, obj)
    if isinstance(obj, list):
        return [render(x, variables) for x in obj]
    if isinstance(obj, dict):
        return {render(k, variables): render(v, variables) for k, v in obj.items()}
    return obj


def detect_os() -> str:
    if os.name == "nt":
        return "windows"
    try:
        if "microsoft" in Path("/proc/version").read_text().lower():
            return "wsl2"
    except OSError:
        pass
    return "linux"


def default_vars(repo_root) -> dict:
    return {
        "REPO_ROOT": str(repo_root),
        "HOST": socket.gethostname().lower(),
        "OS": detect_os(),
        "OTLP_ENDPOINT": "http://control-host:4318",
    }


def load_json(path, required=True):
    p = Path(path)
    if not p.is_file():
        if required:
            raise lib.KeystoneError(f"file not found: {p}")
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise lib.KeystoneError(f"invalid JSON in {p}: {exc}")
    if not isinstance(data, dict):
        raise lib.KeystoneError(f"{p}: top level must be an object")
    return data


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def merge_file(live_path, base: dict, overlays=(), dry_run=False, out=None):
    """Merge already-rendered base/overlays into `live_path`. Returns (changed, backup)."""
    out = out or sys.stdout
    live_path = Path(live_path)
    lib.check_forbidden_basename(live_path)
    if lib.is_link_like(live_path):
        raise lib.KeystoneError(f"refusing symlink: {live_path}")
    live = load_json(live_path, required=False)
    merged = merge_settings(live, base, overlays)
    new_text = dumps(merged)
    json.loads(new_text)  # validate
    old_text = dumps(live)
    if new_text == old_text and live_path.exists():
        print(f"unchanged: {live_path}", file=out)
        return False, None
    if dry_run:
        diff = difflib.unified_diff(old_text.splitlines(True), new_text.splitlines(True),
                                    f"{live_path} (current)", f"{live_path} (merged)")
        out.writelines(diff)
        return True, None
    bak = lib.backup_file(live_path)
    lib.atomic_write_text(live_path, new_text)
    json.loads(live_path.read_text(encoding="utf-8"))
    print(f"merged: {live_path}" + (f" (backup {bak})" if bak else ""), file=out)
    return True, bak


def run(live_path, base_path, overlay_paths, variables, dry_run=False, out=None):
    base = render(load_json(base_path), variables)
    overlays = [render(load_json(p), variables) for p in overlay_paths]
    return merge_file(live_path, base, overlays, dry_run, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", required=True, help="settings.json to update (created if missing)")
    ap.add_argument("--base", required=True)
    ap.add_argument("--overlay", action="append", default=[])
    ap.add_argument("--var", action="append", default=[], metavar="KEY=VAL")
    ap.add_argument("--dry-run", action="store_true", help="print a unified diff, write nothing")
    args = ap.parse_args(argv)
    variables = default_vars(lib.REPO_ROOT)
    for item in args.var:
        if "=" not in item:
            ap.error(f"--var expects KEY=VAL, got {item!r}")
        k, v = item.split("=", 1)
        variables[k.strip()] = v
    try:
        run(args.live, args.base, args.overlay, variables, args.dry_run)
    except lib.KeystoneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
