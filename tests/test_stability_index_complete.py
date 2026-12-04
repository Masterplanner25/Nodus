"""Every CLI command and `NodusRuntime` parameter has a row in the stability index.

`LANGUAGE_STABILITY_INDEX.md` is meant to classify every public surface, and on
2026-12-03 forty-six had no row: 25 visible commands and 13 constructor
parameters among them, each added in some release without anyone deciding a
tier. Nothing checked, so a surface with no promise looked like one with an
unstated one. These two sets are enumerable from the code, so a test holds the
index to them; a new command or parameter fails here until it is given a tier.
"""

import inspect
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))  # noqa: E402

from nodus.cli.commands import COMMANDS  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402

_INDEX = (REPO / "docs" / "governance" / "LANGUAGE_STABILITY_INDEX.md").read_text(encoding="utf-8")


def _section(start: str, end: str) -> str:
    return _INDEX.split(start, 1)[1].split(end, 1)[0]


def _first_cells(section: str) -> list[str]:
    rows = [line for line in section.splitlines() if line.startswith("| ") and "---" not in line]
    return [row.split("|")[1] for row in rows[1:]]  # rows[0] is the header


def _code_spans(text: str) -> list[str]:
    # Paired per line, so one stray backtick cannot flip the rest of a section.
    return [span for line in text.splitlines() for span in re.findall(r"`([^`]*)`", line)]


class EveryPublicSurfaceHasATier(unittest.TestCase):
    def test_every_visible_command_is_named_in_a_cli_row(self):
        cells = " ".join(_first_cells(_section("## 6. CLI", "## 7.")))
        named = set(re.findall(r"nodus ([a-z][a-z-]*)", cells))
        # A row naming several commands may drop the prefix after the first:
        # `nodus memory-get` / `memory-put`.
        named |= set(re.findall(r"`(memory-[a-z]+)`", cells))
        visible = {name for name, entry in COMMANDS.items() if not entry.hidden}
        self.assertEqual(sorted(visible - named), [], "give each command a row in LANGUAGE_STABILITY_INDEX.md section 6")

    def test_every_constructor_parameter_is_named_in_an_embedding_row(self):
        spans = " ".join(_code_spans(_section("## 3. Embedding API", "## 4.")))
        params = [p for p in inspect.signature(NodusRuntime.__init__).parameters if p != "self"]
        # As a word inside a code span: `max_steps`, `NodusRuntime(writable_paths=...)`.
        missing = [p for p in params if not re.search(r"\b" + re.escape(p) + r"\b", spans)]
        self.assertEqual(missing, [], "give each parameter a row in LANGUAGE_STABILITY_INDEX.md section 3")

    def test_the_cli_check_reads_rows_not_prose(self):
        """A command named only in a Notes cell has no row; the check reads first cells."""
        cells = _first_cells(_section("## 6. CLI", "## 7."))
        self.assertTrue(cells)
        self.assertTrue(all("nodus" in c or "REPL" in c for c in cells), cells)


if __name__ == "__main__":
    unittest.main()
