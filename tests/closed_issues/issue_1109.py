"""Re-throwing a caught error raises that error again (#1109).

`throw e` in a catch treated the error record like any structured value: the
outer handler got kind "thrown", the record as its payload, and the line and
stack of the `throw e`. So it could not match on the kind (`"type"`, `"io"`),
and did not know where the error happened. `try`/`finally` without `catch`
compiles to a catch that re-throws (#415), so it lost the inner frame too.

A record a catch hands out is now marked, and throwing it raises the error it
describes: kind, message, payload, line and stack, as the record now holds
them. Throwing any other value, a copy of the record included, is unchanged.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402

PRELUDE = """
fn inner() {
    let x = 1 + "a"
}
"""
INNER_LINE = 3  # the `1 + "a"` line of PRELUDE


def _run(body: str, compiled: bool) -> dict:
    return NodusRuntime(timeout_ms=None, compile_functions=compiled).run_source(PRELUDE + body)


def _out(body: str, compiled: bool) -> list[str]:
    result = _run(body, compiled)
    if not result["ok"]:
        raise AssertionError(result.get("error"))
    return result["stdout"].splitlines()


# closes: #1109
class ARethrowIsTheSameError(unittest.TestCase):
    def _both(self, body: str) -> list[str]:
        interpreted, compiled = _out(body, False), _out(body, True)
        self.assertEqual(interpreted, compiled)
        return interpreted

    def test_kind_line_and_stack_survive(self):
        out = self._both("""
fn mid() {
    try { inner() } catch e { throw e }
}
try { mid() } catch e {
    print("\\(e.kind) \\(e.line) \\(len(e.stack))")
    print(e.stack[0])
}
""")
        kind, line, frames = out[0].split()
        self.assertEqual((kind, int(line), int(frames)), ("type", INNER_LINE, 3))
        self.assertIn("at inner", out[1])

    def test_try_finally_without_catch(self):
        out = self._both("""
fn via_finally() {
    try { inner() } finally { print("cleanup") }
}
try { via_finally() } catch e { print("\\(e.kind) \\(e.line)") }
""")
        self.assertEqual(out, ["cleanup", f"type {INNER_LINE}"])

    def test_an_edit_before_rethrowing_is_kept(self):
        out = self._both("""
fn ctx() {
    try { inner() } catch e {
        e.message = "loading config: " + e.message
        throw e
    }
}
try { ctx() } catch e { print("\\(e.kind)|\\(e.message)|\\(e.line)") }
""")
        self.assertEqual(out, [f"type|loading config: Cannot add float and string|{INNER_LINE}"])

    def test_a_thrown_payload_survives_a_rethrow(self):
        out = self._both("""
fn thrower() {
    throw {"code": 7i}
}
try {
    try { thrower() } catch e { throw e }
} catch e { print("\\(e.kind) \\(e.payload["code"])") }
""")
        self.assertEqual(out, ["thrown 7"])

    def test_other_values_are_unchanged(self):
        # A copy is an ordinary record: wrapped, as any structured throw is.
        out = self._both("""
fn copied() {
    try { inner() } catch e { throw copy(e) }
}
try { copied() } catch e { print("\\(e.kind) \\(e.payload.kind)") }
try { throw record {code: 1i} } catch e { print(e.kind) }
""")
        self.assertEqual(out, ["thrown type", "thrown"])

    def test_an_uncaught_rethrow_reports_where_it_happened(self):
        result = _run("""
fn rethrow() {
    try { inner() } catch e { throw e }
}
rethrow()
""", compiled=False)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["kind"], "type")
        self.assertEqual(result["error"]["line"], INNER_LINE)


if __name__ == "__main__":
    unittest.main()
