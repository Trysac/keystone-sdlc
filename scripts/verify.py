#!/usr/bin/env python3
"""Cross-platform validation gate for keystone-sdlc (SPEC-V1 §18).

Runs: py_compile, bash -n, PowerShell parser, JSON parse, YAML parse,
audit-budgets, evals, unittest, plugin validate, lockfile verify,
pricing freshness. Missing optional tools are reported as SKIP, never as PASS.
A stale pricing table is a WARN: reported, but it does not fail the gate.
"""
from __future__ import annotations

import json
import py_compile
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".claude"}
results: list[tuple[str, str, str]] = []


def files(pattern: str) -> list[Path]:
    return sorted(p for p in ROOT.rglob(pattern) if not SKIP_DIRS.intersection(p.relative_to(ROOT).parts))


def record(name: str, status: str, detail: str = "") -> None:
    results.append((name, status, detail))


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def check_python() -> None:
    bad = []
    for f in files("*.py"):
        try:
            py_compile.compile(str(f), doraise=True)
        except py_compile.PyCompileError as e:
            bad.append(f"{f.relative_to(ROOT)}: {e.msg.splitlines()[-1]}")
    record("py_compile", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(files('*.py'))} files")


def check_bash() -> None:
    bash = shutil.which("bash")
    sh = files("*.sh")
    if not bash:
        record("bash -n", "SKIP", "bash not found")
        return
    bad = [f"{f.relative_to(ROOT)}: {r.stderr.strip()}" for f in sh if (r := run([bash, "-n", str(f)])).returncode]
    record("bash -n", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(sh)} files")


def check_powershell() -> None:
    ps = shutil.which("pwsh") or shutil.which("powershell")
    ps1 = files("*.ps1")
    if not ps:
        record("ps parser", "SKIP", "PowerShell not found")
        return
    bad = []
    for f in ps1:
        script = (
            "$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
            f"'{f}',[ref]$null,[ref]$e);$e.Count"
        )
        r = run([ps, "-NoProfile", "-NonInteractive", "-Command", script])
        if r.stdout.strip() != "0":
            bad.append(f"{f.relative_to(ROOT)}: {r.stdout.strip() or r.stderr.strip()}")
    record("ps parser", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(ps1)} files")


def check_json() -> None:
    bad = []
    js = files("*.json")
    for f in js:
        try:
            json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            bad.append(f"{f.relative_to(ROOT)}: {e}")
    record("json", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(js)} files")


def check_yaml() -> None:
    ys = files("*.yaml") + files("*.yml")
    code = (
        "import sys,yaml\n"
        "bad=[]\n"
        "for p in sys.argv[1:]:\n"
        "    try: list(yaml.safe_load_all(open(p,encoding='utf-8')))\n"
        "    except Exception as e: bad.append(f'{p}: {e}')\n"
        "print('\\n'.join(bad)); sys.exit(1 if bad else 0)\n"
    )
    try:
        import yaml  # noqa: F401
        cmd = [sys.executable, "-c", code]
    except ImportError:
        uv = shutil.which("uv")
        if not uv:
            record("yaml", "SKIP", "pyyaml and uv unavailable")
            return
        cmd = [uv, "run", "--quiet", "--no-project", "--with", "pyyaml", "python", "-c", code]
    r = run(cmd + [str(f) for f in ys])
    record("yaml", "PASS" if r.returncode == 0 else "FAIL", r.stdout.strip() or f"{len(ys)} files")


def check_compose() -> None:
    docker = shutil.which("docker")
    composes = [f for f in files("*.yml") + files("*.yaml") if "compose" in f.name]
    if not docker:
        record("compose config", "SKIP", "docker not found")
        return
    bad = []
    for f in composes:
        env = f.parent / ".env.example"
        base = f.parent / "docker-compose.yml"
        cmd = [docker, "compose"]
        if f != base and base.exists() and "template" not in f.name:
            cmd += ["-f", str(base)]  # override files validate on top of their base
        cmd += ["-f", str(f)]
        if env.exists():
            cmd += ["--env-file", str(env)]
        r = run(cmd + ["config", "-q"])
        if r.returncode:
            bad.append(f"{f.relative_to(ROOT)}: {r.stderr.strip()[:200]}")
    record("compose config", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(composes)} files")


def check_script(name: str, rel: str, *args: str) -> None:
    p = ROOT / rel
    if not p.exists():
        record(name, "FAIL", f"{rel} missing")
        return
    r = run([sys.executable, str(p), *args])
    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
    record(name, "PASS" if r.returncode == 0 else "FAIL", " | ".join(tail))


def check_unittest() -> None:
    r = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."])
    tail = r.stderr.strip().splitlines()[-1:] if r.stderr else []
    record("unittest", "PASS" if r.returncode == 0 else "FAIL", " ".join(tail))


def check_plugin() -> None:
    claude = shutil.which("claude")
    if not claude:
        record("plugin validate", "SKIP", "claude CLI not found")
        return
    bad = []
    # The public edition ships without the personal bridge; validate what exists.
    targets = [t for t in [".", "plugins/core-guardrails", "plugins/personal-skills-bridge"]
               if (ROOT / t / ".claude-plugin").is_dir()]
    for target in targets:
        r = run([claude, "plugin", "validate", target])
        if r.returncode:
            bad.append(f"{target}: {(r.stdout + r.stderr).strip()[:200]}")
    record("plugin validate", "FAIL" if bad else "PASS", "; ".join(bad) or f"{len(targets)} targets")


def pricing_status(data: dict, today: date) -> tuple[str, str]:
    """PASS while verified_on + stale_after_days >= today, WARN after, FAIL if malformed."""
    try:
        verified = date.fromisoformat(data["verified_on"])
        days = int(data["stale_after_days"])
    except (KeyError, TypeError, ValueError) as exc:
        return "FAIL", f"pricing.json needs verified_on (YYYY-MM-DD) and stale_after_days: {exc!r}"
    age = (today - verified).days
    if today > verified + timedelta(days=days):
        return "WARN", f"verified_on {verified} is {age} days old (limit {days}); re-check {data.get('source', 'the pricing page')}"
    return "PASS", f"verified_on {verified}, {age}/{days} days"


def check_pricing() -> None:
    path = ROOT / "contracts" / "pricing.json"
    if not path.exists():
        record("pricing freshness", "SKIP", "contracts/pricing.json not found")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        record("pricing freshness", "FAIL", f"invalid JSON: {exc}")
        return
    record("pricing freshness", *pricing_status(data, date.today()))


def exit_code(rows: list[tuple[str, str, str]]) -> int:
    return 1 if any(s == "FAIL" for _, s, _ in rows) else 0


def main() -> int:
    check_python()
    check_bash()
    check_powershell()
    check_json()
    check_yaml()
    check_compose()
    check_script("audit-budgets", "scripts/audit-budgets.py")
    check_script("evals", "evals/run_evals.py")
    check_script("adapters", "scripts/gen-adapters.py", "--check")
    check_unittest()
    check_plugin()
    check_script("lock verify", "scripts/sync-all.py", "verify", "--no-user")
    check_pricing()
    width = max(len(n) for n, _, _ in results)
    for name, status, detail in results:
        print(f"{status:4}  {name:<{width}}  {detail}")
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
