"""Resume and replay reach the runner that owns the VM's runs (#1207, #390).

`resume_workflow_in_vm` asked the VM when there was no payload and the process
default when there was one, and `replay_workflow_in_vm` always asked the default.
A second service in the process replaces that default, so the first service then
looked for its own runs in the second one's store.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nodus.services.server import RuntimeService  # noqa: E402
from nodus_lang_workflow.runner import reset_default_workflow_runner  # noqa: E402

WAITING = """
workflow approval {
    step ask {
        return workflow_wait("approved")
    }
    step done after ask {
        return "finished"
    }
}
"""


# closes: #1207
class TwoServicesInOneProcess(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(reset_default_workflow_runner)
        # Graph state goes under the working directory, not the store path.
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self._tmp.name)
        self.first = self._service("a")
        started = self.first.workflow_run({"code": WAITING, "filename": "approval.nd"})
        self.assertTrue(started["ok"], started)
        self.graph_id = started["graph_id"]
        self.assertIsNotNone(self.first.workflow_runner.get_run(self.graph_id))
        self.second = self._service("b")
        self.assertIsNone(self.second.workflow_runner.get_run(self.graph_id))

    def _service(self, name: str) -> RuntimeService:
        service = RuntimeService(
            workflow_store_backend="sqlite",
            workflow_store_path=os.path.join(self._tmp.name, f"{name}.sqlite3"),
        )
        self.addCleanup(service.close)
        return service

    def _payload(self, **extra) -> dict:
        return {"graph_id": self.graph_id, "event_type": "approved",
                "resume_payload": {"by": "ops"}, **extra}

    def test_resume_with_a_payload(self):
        result = self.first.workflow_resume(self._payload())
        self.assertTrue(result["ok"], result)
        self.assertEqual("completed", self.first.workflow_runner.get_run(self.graph_id).status)

    def test_replay(self):
        result = self.first.workflow_replay(self._payload())
        self.assertTrue(result["ok"], result)
        self.assertEqual("completed", self.first.workflow_runner.get_run(self.graph_id).status)


if __name__ == "__main__":
    unittest.main()
