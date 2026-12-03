"""Closed-issue test for #1050: a dynamic function in a module never ran compiled.

Compile-to-Python runs a dynamic function (one that can reach a `CALL_VALUE`
or `CALL_METHOD`) compiled only where nothing can suspend. That was "outside
any coroutine", and a module call, a builtin's callback and a graph task all
run inside the temporary coroutine `VM.run_closure` makes. So every library
function taking a callback or calling another module stayed interpreted when
called from another module: 10× slower for a loop with one callback at the
end.

Nothing suspends in that coroutine either: `run_closure` turns a `yield` into
the error "Task yielded during graph execution". So a dynamic function may run
compiled there, provided a suspension it meets ends the same way: the same
error, at the same place, with the same stack, and out of reach of a `try` in
the same call, which never sees a `yield`.

Held three ways: the function compiles and gives the interpreter's results;
a suspension under it gives the interpreter's error, through compiled code;
and a coroutine the scheduler runs still keeps it interpreted.

#1112: from top-level code, the temporary coroutine now stands in for top
level, so a suspension there is the ordinary "outside coroutine" refusal, which
a `try` catches as at top level. The temporary-coroutine error is still what a
module call made *inside* a scheduled coroutine meets when it does not run in
that coroutine's loop -- here, a module function called through a variable --
so the suspension tests drive it from there.
"""
import ast
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus.runtime.coroutine import Coroutine  # noqa: E402
from nodus.tooling.runner import run_source  # noqa: E402
from nodus.vm import pycompile  # noqa: E402

LIB = """export fn work(n, f) {
    let i = 0i
    let total = 0i
    while (i < n) {
        total = total + i % 7i
        i = i + 1i
    }
    return total + f()
}
fn apply(g, n) {
    let i = 0i
    let out = 0i
    while (i < n) {
        out = out + len(str(i))
        i = i + 1i
    }
    return out + g()
}
export fn suspends() {
    let g = fn() {
        sleep(5)
        return 1i
    }
    return apply(g, 3i)
}
export fn suspends_inside_try() {
    let g = fn() {
        sleep(5)
        return 1i
    }
    try {
        return apply(g, 3i)
    } catch e {
        return "caught in the same call: " + str(e)
    }
}
"""


