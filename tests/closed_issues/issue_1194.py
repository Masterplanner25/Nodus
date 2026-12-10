"""#1194: the scheduler's time slice ran out inside code that cannot suspend.

A coroutine gets 1,000 instructions at a time, and then the VM yields. A function
run by `VM.run_closure` -- a tool's handler, a circuit breaker's call, any builtin's
callback -- runs to completion in a nested loop where a yield is an error. The slice
was left in force there, so a long enough function failed with "Task yielded during
graph execution".

#1191 exposed it: a tool's handler had run on a VM of its own, with no slice.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.runtime.scheduler import TASK_STEP_BUDGET  # noqa: E402

LONG = (
    'fn work(args) {\n'
    '    let i = 0i\n'
    f'    while (i < {TASK_STEP_BUDGET * 3}i) {{ i = i + 1i }}\n'
    '    return i\n'
    '}\n'
)
DONE = str(TASK_STEP_BUDGET * 3)

#: What runs a function to completion inside a coroutine: (setup, call).
CALLERS = {
    "a tool": (
        'import "std:tool" as tool\n' + LONG +
        'tool.register({name: "x.work", description: "d", handler: work, schema: {}})\n',
        'tool.invoke("x.work", {})'),
    "a tool builtin": (
        LONG + 'tool_register({name: "x.work", description: "d", handler: work, schema: {}})\n',
        'tool_invoke("x.work", {})'),
    "std:collections": (
        'import "std:collections" as col\n' + LONG, 'col.map([1i], work)[0i]'),
    "a closure": (LONG, 'work(nil)'),
}


def _run(source):
    results = []
    for compiled in (True, False):
        rt = NodusRuntime(timeout_ms=None, max_steps=None, compile_functions=compiled)
        result = rt.run_source(source)
        rt.shutdown()
        assert result["ok"], result["error"]
        assert "spawned_errors" not in result, result["spawned_errors"]
        results.append(result["stdout"].strip().splitlines())
    assert results[0] == results[1], results
    return results[0]


class ALongFunctionInsideACoroutineTests(unittest.TestCase):

    # closes: #1194
    def test_in_a_workflow_step(self):
        for name, (setup, call) in CALLERS.items():
            with self.subTest(name):
                self.assertEqual(_run(
                    f'{setup}workflow w {{ step a {{ return {call} }} }}\n'
                    'let r = run_workflow(w)\nprint(r["failed"])\nprint(r["steps"]["a"])\n'
                ), ["[]", DONE])

    # closes: #1194
    def test_in_a_spawned_coroutine(self):
        for name, (setup, call) in CALLERS.items():
            with self.subTest(name):
                self.assertEqual(_run(
                    f'{setup}spawn(coroutine(fn() {{ print({call}) }}))\nrun_loop()\n'), [DONE])

    # closes: #1194
    def test_through_a_circuit_breaker(self):
        try:
            import nodus_circuit_breaker  # noqa: F401
        except ImportError:
            self.skipTest("nodus-circuit-breaker is not installed")
        self.assertEqual(_run(
            'import "std:circuit_breaker" as cb\n' + LONG + 'cb.create("p", 3i, 60i)\n'
            'workflow w { step a { return cb.call("p", fn() { return work(nil) }) } }\n'
            'print(run_workflow(w)["steps"]["a"])\n'), [DONE])


class TheSliceIsPutBackTests(unittest.TestCase):

    # closes: #1194
    def test_coroutines_still_take_turns_after_one(self):
        # Two long loops that call a tool first. With the slice not restored, the
        # first one runs to its end before the second starts.
        out = _run(
            LONG + 'tool_register({name: "x.work", description: "d", handler: work, schema: {}})\n'
            'fn loop(name) { return fn() {\n'
            '    tool_invoke("x.work", {})\n'
            '    let i = 0i\n'
            f'    while (i < {TASK_STEP_BUDGET * 3}i) {{ i = i + 1i }}\n'
            '    print("\\(name) done")\n'
            '} }\n'
            'spawn(coroutine(loop("long")))\n'
            'spawn(coroutine(fn() { print("short done") }))\n'
            'run_loop()\n')
        self.assertEqual(out, ["short done", "long done"])


if __name__ == "__main__":
    unittest.main()
