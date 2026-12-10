"""#1199: under `nodus serve`, a workflow step that suspended always failed.

The service gives every VM a worker dispatcher, and the graph runner sent every
step through it, worker or no worker: on a thread, through `run_closure`, where
there is no coroutine to suspend. `Task yielded during graph execution`.
"""

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus.orchestration.task_graph import set_default_dispatcher  # noqa: E402
from nodus.services.server import RuntimeService  # noqa: E402
from nodus_lang_workflow.runner import reset_default_workflow_runner  # noqa: E402

SUSPENDS = {
    "sleep": "sleep(5i)",
    "yield": "yield 1i",
    "recv": 'let ch = channel()\n spawn(coroutine(fn() { send(ch, 1i) }))\n let v = recv(ch)',
    "nested": "let r = run_graph([task(fn() { sleep(5i)\n return 1i }, [])])",
}


class _Case(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict("os.environ", {"NODUS_RUN_STATE_ROOT": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        reset_default_workflow_runner()
        self.addCleanup(reset_default_workflow_runner)
        self.addCleanup(set_default_dispatcher, None)
        self.service = RuntimeService(timeout_ms=60_000)
        self.addCleanup(self.service.close)

    def run_workflow(self, code, **more):
        return self.service.workflow_run({"code": code, "workflow": "w", **more})

    def worker(self, *capabilities):
        """A worker, as `nodus worker` is: it polls, and says to run each job."""
        workers = self.service.workers
        name = workers.register(list(capabilities))
        stop = threading.Event()

        def poll():
            while not stop.is_set():
                job = workers.poll(name)
                if job.get("job_id"):
                    workers.result(name, job["job_id"], "execute")
                else:
                    time.sleep(0.005)

        thread = threading.Thread(target=poll, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(stop.set)

    def steps(self, reply):
        self.assertTrue(reply["ok"], reply["error"])
        self.assertEqual(reply["result"]["failed"], [], reply["result"].get("error"))
        return reply["result"]["steps"]


class SuspendingStepTests(_Case):

    # closes: #1199
    def test_on_a_run(self):
        for name, body in SUSPENDS.items():
            with self.subTest(name):
                reply = self.run_workflow(f"workflow w {{ step a {{ {body}\n return 7i }} }}")
                self.assertEqual(self.steps(reply), {"a": 7})

    # closes: #1199
    def test_on_a_resume(self):
        for name, body in SUSPENDS.items():
            with self.subTest(name):
                run = self.run_workflow(
                    'workflow w { step a { return workflow_wait("go", "x", {}) }\n'
                    f"step b after a {{ {body}\n return 7i }} }}")
                reply = self.service.workflow_resume({"graph_id": run["graph_id"], "resume_payload": {}})
                self.assertEqual(self.steps(reply)["b"], 7)

    # closes: #1199
    def test_on_a_goal(self):
        reply = self.service.goal_run({"code": "goal g { step a { sleep(5i)\n return 7i } }", "goal": "g"})
        self.assertEqual(self.steps(reply), {"a": 7})

    # closes: #1199
    def test_on_a_worker(self):
        self.worker("gpu")
        for name in ("sleep", "yield", "recv"):
            for options in ("", 'with { worker: "gpu" }'):
                with self.subTest(name, options=options):
                    reply = self.run_workflow(
                        f"workflow w {{ step a {options} {{ {SUSPENDS[name]}\n return 7i }} }}")
                    self.assertEqual(self.steps(reply), {"a": 7})

    def test_a_step_that_fails_on_a_worker_still_fails(self):
        self.worker()
        reply = self.run_workflow('workflow w { step a { sleep(5i)\n throw "boom" } step b after a { return 1i } }')
        self.assertFalse(reply["ok"])
        self.assertIn("boom", reply["error"]["message"])

    def test_a_step_that_can_never_wake_is_an_error_on_a_worker(self):
        self.worker()
        reply = self.run_workflow("workflow w { step a { return recv(channel()) } }")
        self.assertFalse(reply["ok"], reply)

    def test_a_step_past_the_budget_still_ends_the_run(self):
        for worker in (False, True):      # #862
            with self.subTest(worker=worker):
                if worker:
                    self.worker()
                reply = self.run_workflow("workflow w { step a { sleep(1i)\n while (true) { } } }", timeout_ms=300)
                self.assertFalse(reply["ok"])
                self.assertRegex(reply["error"]["message"], "timed out|step limit")


class WorkerStepTests(_Case):

    def test_a_resumed_run_still_has_its_workers(self):
        self.worker("gpu")
        run = self.run_workflow(
            'workflow w { step a { return workflow_wait("go", "x", {}) }\n'
            'step b after a with { worker: "gpu" } { return 7i } }')
        self.service.last_vm = None      # as after a restart
        reply = self.service.workflow_resume({"graph_id": run["graph_id"], "resume_payload": {}})
        self.assertEqual(self.steps(reply)["b"], 7)

    def test_a_step_naming_a_worker_nobody_is_still_fails(self):
        reply = self.run_workflow('workflow w { step a with { worker: "gpu", worker_timeout_ms: 50i } { return 7i } }')
        self.assertFalse(reply["ok"], reply)


if __name__ == "__main__":
    unittest.main()
