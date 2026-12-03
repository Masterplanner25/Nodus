"""A suspension in a module call from top level gives its own refusal (#1112).

`sleep`, `recv` and `yield` outside a coroutine refuse with a message saying
what to do ("sleep(ms) outside coroutine -- wrap your code in spawn(...)").
Reached through a module call from top-level code -- `async.sleep(1)`, a user
module's `recv`, a callback passed to `col.map` -- they instead failed with the
internal "Task yielded during graph execution": the call runs in a temporary
coroutine, which the suspension tried to suspend. #1086 fixed the same for the
auto-run `main()`.

`VM.run_closure_for(asker, ...)` decides it once: the temporary coroutine stands
in for top level exactly when the asking code was outside a coroutine. The
module call, the closure proxy and the foreign-closure fallback all use it, and
so do the builtins that call back into Nodus: the iterator protocol, tool
handlers, `std:retry` and `std:circuit_breaker`.
"""

import inspect
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.builtins import circuit_breaker_module, retry_module, tool_module  # noqa: E402
from nodus.runtime import module as module_runtime  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.vm import types as vm_types  # noqa: E402
from nodus.vm import vm as vm_module  # noqa: E402

LIB = """
export fn take(c) { return recv(c) }
export fn produce() { yield 1 }
export fn call_first(fs) { return fs[0]() }
"""

INTERNAL = "Task yielded during graph execution"


def _run(main: str, compiled: bool) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "lib.nd"), "w", encoding="utf-8") as fh:
            fh.write(LIB)
        path = os.path.join(tmp, "main.nd")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(main)
        return NodusRuntime(timeout_ms=None, compile_functions=compiled).run_file(path)


# closes: #1112
class TopLevelModuleCallsRefuseClearly(unittest.TestCase):
    CASES = {
        "std:async.sleep": ('import "std:async" as a\na.sleep(1)\n', "sleep(ms) outside coroutine"),
        "a module's recv": ('import "./lib.nd" as lib\nlib.take(channel())\n', "recv(channel) outside coroutine"),
        "a module's yield": ('import "./lib.nd" as lib\nlib.produce()\n', "yield outside coroutine"),
        "a callback": ('import "std:collections" as col\ncol.map([1], fn(x) { sleep(1) })\n',
                       "sleep(ms) outside coroutine"),
        # Nested in a list, the closure is not proxied: the foreign-closure route.
        "a callback in a list": ('import "./lib.nd" as lib\nlib.call_first([fn() { sleep(1) }])\n',
                                 "sleep(ms) outside coroutine"),
        "auto-run main": ('import "std:async" as a\nfn main() {\n    a.sleep(1)\n}\n', "sleep(ms) outside coroutine"),
        # Builtin callbacks: the same question through run_closure on the VM itself.
        "an iterator's __next__": ('let it = {__next__: fn(r) {\n    sleep(1)\n    return nil\n}}\n'
                                   'for x in it {\n    print(x)\n}\n', "sleep(ms) outside coroutine"),
        "a tool handler": ('import "std:tool" as tool\ntool.register({"name": "a.b", "description": "d", '
                           '"handler": fn(args) {\n    sleep(1)\n    return 1\n}})\nprint(tool.invoke("a.b", {}))\n',
                           "sleep(ms) outside coroutine"),
    }

    def test_each_route_gives_its_own_refusal(self):
        for name, (source, expected) in self.CASES.items():
            for compiled in (False, True):
                with self.subTest(name, compiled=compiled):
                    result = _run(source, compiled)
                    self.assertFalse(result["ok"])
                    message = result["error"]["message"]
                    self.assertIn(expected, message)
                    self.assertNotIn(INTERNAL, message)

    def test_inside_a_coroutine_it_still_suspends(self):
        source = ('import "std:async" as a\nimport "./lib.nd" as lib\n'
                  'spawn(fn() {\n    a.sleep(5)\n    print("slept")\n})\n'
                  'let c = channel()\nspawn(fn() { print(lib.take(c)) })\n'
                  'spawn(fn() { send(c, "got") })\nrun_loop()\n')
        for compiled in (False, True):
            with self.subTest(compiled=compiled):
                result = _run(source, compiled)
                self.assertTrue(result["ok"], result.get("error"))
                self.assertEqual(sorted(result["stdout"].split()), ["got", "slept"])

    def test_the_three_routes_ask_one_question(self):
        # The behavioural cases go red without the fix; this names the routes.
        sources = {
            "ModuleFunction call": inspect.getsource(module_runtime.NodusModule.invoke_function),
            "closure proxy": inspect.getsource(vm_types._ClosureProxy.__call__),
            "foreign closure fallback": inspect.getsource(vm_module.VM._op_call_value),
            "iterator protocol": inspect.getsource(vm_module.VM._make_record_iterator)
            + inspect.getsource(vm_module.VM._op_get_iter),
            "tool handler": inspect.getsource(tool_module),
            "std:retry": inspect.getsource(retry_module),
            "std:circuit_breaker": inspect.getsource(circuit_breaker_module),
        }
        for name, source in sources.items():
            with self.subTest(name):
                self.assertIn("run_closure_for(", source)
                self.assertNotIn(".run_closure(", source.replace("def run_closure(", ""))


if __name__ == "__main__":
    unittest.main()
