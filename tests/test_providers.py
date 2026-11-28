import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from muse_local import providers


class ProvidersTest(unittest.TestCase):
    def test_unknown_provider(self):
        with self.assertRaises(providers.ProviderError):
            providers.get_provider("nope")

    def test_muse_missing_binary(self):
        with mock.patch("muse_local.providers.shutil.which", return_value=None):
            with self.assertRaises(providers.ProviderError) as cm:
                providers.MuseProvider().ask("hi")
        self.assertIn("muse-cli is not installed", str(cm.exception))

    def test_muse_extracts_reply_text(self):
        fake = mock.Mock()
        fake.returncode = 0
        fake.stdout = json.dumps({"sent": True, "reply": {"text": "hello there", "seq": 1}})
        fake.stderr = ""
        with mock.patch("muse_local.providers.shutil.which", return_value="/usr/bin/muse-cli"):
            with mock.patch("muse_local.providers.subprocess.run", return_value=fake):
                self.assertEqual(providers.MuseProvider().ask("hi"), "hello there")

    def test_muse_no_reply_raises(self):
        fake = mock.Mock()
        fake.returncode = 0
        fake.stdout = json.dumps({"sent": True, "note": "no assistant reply within 120s"})
        fake.stderr = ""
        with mock.patch("muse_local.providers.shutil.which", return_value="/usr/bin/muse-cli"):
            with mock.patch("muse_local.providers.subprocess.run", return_value=fake):
                with self.assertRaises(providers.ProviderError):
                    providers.MuseProvider().ask("hi")

    def test_anthropic_needs_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(providers.ProviderError) as cm:
                providers.AnthropicProvider().ask("hi")
        self.assertIn("ANTHROPIC_API_KEY", str(cm.exception))

    def test_openai_needs_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(providers.ProviderError) as cm:
                providers.OpenAIProvider().ask("hi")
        self.assertIn("OPENAI_API_KEY", str(cm.exception))

    def test_mock_provider(self):
        self.assertEqual(providers.MockProvider(reply="x").ask("hi"), "x")


if __name__ == "__main__":
    unittest.main()
