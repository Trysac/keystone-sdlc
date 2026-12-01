#!/usr/bin/env python3
"""Deterministic static evals for keystone-sdlc. Stdlib only.

Each case in evals/cases/*.json is {"suite": str, "cases": [{"id", "type", ...}]}.
Exit 1 if any case fails.
"""
import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(HERE)
EXISTS = "__exists__"


class CaseError(Exception):
    pass


def _read(root, rel):
    p = os.path.join(root, *rel.split("/"))
    if not os.path.isfile(p):
        raise CaseError("missing file: %s" % rel)
    with open(p, "r", encoding="utf-8", newline="") as f:
        return f.read()


def _json(root, rel):
    try:
        return json.loads(_read(root, rel))
    except ValueError as e:
        raise CaseError("invalid JSON in %s: %s" % (rel, e))


def _dig(obj, dotted):
    """Resolve `a/b/c` (slash-separated so keys may contain dots)."""
    cur = obj
    for part in dotted.split("/"):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(dotted)
    return cur


def t_file_exists(root, c):
    for p in c["paths"]:
        if not os.path.isfile(os.path.join(root, *p.split("/"))):
            raise CaseError("missing file: %s" % p)


def t_contains(root, c):
    text = _read(root, c["path"])
    for s in c["all"]:
        if s not in text:
            raise CaseError("%s lacks required text: %r" % (c["path"], s))


def t_not_matches(root, c):
    text = _read(root, c["path"])
    for rx in c["patterns"]:
        m = re.search(rx, text, re.M)
        if m:
            raise CaseError("%s matches forbidden /%s/: %r" % (c["path"], rx, m.group(0)))


def t_line_equals(root, c):
    lines = _read(root, c["path"]).splitlines()
    idx = c.get("line", 1) - 1
    if idx >= len(lines) or lines[idx] != c["text"]:
        got = lines[idx] if idx < len(lines) else None
        raise CaseError("%s line %d is %r, want %r" % (c["path"], idx + 1, got, c["text"]))


def t_max_size(root, c):
    text = _read(root, c["path"])
    n = len(text.splitlines())
    b = len(text.encode("utf-8"))
    if "max_lines" in c and n > c["max_lines"]:
        raise CaseError("%s has %d lines > %d" % (c["path"], n, c["max_lines"]))
    if "max_bytes" in c and b >= c["max_bytes"]:
        raise CaseError("%s has %d bytes >= %d" % (c["path"], b, c["max_bytes"]))


def t_json_values(root, c):
    data = _json(root, c["path"])
    for key, want in c["values"].items():
        try:
            got = _dig(data, key)
        except KeyError:
            raise CaseError("%s missing key %s" % (c["path"], key))
        if want != EXISTS and got != want:
            raise CaseError("%s key %s = %r, want %r" % (c["path"], key, got, want))


def t_json_list_has(root, c):
    data = _json(root, c["path"])
    try:
        got = _dig(data, c["key"])
    except KeyError:
        raise CaseError("%s missing key %s" % (c["path"], c["key"]))
    if not isinstance(got, list):
        raise CaseError("%s key %s is not a list" % (c["path"], c["key"]))
    for v in c["values"]:
        if v not in got:
            raise CaseError("%s key %s lacks %r" % (c["path"], c["key"], v))


def t_profile_complete(root, c):
    errs = []
    for name in c["profiles"]:
        base = "profiles/%s" % name
        for f in ("profile.json", "AGENTS.profile.md", "permissions.deny.json"):
            if not os.path.isfile(os.path.join(root, base, f)):
                errs.append("%s/%s missing" % (base, f))
        rules = glob.glob(os.path.join(root, base, "rules", "*.md"))
        if not 2 <= len(rules) <= 4:
            errs.append("%s has %d rules, want 2-4" % (base, len(rules)))
        for r in rules:
            if not re.match(r"---\r?\npaths:\r?\n", open(r, encoding="utf-8").read()):
                errs.append("%s rule lacks paths: frontmatter" % os.path.relpath(r, root))
        pj = os.path.join(root, base, "profile.json")
        if os.path.isfile(pj):
            try:
                with open(pj, encoding="utf-8") as fh:
                    d = json.load(fh)
            except ValueError:
                errs.append("%s/profile.json invalid JSON" % base)
                continue
            for k, typ in (("name", str), ("variant", str), ("lsp_plugins", list), ("cli", list),
                           ("test_cmd", str), ("typecheck_cmd", str), ("format_cmds", dict)):
                if not isinstance(d.get(k), typ):
                    errs.append("%s/profile.json field %s missing or wrong type" % (base, k))
            if d.get("variant") not in ("A", "B"):
                errs.append("%s/profile.json variant must be A or B" % base)
            if d.get("name") != name:
                errs.append("%s/profile.json name != %s" % (base, name))
        dj = os.path.join(root, base, "permissions.deny.json")
        if os.path.isfile(dj):
            try:
                with open(dj, encoding="utf-8") as fh:
                    deny = json.load(fh)["permissions"]["deny"]
                if not deny or not all(re.match(r"^Read\(.+\)$", x) for x in deny):
                    errs.append("%s/permissions.deny.json needs Read(...) entries" % base)
            except (ValueError, KeyError, TypeError):
                errs.append("%s/permissions.deny.json bad shape" % base)
    if errs:
        raise CaseError("; ".join(errs))


def t_no_at_imports(root, c):
    for rel in c["paths"]:
        for m in re.finditer(r"(?m)^\s*@\S+", _read(root, rel)):
            raise CaseError("%s contains @-import: %s" % (rel, m.group(0).strip()))


TYPES = {
    "file_exists": t_file_exists,
    "contains": t_contains,
    "not_matches": t_not_matches,
    "line_equals": t_line_equals,
    "max_size": t_max_size,
    "json_values": t_json_values,
    "json_list_has": t_json_list_has,
    "profile_complete": t_profile_complete,
    "no_at_imports": t_no_at_imports,
}


def load_cases(cases_dir):
    out = []
    for f in sorted(glob.glob(os.path.join(cases_dir, "*.json"))):
        with open(f, "r", encoding="utf-8") as fh:
            suite = json.load(fh)
        for c in suite.get("cases", []):
            c = dict(c)
            c["_suite"] = suite.get("suite", os.path.basename(f))
            out.append(c)
    return out


def run_case(root, case):
    gate = case.get("skip_unless")
    if gate and not os.path.exists(os.path.join(root, *gate.split("/"))):
        return True, "skipped: %s missing" % gate
    fn = TYPES.get(case.get("type"))
    if fn is None:
        return False, "unknown case type %r" % case.get("type")
    try:
        fn(root, case)
        return True, "ok"
    except CaseError as e:
        return False, str(e)
    except (KeyError, TypeError) as e:
        return False, "malformed case: %r" % (e,)


def run_all(root, cases_dir):
    results = []
    for c in load_cases(cases_dir):
        ok, msg = run_case(root, c)
        results.append({"suite": c["_suite"], "id": c.get("id", "?"), "ok": ok, "message": msg})
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run static evals")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--cases", default=os.path.join(HERE, "cases"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    results = run_all(args.root, args.cases)
    failed = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"passed": len(results) - len(failed), "failed": len(failed),
                          "results": results}, indent=2))
    else:
        for r in results:
            print("%s %s/%s%s" % ("PASS" if r["ok"] else "FAIL", r["suite"], r["id"],
                                  "" if r["ok"] else ": " + r["message"]))
        print("evals: %d passed, %d failed" % (len(results) - len(failed), len(failed)))
    if not results:
        print("evals: no cases found", file=sys.stderr)
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
