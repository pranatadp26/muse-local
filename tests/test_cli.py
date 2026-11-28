import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from muse_local import cli


class CliTest(unittest.TestCase):
    def test_version_flag(self):
        with self.assertRaises(SystemExit) as cm:
            cli.main(["--version"])
        self.assertEqual(cm.exception.code, 0)

    def test_no_args_prints_help_and_returns_2(self):
        self.assertEqual(cli.main([]), 2)

    def test_unknown_provider(self):
        # argparse rejects an unknown --provider choice with exit 2.
        with self.assertRaises(SystemExit) as cm:
            cli.main(["run", "hi", "--provider", "nope", "--yes"])
        self.assertEqual(cm.exception.code, 2)

    def test_providers_lists_all(self):
        self.assertEqual(cli.main(["providers"]), 0)

    def test_doctor_runs(self):
        self.assertIn(cli.main(["doctor"]), (0, 1))

    def test_exec_dangerous_blocked(self):
        self.assertEqual(cli.main(["exec", "rm -rf /", "--yes"]), 1)


if __name__ == "__main__":
    unittest.main()
