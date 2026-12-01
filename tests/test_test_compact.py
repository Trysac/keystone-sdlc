"""Minimal tests for scripts/test-compact.py."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "test-compact.py")


def run(cwd, *args):
    p = subprocess.run([sys.executable, SCRIPT, "--cwd", cwd] + list(args), capture_output=True,
                       text=True, encoding="utf-8", timeout=120)
    return p.returncode, p.stdout


class TestCompact(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="keystone-tc-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def write(self, rel, text):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", newline="\n") as f:
            f.write(text)

    def test_no_runner_detected(self):
        rc, out = run(self.d)
        self.assertEqual(rc, 0)
        self.assertIn("runner=none", out)

    def test_unittest_pass_and_log(self):
        self.write("tests/test_ok.py", "import unittest\nclass T(unittest.TestCase):\n"
                                       "    def test_a(self):\n        self.assertTrue(True)\n")
        rc, out = run(self.d)
        self.assertEqual(rc, 0, out)
        self.assertIn("TESTS PASS", out)
        self.assertTrue(os.path.isfile(os.path.join(self.d, ".claude", "tmp", "last-test.log")))

    def test_unittest_failure_error_line(self):
        self.write("tests/test_bad.py", "import unittest\nclass T(unittest.TestCase):\n"
                                        "    def test_a(self):\n        self.assertEqual(1, 2)\n")
        rc, out = run(self.d)
        self.assertNotEqual(rc, 0)
        self.assertIn("TESTS FAIL", out)
        errs = [x for x in out.splitlines() if x.startswith("ERROR ")]
        self.assertTrue(errs, out)
        self.assertRegex(errs[0], r"^ERROR \S*test_bad\.py:4 ")

    def test_explicit_cmd(self):
        rc, out = run(self.d, "--cmd", '"%s" -c "import sys; sys.exit(3)"' % sys.executable)
        self.assertEqual(rc, 3)
        self.assertIn("rc=3", out)

    def test_fast_maps_changed_source_to_test(self):
        env_git = ["git", "-C", self.d]
        subprocess.run(env_git + ["init", "-q", "-b", "main"], check=True)
        self.write("mod.py", "X = 1\n")
        self.write("tests/test_mod.py", "import unittest\nclass T(unittest.TestCase):\n"
                                        "    def test_a(self):\n        self.assertTrue(True)\n")
        self.write("tests/test_other.py", "import unittest\nclass T(unittest.TestCase):\n"
                                          "    def test_b(self):\n        self.fail('not selected')\n")
        rc, out = run(self.d, "--fast")
        self.assertIn("TESTS", out)


if __name__ == "__main__":
    unittest.main()
