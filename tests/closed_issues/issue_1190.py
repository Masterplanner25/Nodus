"""#1190: a coroutine's failure ended whichever workflow's loop was running.

The graph runner handed the scheduler two callbacks, and the loop called them
for every coroutine it resumed, the graph's own steps or not. Anything that was
not one of *that* graph's steps made `on_error` answer True, "stop the loop":

- a coroutine a step had spawned: the steps after it never ran;
- a task a step was waiting on: the step was never resumed, so its `catch` did
  not run, and the run reported success with nothing in `failed`;
- an outer workflow's step, failing or retrying while an inner `run_graph` was
  driving the same scheduler: its failure reached nobody.

The callbacks belong to the step's coroutine now, so any loop that resumes it
reports to the graph that owns it.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.orchestration import task_graph  # noqa: E402


def _run(source):
    rt = NodusRuntime(timeout_ms=None, max_steps=None)
    try:
        return rt.run_source(source)
    finally:
        rt.shutdown()


def _lines(result):
    assert result["ok"], result["error"]
    return result["stdout"].strip().splitlines()


BOOM = 'coroutine(fn() { throw "boom" })'


class SpawnedCoroutineFailsInAStepTests(unittest.TestCase):

    # closes: #1190
    def test_the_steps_after_it_still_run(self):
        result = _run(
            'workflow w {\n'
            f'    step a {{ spawn({BOOM})\n        return 1i }}\n'
            '    step b after a { return 2i }\n'
            '}\n'
            'let r = run_workflow(w)\n'
            'print(r["failed"])\nprint(r["statuses"])\nprint(r["steps"])\n'
        )
        self.assertEqual(_lines(result), [
            "[]", '{"a": "completed", "b": "completed"}', '{"a": 1, "b": 2}'])
        # And the failure is still reported, as any unjoined one is (#1117).
        self.assertEqual([e["message"] for e in result["spawned_errors"]], ["boom"])

    # closes: #1190
    def test_a_step_waiting_on_it_can_catch_it(self):
        result = _run(
            'workflow w {\n'
            f'    step a {{ let t = spawn({BOOM})\n'
            '        try { wait(t) } catch e { return "caught \\(e.message)" }\n'
            '        return "no error" }\n'
            '}\n'
            'let r = run_workflow(w)\nprint(r["steps"]["a"])\nprint(r["statuses"])\n'
        )
        self.assertEqual(_lines(result), ["caught boom", '{"a": "completed"}'])
        self.assertNotIn("spawned_errors", result)

    # closes: #1190
    def test_uncaught_the_waiting_step_fails_and_says_so(self):
        result = _run(
            'workflow w {\n'
            f'    step a {{ wait(spawn({BOOM}))\n        return 1i }}\n'
            '    step b after a { return 2i }\n'
            '}\n'
            'let r = run_workflow(w)\n'
            'print(r["failed"])\nprint(r["error"])\nprint(r["statuses"])\n'
        )
        self.assertEqual(_lines(result), [
            '["a"]', "boom", '{"a": "failed", "b": "upstream_failed"}'])

    # closes: #1190
    def test_a_bare_graph_too(self):
        result = _run(
            'let t = task(fn() {\n'
            f'    try {{ wait(spawn({BOOM})) }} catch e {{ return "caught" }}\n'
            '    return "no error"\n}, nil)\n'
            'let r = run_graph([t])\n'
            'for k in keys(r["tasks"]) { print(r["tasks"][k]) }\n'
        )
        self.assertEqual(_lines(result), ["caught"])


class NestedGraphTests(unittest.TestCase):
    """An inner `run_graph` drives the same scheduler, so it resumes outer steps."""

    NESTED = (
        '    step nested {\n'
        '        let a = task(fn() { sleep(30i)\n            return "x" }, nil)\n'
        '        let b = task(fn() { return "y" }, {"deps": [a]})\n'
        '        return len(keys(run_graph([a, b])["tasks"]))\n'
        '    }\n'
    )

    # closes: #1190
    def test_an_outer_step_retries_meanwhile(self):
        result = _run(
            'workflow w {\n    state n = 0i\n'
            '    step flaky with { retries: 3, retry_delay_ms: 5 } {\n'
            '        n = n + 1i\n'
            '        if (n < 3i) { throw "not yet" }\n'
            '        return n\n    }\n'
            + self.NESTED +
            '    step last after flaky, nested { return "done" }\n}\n'
            'let r = run_workflow(w)\nprint(r["steps"])\n'
        )
        self.assertEqual(_lines(result), ['{"flaky": 3, "nested": 2, "last": "done"}'])

    # closes: #1190
    def test_an_outer_step_fails_meanwhile(self):
        result = _run(
            'workflow w {\n'
            '    step bad { sleep(5i)\n        throw "bad step" }\n'
            + self.NESTED +
            '    step last after bad, nested { return "done" }\n}\n'
            'let r = run_workflow(w)\n'
            'print(r["failed"])\nprint(r["error"])\nprint(r["statuses"])\n'
        )
        self.assertEqual(_lines(result), [
            '["bad"]', "bad step",
            '{"bad": "failed", "nested": "completed", "last": "upstream_failed"}'])

    # closes: #1190
    def test_an_outer_step_finishing_meanwhile_is_recorded(self):
        result = _run(
            'workflow w {\n'
            '    step slow { sleep(5i)\n        return "slow done" }\n'
            '    step after_slow after slow { return "ran" }\n'
            + self.NESTED + '}\n'
            'let r = run_workflow(w)\nprint(r["steps"])\n'
        )
        self.assertEqual(_lines(result), [
            '{"slow": "slow done", "after_slow": "ran", "nested": 2}'])

    # closes: #1190
    def test_the_inner_graph_failing_is_the_inner_graphs(self):
        result = _run(
            'workflow w {\n'
            '    step nested {\n'
            '        let t = task(fn() { throw "inner" }, nil)\n'
            '        return run_graph([t])["error"]\n    }\n'
            '    step last after nested { return nested }\n}\n'
            'let r = run_workflow(w)\nprint(r["failed"])\nprint(r["steps"])\n'
        )
        self.assertEqual(_lines(result), ["[]", '{"nested": "inner", "last": "inner"}'])


class AnAbandonedStepIsAnErrorTests(unittest.TestCase):
    """What hid this: a run with an unfinished step was reported as a success."""

    # closes: #1190
    def test_a_run_that_leaves_a_step_unfinished_says_so(self):
        # The one way to get here is a bug in the runner, so simulate one: a loop
        # that returns without having run anything.
        from nodus.runtime.scheduler import Scheduler
        real = Scheduler.run_loop
        Scheduler.run_loop = lambda self, *a, **k: None
        try:
            result = _run(
                'workflow w { step a { return 1i } }\n'
                'let r = run_workflow(w)\nprint(type(r))\nprint(r.message)\n')
        finally:
            Scheduler.run_loop = real
        self.assertEqual(_lines(result), [
            "error", "workflow 'w' ended with steps that did not finish: a"])


class TheCallbacksBelongToTheCoroutineTests(unittest.TestCase):

    # closes: #1190
    def test_the_graph_runner_gives_the_loop_no_callbacks(self):
        # A loop's callbacks are called for whatever it resumes. That is the bug.
        source = Path(task_graph.__file__).read_text(encoding="utf-8")
        self.assertNotIn("on_complete=on_complete", source)
        self.assertNotIn("on_error=on_error", source)


if __name__ == "__main__":
    unittest.main()
