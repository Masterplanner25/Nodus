"""The Nodus compiler written in Nodus agrees with the Python one (#173).

`examples/selfhost/compiler.nd` ports `Compiler.compile_program`, its symbol
table, the annotation lowering, and the workflow and goal lowering, and
`optimizer.nd` ports `optimize_bytecode`. They exist to measure what compiling
Nodus in Nodus costs, and a measurement of a port that has drifted would
describe some other program. So this holds them to the Python compiler and
optimizer, instruction and position for position, on a sample:
- every branch the compiler has, in
  `tests/fixtures/selfhost/compile_constructs.nd`, every branch the
  lowering has, in `lower_constructs.nd`, and every branch of the annotations,
  in `annotation_constructs.nd`, and every branch of the optimizer, in
  `optimize_constructs.nd`, because the tracked corpus never reaches some of
  them;
- every compile error, one program each, which must be refused with the
  Python compiler's message, line and column;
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
from nodus.compiler.optimizer import optimize_bytecode  # noqa: E402
from nodus.runtime.diagnostics import LangSyntaxError  # noqa: E402
from tools.selfhost_check import SelfHosted, check_file, compile_error_text, exact_difference, untag  # noqa: E402

_SAMPLE = (
    "tests/fixtures/selfhost/compile_constructs.nd",
    "tests/fixtures/selfhost/lower_constructs.nd",
    "tests/fixtures/selfhost/annotation_constructs.nd",
    "tests/fixtures/selfhost/optimize_constructs.nd",
    "examples/expr_compiler.nd",
    "src/nodus/stdlib/loop.nd",
    "examples/selfhost/compiler.nd",
)

_PHASES = ("lex", "parse", "compile")
_PROBLEMS = ("compile_skipped", "compile_unsupported", "compile_error", "compile_diff", "optimize_diff",
             "parse_skipped", "parse_error", "parse_diff")


# Every compile error, the lowering's included. Each program is refused for
# one reason; the test checks the Python compiler refuses it, then that the
# Nodus compiler refuses it with the same text.
_REFUSED = {
    'reserved fn': (
        'fn __nodus_builtin__x() {\n'
        '    return 1i\n'
        '}\n'
    ),
    'reserved param': (
        'fn f(a, __nodus_builtin__p) {\n'
        '    return a\n'
        '}\n'
    ),
    'reserved let': (
        'let ok = 1i\n'
        'let __nodus_builtin__v = 1i\n'
    ),
    'capture a top-level shadow': (
        'let x = 1i\n'
        'if (true) {\n'
        '    let x = 2i\n'
        '    let f = fn() { return x }\n'
        '}\n'
    ),
    'assign a top-level shadow': (
        'let x = 1i\n'
        'if (true) {\n'
        '    let x = 2i\n'
        '    let f = fn() { x = 3i }\n'
        '}\n'
    ),
    'duplicate fn': (
        'fn f() {\n'
        '    return 1i\n'
        '}\n'
        'fn f() {\n'
        '    return 2i\n'
        '}\n'
    ),
    'break outside loop': (
        'fn f() {\n'
        '    break\n'
        '}\n'
    ),
    'continue outside loop': (
        'let x = 1i\n'
        'continue\n'
    ),
    'break across try': (
        'while (true) {\n'
        '    try {\n'
        '        break\n'
        '    } catch e {\n'
        '        print(e)\n'
        '    }\n'
        '}\n'
    ),
    'continue across finally': (
        'for (let i = 0i; i < 3i; i = i + 1i) {\n'
        '    try {\n'
        '        print(i)\n'
        '    } finally {\n'
        '        continue\n'
        '    }\n'
        '}\n'
    ),
    'yield outside fn': (
        'let x = 1i\n'
        'yield x\n'
    ),
    'nested import': (
        'fn f() {\n'
        '    import "./other.nd" as other\n'
        '    return 1i\n'
        '}\n'
    ),
    'undefined var': (
        'fn f() {\n'
        '    let secret = 1i\n'
        '    return secret\n'
        '}\n'
        'print(secret)\n'
    ),
    'undefined call': (
        'fn f() {\n'
        '    let helper = fn() {\n'
        '        return 1i\n'
        '    }\n'
        '    return helper()\n'
        '}\n'
        'helper()\n'
    ),
    'cannot capture': (
        'while (true) {\n'
        '    let snap = 1i\n'
        '    let h = fn() {\n'
        '        return snap\n'
        '    }\n'
        '    break\n'
        '}\n'
    ),
    'unknown annotation': (
        '@cached\n'
        'fn f() {\n'
        '    return 1i\n'
        '}\n'
    ),
    'merge computed': (
        'let p = "sum"\n'
        'workflow w {\n'
        '    state c = 0i with { merge: p }\n'
        '    step a {\n'
        '        c += 1i\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'barrier false': (
        'workflow w {\n'
        '    state c = 0i with { barrier: false }\n'
        '    step a {\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'fold assign': (
        'workflow w {\n'
        '    state c = 0i with { merge: "sum" }\n'
        '    step a {\n'
        '        c = 1i\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'fold minus': (
        'workflow w {\n'
        '    state c = 0i with { merge: "sum" }\n'
        '    step a {\n'
        '        c -= 1i\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'fold index write': (
        'workflow w {\n'
        '    state c = [] with { merge: "append" }\n'
        '    step a {\n'
        '        c[0i] = 1i\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'fold field write': (
        'workflow w {\n'
        '    state c = {} with { merge: "union" }\n'
        '    step a {\n'
        '        c.k.j = 1i\n'
        '        return 1i\n'
        '    }\n'
        '}\n'
    ),
    'barrier writer in if': (
        'workflow w {\n'
        '    state c = 0i with { barrier: true }\n'
        '    step a {\n'
        '        if (true) {\n'
        '            c = 1i\n'
        '        }\n'
        '        return 1i\n'
        '    }\n'
        '    step r {\n'
        '        return c\n'
        '    }\n'
        '}\n'
    ),
    'barrier writer with when': (
        'workflow w {\n'
        '    state c = 0i with { barrier: true }\n'
        '    step s0 {\n'
        '        checkpoint "s0"\n'
        '        return 0i\n'
        '    }\n'
        '    step a after s0 when reached("s0") {\n'
        '        c = 1i\n'
        '        return 1i\n'
        '    }\n'
        '    step r {\n'
        '        return c\n'
        '    }\n'
        '}\n'
    ),
    'barrier cycle': (
        'workflow w {\n'
        '    state x = 0i with { barrier: true }\n'
        '    state y = 0i with { barrier: true }\n'
        '    step a {\n'
        '        y = 1i\n'
        '        return x\n'
        '    }\n'
        '    step b {\n'
        '        x = 1i\n'
        '        return y\n'
        '    }\n'
        '}\n'
    ),
    'fold read, one missing': (
        'workflow w {\n'
        '    state s = 0i with { merge: "sum" }\n'
        '    step a {\n'
        '        s += 1i\n'
        '        return 1i\n'
        '    }\n'
        '    step b {\n'
        '        s += 2i\n'
        '        return 2i\n'
        '    }\n'
        '    step r after a {\n'
        '        return s\n'
        '    }\n'
        '}\n'
    ),
    'fold read, two missing': (
        'workflow w {\n'
        '    state s = 0i with { merge: "sum" }\n'
        '    step b {\n'
        '        s += 1i\n'
        '        return 1i\n'
        '    }\n'
        '    step a {\n'
        '        s += 2i\n'
        '        return 2i\n'
        '    }\n'
        '    step r {\n'
        '        return s\n'
        '    }\n'
        '}\n'
    ),
    'barrier cycle of three': (
        'workflow w {\n'
        '    state x = 0i with { barrier: true }\n'
        '    state y = 0i with { barrier: true }\n'
        '    state z = 0i with { barrier: true }\n'
        '    step a {\n'
        '        z = 1i\n'
        '        return x\n'
        '    }\n'
        '    step b {\n'
        '        x = 1i\n'
        '        return y\n'
        '    }\n'
        '    step c {\n'
        '        y = 1i\n'
        '        return z\n'
        '    }\n'
        '}\n'
    ),
}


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

    def test_each_compile_error_matches_the_python_compiler(self):
        """Message, line and column. Only the first error is reported, so each
        needs a program of its own."""
        for label, source in _REFUSED.items():
            with self.subTest(label):
                with self.assertRaises(LangSyntaxError) as raised:
                    selfhost_check.python_bytecode(source)
                expected = compile_error_text(raised.exception)
                _, _, emitted, error = self.sh.run("bytecode", source)
                self.assertIsNone(emitted)
                self.assertEqual(error, expected)

    def test_a_refused_file_is_reported_as_refused(self):
        row = check_file(self.sh, _REPO / "tests/fixtures/selfhost/constructs.nd", _PHASES, measure=False)
        self.assertIn("is declared merge", row.get("compile_refused", ""))
        self.assertEqual({k: row[k] for k in _PROBLEMS if k in row}, {})

    def test_a_refusal_the_nodus_compiler_misses_is_a_difference(self):
        real = self.sh.run

        def accepts(phase, src):
            if phase == "bytecode":
                return 0, 0.0, [[], {}, [], []], None
            return real(phase, src)

        with mock.patch.object(self.sh, "run", accepts):
            row = check_file(self.sh, _REPO / "tests/fixtures/selfhost/constructs.nd", _PHASES, measure=False)
        self.assertIn("the Nodus compiler does not", row.get("compile_diff", ""))

    def test_a_program_the_loader_refuses_is_skipped(self):
        row = check_file(self.sh, _REPO / "tests/fixtures/fmt/fmt_import_export_input.nd", _PHASES, measure=False)
        self.assertIn("the module loader rejects it", row.get("compile_skipped", ""))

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

    def test_an_optimizer_difference_reaches_the_row(self):
        real = selfhost_check.python_optimized

        def one_more(src, *args, **kwargs):
            out = real(src, *args, **kwargs)
            out[0].append(["POP"])
            return out

        path = _REPO / "examples" / "expr_compiler.nd"
        with mock.patch.object(selfhost_check, "python_optimized", one_more):
            row = check_file(self.sh, path, _PHASES, measure=False)
        self.assertNotIn("compile_diff", row)
        self.assertIn("optimize_diff", row)

    def test_hand_built_bytecode_optimizes_alike(self):
        """Shapes the compiler never emits, so no source reaches them: a
        `SETUP_TRY` whose `finally` is 0 or nil, a fusable pair whose second
        instruction is a jump target, and a list constant before a compare."""
        cases = {
            "finally 0": [("JUMP", 1), ("SETUP_TRY", 4, 0), ("PUSH_CONST", 1), ("POP_TRY",), ("HALT",)],
            "finally nil": [("JUMP", 1), ("SETUP_TRY", 4, None), ("PUSH_CONST", 1), ("POP_TRY",), ("HALT",)],
            "field read at a jump target": [("LOAD_LOCAL_IDX", 0), ("LOAD_FIELD", "f"), ("JUMP_IF_FALSE", 1),
                                            ("HALT",)],
            "list constant": [("LOAD_LOCAL_IDX", 0), ("PUSH_CONST", [1]), ("EQ",), ("JUMP_IF_FALSE", 5),
                              ("PUSH_CONST", 1), ("HALT",)],
        }
        program = (selfhost_check._IMPORTS + selfhost_check._TAG
                   + "host_emit(tag(optimizer.optimize(host_bytecode())))\n")
        given = {}
        self.sh.rt.register_function("host_bytecode", lambda: given["value"], arity=0)
        for label, code in cases.items():
            with self.subTest(label):
                locs = [(None, i + 1, 1) for i in range(len(code))]
                expected = optimize_bytecode(list(code), {}, list(locs))
                given["value"] = [[list(i) for i in code], {}, [], [list(loc) for loc in locs]]
                self.sh.emitted = None
                result = self.sh.rt.run_source(program, filename=str(selfhost_check._SELFHOST / "README.md"))
                self.assertTrue(result.get("ok"), result.get("error"))
                self.assertEqual(exact_difference(selfhost_check._listed(list(expected)),
                                                  untag(self.sh.emitted)), "")

    def test_the_optimizer_changes_the_fixture(self):
        """Otherwise agreeing would prove nothing about the passes."""
        row = check_file(self.sh, _REPO / "tests/fixtures/selfhost/optimize_constructs.nd", _PHASES, measure=False)
        self.assertLess(row["instructions_optimized"], row["instructions_emitted"])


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
        raw, _optimized = selfhost_check.untag(emitted)
        constants = [i[1] for i in raw[0] if i[0] == "PUSH_CONST"]
        self.assertIn(0.0, constants)
        self.assertIs(type(constants[constants.index(0.0)]), float)

    def test_the_sign_of_zero_survives_and_is_compared(self):
        # Floats cross as text, so the folded -0.0 arrives negative, and the
        # comparison reads the sign that `==` ignores.
        sh = SelfHosted()
        _, _, emitted, error = sh.run("bytecode", "let z = -0.0\n")
        self.assertIsNone(error)
        _raw, optimized = selfhost_check.untag(emitted)
        constants = [repr(i[1]) for i in optimized[0] if i[0] == "PUSH_CONST"]
        self.assertIn("-0.0", constants)
        self.assertNotEqual(exact_difference([0.0], [-0.0]), "")


if __name__ == "__main__":
    unittest.main()
