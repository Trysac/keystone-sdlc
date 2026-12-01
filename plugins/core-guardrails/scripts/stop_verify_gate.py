#!/usr/bin/env python3
"""Stop: run fast tests when source changed; block on failure. Fails open."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402


def main():
    data = c.read_input()
    c.exit_if_stop_active(data)
    cwd = c.get_cwd(data)
    if not any(c.ext_of(f) in c.SOURCE_EXTS for f in c.changed_files(cwd)):
        return
    runner = os.path.join(cwd, "scripts", "test-compact.py")
    if not os.path.isfile(runner):
        return
    r = c.run_cmd([sys.executable, runner, "--fast"], cwd=cwd, timeout=55)
    if r is None or r[0] == 0:
        return
    lines = r[1].splitlines()[:40]
    c.block("Tests failed after your changes. Fix before stopping.\n%s\nlog: .claude/tmp/last-test.log"
            % "\n".join(lines))


if __name__ == "__main__":
    c.run_main(main, False)
