"""Closed-issue test for #1092: two `std:math` messages broke the Replace contract.

`docs/policy/error-surfaces.md` §1 promises that an err record's message holds
no Python text. `math.pow` interpolated CPython's exception into it ("math.pow
error: math range error", "... math domain error"), and `math.log` had the same
shape. `math.idiv`'s type error was hardcoded to say "float", so
`idiv("a", 1i)` reported a float.

Each `math.pow` failure now says what is wrong in Nodus's words, and
`math.idiv` names the types it was given. Every message for a float argument
reads as before. The kinds were right and are unchanged.
"""

import re
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402

import nodus  # noqa: E402

_PKG = Path(nodus.__file__).resolve().parent  # the package under test: src/ in development, the wheel in installed mode

#: CPython's wording for math-module failures.
CPYTHON_WORDING = ("math range error", "math domain error", "float division by zero")


def _err(call: str) -> tuple[str, str]:
    source = f'import "std:math" as math\nlet r = {call}\nprint(r.kind)\nprint(r.message)\n'
    result = NodusRuntime(timeout_ms=None).run_source(source, filename="m.nd")
    assert result["ok"], result.get("error")
    kind, message = result["stdout"].rstrip("\n").split("\n", 1)
    return kind, message


class PowSpeaksNodus(unittest.TestCase):
    # closes: #1092
    def test_pow_failures_carry_no_python_text(self):
        cases = {
            "math.pow(10.0, 400.0)": "math.pow overflow: result is too large",
            "math.pow(-8.0, 0.5)": "math.pow domain error: a negative base with a fractional exponent has no real result",
            "math.pow(0.0, -1.0)": "math.pow domain error: zero cannot be raised to a negative power",
        }
        for call, expected in cases.items():
            with self.subTest(call=call):
                kind, message = _err(call)
                self.assertEqual(kind, "math_error")
                self.assertEqual(message, expected)
                for wording in CPYTHON_WORDING:
                    self.assertNotIn(wording, message)

    def test_no_math_err_interpolates_an_exception(self):
        """The source half: a message built from `{exc}` is CPython's text by
        construction. The behavioural test above covers the cases reachable
        today; this covers the next one written."""
        source = (_PKG / "builtins" / "math.py").read_text(encoding="utf-8")
        offenders = [
            line.strip()
            for line in source.splitlines()
            if "make_err(" in line and re.search(r"\{(exc|e|err|error)\}", line)
        ]
        self.assertEqual(offenders, [])


class IdivNamesTheTypesItGot(unittest.TestCase):
    # closes: #1092
    def test_idiv_names_the_actual_type(self):
        cases = {
            'math.idiv("a", 1i)': "math.idiv requires int args, got string",
            "math.idiv(nil, 1i)": "math.idiv requires int args, got nil",
            "math.idiv(7i, true)": "math.idiv requires int args, got int and bool",
            'math.idiv("a", nil)': "math.idiv requires int args, got string and nil",
        }
        for call, expected in cases.items():
            with self.subTest(call=call):
                self.assertEqual(_err(call), ("type_error", expected))

    def test_float_messages_are_unchanged(self):
        """`tests/test_integer_type.py` and the guide quote these."""
        self.assertEqual(_err("math.idiv(7, 2i)")[1], "math.idiv requires int args, got float")
        self.assertEqual(_err("math.idiv(7i, 2)")[1], "math.idiv requires int args, got int and float")
        self.assertEqual(_err("math.idiv(7, 2)")[1], "math.idiv requires int args, got float and float")


if __name__ == "__main__":
    unittest.main()
