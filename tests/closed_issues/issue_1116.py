"""`--help` lists every option a command accepts (#1116).

The parser reads its flags from `COMMANDS` in `cli/commands.py`; the help is
hand-written prose beside it. Nothing checked that every accepted flag was in
the help, and they drifted: `nodus workflow cancel --key`, `sweep
--rebuild-effects`, four `runs` filters, `run --trace-json` / `--trace-file` /
`--compile` and `init --project-root` worked and were not listed, `nodus test
--format json` was missing from the format list, and commands with no
hand-written help said only that none had been written.

`tests/test_cli_command_table.py` already checks the other two directions: a
documented flag is declared, and a declared flag is read by something. This is
the third: a declared flag is documented. A command without hand-written help
now lists the table's flags itself.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.cli.commands import _TRACE_NO_VALUE, COMMANDS, command_help  # noqa: E402

_FLAG = re.compile(r"--[a-z0-9-]+")

#: Declared only so `check` can refuse them by name with a specific message
#: (#791); documenting them as options would invite their use.
_DELIBERATELY_UNDOCUMENTED = {"check": set(_TRACE_NO_VALUE)}


def _declared(name: str) -> set[str]:
    entry = COMMANDS[name]
    flags = set(entry.with_values) | set(entry.no_values)
    for sub_with, sub_no in entry.subcommands.values():
        flags |= set(sub_with) | set(sub_no)
    return flags


# closes: #1116
class EveryAcceptedFlagIsInTheHelp(unittest.TestCase):
    def test_every_visible_command(self):
        problems = {}
        for name, entry in COMMANDS.items():
            if entry.hidden:
                continue
            documented = set(_FLAG.findall(command_help(name)))
            missing = _declared(name) - documented - _DELIBERATELY_UNDOCUMENTED.get(name, set())
            if missing:
                problems[name] = sorted(missing)
        self.assertEqual(problems, {}, "accepted by the parser but not in --help")

    def test_the_examples_from_the_issue(self):
        self.assertIn("--key", command_help("workflow"))
        self.assertRegex(command_help("test"), r"--format FMT .*json")

    def test_a_command_without_written_help_lists_its_flags(self):
        text = command_help("snapshot")
        for flag in ("--host VALUE", "--port VALUE", "--auth-token VALUE"):
            self.assertIn(flag, text)
        self.assertNotIn("No detailed option help has been written", text)


if __name__ == "__main__":
    unittest.main()
