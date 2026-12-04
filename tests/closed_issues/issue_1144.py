"""A command's usage line names the arguments it takes (#1144).

`nodus memory-get --help` printed `Usage: nodus memory-get`, with no `<key>`,
and so did `memory-put`, `memory-delete`, `tool-call`, `agent-call`,
`snapshot` and `restore`: the usage line is the command table's `signature`,
and theirs named only the command. The parser knew they took an argument
(`max_args`), and `cli.py` printed the full form when one was missing, so the
table disagreed with both.

The check is driven off the table, so a command added later with an argument
and a bare signature fails here.
"""

import re
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

import nodus  # noqa: E402
from nodus.cli.commands import COMMANDS, command_help, render_help  # noqa: E402

_PLACEHOLDER = re.compile(r"<[^>]+>|\[[^\]]+\]")


# closes: #1144
class EverySignatureNamesItsArguments(unittest.TestCase):
    def test_a_command_that_takes_an_argument_shows_one(self):
        bare = []
        for name, entry in COMMANDS.items():
            if entry.hidden or entry.max_args == 0:
                continue
            # A command with subcommands may spell one literally (`cache clear`).
            if entry.subcommands and len(entry.signature.split()) > 1:
                continue
            if not _PLACEHOLDER.search(entry.signature):
                bare.append(f"{name}: {entry.signature!r}")
        self.assertEqual(bare, [], "name the argument in the command table's signature")

    def test_the_usage_line_is_the_signature(self):
        self.assertTrue(command_help("memory-get").startswith("Usage: nodus memory-get <key>"))
        self.assertTrue(command_help("snapshot").startswith("Usage: nodus snapshot <session>"))

    def test_the_table_agrees_with_the_usage_cli_py_prints(self):
        """`cli.py` prints its own usage when an argument is missing; for the
        commands this issue named, the table now says the same."""
        from nodus.cli.cli import _SERVER_CLIENT_USAGE

        for name, (usage, _needs_name, _needs_json) in _SERVER_CLIENT_USAGE.items():
            with self.subTest(command=name):
                self.assertEqual("nodus " + COMMANDS[name].signature, usage)
        source = (Path(nodus.__path__[0]).resolve() / "cli" / "cli.py").read_text(encoding="utf-8")
        for name in ("snapshot", "restore"):
            with self.subTest(command=name):
                usage = f'"Usage: nodus {COMMANDS[name].signature}"'
                self.assertTrue(usage in source, f"cli.py prints no {usage}")


class TheListingStaysAligned(unittest.TestCase):
    def test_each_group_has_one_summary_column(self):
        """Signatures that name a required `--json` are wider than the default
        column; the column widens with the group instead of breaking it."""
        for block in render_help().split("\n\n"):
            title = block.splitlines()[0]
            if title.startswith(("Usage", "Global options", "Stability tiers", "Use ")):
                continue
            columns = set()
            for row in block.splitlines()[1:]:
                found = re.match(r"  \S.*?  +(?=\S)", row)
                if found:
                    columns.add(found.end())
            with self.subTest(group=title):
                self.assertEqual(len(columns), 1, block)


if __name__ == "__main__":
    unittest.main()