class DynamicFunctionsInModuleCalls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        (self.dir / "lib.nd").write_text(LIB, encoding="utf-8")

    def run_program(self, body: str, *, compiled: bool):
        main = self.dir / "main.nd"
        src = 'import "./lib.nd" as lib\n' + body
        main.write_text(src, encoding="utf-8")
        allowed_in_temporary = []
        refused = []
        real_allowed = pycompile.CompileState.allowed
        real_refuse = pycompile.refuse_suspension

        def allowed(state, vm, chunk, name):
            ok = real_allowed(state, vm, chunk, name)
            co = vm.current_coroutine
            if ok and name in chunk.dynamic and co is not None and co.temporary:
                allowed_in_temporary.append(name)
            return ok

        def refuse(vm, status, internal):
            refused.append(status)
            return real_refuse(vm, status, internal)

        with mock.patch.dict(os.environ, {"NODUS_COMPILE_FUNCTIONS": "always" if compiled else "0"}), \
                mock.patch.object(pycompile.CompileState, "allowed", allowed), \
                mock.patch.object(pycompile, "refuse_suspension", refuse):
            result, vm = run_source(src, filename=str(main), max_steps=None, timeout_ms=None,
                                    compile_functions=compiled)
        error = result.get("error") or {}
        observed = {
            "ok": result.get("ok"),
            "stdout": result.get("stdout"),
            "kind": error.get("type") or error.get("kind"),
            "message": error.get("message"),
            "line": error.get("line"),
            "stack": (result.get("errors") or [{}])[0].get("stack"),
            "spawned": [e.get("message") for e in result.get("spawned_errors") or []],
        }
        return observed, set(allowed_in_temporary), refused

    def assert_same(self, body: str):
        plain, _, _ = self.run_program(body, compiled=False)
        fast, allowed, refused = self.run_program(body, compiled=True)
        self.assertEqual(fast, plain)
        return fast, allowed, refused

    # closes: #1050
    def test_a_function_taking_a_callback_runs_compiled_from_another_module(self):
        fast, allowed, _ = self.assert_same("print(lib.work(3000i, fn() { return 1i }))\n")
        self.assertEqual(fast["stdout"], "8995\n")
        self.assertIn("work", allowed)

    @staticmethod
    def in_a_coroutine(call: str, *, catch: bool = False) -> str:
        """`call` made inside a scheduled coroutine, through a variable, so the
        module call takes the child VM's temporary coroutine (#1112)."""
        body = f"let f = lib.{call}\n    print(f())"
        if catch:
            body = (f"try {{\n        let f = lib.{call}\n        print(f())\n    }} catch e {{\n"
                    f"        print(\"caught by the caller: \" + str(e))\n    }}")
        return f"spawn(fn() {{\n    {body}\n}})\nrun_loop()\n"

    def test_a_suspension_under_it_is_the_interpreters_error(self):
        fast, allowed, refused = self.assert_same(self.in_a_coroutine("suspends"))
        self.assertEqual(fast["spawned"], ["Task yielded during graph execution"])
        self.assertIn("apply", allowed)
        self.assertTrue(refused, "the suspension never reached compiled code")

    def test_a_try_in_the_same_call_does_not_catch_it(self):
        fast, _, refused = self.assert_same(self.in_a_coroutine("suspends_inside_try"))
        self.assertEqual(fast["spawned"], ["Task yielded during graph execution"])
        self.assertNotIn("caught in the same call", fast["stdout"] or "")
        self.assertTrue(refused)

    def test_a_try_one_module_call_up_does_catch_it(self):
        fast, _, _ = self.assert_same(self.in_a_coroutine("suspends", catch=True))
        self.assertIn("caught by the caller: Task yielded during graph execution", fast["stdout"])

    def test_from_top_level_it_is_the_outside_coroutine_refusal(self):
        # #1112: a module call from top level stands in for top level.
        fast, _, _ = self.assert_same("print(lib.suspends())\n")
        self.assertFalse(fast["ok"])
        self.assertIn("sleep(ms) outside coroutine", fast["message"])
        fast, _, _ = self.assert_same("print(lib.suspends_inside_try())\n")
        self.assertIn("caught in the same call: sleep(ms) outside coroutine", fast["stdout"])


class WhereADynamicFunctionMayRun(unittest.TestCase):
    def test_outside_a_coroutine_and_in_a_temporary_one_only(self):
        class FakeVM:
            current_coroutine = None
        vm = FakeVM()
        self.assertTrue(pycompile.dynamic_may_run(vm))
        temporary = Coroutine(closure=None)
        temporary.temporary = True
        vm.current_coroutine = temporary
        self.assertTrue(pycompile.dynamic_may_run(vm))
        vm.current_coroutine = Coroutine(closure=None)  # one the scheduler runs
        self.assertFalse(pycompile.dynamic_may_run(vm))

    def test_the_rule_is_written_once(self):
        """The generated code and `allowed` both ask `dynamic_may_run`; no other
        place in the module reads `current_coroutine` to decide it."""
        source = pathlib.Path(pycompile.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        readers = set()
        for fn in ast.walk(tree):
            if isinstance(fn, ast.FunctionDef):
                for node in ast.walk(fn):
                    if isinstance(node, ast.Attribute) and node.attr == "current_coroutine":
                        readers.add(fn.name)
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                            and "current_coroutine" in node.value:
                        readers.add(fn.name + " (generated code)")
        self.assertEqual(readers, {"dynamic_may_run", "refuse_suspension"})


if __name__ == "__main__":
    unittest.main()
