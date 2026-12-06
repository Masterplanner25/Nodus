"""#1160: a schema's `"integer"` accepts a whole number written in Nodus.

Every Nodus number literal is a float (`21` is `21.0`; `21i` is the int), and a
whole-number float reaches a Python host as an `int` (F31). The tool checker
(`schema_contract.check_json_type`) and the syscall/extension checker
(`nodus_lang_schema.validation.validate_payload`) both tested
`isinstance(value, int)`, so `tool_invoke("t", {x: 21})` against an `"integer"`
schema was refused while the handler would have received `21`. Both now ask
`is_json_integer`, and a syscall handler receives the accepted value as an
`int`. `register_function`, which checks the converted value, was already right
and is the control.
"""

import inspect
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.runtime import schema_contract  # noqa: E402
from nodus.services.syscall_runtime import SYSCALL_REGISTRY, register_syscall  # noqa: E402
from nodus_lang_schema import validation  # noqa: E402
from nodus_lang_schema.syscalls import SyscallSpec  # noqa: E402

INT_SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]}


class TheOneAnswer(unittest.TestCase):

    # closes: #1160
    def test_what_counts_as_an_integer(self):
        for value in (0, 21, -3, 21.0, -3.0, 0.0, 1e15):
            self.assertTrue(validation.is_json_integer(value), value)
        for value in (21.5, True, False, float("nan"), float("inf"), "21", None):
            self.assertFalse(validation.is_json_integer(value), value)

    # closes: #1160
    def test_both_checkers_ask_it(self):
        # Asserted on the source: each module answered the question itself, and
        # fixing one would have left the other refusing. Docstrings stripped.
        def body(fn):
            return re.sub(r'"""(.|\n)*?"""', "", inspect.getsource(fn), count=1)

        for fn in (schema_contract.check_json_type, validation.validate_payload):
            self.assertIn("is_json_integer(", body(fn), fn.__name__)
            self.assertNotRegex(body(fn), r"isinstance\([^)]*,\s*int\)", fn.__name__)


def _host_tool(rt, received):
    rt.tool_registry.register({
        "name": "h.double", "description": "d", "schema": INT_SCHEMA,
        "handler": lambda a: received.append(a["x"]) or {"v": a["x"] * 2},
    })


class ToolsAcceptAWholeNumber(unittest.TestCase):

    # closes: #1160
    def test_a_host_tool_takes_21_and_receives_an_int(self):
        received = []
        rt = NodusRuntime(timeout_ms=None)
        _host_tool(rt, received)
        result = rt.run_source('print(tool_invoke("h.double", {x: 21}))')
        self.assertIsNone(result.get("error"), result)
        self.assertIn('"v": 42', result["stdout"])
        self.assertEqual(received, [21])
        self.assertIs(type(received[0]), int)

    def test_a_fraction_is_still_refused(self):
        received = []
        rt = NodusRuntime(timeout_ms=None)
        _host_tool(rt, received)
        result = rt.run_source('print(tool_invoke("h.double", {x: 21.5}))')
        self.assertIn("must be an integer", result["stdout"])
        self.assertEqual(received, [])

    # closes: #1160
    def test_a_guest_tool_takes_21(self):
        src = "\n".join([
            "fn h(args) {",
            "    return {v: 1}",
            "}",
            'tool_register({name: "g.t", description: "d", handler: h,',
            '    schema: {type: "object", properties: {x: {type: "integer"}}, required: ["x"]}})',
            'print(tool_invoke("g.t", {x: 21}))',
            "",
        ])
        result = NodusRuntime(timeout_ms=None).run_source(src)
        self.assertIsNone(result.get("error"), result)
        self.assertNotIn("must be an integer", result["stdout"])
        self.assertIn('"v": 1', result["stdout"])


class SyscallsAcceptAWholeNumber(unittest.TestCase):
    """A map payload (`{"n": 21}`): `call_syscall` drops a record literal to
    `{}`, a separate defect, so a record cannot carry the value here."""

    NAME = "sys.v1.probe1160.n"

    def setUp(self):
        self.received = []
        register_syscall(
            SyscallSpec(name="probe1160.n", version="v1", capability="memory.read",
                        description="test-only", input_schema={"n": "int"}),
            lambda payload, vm=None: self.received.append(payload["n"]) or {"ok": True},
        )
        self.addCleanup(SYSCALL_REGISTRY.pop, self.NAME, None)

    def _call(self, literal):
        return NodusRuntime(timeout_ms=None).run_source(
            'print(syscall("%s", {"n": %s}))' % (self.NAME, literal))

    # closes: #1160
    def test_a_syscall_takes_21_and_its_handler_receives_an_int(self):
        result = self._call("21")
        self.assertIn('"status": "ok"', result["stdout"], result)
        self.assertEqual(self.received, [21])
        self.assertIs(type(self.received[0]), int)

    def test_an_int_literal_is_unchanged(self):
        self._call("21i")
        self.assertEqual(self.received, [21])

    def test_a_fraction_is_still_refused(self):
        result = self._call("21.5")
        self.assertIn("expected type 'integer', got 'float'", result["stdout"])
        self.assertEqual(self.received, [])


class HostFunctionsWereAlreadyRight(unittest.TestCase):

    def test_register_function_takes_21(self):
        # The control: it checks the converted host value, which is an int.
        rt = NodusRuntime(timeout_ms=None)
        rt.register_function("dbl", lambda x: x * 2, arity=1, schema={"x": "int"})
        result = rt.run_source("print(dbl(21))")
        self.assertIsNone(result.get("error"), result)
        self.assertIn("42", result["stdout"])


if __name__ == "__main__":
    unittest.main()
