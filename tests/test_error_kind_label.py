"""An error's printed prefix reads as words: "Workflow error", not "Workflow_error error".

`format_error_payload` built the prefix as `kind.capitalize() + " error"`, so a
kind with an underscore, or one that already ends in "error", printed as
`Workflow_error error at w.nd:8:13: ...`. Users meet that more since 6.0.0,
where #547 and #798 refuse with `kind: "workflow_error"`.

Only the text changes. `error["kind"]` is what embedders match on, and it is
untouched: asserted below, so a future tidy-up cannot rename the kind to get the
words.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))  # noqa: E402

from nodus.runtime.errors import format_error_payload  # noqa: E402


def _text(err_type, kind=None):
    payload = {"type": err_type, "message": "boom", "path": "a.nd", "line": 1, "column": 2}
    if kind is not None:
        payload["kind"] = kind
    return format_error_payload(payload)


class PrefixTests(unittest.TestCase):
    def test_an_underscored_kind_reads_as_words(self):
        self.assertEqual(_text("runtime", "workflow_error"), "Workflow error at a.nd:1:2: boom")
        self.assertEqual(_text("runtime", "circuit_open"), "Circuit open error at a.nd:1:2: boom")

    def test_the_same_holds_when_the_type_is_the_kind(self):
        self.assertEqual(_text("workflow_error"), "Workflow error at a.nd:1:2: boom")

    def test_ordinary_kinds_are_unchanged(self):
        for kind, prefix in (("type", "Type error"), ("key", "Key error"),
                             ("import", "Import error"), ("value", "Value error")):
            with self.subTest(kind=kind):
                self.assertEqual(_text("runtime", kind), f"{prefix} at a.nd:1:2: boom")

    def test_the_fixed_prefixes_are_unchanged(self):
        self.assertEqual(_text("syntax"), "Syntax error at a.nd:1:2: boom")
        self.assertEqual(_text("sandbox"), "Sandbox error at a.nd:1:2: boom")
        self.assertEqual(_text("runtime"), "Runtime error at a.nd:1:2: boom")
        self.assertEqual(_text("error"), "Error at a.nd:1:2: boom")


class TheKindIsUntouched(unittest.TestCase):
    def test_a_refused_workflow_still_reports_kind_workflow_error(self):
        """The contract embedders match on; the words are only the rendering."""
        from nodus.runtime.embedding import NodusRuntime

        result = NodusRuntime().run_source(
            "workflow w {\n"
            '    step a with { worker: "gpu" } { return 1i }\n'
            "}\n"
            "run_workflow(w)\n"
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["kind"], "workflow_error")


if __name__ == "__main__":
    unittest.main()
