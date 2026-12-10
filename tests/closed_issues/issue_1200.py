"""#1200: `nodus check` took a variable's type from its first value, for good.

So a variable that started as `nil`, or a counter that started at `0`, could
not be given the value it was declared to hold, in a program that ran.
"""

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).parents[2]
sys.path.insert(0, str(REPO / "src"))  # noqa: E402

from nodus.tooling.runner import check_source  # noqa: E402

CORRECT = [
    'let a = nil\na = "x"',
    'let a = "x"\na = nil\na = "y"',
    "let a = []\na = nil",
    "let a = nil\nif (true) { a = {\"k\": 1i} }",
    "let a = nil\nfn f() { a = 2i }\nf()",
    "let a = 0\na = a + 0.5",
    "let a = 1i\na = 2.5\na = 3i",
    "for (let i = 0; i < 2; i = i + 0.5) { print(i) }",
    "fn half(n: int) -> int { return n / 2i }",
    "fn f(e: record) { return e.message }\ntry { throw \"x\" } catch e { f(e) }",
    'fn f(e: string) { return e }\ntry { throw "x" } catch e { f(e) }',
    "workflow w { step a { let x = nil\n x = 1i\n return x } }",
]

WRONG = {
    'let a = 1i\na = "s"': "expected int but got string",
    'let a = "s"\nif (true) { a = 1i }': "expected string but got int",
    'a = 1i\na = "s"': "expected int but got string",
    # What the program wrote down is not a guess.
    'let a: string = "x"\na = nil': "expected string but got nil",
    "let a: string = nil": "expected string but got nil",
    "let a: nil = nil\na = 1i": "expected nil but got int",
    "let a: int = 1i\na = 2.5": "expected int but got float",
    'let a: int = 1i\nfn f() { if (true) { a = nil } }': "expected int but got nil",
    "fn f(n: int) { n = nil }": "expected int but got nil",
    "fn f() -> string { return nil }": "expected string but got nil",
    "fn f(a: int) { return a }\nf(nil)": "expected int but got nil",
    # An unannotated one that hides an annotated one of the same name.
    'let a = nil\nfn f(a: int) { a = "x" }': "expected int but got string",
}


class CheckTests(unittest.TestCase):

    # closes: #1200
    def test_a_correct_program_passes(self):
        for source in CORRECT:
            with self.subTest(source):
                result = check_source(source + "\n", "x.nd")
                self.assertTrue(result["ok"], result.get("error"))

    # closes: #1200
    def test_an_unannotated_variable_may_hide_an_annotated_one(self):
        source = "let a: int = 1i\nfn f() { let a = nil\n a = \"x\"\n return a }\n"
        self.assertTrue(check_source(source, "x.nd")["ok"])

    def test_a_wrong_one_is_still_reported(self):
        for source, message in WRONG.items():
            with self.subTest(source):
                result = check_source(source + "\n", "x.nd")
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"]["message"], message)

    # closes: #1200
    def test_the_example_that_failed_its_own_check(self):
        path = REPO / "examples" / "selfhost" / "parser.nd"
        result = check_source(path.read_text(encoding="utf-8"), str(path))
        self.assertTrue(result["ok"], result.get("error"))


if __name__ == "__main__":
    unittest.main()
