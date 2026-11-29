"""Closed-issue test for #1048: `nodus fmt` dropped a workflow's or goal's parameters.

`format_stmt` printed `workflow NAME {` and `goal NAME {` without reading
`stmt.params` (#481, 5.6.0). The output still parsed, but the parameters had
become undefined names, and a call that passed arguments was refused. And
`fmt --check` reported the original as unformatted, so the format gate pushed
the rewrite on anyone who ran it.

Held two ways: the formatted source keeps the parameters, and the formatted
program still runs with its arguments.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus.frontend.lexer import tokenize  # noqa: E402
from nodus.frontend.parser import Parser  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.tooling.formatter import format_source  # noqa: E402

_WORKFLOW = (
    "workflow build(mode: string, label) {\n"
    "    step a {\n"
    "        return mode + label\n"
    "    }\n"
    "}\n"
    'let r = run_workflow(build, {mode: "x", label: "y"})\n'
    'print(r["steps"]["a"])\n'
)
_GOAL = (
    "goal reach(target) {\n"
    "    step a {\n"
    '        checkpoint "done"\n'
    "        return target\n"
    "    }\n"
    "}\n"
)


def _params(source: str) -> list[list]:
    flow = Parser(tokenize(source)).parse()[0]
    return [[p.name, p.type_hint] for p in flow.params]


class FormattingKeepsFlowParameters(unittest.TestCase):
    # closes: #1048
    def test_a_workflow_keeps_its_parameters(self):
        formatted = format_source(_WORKFLOW)
        self.assertIn("workflow build(mode: string, label) {", formatted)
        self.assertEqual(_params(formatted), [["mode", "string"], ["label", None]])

    def test_a_goal_keeps_its_parameters(self):
        formatted = format_source(_GOAL)
        self.assertIn("goal reach(target) {", formatted)
        self.assertEqual(_params(formatted), [["target", None]])

    def test_the_formatted_program_still_runs_with_its_arguments(self):
        """The defect changed the program, not only its text."""
        result = NodusRuntime().run_source(format_source(_WORKFLOW), filename="w.nd")
        self.assertTrue(result.get("ok"), result.get("error"))
        self.assertEqual(result.get("stdout", "").strip(), "xy")

    def test_a_flow_without_parameters_prints_none(self):
        # The parser refuses `workflow w() {`, so an empty list must print nothing.
        source = "workflow w {\n    step a {\n        return 1i\n    }\n}\n"
        self.assertIn("workflow w {", format_source(source))


if __name__ == "__main__":
    unittest.main()
