"""`rt.typeof` agrees with `type()`; a whole float is "float" (#1102).

`builtin_runtime_typeof` kept its own copy of `builtin_type`'s classification,
and the copy still sorted a float by its value: `rt.typeof(1.0)` and
`rt.typeof(42)` were "int" while `type()` said "float", as it has since 3.0
made int a type of its own. Two tests pinned the old answer.

It now asks `builtin_type` and adds only "module", the one kind `type()` does
not name.
"""

import inspect
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.vm.vm import VM  # noqa: E402

# Expressions covering every kind both functions name.
VALUES = [
    "nil", "true", "1i", "1.0", "42", "1.5", "-0.0", "1e300", '"s"', "[1i]",
    '{"a": 1i}', "record {ok: true}", "fn() { return 1i }", "channel()",
]


def _run(source: str) -> list[str]:
    result = NodusRuntime(timeout_ms=None).run_source(source)
    if not result.get("ok"):
        raise AssertionError(f"{result.get('error')}\n{source}")
    return (result.get("stdout") or "").splitlines()


# closes: #1102
class TypeofAgreesWithType(unittest.TestCase):
    def test_a_whole_float_is_float(self):
        out = _run('import "std:runtime" as rt\nprint(rt.typeof(1.0))\nprint(rt.typeof(42))\nprint(rt.typeof(42i))\n')
        self.assertEqual(out, ["float", "float", "int"])

    def test_every_value_agrees(self):
        lines = ['import "std:runtime" as rt']
        for expr in VALUES:
            lines.append(f"let v = {expr}")
            lines.append("print(type(v) + \" \" + rt.typeof(v))")
        out = _run("\n".join(lines) + "\n")
        self.assertEqual(len(out), len(VALUES))
        for expr, line in zip(VALUES, out):
            with self.subTest(expr=expr):
                kind_by_type, kind_by_typeof = line.split(" ")
                self.assertEqual(kind_by_typeof, kind_by_type)

    def test_bytes_agree(self):
        # typeof called a byte string "unknown"; type() says "bytes".
        out = _run('import "std:secrets" as sec\nimport "std:runtime" as rt\n'
                   'let b = sec.random_bytes(4i)\nprint(type(b))\nprint(rt.typeof(b))\n')
        self.assertEqual(out, ["bytes", "bytes"])

    def test_a_module_is_module(self):
        self.assertEqual(_run('import "std:math" as m\nimport "std:runtime" as rt\nprint(rt.typeof(m))\n'), ["module"])

    def test_typeof_asks_builtin_type(self):
        # The source check pairs with the behavioural ones: one classification,
        # so a kind added to `type()` reaches `typeof` without a second edit.
        source = inspect.getsource(VM.builtin_runtime_typeof)
        body = source.split('"""')[-1]
        self.assertIn("self.builtin_type(value)", body)
        self.assertNotIn("is_integer", body)


if __name__ == "__main__":
    unittest.main()
