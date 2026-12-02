"""A top-level block's `let` shadows a global; it does not overwrite it (#1101).

Inside a function, a block's `let x` gets a frame slot of its own, so the outer
`x` is untouched once the block ends (#957). At module top level there is no
frame: a block's locals are stored by name, in the same table as the globals,
so `let x = 10i` inside a top-level `if` wrote the global `x`, and the program
printed 10 where the same code in a function printed 1. `for` loop variables,
`catch` variables, destructuring and nested `fn` names took the same path.

Each case runs twice, at top level and inside `fn main()`, and the two must
agree with the expected output, interpreted and with compile-to-Python on.
"""

import os
import sys
import textwrap
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402

# (name, top-level source, expected stdout lines)
CASES = [
    ("if", """
        let x = 1i
        if (true) { let x = 10i
            print(x) }
        print(x)
    """, ["10", "1"]),
    ("for_body", """
        let y = 1i
        for i in [1i, 2i] { let y = 50i }
        print(y)
    """, ["1"]),
    ("while", """
        let w = 1i
        let n = 0i
        while (n < 2i) { let w = 9i
            n = n + 1i }
        print(w)
    """, ["1"]),
    ("nested_blocks", """
        let z = 1i
        if (true) { let z = 2i
            if (true) { let z = 7i
                print(z) }
            print(z) }
        print(z)
    """, ["7", "2", "1"]),
    ("initializer_reads_outer", """
        let x = 1i
        if (true) { let x = x + 1i
            print(x) }
        print(x)
    """, ["2", "1"]),
    ("assign_to_shadow", """
        let x = 1i
        if (true) { let x = 10i
            x = 11i
            print(x) }
        print(x)
    """, ["11", "1"]),
    ("assign_without_let_still_writes_outer", """
        let x = 1i
        if (true) { x = 3i }
        print(x)
    """, ["3"]),
    ("function_sees_the_global", """
        let x = 1i
        fn rx() { return x }
        if (true) { let x = 10i
            print(rx()) }
    """, ["1"]),
    ("loop_variable", """
        let i = 5i
        for i in [1i, 2i] { }
        print(i)
    """, ["5"]),
    ("catch_variable", """
        let e = "kept"
        try { throw "boom" } catch e { print(e) }
        print(e)
    """, ["boom", "kept"]),
    ("destructuring", """
        let a = 1i
        if (true) { let [a, b] = [9i, 8i]
            print(a) }
        print(a)
    """, ["9", "1"]),
    ("loop_body_reruns_let", """
        let t = 0i
        for k in [1i, 2i, 3i] { let t = t + k
            print(t) }
        print(t)
    """, ["1", "2", "3", "0"]),
]


def _source(body: str, in_function: bool) -> str:
    body = textwrap.dedent(body).strip("\n")
    if not in_function:
        return body + "\n"
    return "fn main() {\n" + textwrap.indent(body, "    ") + "\n}\nmain()\n"


def _run(source: str, compiled: bool) -> list[str]:
    runtime = NodusRuntime(timeout_ms=None, compile_functions=compiled)
    result = runtime.run_source(source)
    if not result.get("ok"):
        raise AssertionError(f"{result.get('error')}\n--- source ---\n{source}")
    return (result.get("stdout") or "").split()


# closes: #1101
class TopLevelBlockLetShadows(unittest.TestCase):
    def test_top_level_matches_function(self):
        for name, body, expected in CASES:
            for in_function in (False, True):
                for compiled in (False, True):
                    with self.subTest(case=name, in_function=in_function, compiled=compiled):
                        self.assertEqual(_run(_source(body, in_function), compiled), expected)

    def test_a_closure_in_the_block_cannot_capture_the_shadow(self):
        # Capture needs a frame, and a top-level block has none (#416). Before
        # #1101 the closure resolved past the shadow to the global; with the
        # shadow stored apart, that would read (or write) the wrong variable
        # silently. It is the #416 error instead, as for an unshadowed local.
        for body in ("let f = fn() { return x }", "let f = fn() { x = 5i }"):
            with self.subTest(body=body):
                source = f"let x = 1i\nif (true) {{\n    let x = 10i\n    {body}\n}}\n"
                result = NodusRuntime(timeout_ms=None).run_source(source)
                self.assertFalse(result.get("ok"), result.get("stdout"))
                self.assertIn("Cannot capture 'x'", str((result.get("error") or {}).get("message")))

    def test_an_imported_module_keeps_its_global(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "lib.nd"), "w", encoding="utf-8") as fh:
                fh.write("let g = 1i\nif (true) { let g = 2i }\nexport fn get_g() { return g }\n")
            main = os.path.join(tmp, "main.nd")
            with open(main, "w", encoding="utf-8") as fh:
                fh.write('import "./lib.nd" as lib\nprint(lib.get_g())\n')
            result = NodusRuntime(timeout_ms=None).run_file(main)
            self.assertTrue(result.get("ok"), result.get("error"))
            self.assertEqual((result.get("stdout") or "").split(), ["1"])

    def test_a_bytecode_cache_hit_keeps_the_shadow(self):
        # The cache is usually one of the paths: run the same file twice.
        import tempfile
        source = _source(CASES[0][1], in_function=False)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shadow.nd")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(source)
            for _ in range(2):
                result = NodusRuntime(timeout_ms=None).run_file(path)
                self.assertTrue(result.get("ok"), result.get("error"))
                self.assertEqual((result.get("stdout") or "").split(), ["10", "1"])


if __name__ == "__main__":
    unittest.main()
