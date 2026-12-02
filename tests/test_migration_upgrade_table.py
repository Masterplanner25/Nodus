"""Every release since 5.0.0 is accounted for in `what-can-stop-working.md`.

The table of changes that can break a working setup lived in a maintainer file
(`.claude/commands/release-sequence.md`) until 2026-12-02, where users were sent
to read it. It had no rows for 5.0.3, whose per-runtime memory (#185) and
frame cap on a bare `VM()` (#387) both change behaviour, and nothing said
whether 5.0.1, 5.0.2, 5.2.0, 5.7.1 or 5.15.1 had been checked or skipped.

Now each released version must appear in the guide: in the release table if it
has a row, or under *Releases with no rows* with the reason. A release cut
without either fails here, which is the point: an absence must be recorded as
checked.
"""

import re
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
GUIDE = _REPO / "docs" / "migration" / "what-can-stop-working.md"
CHANGELOG = _REPO / "CHANGELOG.md"

_VERSION = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\]", re.MULTILINE)
_ROW_VERSION = re.compile(r"^\| (\d+\.\d+\.\d+) \|", re.MULTILINE)
_FIRST = (5, 0, 1)


def _released() -> set[str]:
    text = CHANGELOG.read_text(encoding="utf-8")
    return {
        ".".join(m.groups())
        for m in _VERSION.finditer(text)
        if tuple(int(g) for g in m.groups()) >= _FIRST
    }


def _sections() -> tuple[set[str], set[str]]:
    text = GUIDE.read_text(encoding="utf-8")
    head, sep, rest = text.partition("## Releases with no rows")
    assert sep, "the guide lost its 'Releases with no rows' section"
    no_rows, _, _ = rest.partition("\n## ")
    return set(_ROW_VERSION.findall(head)), set(_ROW_VERSION.findall(no_rows))


class EveryReleaseIsAccountedFor(unittest.TestCase):
    def test_every_release_has_rows_or_a_recorded_reason(self):
        with_rows, without = _sections()
        missing = sorted(_released() - with_rows - without)
        self.assertEqual(missing, [], "add rows to the table, or the release to 'Releases with no rows'")

    def test_no_release_is_in_both_tables(self):
        with_rows, without = _sections()
        self.assertEqual(sorted(with_rows & without), [])

    def test_every_version_named_was_released(self):
        """A typo'd version would satisfy nothing and hide a real gap."""
        with_rows, without = _sections()
        self.assertEqual(sorted((with_rows | without) - _released()), [])

    def test_the_maintainer_file_no_longer_keeps_its_own_copy(self):
        """One table. The old copy lived in release-sequence.md; a second copy is
        how this went stale before."""
        source = (_REPO / ".claude" / "commands" / "release-sequence.md")
        if not source.exists():
            self.skipTest(".claude/ not checked out")
        rows = _ROW_VERSION.findall(source.read_text(encoding="utf-8"))
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
