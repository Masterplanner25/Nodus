"""The README introduces Nodus. It is not where release history goes.

`pyproject.toml` sets `readme = "README.md"`, so this file is the PyPI project
page. From 5.0.0 to 6.0.2 every release wrote a new paragraph above the
`**Recent:**` one instead of replacing it. Release notes grew to fill 460 of the
page's 793 lines, and the paragraph saying what Nodus is sat at line 548. Those
paragraphs now live in `docs/history/release-notes/RELEASE_THEMES_5.0.0-6.0.2.md`.

Nothing failed while the page grew, because every paragraph was true.
These tests check the page's shape instead of its claims.
"""

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"

#: Lines allowed above `## Install`: the badges, what Nodus is, the one Recent
#: paragraph and the upgrade notices. About 70 today. A second release
#: paragraph fits under the bound, and the version-lead check below catches it.
MAX_LINES_BEFORE_INSTALL = 100


class TheReadmeIsNotAReleaseLogTests(unittest.TestCase):
    def setUp(self):
        self.text = README.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()

    def test_one_recent_paragraph(self):
        self.assertEqual(
            self.text.count("**Recent:**"), 1,
            "README.md must hold exactly one **Recent:** paragraph. Replace it at "
            "each release; the version-claims gate reads the version from it.",
        )

    def test_no_paragraph_leads_with_a_release_number(self):
        """`5.13.0 is about ...` is how each piled-up paragraph began."""
        leads = [
            f"README.md:{n}"
            for n, line in enumerate(self.lines, 1)
            if re.match(r"^\d+\.\d+\.\d+ ", line)
        ]
        self.assertEqual(
            [], leads,
            "a paragraph opens with a release number. Release history belongs in "
            "CHANGELOG.md; the README keeps one **Recent:** paragraph.",
        )

    def test_install_is_near_the_top(self):
        self.assertIn("## Install", self.lines)
        position = self.lines.index("## Install")
        self.assertLessEqual(
            position, MAX_LINES_BEFORE_INSTALL,
            f"`## Install` is at line {position + 1}. Something is piling up above "
            "it; the README introduces Nodus and is not a release log.",
        )

    def test_the_description_comes_before_release_news(self):
        description = self.text.index("Nodus is an **orchestration DSL")
        self.assertLess(description, self.text.index("**Recent:**"))
        self.assertLess(description, self.text.index("> [!"))


if __name__ == "__main__":
    unittest.main()
