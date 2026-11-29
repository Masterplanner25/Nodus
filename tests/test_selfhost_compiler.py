"""The Nodus compiler written in Nodus agrees with the Python one (#173).

`examples/selfhost/compiler.nd` ports `Compiler.compile_program`, its symbol
table, the annotation lowering, and the workflow and goal lowering. It exists
to measure what compiling Nodus in Nodus costs, and a measurement of a port
that has drifted would describe some other program. So this holds it to the Python
compiler, instruction and position for position, on a sample:
- every branch the compiler has, in
  `tests/fixtures/selfhost/compile_constructs.nd`, every branch the
  lowering has, in `lower_constructs.nd`, and every branch of the annotations,
  in `annotation_constructs.nd`, because the tracked corpus never reaches some
  of them;
- the expression compiler example;
- a stdlib module;
- the compiler itself.

The whole corpus takes minutes on CPython, so it is left to
`python -m tools.selfhost_check`.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "src"))
sys.path.insert(0, str(_REPO))

import tools.selfhost_check as selfhost_check  # noqa: E402
from tools.selfhost_check import SelfHosted, check_file, exact_difference  # noqa: E402

_SAMPLE = (
    "tests/fixtures/selfhost/compile_constructs.nd",
    "tests/fixtures/selfhost/lower_constructs.nd",
    "tests/fixtures/selfhost/annotation_constructs.nd",
    "examples/expr_compiler.nd",
    "src/nodus/stdlib/loop.nd",
    "examples/selfhost/compiler.nd",
)

_PHASES = ("lex", "parse", "compile")
_PROBLEMS = ("compile_skipped", "compile_unsupported", "compile_error", "compile_diff",
             "parse_skipped", "parse_error", "parse_diff")


class TheSelfHostedCompilerAgrees(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sh = SelfHosted()

    def test_bytecode_matches_the_python_compiler(self):
        for relative in _SAMPLE:
            with self.subTest(relative):
                row = check_file(self.sh, _REPO / relative, _PHASES, measure=False)
                self.assertEqual({k: row[k] for k in _PROBLEMS if k in row}, {}, relative)
                self.assertGreater(row["instructions_emitted"], 10)

    def test_an_unknown_annotation_is_refused_as_python_refuses_it(self):
        source = "@cached\nfn f() {\n    return 1i\n}\n"
        _, _, emitted, error = self.sh.run("bytecode", source)
        self.assertIsNone(emitted)
        self.assertEqual(error, "Unknown annotation: @cached")
        with self.assertRaisesRegex(Exception, "Unknown annotation: @cached"):
            selfhost_check.python_bytecode(source)

    def test_a_construct_it_does_not_handle_is_reported_as_unsupported(self):
        # Reported, so coverage is a number rather than a silent difference.
        # No source reaches `unsupported` now that every construct is ported,
        # so the Nodus side is made to throw it.
        real = self.sh.run

        def refuses(phase, src):
            if phase == "bytecode":
                return 0, 0.0, None, "unsupported: something new"
            return real(phase, src)

        path = _REPO / "examples" / "expr_compiler.nd"
        with mock.patch.object(self.sh, "run", refuses):
            row = check_file(self.sh, path, _PHASES, measure=False)
        self.assertEqual(row.get("compile_unsupported"), "something new")
        self.assertNotIn("compile_error", row)

    def test_a_difference_reaches_the_row(self):
        """The harness is only evidence if a disagreement shows up in its output:
        here the Python side is made to expect one instruction more."""
        real = selfhost_check.python_bytecode

        def one_more(src, *args, **kwargs):
            out = real(src, *args, **kwargs)
            out[0].append(["POP"])
            return out

        path = _REPO / "examples" / "expr_compiler.nd"
        with mock.patch.object(selfhost_check, "python_bytecode", one_more):
            row = check_file(self.sh, path, _PHASES, measure=False)
        self.assertIn("compile_diff", row)


class TheBytecodeComparisonIsExact(unittest.TestCase):
    """A constant's type is the only record of it, so the comparison cannot be
    the AST's, which lets an int and an equal float agree."""

    def test_an_int_and_an_equal_float_differ(self):
        self.assertIn("expected 0.0 (float), got 0 (int)",
                      exact_difference([["PUSH_CONST", 0.0]], [["PUSH_CONST", 0]]))

    def test_a_bool_and_an_int_differ(self):
        self.assertNotEqual(exact_difference([1], [True]), "")

    def test_map_keys_are_compared(self):
        self.assertIn("keys differ", exact_difference({"a": 1}, {"b": 1}))

    def test_floats_survive_the_host_boundary(self):
        # A host function gets a whole-number float as an int (the embedding
        # guide's F31); the harness tags floats so that cannot hide a mismatch.
        sh = SelfHosted()
        _, _, emitted, error = sh.run("bytecode", "let [a, b] = [1i, 2i]\n")
        self.assertIsNone(error)
        constants = [i[1] for i in selfhost_check.untag(emitted)[0] if i[0] == "PUSH_CONST"]
        self.assertIn(0.0, constants)
        self.assertIs(type(constants[constants.index(0.0)]), float)


if __name__ == "__main__":
    unittest.main()
