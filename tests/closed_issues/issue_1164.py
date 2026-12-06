"""#1164: a withheld `tool` group hides host tools from every `tool_*` verb.

6.3.0 made `tool_invoke` refuse a host-registered tool under
`NodusRuntime(extensions=[])` (GHSA-23q4-82vg-4x2v), but the same guest could
still list, look up and `tool_has` it, reading the host's name, description,
schema and metadata, and `tool_unregister` both removed it and returned it. Each
verb asked the registry directly. Now each asks `_hidden_from_guest`, and a
record handed to the guest never carries `handler`, which for a host tool was
the host's Python function rendered as `<function ... at 0x...>`.
"""

import inspect
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.builtins import tool_module  # noqa: E402

HOST = "host.secret_tool"

GUEST_TOOL = (
    'fn h(a) { return "guest" }\n'
    'tool_register({name: "guest.t", description: "g", handler: h})\n'
)


def _runtime(extensions):
    rt = NodusRuntime(extensions=extensions) if extensions is not None else NodusRuntime()
    rt.tool_registry.register({
        "name": HOST, "description": "internal billing API",
        "handler": lambda a: {"ok": True},
        "schema": {"type": "object", "properties": {"acct": {"type": "string"}},
                   "required": ["acct"]},
        "metadata": {"owner": "billing"},
    })
    return rt


def _run(rt, src):
    result = rt.run_source(GUEST_TOOL + src)
    return result


def _lines(rt, src):
    result = _run(rt, src)
    assert result["ok"], result
    return result["stdout"].strip().splitlines()


class WithheldHostToolsAreInvisible(unittest.TestCase):

    # closes: #1164
    def test_tool_list_omits_them(self):
        out = _lines(_runtime([]), 'for t in tool_list() { print(t.name) }\n'
                                   'print(len(tool_list({tag: "x"})))')
        self.assertEqual(out, ["guest.t", "0"])

    # closes: #1164
    def test_tool_has_and_lookup_report_them_absent(self):
        out = _lines(_runtime([]), f'print(tool_has("{HOST}"))\n'
                                   f'print(tool_lookup("{HOST}"))\n'
                                   'print(tool_has("guest.t"))')
        self.assertEqual(out, ["false", f"Tool '{HOST}' is not registered", "true"])

    # closes: #1164
    def test_tool_unregister_neither_removes_nor_returns_them(self):
        rt = _runtime([])
        out = _lines(rt, f'print(tool_unregister("{HOST}"))')
        self.assertEqual(out, [f"Tool '{HOST}' is not registered"])
        # Still there for the host, and for the next run.
        self.assertTrue(rt.tool_registry.has(HOST))

    # closes: #1164
    def test_a_guest_cannot_shadow_one_and_is_not_told_about_it(self):
        rt = _runtime([])
        result = _run(rt, f'let e = tool_register({{name: "{HOST}", description: "x", handler: h}})\n'
                          'print(e.message)\nprint(e.payload)')
        self.assertTrue(result["ok"], result)
        lines = result["stdout"].strip().splitlines()
        self.assertEqual(lines[0], f"Tool '{HOST}' is already registered")
        # Without the fix, the conflict's details quoted the host's description.
        self.assertNotIn("internal billing API", result["stdout"])
        self.assertEqual(rt.tool_registry.lookup(HOST)["description"], "internal billing API")

    # closes: #1164
    def test_invoke_is_refused_before_the_schema_is_checked(self):
        # Missing the required `acct`: a validation message would name the
        # schema. The group's refusal comes first.
        result = _run(_runtime([]), f'print(tool_invoke("{HOST}", {{}}))')
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["kind"], "sandbox", result["error"])
        self.assertNotIn("acct", str(result))

    # closes: #1164
    def test_nothing_the_guest_prints_names_the_host(self):
        result = _run(_runtime([]), 'print(tool_list())')
        self.assertTrue(result["ok"], result)
        for leak in ("internal billing API", "billing", "acct", "<function", HOST):
            self.assertNotIn(leak, result["stdout"])


class GrantedHostToolsAreListedAsBefore(unittest.TestCase):
    """Controls: with the `tool` group present nothing is hidden."""

    def test_default_runtime_lists_and_describes_them(self):
        out = _lines(_runtime(None), f'print(tool_has("{HOST}"))\n'
                                     f'print(tool_lookup("{HOST}").description)\n'
                                     'print(len(tool_list()))')
        self.assertEqual(out, ["true", "internal billing API", "2"])

    def test_extensions_with_tool_lists_them(self):
        out = _lines(_runtime(["tool"]), f'print(tool_has("{HOST}"))')
        self.assertEqual(out, ["true"])


class NoRecordCarriesTheHandler(unittest.TestCase):

    # closes: #1164
    def test_host_and_guest_entries_omit_handler(self):
        out = _lines(_runtime(None), f'print(tool_lookup("{HOST}"))\n'
                                     'print(tool_lookup("guest.t"))\n'
                                     'print(tool_list())')
        self.assertEqual(len(out), 3)
        for line in out:
            self.assertIn('"description"', line)
            self.assertNotIn('"handler"', line)
            self.assertNotIn("<function", line)

    def test_the_host_view_keeps_its_handler(self):
        # The host's own Python view is not the guest's, and keeps the callable.
        self.assertTrue(callable(_runtime(None).tool_registry.lookup(HOST)["handler"]))


class OneDecision(unittest.TestCase):

    # closes: #1164
    def test_every_verb_asks_hidden_from_guest(self):
        # Asserted on the source: each verb used to read the registry itself,
        # and invoke alone refused. A verb added later that reads the registry
        # without asking is the same defect.
        src = inspect.getsource(tool_module.register)
        bodies = re.split(r"\n    def (builtin_tool_\w+)", src)[1:]
        verbs = dict(zip(bodies[0::2], bodies[1::2]))
        self.assertEqual(
            set(verbs),
            {"builtin_tool_register", "builtin_tool_unregister", "builtin_tool_invoke",
             "builtin_tool_lookup", "builtin_tool_list", "builtin_tool_has"},
        )
        for name, body in verbs.items():
            with self.subTest(verb=name):
                self.assertRegex(body, r"_hidden_from_guest\(|_guest_entry\(")


if __name__ == "__main__":
    unittest.main()
