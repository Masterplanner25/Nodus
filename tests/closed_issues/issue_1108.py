"""`std:tools.has` asks the registry `execute` runs from (#1108).

`std:tools` is the adapter for the runtime's own tools: `execute`, `available`
and `describe` answer from `services.tool_runtime`. `has` was added (#238) as a
copy of `std:tool.has` and called `tool_has`, which looks in the `std:tool`
registry instead. So after `tool.register({name: "myapp.greet", ...})`,
`tools.has("myapp.greet")` was true and `tools.execute("myapp.greet", ...)`
answered "Unknown tool"; and `tools.has("nodus_ast")` was false while
`tools.available()` listed it.

`has` now asks through `describe`, so it cannot disagree with the other three.
`std:tool.has` is unchanged.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402

import nodus  # noqa: E402

_PKG = os.path.dirname(os.path.abspath(nodus.__file__))  # the package under test: src/ in development, the wheel in installed mode

_TOOLS_ND = os.path.join(_PKG, "stdlib", "tools.nd")

PROGRAM = """
import "std:tool" as tool
import "std:tools" as tools
tool.register({"name": "myapp.greet", "description": "g", "handler": fn(args) { return "hi" }})
for name in tools.available() {
    print("listed \\(name) has=\\(tools.has(name)) described=\\(tools.describe(name) != nil)")
}
print("registered has=\\(tools.has("myapp.greet")) runs=\\(tools.execute("myapp.greet", {})["ok"])")
print("std:tool has=\\(tool.has("myapp.greet"))")
print("non-string has=\\(tools.has(42))")
"""


# closes: #1108
class HasAgreesWithExecute(unittest.TestCase):
    def setUp(self):
        result = NodusRuntime(timeout_ms=None).run_source(PROGRAM)
        self.assertTrue(result["ok"], result.get("error"))
        self.lines = result["stdout"].splitlines()

    def test_every_listed_tool_is_had_and_described(self):
        listed = [line for line in self.lines if line.startswith("listed ")]
        self.assertGreaterEqual(len(listed), 4)
        for line in listed:
            with self.subTest(line):
                self.assertIn("has=true described=true", line)

    def test_a_std_tool_registration_is_not_a_runtime_tool(self):
        # Both answers agree now: not here, and not runnable from here.
        self.assertIn("registered has=false runs=false", self.lines)
        self.assertIn("std:tool has=true", self.lines)

    def test_a_non_string_is_false_not_an_error(self):
        self.assertIn("non-string has=false", self.lines)

    def test_has_does_not_ask_the_std_tool_registry(self):
        # The behavioural checks above go red without the fix; this names why.
        with open(_TOOLS_ND, encoding="utf-8") as fh:
            code = "\n".join(line.split("//", 1)[0] for line in fh)
        body = re.search(r"fn has\(name\) \{(.*?)\n\}", code, re.S).group(1)
        self.assertNotIn("tool_has", body)
        self.assertIn("tool_describe", body)


if __name__ == "__main__":
    unittest.main()
