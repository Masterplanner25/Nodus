"""Closed-issue test for #1052: `nodus fmt` deleted `@exactly_once` and `@retry`.

The FnDef case in `format_stmt` printed the header without reading
`stmt.annotations` (since 4.0.1, #101). The output still parsed and ran, but
without the guarantee the annotation asked for. And `fmt --check` reported the
original as unformatted, so the format gate pushed the deletion on anyone who
ran it.

Held two ways: the formatted source keeps the annotations, and the formatted
program still runs its `@exactly_once` body once.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus.frontend.lexer import tokenize  # noqa: E402
from nodus.frontend.parser import Parser  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.tooling.formatter import format_source  # noqa: E402

_ONCE = (
    "let calls = []\n"
    "@exactly_once\n"
    "fn charge(account) {\n"
    "    push(calls, account)\n"
    "    return account\n"
    "}\n"
    'charge("a")\n'
    'charge("a")\n'
    "print(len(calls))\n"
)
_STACKED = (
    "@retry(attempts: 3i, delay_ms: 1i)\n"
    "@exactly_once\n"
    "fn work() {\n"
    "    return 1i\n"
    "}\n"
    "@retry\n"
    "fn bare() {\n"
    "    return 2i\n"
    "}\n"
)


def _annotations(source: str) -> list[list]:
    return [[[a.name, None if a.args is None else [k for k, _ in a.args]] for a in fn.annotations]
            for fn in Parser(tokenize(source)).parse()
            if hasattr(fn, "annotations")]


class FormattingKeepsAnnotations(unittest.TestCase):
    # closes: #1052
    def test_annotations_survive_in_order_with_their_arguments(self):
        formatted = format_source(_STACKED)
        self.assertIn("@retry(attempts: 3i, delay_ms: 1i)\n@exactly_once\nfn work() {", formatted)
        self.assertEqual(_annotations(formatted), _annotations(_STACKED))
        self.assertEqual(_annotations(formatted), [[["retry", ["attempts", "delay_ms"]], ["exactly_once", None]],
                                                   [["retry", None]]])

    def test_the_formatted_program_still_runs_its_body_once(self):
        """The defect changed the program, not only its text."""
        for source in (_ONCE, format_source(_ONCE)):
            result = NodusRuntime().run_source(source, filename="once.nd")
            self.assertTrue(result.get("ok"), result.get("error"))
            self.assertEqual(result.get("stdout", "").strip(), "1")

    def test_formatting_is_stable(self):
        once = format_source(_STACKED)
        self.assertEqual(format_source(once), once)


if __name__ == "__main__":
    unittest.main()
