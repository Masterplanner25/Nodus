"""Closed-issue test for #1098: `nodus stability` disagreed with the index.

The command printed prose written on 2026-05-31 that never moved with
`docs/governance/LANGUAGE_STABILITY_INDEX.md`. By 6.1.0 it listed `break` /
`continue` as not implemented (shipped 4.1.0), called coroutines, channels and
the workflow DSL experimental (graduated 4.0.5), omitted `match`, and pointed an
installed user at `.claude/commands/` skills that only exist in this repo.

The summary is data now (`nodus.cli.stability.SUMMARY`), each line naming the
index rows it covers. These tests parse the index's tables, so a tier changed
in either place without the other fails here.
"""

import io
import re
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus.cli.cli import main as cli_main  # noqa: E402
from nodus.cli.stability import INDEX_PATH, SUMMARY, TIERS, render  # noqa: E402

import nodus  # noqa: E402

_PKG = Path(nodus.__file__).resolve().parent  # the package under test: src/ in development, the wheel in installed mode

_ROW = re.compile(r"^\|\s*(?P<surface>.+?)\s*\|\s*(?P<tier>[^|]+?)\s*\|")


def _index_rows() -> dict[str, list[str]]:
    """First cell -> tiers, from every table row in the index."""
    rows: dict[str, list[str]] = {}
    for line in (_REPO / INDEX_PATH).read_text(encoding="utf-8").splitlines():
        # A `\|` inside a cell is an escaped pipe, not a column break.
        m = _ROW.match(line.replace("\\|", "\0"))
        if not m:
            continue
        surface = m["surface"].replace("\0", "\\|")
        if surface in ("Surface", "Module", "Tier") or set(surface) <= set("-: "):
            continue
        rows.setdefault(surface, []).append(m["tier"].strip())
    return rows


def _stability_output() -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli_main(["nodus", "stability"])
    assert code == 0
    return buf.getvalue()


class SummaryAgreesWithIndex(unittest.TestCase):
    # closes: #1098
    def test_every_named_row_exists_once_with_the_printed_tier(self):
        rows = _index_rows()
        problems = []
        for tier, label, _detail, names in SUMMARY:
            for name in names:
                found = rows.get(name)
                if found is None:
                    problems.append(f"{label or '(continued)'}: no index row {name!r}")
                elif len(found) != 1:
                    problems.append(f"{name!r} appears {len(found)} times in the index")
                elif found[0] != tier:
                    problems.append(f"{name!r}: index says {found[0]!r}, nodus stability prints {tier!r}")
        self.assertEqual(problems, [])

    def test_every_stdlib_module_is_in_the_index_and_the_summary(self):
        """A module added to `stdlib/` must get a tier: `std:loop` had none for
        nine releases."""
        modules = sorted(
            p.stem for p in (_PKG / "stdlib").glob("*.nd")
        )
        index_text = (_REPO / INDEX_PATH).read_text(encoding="utf-8")
        printed = render()
        missing_index = [m for m in modules if f"`std:{m}`" not in index_text]
        missing_cli = [m for m in modules if f"std:{m}" not in printed]
        self.assertEqual(missing_index, [])
        self.assertEqual(missing_cli, [])

    def test_every_module_a_line_covers_is_printed(self):
        """The experimental stdlib line wraps; a module named in its rows but
        dropped from the printed text would pass the tier check."""
        printed = render()
        for _tier, _label, _detail, names in SUMMARY:
            for name in names:
                for module in re.findall(r"std:\w+", name):
                    self.assertIn(module, printed)


class OutputSaysWhatIsTrue(unittest.TestCase):
    # closes: #1098
    def test_no_claim_that_break_continue_or_match_are_missing(self):
        out = _stability_output()
        self.assertNotIn("NOT YET IMPLEMENTED", out)
        self.assertIn("break/continue", out)
        self.assertIn("match", out)

    def test_no_pointer_into_the_repo_checkout(self):
        out = _stability_output()
        self.assertNotIn(".claude/commands", out)
        self.assertNotIn("-freeze", out)
        self.assertIn("https://github.com/Masterplanner25/Nodus/blob/", out)
        self.assertIn(INDEX_PATH, out)

    def test_tiers_print_in_order_and_ascii(self):
        out = _stability_output()
        positions = [out.index(f"{heading} --") for heading, _, _ in TIERS]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(out.isascii(), "BUG-131: cp1252 consoles print non-ASCII as mojibake")

    def test_the_old_prose_is_gone_from_cli_py(self):
        """The source half: the hardcoded block must not come back beside the data."""
        source = (_PKG / "cli" / "cli.py").read_text(encoding="utf-8")
        self.assertNotIn("NOT YET IMPLEMENTED", source)
        self.assertNotIn("[Phase B]", source)


if __name__ == "__main__":
    unittest.main()
