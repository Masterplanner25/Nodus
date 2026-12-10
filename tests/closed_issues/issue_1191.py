"""#1191: code from an imported file ran as the wrong function inside a workflow.

A closure is an address, and the address means nothing without the file's code
it was compiled into. `spawn()` records which VM and which code a coroutine runs
on. Two other places that start one did not:

- the graph runner, for a step's coroutine: a step from an imported file ran the
  entry file's instructions at its own address, which usually ended at once;
- `tool.register`, which recorded the *entry* file's code as every handler's: a
  handler from an imported file, invoked from a step, ran whatever function the
  entry file had at that address. `tool.invoke` reached `tool.unregister`.

Both reported success.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402

SRC = Path(__file__).parents[2] / "src"


def run_cli(args, *, cwd):
    return subprocess.run(
        [sys.executable, "-m", "nodus", *args], cwd=cwd, capture_output=True, text=True,
        encoding="utf-8", timeout=120,
        env={**os.environ, "PYTHONPATH": str(SRC), "PYTHONIOENCODING": "utf-8"},
    )


LIB = '''import "std:tool" as tool
import "std:collections" as col
import "std:async" as async
import "lib/inner" as inner

let greeting = "hello"

fn pad_one() { return 1i }

fn pad_two() { return 2i }

fn helper(x) {
    return "\\(greeting) \\(x)"
}

workflow w {
    state seen = []
    step a {
        sleep(1i)
        seen = ["a"]
        return helper("a")
    }
    step b after a { return helper(a) }
}

goal g {
    step a { return helper("goal") }
}

fn the_workflow() { return w }

fn run_w() { return run_workflow(w) }

fn run_g() { return run_goal(g) }

fn graph_tasks() {
    let t = task(fn() { return helper("task") }, nil)
    let u = task(fn(v) { return helper(v) }, {"deps": [t]})
    return [t, u]
}

fn graph() { return run_graph(graph_tasks()) }

// A step that hands its own function to other modules, every way there is.
workflow passes {
    step direct { return col.map(["x"], fn(v) { return helper(v) })[0i] }
    step onward after direct { return inner.forward(["y"], fn(v) { return helper(v) })[0i] }
    step held after onward { return inner.call_all([fn() { return helper("z") }])[0i] }
    step kept after held { return inner.wrap(fn(v) { return helper(v) })("w") }
    step fanned after kept {
        let out = []
        async.parallel([fn() { sleep(1i)
            list_push(out, helper("p")) }, fn() { list_push(out, helper("q")) }])
        return out
    }
}

fn run_passes() { return run_workflow(passes) }

fn shout(args) { return helper(args["m"]) }

fn register() {
    return tool.register({name: "m.shout", description: "d", handler: shout, schema: {"m": "string"}})
}

fn ask(m) { return tool.invoke("m.shout", {"m": m}) }
'''

INNER = '''import "std:collections" as col

fn forward(xs, f) { return col.map(xs, f) }

fn call_all(fs) {
    let out = []
    for f in fs { list_push(out, f()) }
    return out
}

fn wrap(f) { return fn(v) { return f(v) } }
'''

# A module that imports the module, so ownership has to be found two steps away.
OUTER = '''import "lib/m" as m

fn run_w() { return m.run_w() }

fn the_workflow() { return m.the_workflow() }

fn register() { return m.register() }

fn graph() { return m.graph() }
'''

STEPS = '{"a": "hello a", "b": "hello hello a"}'


class Base(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "lib").mkdir()
        (self.root / "lib" / "m.nd").write_text(LIB, encoding="utf-8")
        (self.root / "lib" / "inner.nd").write_text(INNER, encoding="utf-8")
        (self.root / "lib" / "outer.nd").write_text(OUTER, encoding="utf-8")

    def check(self, program, expected):
        """Every way of running it, the second time included: that one is cached."""
        main = self.root / "main.nd"
        main.write_text(program, encoding="utf-8")
        for attempt in ("cold", "cached"):
            with self.subTest(door="cli", attempt=attempt):
                out = run_cli(["run", "--time-limit", "60", str(main)], cwd=self.root)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertEqual(out.stdout.strip().splitlines(), expected)
        for compiled in (True, False):
            with self.subTest(door="embedded", compile_functions=compiled):
                rt = NodusRuntime(timeout_ms=None, max_steps=None, project_root=str(self.root),
                                  compile_functions=compiled)
                result = rt.run_file(str(main))
                rt.shutdown()
                self.assertTrue(result["ok"], result["error"])
                self.assertEqual(result["stdout"].strip().splitlines(), expected)


class ImportedWorkflowTests(Base):

    # closes: #1191
    def test_run_by_the_entry_file(self):
        for imports, flow in (
            ('import "lib/m" as m', "m.w"),
            ('import { w } from "lib/m"', "w"),
            ('import { the_workflow } from "lib/m"', "the_workflow()"),
            ('import "lib/outer" as o', "o.the_workflow()"),
        ):
            with self.subTest(flow=flow):
                self.check(f'{imports}\nprint(run_workflow({flow})["steps"])\n', [STEPS])

    # closes: #1191
    def test_run_by_the_module_itself(self):
        for imports, call in (
            ('import "lib/m" as m', "m.run_w()"),
            ('import { run_w } from "lib/m"', "run_w()"),
            ('import "lib/outer" as o', "o.run_w()"),
        ):
            with self.subTest(call=call):
                self.check(f'{imports}\nlet r = {call}\nprint(r["steps"])\nprint(r["state"])\n',
                           [STEPS, '{"seen": ["a"]}'])

    # closes: #1191
    def test_run_from_inside_another_workflows_step(self):
        self.check(
            'import "lib/m" as m\n'
            'workflow mine {\n'
            '    step first { return m.run_w()["steps"] }\n'
            '    step second after first { return run_workflow(m.w)["steps"] }\n'
            '    step third after second { return "still here" }\n}\n'
            'let r = run_workflow(mine)\n'
            'print(r["steps"]["first"])\nprint(r["steps"]["second"])\nprint(r["steps"]["third"])\n',
            [STEPS, STEPS, "still here"])

    # closes: #1191
    def test_its_steps_hand_functions_to_other_modules(self):
        for call in ("m.run_passes()", "run_workflow(m.passes)"):
            with self.subTest(call=call):
                self.check(
                    f'import "lib/m" as m\nlet r = {call}\nprint(r["failed"])\nprint(r["steps"])\n',
                    ["[]", '{"direct": "hello x", "onward": "hello y", "held": "hello z", '
                           '"kept": "hello w", "fanned": ["hello q", "hello p"]}'])

    # closes: #1191
    def test_a_goal_too(self):
        self.check('import "lib/m" as m\n'
                   'print(m.run_g()["steps"])\nprint(run_goal(m.g)["steps"])\n',
                   ['{"a": "hello goal"}', '{"a": "hello goal"}'])


class ImportedGraphTests(Base):

    # closes: #1191
    def test_a_graph_a_module_builds(self):
        for call in ("m.graph()", "run_graph(m.graph_tasks())"):
            with self.subTest(call=call):
                self.check(
                    'import "lib/m" as m\n'
                    f'let r = {call}\nprint(len(keys(r["tasks"])))\nprint(r["failed"])\n'
                    'for k in keys(r["tasks"]) { print(r["tasks"][k]) }\n',
                    ["2", "[]", "hello task", "hello hello task"])

    # closes: #1191
    def test_called_after_a_workflow_has_run(self):
        # "Stack underflow", in nodus-sentinel.
        self.check(
            'import "lib/m" as m\n'
            'workflow mine { step a { return len(keys(m.graph()["tasks"])) } }\n'
            'print(run_workflow(mine)["steps"])\nprint(len(keys(m.graph()["tasks"])))\n',
            ['{"a": 2}', "2"])


class ImportedToolHandlerTests(Base):

    CALLS = (
        'print(tool.invoke("m.shout", {"m": "top"}))\n'
        'workflow mine {\n'
        '    step direct { return tool.invoke("m.shout", {"m": "step"}) }\n'
        '    step spawned after direct {\n'
        '        return wait(spawn(coroutine(fn() { return tool.invoke("m.shout", {"m": "spawned"}) })))\n'
        '    }\n}\n'
        'let r = run_workflow(mine)\n'
        'print(r["steps"]["direct"])\nprint(r["steps"]["spawned"])\n'
        'print(tool.invoke("m.shout", {"m": "after"}))\n'
    )
    SAID = ["hello top", "hello step", "hello spawned", "hello after"]

    # closes: #1191
    def test_whoever_registers_it(self):
        for imports, register in (
            ('import "lib/m" as m', "m.register()"),
            ('import { register } from "lib/m"', "register()"),
            ('import "lib/outer" as o', "o.register()"),
            ('import "lib/m" as m',
             'tool.register({name: "m.shout", description: "d", handler: m.shout, '
             'schema: {"m": "string"}})'),
        ):
            with self.subTest(register=register):
                self.check(f'{imports}\nimport "std:tool" as tool\n{register}\n' + self.CALLS,
                           self.SAID)

    # closes: #1191
    def test_invoked_by_the_module(self):
        self.check(
            'import "lib/m" as m\nm.register()\n'
            'workflow mine { step a { return m.ask("x") } }\n'
            'print(m.ask("top"))\nprint(run_workflow(mine)["steps"]["a"])\n',
            ["hello top", "hello x"])

    # closes: #1191
    def test_a_handler_from_the_entry_file_still_works(self):
        self.check(
            'import "lib/m" as m\nimport "std:tool" as tool\n'
            'let greeting = "hello"\n'
            'fn say(x) { return "\\(greeting) \\(x)" }\n'
            'fn shout(args) { return say(args["m"]) }\n'
            'tool.register({name: "m.shout", description: "d", handler: shout, schema: {"m": "string"}})\n'
            + self.CALLS + 'print(m.ask("from the module"))\n',
            self.SAID + ["hello from the module"])


if __name__ == "__main__":
    unittest.main()
