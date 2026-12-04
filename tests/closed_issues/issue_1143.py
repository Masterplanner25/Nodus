"""Stability tiers are stated in one place, and everything else points there (#1143).

`LANGUAGE_STABILITY_INDEX.md` is the authority, and `nodus stability` is held to
it by `issue_1098.py`. Three other places kept their own copy, and each had
drifted: the `nodus --help` footer called orchestration Experimental (Mostly
Stable since 4.0.5) and "stdlib I/O" Stable (`std:http`, `std:env` and
`std:subprocess` are Experimental); `LANGUAGE_SPEC.md` gave Coroutines, Channels
and Projects their pre-4.0.5 tiers; and `EMBEDDING.md` called every constructor
parameter stable.

They point at the index now. These tests keep a tier from being written into
them again, and check that every index row a pointer names still exists, so a
renamed row breaks here rather than leaving a pointer to nothing.
"""

import re
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus.cli.commands import render_help  # noqa: E402

_INDEX = (_REPO / "docs" / "governance" / "LANGUAGE_STABILITY_INDEX.md").read_text(encoding="utf-8")
_SPEC = (_REPO / "docs" / "language" / "LANGUAGE_SPEC.md").read_text(encoding="utf-8")
_EMBEDDING = (_REPO / "docs" / "runtime" / "EMBEDDING.md").read_text(encoding="utf-8")

# A tier stated as fact: "Stable", "Mostly stable", "Experimental", "Internal".
_TIER = re.compile(r"\b(stable|experimental|internal)\b", re.IGNORECASE)


def _first_cells() -> list[str]:
    cells = []
    for line in _INDEX.splitlines():
        if line.startswith("| ") and "---" not in line:
            cells.append(line.split("|")[1].strip())
    return cells


def _spec_stability_lines() -> list[str]:
    return [line for line in _SPEC.splitlines() if line.startswith("Stability:")]


# closes: #1143
class TheSpecPointsAtTheIndex(unittest.TestCase):
    def test_no_stability_line_states_a_tier(self):
        lines = _spec_stability_lines()
        self.assertGreaterEqual(len(lines), 10, "the spec's Stability lines were not found")
        stated = [line for line in lines if _TIER.search(line.split("](", 1)[0].replace("Stability:", ""))]
        self.assertEqual(stated, [], "point at LANGUAGE_STABILITY_INDEX.md instead of stating a tier")

    def test_every_row_a_pointer_names_exists(self):
        cells = _first_cells()
        missing = []
        for line in _spec_stability_lines():
            for row in re.findall(r'"([^"]+)"', line):
                if not any(cell.startswith(row) for cell in cells):
                    missing.append(row)
        self.assertEqual(missing, [], "a pointer names an index row that does not exist")


class TheHelpFooterPointsAtStability(unittest.TestCase):
    def test_it_names_no_surface_with_a_tier(self):
        footer = render_help().split("Stability tiers:", 1)[1]
        footer = footer.split("Use 'nodus <command> --help'", 1)[0]
        self.assertIn("nodus stability", footer)
        # The tier names may be listed; a surface beside one may not.
        for word in ("Orchestration", "workflow", "coroutine", "stdlib", "embedding", "Core language"):
            self.assertNotIn(word, footer)


class EmbeddingDocPointsAtTheIndex(unittest.TestCase):
    def test_section_10_does_not_call_every_parameter_stable(self):
        section = _EMBEDDING.split("## 10.", 1)[1].split("\n## ", 1)[0]
        self.assertIn("LANGUAGE_STABILITY_INDEX.md", section)
        self.assertNotIn("constructor parameters are stable", section)


if __name__ == "__main__":
    unittest.main()
