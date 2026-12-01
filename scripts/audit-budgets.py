#!/usr/bin/env python3
"""Enforce the keystone-sdlc context budgets (SPEC section 2).

target exceeded -> warn; hard limit exceeded -> fail (exit 1).
Stdlib only.
"""
import argparse
import itertools
import json
import os
import re
import sys

OK, WARN, FAIL = "ok", "warn", "fail"


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def count_lines(text):
    if not text:
        return 0
    return len(text.splitlines())


def tokens(text):
    return (len(text) + 3) // 4


def split_frontmatter(text):
    """Return (frontmatter_lines or None, body_text)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], "\n".join(lines[i + 1:])
    return None, text


_UNSAFE_START = set("*&!%@`|>{[#")


def _unquote(value):
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1], True
    return v, False


def parse_frontmatter(fm_lines):
    """Tiny YAML subset: `key: scalar`, `key:` + `- item` list, `key: [a, b]`.

    Returns (dict, errors). Unquoted scalars that real YAML would reject
    (leading `*`, `{`, `&`, ...) are reported as errors.
    """
    data, errors = {}, []
    current = None
    for n, raw in enumerate(fm_lines, 2):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m_item = re.match(r"^\s+-\s*(.*)$", raw) or re.match(r"^-\s*(.*)$", raw)
        if m_item and current is not None and isinstance(data.get(current), list):
            val, quoted = _unquote(m_item.group(1))
            if not quoted and val and (val[0] in _UNSAFE_START or ": " in val or " #" in val):
                errors.append("line %d: unquoted list item is invalid YAML: %s" % (n, val))
            if not val:
                errors.append("line %d: empty list item" % n)
            data[current].append(val)
            continue
        m_key = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", raw)
        if not m_key:
            errors.append("line %d: cannot parse: %s" % (n, raw.strip()))
            continue
        key, rest = m_key.group(1), m_key.group(2).strip()
        current = key
        if rest == "":
            data[key] = []
        elif rest.startswith("["):
            if not rest.endswith("]"):
                errors.append("line %d: unterminated inline list" % n)
                data[key] = []
            else:
                inner = rest[1:-1].strip()
                items = []
                if inner:
                    for part in re.findall(r'"[^"]*"|\'[^\']*\'|[^,]+', inner):
                        p = part.strip()
                        if not p or p == ",":
                            continue
                        val, quoted = _unquote(p)
                        if not quoted and val and val[0] in _UNSAFE_START:
                            errors.append("line %d: unquoted inline item is invalid YAML: %s" % (n, val))
                        items.append(val)
                data[key] = items
        else:
            val, quoted = _unquote(rest)
            if not quoted and val and (val[0] in "*&!%@`{|>" or ": " in val):
                errors.append("line %d: unquoted scalar is invalid YAML: %s" % (n, val))
            data[key] = val
    return data, errors


class Audit:
    def __init__(self, root, required=False):
        self.root = os.path.abspath(root)
        self.required = required
        self.results = []

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, "/")

    def add(self, status, path, message, metric=None):
        r = {"status": status, "path": self.rel(path) if os.path.isabs(path) else path,
             "message": message}
        if metric is not None:
            r["metric"] = metric
        self.results.append(r)

    def glob(self, sub, pattern_ext=".md", recursive=False):
        base = os.path.join(self.root, *sub.split("/"))
        out = []
        if not os.path.isdir(base):
            return out
        if recursive:
            for d, _, files in os.walk(base):
                out += [os.path.join(d, f) for f in files if f.endswith(pattern_ext)]
        else:
            out += [os.path.join(base, f) for f in os.listdir(base) if f.endswith(pattern_ext)]
        return sorted(out)

    # -- generic size checks -------------------------------------------------
    def check_size(self, path, lines_target=None, lines_fail=None, bytes_target=None,
                   bytes_fail=None, lines_fail_inclusive=False, label=None):
        if not os.path.isfile(path):
            if self.required:
                self.add(FAIL, path, "missing file")
            return None
        text = read_text(path)
        n, b = count_lines(text), len(text.encode("utf-8"))
        status, msgs = OK, []
        if lines_target is not None and n > lines_target:
            status = WARN
            msgs.append("%d lines > target %d" % (n, lines_target))
        if lines_fail is not None:
            over = n >= lines_fail if lines_fail_inclusive else n > lines_fail
            if over:
                status = FAIL
                msgs.append("%d lines %s hard %d" % (n, ">=" if lines_fail_inclusive else ">", lines_fail))
        if bytes_target is not None and b >= bytes_target and status == OK:
            status = WARN
            msgs.append("%d bytes >= target %d" % (b, bytes_target))
        if bytes_fail is not None and b > bytes_fail:
            status = FAIL
            msgs.append("%d bytes > hard %d" % (b, bytes_fail))
        if not msgs:
            msgs.append("%d lines, %d bytes" % (n, b))
        self.add(status, path, "; ".join(msgs), {"lines": n, "bytes": b})
        return text

    # -- artifacts -----------------------------------------------------------
    def check_core(self):
        p = os.path.join(self.root, "core", "AGENTS.md")
        text = self.check_size(p, lines_target=100, lines_fail=150, bytes_target=6 * 1024,
                               bytes_fail=10 * 1024)
        if text is not None:
            n = count_lines(text)
            b = len(text.encode("utf-8"))
            if n >= 85 and n <= 100 or (b >= 0.85 * 6 * 1024 and b < 6 * 1024):
                self.add(WARN, p, "at >=85%% of target: One-In-One-Out (remove a rule before adding one)")
            if re.search(r"(?m)^\s*@\S", text):
                self.add(FAIL, p, "contains @-import; refs must be plain paths")
        for ref in self.glob("core/refs"):
            self.check_size(ref, lines_target=150, lines_fail=200)

    def check_shim(self):
        p = os.path.join(self.root, "adapters", "claude", "CLAUDE.md")
        self.check_size(p, lines_target=25, lines_fail=40)

    def check_profiles(self):
        base = os.path.join(self.root, "profiles")
        if not os.path.isdir(base):
            return
        for prof in sorted(os.listdir(base)):
            pdir = os.path.join(base, prof)
            if not os.path.isdir(pdir):
                continue
            ap = os.path.join(pdir, "AGENTS.profile.md")
            self.check_size(ap, lines_fail=40, lines_fail_inclusive=True)
            for rule in self.glob("profiles/%s/rules" % prof):
                text = self.check_size(rule, lines_target=60, lines_fail=80)
                if text is not None:
                    self.check_paths_frontmatter(rule, text)

    def check_paths_frontmatter(self, path, text):
        fm, _ = split_frontmatter(text)
        if fm is None:
            self.add(FAIL, path, "missing YAML frontmatter (rule would always load)")
            return
        data, errors = parse_frontmatter(fm)
        for e in errors:
            self.add(FAIL, path, "frontmatter YAML error: " + e)
        paths = data.get("paths")
        if not isinstance(paths, list) or not paths or not all(p for p in paths):
            self.add(FAIL, path, "frontmatter needs non-empty `paths:` list")
        elif not errors:
            self.add(OK, path, "paths: %d entries" % len(paths))

    def check_templates(self):
        t = os.path.join(self.root, "templates")
        if not os.path.isdir(t):
            return
        spec = {"SPEC.md": (120, None), "HANDOFF.md": (60, 80), "STATE.md": (40, 50), "ADR.md": (40, None)}
        for name, (target, hard) in spec.items():
            p = os.path.join(t, name)
            if os.path.isfile(p):
                self.check_size(p, lines_target=target, lines_fail=hard)

    def check_agents(self):
        files = self.glob("plugins/core-guardrails/agents")
        if not files:
            self.add(OK, "plugins/core-guardrails/agents", "no agents present; skipped")
            return
        total = 0
        for f in files:
            text = read_text(f)
            fm, body = split_frontmatter(text)
            desc = ""
            if fm is not None:
                data, errors = parse_frontmatter(fm)
                for e in errors:
                    self.add(WARN, f, "frontmatter note: " + e)
                d = data.get("description", "")
                desc = d if isinstance(d, str) else " ".join(d)
            else:
                self.add(FAIL, f, "missing frontmatter")
            total += tokens(desc)
            if len(desc) > 150:
                self.add(WARN, f, "description %d chars > 150" % len(desc), {"chars": len(desc)})
            else:
                self.add(OK, f, "description %d chars" % len(desc), {"chars": len(desc)})
            bl = count_lines(body)
            if bl > 120:
                self.add(WARN, f, "body %d lines > 120" % bl, {"lines": bl})
        if total > 15000:
            self.add(WARN, "agents", "combined description tokens %d > 15000 (startup warning)" % total,
                     {"tokens": total})
        elif total > 1500:
            self.add(WARN, "agents", "combined description tokens %d > 1500" % total, {"tokens": total})
        else:
            self.add(OK, "agents", "combined description tokens %d" % total, {"tokens": total})

    @staticmethod
    def _words(s):
        return set(re.findall(r"[a-z0-9]+", s.lower()))

    def check_skills(self):
        base = os.path.join(self.root, "plugins", "personal-skills-bridge", "skills")
        files = []
        if os.path.isdir(base):
            for d, _, fs in os.walk(base):
                files += [os.path.join(d, f) for f in fs if f == "SKILL.md"]
        files.sort()
        if not files:
            self.add(OK, "plugins/personal-skills-bridge/skills", "no skills present; skipped")
            return
        descs, total = {}, 0
        for f in files:
            text = read_text(f)
            fm, body = split_frontmatter(text)
            desc = ""
            if fm is None:
                self.add(FAIL, f, "missing frontmatter")
            else:
                data, errors = parse_frontmatter(fm)
                for e in errors:
                    self.add(FAIL, f, "frontmatter YAML error: " + e)
                d = data.get("description", "")
                desc = d if isinstance(d, str) else " ".join(d)
                if str(data.get("disable-model-invocation", "")).lower() != "true":
                    self.add(WARN, f, "manual skill should set disable-model-invocation: true")
            descs[f] = desc
            total += tokens(desc)
            if len(desc) > 200:
                self.add(WARN, f, "description %d chars > 200" % len(desc), {"chars": len(desc)})
            elif not desc:
                self.add(FAIL, f, "missing description")
            bl = count_lines(body)
            if bl < 150 or bl > 250:
                self.add(WARN, f, "body %d lines outside 150-250" % bl, {"lines": bl})
        if total > 3000:
            self.add(FAIL, "skills", "combined description tokens %d > 3000" % total, {"tokens": total})
        elif total > 2000:
            self.add(WARN, "skills", "combined description tokens %d > 2000" % total, {"tokens": total})
        else:
            self.add(OK, "skills", "combined description tokens %d" % total, {"tokens": total})
        for a, b in itertools.combinations(sorted(descs), 2):
            wa, wb = self._words(descs[a]), self._words(descs[b])
            if not wa or not wb:
                continue
            j = len(wa & wb) / float(len(wa | wb))
            if j > 0.30:
                self.add(FAIL, a, "description Jaccard %.2f > 0.30 with %s" % (j, self.rel(b)),
                         {"jaccard": round(j, 3)})

    def check_memory(self, paths):
        for p in paths:
            ap = p if os.path.isabs(p) else os.path.join(self.root, p)
            self.check_size(ap, lines_fail=180, bytes_fail=22 * 1024)
            if os.path.isfile(ap):
                n = count_lines(read_text(ap))
                if n < 100 and n > 0:
                    self.add(WARN, ap, "%d lines < 100 index target" % n)
                elif 150 < n <= 180:
                    self.add(WARN, ap, "%d lines > 150 target" % n)

    def run(self, memory=()):
        self.check_core()
        self.check_shim()
        self.check_profiles()
        self.check_templates()
        self.check_agents()
        self.check_skills()
        if memory:
            self.check_memory(memory)
        return self.results


# -- token delta vs saved baseline (SPEC-V2 S9) -------------------------------
TOKEN_FACTOR = 1.3  # chars/4 heuristic calibrated to the current tokenizer (+30%)
BASELINE_DEFAULT = os.path.join("scripts", "budgets-baseline.v1.0.0.json")
AGENT_DESCRIPTIONS = "plugins/core-guardrails/agents/*.md#description"


def est_tokens(text):
    return int(round(len(text) / 4.0 * TOKEN_FACTOR))


def always_on_files(root):
    """Repo files that load on every session (startup prefix)."""
    a = Audit(root)
    files = [os.path.join(root, "core", "AGENTS.md"), os.path.join(root, "adapters", "claude", "CLAUDE.md")]
    files += a.glob("adapters/claude/output-styles")
    base = os.path.join(root, "profiles")
    if os.path.isdir(base):
        for prof in sorted(os.listdir(base)):
            files.append(os.path.join(base, prof, "AGENTS.profile.md"))
    return [f for f in files if os.path.isfile(f)]


def measure(root):
    """Return {rel_path: {lines, bytes, tokens}} for always-on files + agent descriptions."""
    a = Audit(root)
    out = {}
    for f in always_on_files(root):
        text = read_text(f)
        out[a.rel(f)] = {"lines": count_lines(text), "bytes": len(text.encode("utf-8")),
                         "tokens": est_tokens(text)}
    desc = []
    for f in a.glob("plugins/core-guardrails/agents"):
        fm, _ = split_frontmatter(read_text(f))
        if fm is not None:
            d = parse_frontmatter(fm)[0].get("description", "")
            desc.append(d if isinstance(d, str) else " ".join(d))
    if desc:
        joined = "\n".join(desc)
        out[AGENT_DESCRIPTIONS] = {"lines": len(desc), "bytes": len(joined.encode("utf-8")),
                                   "tokens": est_tokens(joined)}
    return out


def startup_total(m):
    """Per-project startup cost: core + shim + output styles + agents + mean profile."""
    prof = [v for k, v in m.items() if k.endswith("AGENTS.profile.md")]
    tot = {"lines": 0, "bytes": 0, "tokens": 0}
    for k, v in m.items():
        if not k.endswith("AGENTS.profile.md"):
            for f in tot:
                tot[f] += v[f]
    for f in tot:
        tot[f] += int(round(sum(p[f] for p in prof) / float(len(prof)))) if prof else 0
    return tot


def compare(current, baseline):
    """Return (rows, cur_total, base_total, status). FAIL if net startup tokens grew."""
    rows = []
    for k in sorted(set(current) | set(baseline)):
        c, b = current.get(k), baseline.get(k)
        rows.append((k, b, c))
    cur_t, base_t = startup_total(current), startup_total(baseline)
    status = FAIL if cur_t["tokens"] > base_t["tokens"] else OK
    return rows, cur_t, base_t, status


def _fmt(v):
    return "-" if v is None else "%d/%d/%d" % (v["lines"], v["bytes"], v["tokens"])


def print_delta(rows, cur_t, base_t):
    print("%-58s %-16s %-16s %s" % ("always-on file (lines/bytes/tokens)", "baseline", "current", "d_tokens"))
    for k, b, c in rows:
        d = (c["tokens"] if c else 0) - (b["tokens"] if b else 0)
        print("%-58s %-16s %-16s %+d" % (k, _fmt(b), _fmt(c), d))
    d = cur_t["tokens"] - base_t["tokens"]
    pct = 100.0 * d / base_t["tokens"] if base_t["tokens"] else 0.0
    print("%-58s %-16s %-16s %+d (%+.1f%%)" % ("STARTUP TOTAL (core+shim+style+agents+mean profile)",
                                             _fmt(base_t), _fmt(cur_t), d, pct))


def run_audit(root, memory=(), required=False):
    """required=True: missing core/shim/memory files are failures (CLI default)."""
    return Audit(root, required).run(memory)


def summarize(results):
    counts = {OK: 0, WARN: 0, FAIL: 0}
    for r in results:
        counts[r["status"]] += 1
    return counts


def main(argv=None):
    default_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="Audit keystone-sdlc budgets")
    ap.add_argument("--root", default=default_root)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--memory", action="append", default=[], help="MEMORY.md path to audit")
    ap.add_argument("--verbose", "-v", action="store_true", help="show ok results")
    ap.add_argument("--baseline", help="baseline JSON to compare (default: %s if present)" % BASELINE_DEFAULT)
    ap.add_argument("--write-baseline", metavar="FILE", help="save current measurement and exit")
    ap.add_argument("--delta", action="store_true", help="print per-file delta vs baseline")
    args = ap.parse_args(argv)

    if args.write_baseline:
        with open(args.write_baseline, "w", encoding="utf-8", newline="\n") as f:
            json.dump(measure(args.root), f, indent=2, sort_keys=True)
            f.write("\n")
        print("baseline written: %s" % args.write_baseline)
        return 0

    results = run_audit(args.root, args.memory, required=True)
    bpath = args.baseline or os.path.join(args.root, BASELINE_DEFAULT)
    if os.path.isfile(bpath):
        with open(bpath, "r", encoding="utf-8") as f:
            baseline = json.load(f)
        rows, cur_t, base_t, st = compare(measure(args.root), baseline)
        msg = "startup tokens %d vs baseline %d (%+d)" % (cur_t["tokens"], base_t["tokens"],
                                                          cur_t["tokens"] - base_t["tokens"])
        if st == FAIL:
            msg += ": net startup cost grew (v2 rule: must not exceed baseline)"
        results.append({"status": st, "path": "delta", "message": msg,
                        "metric": {"current": cur_t, "baseline": base_t}})
        if args.delta and not args.json:
            print_delta(rows, cur_t, base_t)
    elif args.baseline:
        results.append({"status": FAIL, "path": "delta", "message": "baseline not found: %s" % bpath})
    counts = summarize(results)
    if args.json:
        print(json.dumps({"root": os.path.abspath(args.root), "summary": counts,
                          "results": results}, indent=2))
    else:
        for r in results:
            if r["status"] == OK and not args.verbose:
                continue
            print("%-4s %s: %s" % (r["status"].upper(), r["path"], r["message"]))
        print("audit-budgets: %d ok, %d warn, %d fail" % (counts[OK], counts[WARN], counts[FAIL]))
    return 1 if counts[FAIL] else 0


if __name__ == "__main__":
    sys.exit(main())
