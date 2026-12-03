"""A refused resume, replay or goal resume is a failed result (#1110).

The workflow runner answers a refused call (a run that does not exist, a
checkpoint that is not there, a payload that fails its schema) by returning
`{"ok": false, "error": ...}`. `tooling.runner` wrapped that in a success
result, so the caller saw an outer `ok: true` with the refusal nested in
`result`: the `nodus serve` endpoints and every embedder of the module read a
refused resume as one that worked. Only the CLI looked inside (#920).

The runner now decides it, once: the outer `ok` is false, the error is a
`workflow_error` carrying the refusal's message, and the answer stays under
`result`.
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.cli import cli as nodus_cli  # noqa: E402
from nodus.cli.cli import main  # noqa: E402
from nodus.services.server import RuntimeService  # noqa: E402
from nodus.tooling import runner  # noqa: E402

WAITING = """
workflow w {
    step a { return 1i }
    step gate after a {
        return workflow_wait("approval.granted", "req-1110", {kind: "approval"})
    }
}
let r = run_workflow(w)
print(r["graph_id"])
"""


def _assert_refused(case: unittest.TestCase, result: dict, message: str) -> None:
    case.assertFalse(result["ok"], result)
    case.assertEqual(result["error"]["kind"], "workflow_error")
    case.assertIn(message, result["error"]["message"])
    # The runner's answer is kept for a caller printing the report.
    case.assertEqual(result["result"]["ok"], False)
    case.assertIn(message, result["result"]["error"])


# closes: #1110
class ARefusalIsAFailedResult(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._ctx = nodus_cli._project_root_context(self._tmp.name)
        self._ctx.__enter__()

    def tearDown(self):
        self._ctx.__exit__(None, None, None)
        self._tmp.cleanup()

    def _waiting_run(self) -> str:
        result, _vm = runner.run_source(WAITING, filename=os.path.join(self._tmp.name, "w.nd"))
        self.assertTrue(result["ok"], result)
        return result["stdout"].strip().splitlines()[-1]

    def test_a_missing_checkpoint(self):
        graph_id = self._waiting_run()
        result, _vm = runner.resume_workflow(graph_id, "no_such_checkpoint")
        # A waiting run refuses a checkpoint-only resume, naming the checkpoint.
        _assert_refused(self, result, "no_such_checkpoint")

    def test_a_mismatched_event(self):
        graph_id = self._waiting_run()
        result, _vm = runner.resume_workflow(
            graph_id, resume_payload={}, event_type="approval.denied", correlation_key="req-1110")
        _assert_refused(self, result, "mismatch")

    def test_a_missing_run_on_every_door(self):
        for name, call in (
            ("resume", lambda: runner.resume_workflow("g_missing1110")),
            ("replay", lambda: runner.replay_workflow("g_missing1110")),
            ("goal resume", lambda: runner.resume_goal("g_missing1110")),
        ):
            with self.subTest(name):
                result, _vm = call()
                _assert_refused(self, result, "not found")
        # Found while fixing it: the graph resume wrapped its answer the same way.
        result, _vm = runner.resume_graph("g_missing1110")
        _assert_refused(self, result, "Unknown graph")

    def test_an_accepted_resume_is_still_ok(self):
        graph_id = self._waiting_run()
        result, _vm = runner.resume_workflow(
            graph_id, resume_payload={}, event_type="approval.granted", correlation_key="req-1110")
        self.assertTrue(result["ok"], result)
        self.assertNotEqual(result["result"].get("ok"), False)

    def test_the_server_endpoints_say_so(self):
        svc = RuntimeService()
        try:
            for name, call in (
                ("/workflow/resume", lambda: svc.workflow_resume({"graph_id": "g_missing1110"})),
                ("/workflow/replay", lambda: svc.workflow_replay({"graph_id": "g_missing1110"})),
                ("/goal/resume", lambda: svc.goal_resume({"graph_id": "g_missing1110"})),
            ):
                with self.subTest(name):
                    _assert_refused(self, call(), "not found")
            with self.subTest("/graph/resume"):
                _assert_refused(self, svc.graph_resume({"graph_id": "g_missing1110"}), "Unknown graph")
        finally:
            svc.close()

    def test_the_cli_still_prints_the_answer_and_exits_1(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(["nodus", "workflow", "resume", "g_missing1110"])
        self.assertEqual(code, 1)
        self.assertIn('"ok": false', out.getvalue())
        self.assertIn("not found", out.getvalue())


if __name__ == "__main__":
    unittest.main()
