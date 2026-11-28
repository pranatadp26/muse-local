import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from muse_local import jobs


class JobsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._old = os.environ.get("MUSE_LOCAL_HOME")
        os.environ["MUSE_LOCAL_HOME"] = self.tmp.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MUSE_LOCAL_HOME", None)
        else:
            os.environ["MUSE_LOCAL_HOME"] = self._old

    def _wait_for(self, job_id, status, timeout=15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            job = jobs.get_job(job_id)
            if job and job["status"] == status:
                return job
            time.sleep(0.2)
        return jobs.get_job(job_id)

    def test_bg_job_runs_and_logs(self):
        plan = {"summary": "make a file", "files": [{"path": "bg.txt", "action": "create", "content": "from bg\n"}],
                "commands": [{"command": "echo bg-done", "reason": "check"}]}
        os.environ["MUSE_LOCAL_MOCK_REPLY"] = json.dumps(plan)
        self.addCleanup(os.environ.pop, "MUSE_LOCAL_MOCK_REPLY", None)
        job = jobs.create_job("make bg.txt", provider="mock", root=self.tmp.name)
        jobs.start_job(job)
        done = self._wait_for(job["id"], "done")
        self.assertEqual(done["status"], "done")
        with open(os.path.join(self.tmp.name, "bg.txt")) as f:
            self.assertEqual(f.read(), "from bg\n")
        with open(done["log"]) as f:
            log = f.read()
        self.assertIn("bg-done", log)

    def test_stop_long_job(self):
        plan = {"summary": "sleep", "files": [], "commands": [{"command": "sleep 60", "reason": "long"}]}
        os.environ["MUSE_LOCAL_MOCK_REPLY"] = json.dumps(plan)
        self.addCleanup(os.environ.pop, "MUSE_LOCAL_MOCK_REPLY", None)
        job = jobs.create_job("sleep a while", provider="mock", root=self.tmp.name)
        jobs.start_job(job)
        time.sleep(1)
        stopped = jobs.stop_job(job["id"])
        self.assertEqual(stopped["status"], "stopped")

    def test_list_and_resolve_prefix(self):
        job = jobs.create_job("hello", provider="mock", root=self.tmp.name)
        self.assertEqual(jobs.get_job(job["id"][:4])["id"], job["id"])


if __name__ == "__main__":
    unittest.main()
