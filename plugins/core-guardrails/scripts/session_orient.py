#!/usr/bin/env python3
"""SessionStart: <=40 lines of orientation on stdout. Fails open."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def active_feature(cwd):
    try:
        with open(os.path.join(cwd, "feature_list.json"), encoding="utf-8") as f:
            feats = json.load(f).get("features", [])
    except (OSError, ValueError, AttributeError):
        return None
    for ft in feats:
        if isinstance(ft, dict) and ft.get("passes") is False:
            return "%s: %s" % (ft.get("id", "?"), str(ft.get("description", ""))[:100])
    return None


def vault_dir(cwd):
    v = os.environ.get("KEYSTONE_VAULT")
    if v:
        return v
    try:
        with open(os.path.join(cwd, ".claude", "settings.local.json"), encoding="utf-8") as f:
            return json.load(f).get("autoMemoryDirectory")
    except (OSError, ValueError, AttributeError):
        return None


def main():
    data = c.read_input()
    cwd = c.get_cwd(data)
    out = []
    top = c.git(["rev-parse", "--show-toplevel"], cwd)
    if top is None:
        out.append("WARN: not inside a git repo; start Claude at the repo root")
    else:
        same = os.path.normcase(os.path.realpath(top.strip())) == os.path.normcase(os.path.realpath(cwd))
        if not same:
            out.append("WARN: session started outside repo root (%s); repo hooks/rules may not load. Restart at root."
                       % top.strip())
        st = c.git(["status", "-sb"], cwd)
        if st:
            out.append("git status:")
            out.extend(st.splitlines()[:12])
        lg = c.git(["log", "--oneline", "-5"], cwd)
        if lg:
            out.append("last commits:")
            out.extend(lg.splitlines()[:5])
    for rel in ("STATE.md", ".claude/state/STATE.md"):
        if os.path.isfile(os.path.join(cwd, rel)):
            out.append("STATE: %s" % rel)
            break
    feat = active_feature(cwd)
    if feat:
        out.append("active feature: %s" % feat)
    vault = vault_dir(cwd)
    if vault and os.path.isdir(vault):
        behind = c.git(["rev-list", "--count", "HEAD..@{u}"], vault)
        if behind and behind.strip().isdigit() and int(behind) > 0:
            out.append("WARN: memory vault is %s commit(s) behind its remote; pull before work" % behind.strip())
    if out:
        print("\n".join(out[:40]))


if __name__ == "__main__":
    c.run_main(main, False)
