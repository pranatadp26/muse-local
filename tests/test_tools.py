import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from muse_local import tools


class ToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_read_and_write_with_yes(self):
        path = os.path.join(self.tmp.name, "a.txt")
        self.assertTrue(tools.write_file(path, "hello\n", yes=True))
        self.assertEqual(tools.read_file(path), "hello\n")

    def test_write_shows_diff_and_can_decline(self):
        path = os.path.join(self.tmp.name, "a.txt")
        tools.write_file(path, "one\n", yes=True)
        with mock.patch.object(tools, "confirm", return_value=False):
            self.assertFalse(tools.write_file(path, "two\n", yes=False))
        self.assertEqual(tools.read_file(path), "one\n")

    def test_search(self):
        with open(os.path.join(self.tmp.name, "a.py"), "w") as f:
            f.write("hello world\nsecond line\n")
        results = tools.search("HELLO", root=self.tmp.name)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][1], 1)

    def test_dangerous_blocked(self):
        self.assertTrue(tools.is_dangerous("rm -rf /"))
        self.assertTrue(tools.is_dangerous("mkfs.ext4 /dev/sda1"))
        self.assertTrue(tools.is_dangerous("dd if=/dev/zero of=/dev/sda"))
        self.assertIsNone(tools.is_dangerous("ls -la"))
        self.assertIsNone(tools.is_dangerous("python3 -m pytest tests -q"))

    def test_exec_blocked_without_allow(self):
        with self.assertRaises(ValueError):
            tools.run_shell("rm -rf /", yes=True)

    def test_exec_success(self):
        code, out = tools.run_shell("echo hi", yes=True)
        self.assertEqual(code, 0)
        self.assertIn("hi", out)

    def test_exec_failure_code(self):
        code, _out = tools.run_shell("exit 3", yes=True)
        self.assertEqual(code, 3)


if __name__ == "__main__":
    unittest.main()
