import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from muse_local import agent, context, providers


class AgentTest(unittest.TestCase):
    def test_parse_plan_json_block(self):
        text = '```json\n{"summary": "ok", "files": [], "commands": []}\n```'
        plan = agent.parse_plan(text)
        self.assertEqual(plan["summary"], "ok")

    def test_parse_plan_plain_text_returns_none(self):
        self.assertIsNone(agent.parse_plan("just a normal answer, no json here"))

    def test_parse_plan_with_prose_around(self):
        plan = agent.parse_plan('Here you go:\n{"summary": "s", "files": [], "commands": [{"command": "echo hi"}]}')
        self.assertEqual(plan["commands"][0]["command"], "echo hi")

    def test_run_task_applies_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = {"summary": "make it", "files": [{"path": "hello.txt", "action": "create", "content": "hello\n"}],
                    "commands": [{"command": "echo done", "reason": "check"}]}
            provider = providers.MockProvider(reply=json.dumps(plan))
            result_plan, results = agent.run_task("make hello.txt", provider, root=tmp, yes=True)
            self.assertEqual(result_plan["summary"], "make it")
            with open(os.path.join(tmp, "hello.txt")) as f:
                self.assertEqual(f.read(), "hello\n")
            self.assertTrue(any("wrote hello.txt" in r for r in results))

    def test_run_task_plain_text_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = providers.MockProvider(reply="The answer is 42.")
            plan, _results = agent.run_task("what is it?", provider, root=tmp, yes=True)
            self.assertIsNone(plan)
            self.assertEqual(os.listdir(tmp), [])

    def test_context_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.py"), "w") as f:
                f.write("x = 1\n")
            tree = context.project_tree(tmp)
            self.assertIn("a.py", tree)


if __name__ == "__main__":
    unittest.main()
