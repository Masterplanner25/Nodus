"""Closed-issue test for #1043: a refused workflow was left in the store as `running`.

`WorkflowFrameworkRunner` marks a run `running` and then records its outcome
from what `run_task_graph` *returns*. If it raised, the record stayed `running`,
with no error and no claim, and `cleanup` removes terminal runs only, so it
stayed that way for good. The refusal of an unhonoured `worker:` (#798, since
6.0.0) raises before any step runs, so every such program left one behind. The
cycle check beside it returns an error value, and its run was recorded `failed`.

The fix is on the runner, not the refusal: any raise out of the graph, on the
start path or the resume path, records the run `failed` with the error, then
propagates unchanged.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus.tooling import runner as tooling_runner  # noqa: E402
from nodus_lang_workflow import runner as runner_module  # noqa: E402
from nodus_lang_workflow.models import (  # noqa: E402
    RUN_STATUS_CANCELLED,
    RUN_STATUS_FAILED,
    RUN_STATUS_WAITING,
)
from nodus_lang_workflow.runner import (  # noqa: E402
    get_default_workflow_runner,
    reset_default_workflow_runner,
)

WORKER = 'workflow w {\n    step a with { worker: "gpu" } { return 1i }\n}\nrun_workflow(w)\n'
CYCLE = (
    "workflow w {\n    step a after b { return 1i }\n    step b after a { return 2i }\n}\n"
    "run_workflow(w)\n"
)
PARK = (
    'workflow w {\n    step park { return workflow_wait("go") }\n'
    '    step done after park { return "done" }\n}\n'
    'fn main() {\n    print(run_workflow(w)["graph_id"])\n}\n'
)


class _Case(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory(prefix="nodus1043-", ignore_cleanup_errors=True)
        os.chdir(self._tmp.name)
        reset_default_workflow_runner()
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(os.chdir, self._cwd)
        self.addCleanup(reset_default_workflow_runner)

    def run_nd(self, source, name="w.nd"):
        result, vm = tooling_runner.run_source(source, filename=name, timeout_ms=20000)
        return result, vm

    def only_run(self):
        runs = get_default_workflow_runner().store.list_runs()
        self.assertEqual(len(runs), 1, [r.status for r in runs])
        return runs[0]


class ARefusedRunIsRecordedFailed(_Case):
    # closes: #1043
    def test_an_unhonoured_worker_leaves_a_failed_run_not_a_running_one(self):
        result, _ = self.run_nd(WORKER)
        self.assertFalse(result.get("ok"))
        self.assertEqual((result.get("error") or {}).get("kind"), "workflow_error")
        record = self.only_run()
        self.assertEqual(record.status, RUN_STATUS_FAILED)  # was "running"
        self.assertIn("worker 'gpu'", record.last_error or "")
        self.assertIsNone(record.claim)

    def test_the_cycle_refusal_beside_it_is_still_recorded_failed(self):
        """The control: the sibling refusal that already worked."""
        self.run_nd(CYCLE)
        record = self.only_run()
        self.assertEqual(record.status, RUN_STATUS_FAILED)
        self.assertIn("Dependency cycle", record.last_error or "")


class ARaiseOnEitherPathIsRecorded(_Case):
    def _boom(self, *args, **kwargs):
        raise RuntimeError("graph blew up")

    def test_a_raise_on_the_start_path_is_recorded_and_propagates(self):
        with mock.patch.object(runner_module, "run_task_graph", self._boom):
            result, _ = self.run_nd(
                'workflow w {\n    step a { return 1i }\n}\nrun_workflow(w)\n'
            )
        self.assertFalse(result.get("ok"))
        record = self.only_run()
        self.assertEqual(record.status, RUN_STATUS_FAILED)
        self.assertEqual(record.last_error, "graph blew up")

    # closes: #1043
    def test_a_raise_on_the_resume_path_is_recorded(self):
        result, vm = self.run_nd(PARK)
        self.assertTrue(result.get("ok"), result.get("error"))
        runner = get_default_workflow_runner()
        self.assertEqual(self.only_run().status, RUN_STATUS_WAITING)
        with mock.patch.object(runner_module, "run_task_graph", self._boom):
            try:
                runner.deliver_event(lambda record: vm, "go", payload={})
            except RuntimeError:
                pass  # propagating is fine; what matters is what the store says
        record = self.only_run()
        self.assertEqual(record.status, RUN_STATUS_FAILED)  # was "running"
        self.assertEqual(record.last_error, "graph blew up")

    def test_a_run_cancelled_while_it_raised_stays_cancelled(self):
        """Only a run still `running` is settled: a cancel is the operator's fact."""
        def cancel_then_raise(vm, graph, **kwargs):
            store = get_default_workflow_runner().store
            record = store.get_run(graph.graph_id)
            record.status = RUN_STATUS_CANCELLED
            store.save_run(record)
            raise RuntimeError("stopped")

        with mock.patch.object(runner_module, "run_task_graph", cancel_then_raise):
            self.run_nd('workflow w {\n    step a { return 1i }\n}\nrun_workflow(w)\n')
        self.assertEqual(self.only_run().status, RUN_STATUS_CANCELLED)


if __name__ == "__main__":
    unittest.main()
