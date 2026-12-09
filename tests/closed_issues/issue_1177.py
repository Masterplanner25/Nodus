"""Closed-issue test for #1177: no documented `--time-limit` is in milliseconds.

`--time-limit` takes seconds (`_parse_time_limit` multiplies by 1000; the help
says `SECS`). Two examples, PROJECTS.md and the agent skills under `skills/`
gave millisecond figures (`15000`, `5000`, `30000`). The commands still worked,
because a four-hour limit is never reached, but they taught the wrong unit: a
reader who scaled "5000" down to "500" set an eight-minute limit, not half a
second.

The scan reads every tracked file a user or agent copies a command from. A
value of 1000 or more (over 16 minutes) is taken to be a millisecond figure.
Eval records and archived documents are history and are not scanned.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# What a user or an agent copies commands from.
_SCANNED = re.compile(r"^(examples/|docs/|skills/|README\.md$|llms[^/]*\.txt$|src/nodus/llms\.txt$|CLAUDE\.md$)")
_NOT_SCANNED = re.compile(r"^docs/(evals|archive|history)/")
_SUFFIXES = {".md", ".nd", ".txt", ".skill"}

_TIME_LIMIT = re.compile(r"--time-limit[ =](\d+)(?![\d.])")
_MS_LOOKING = 1000


def _tracked_docs() -> list[Path]:
    if (ROOT / ".git").exists():
        listed = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.splitlines()
    else:
        # `nodus_gate --closed-issues --installed` runs this from a copy of the
        # tracked tree with no `.git` in it, so every file there is tracked.
        listed = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()]
    return [
        ROOT / rel
        for rel in listed
        if _SCANNED.match(rel) and not _NOT_SCANNED.match(rel) and Path(rel).suffix in _SUFFIXES
    ]


def test_the_flag_takes_seconds():
    # The premise of the scan below. If the unit ever changes, so must it.
    from nodus.cli.cli import _parse_time_limit

    assert _parse_time_limit({"--time-limit": "5"}) == 5000


def test_the_scan_reads_the_files_it_guards():
    names = {p.relative_to(ROOT).as_posix() for p in _tracked_docs()}
    for expected in (
        "examples/tiny_vm.nd",
        "examples/benchmark.nd",
        "docs/projects/PROJECTS.md",
        "skills/nodus.skill",
        "skills/project-CLAUDE.md",
        "README.md",
    ):
        assert expected in names, expected


def test_the_pattern_finds_a_millisecond_figure():
    assert [int(v) for v in _TIME_LIMIT.findall("nodus run --time-limit 15000 x.nd")] == [15000]
    assert [int(v) for v in _TIME_LIMIT.findall("nodus run --time-limit=5000 x.nd")] == [5000]
    assert _TIME_LIMIT.findall("nodus run --time-limit 30 x.nd") == ["30"]


# closes: #1177
def test_no_documented_time_limit_is_in_milliseconds():
    offenders = []
    for path in _tracked_docs():
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            for value in _TIME_LIMIT.findall(line):
                if int(value) >= _MS_LOOKING:
                    offenders.append(f"{path.relative_to(ROOT).as_posix()}:{lineno}: --time-limit {value}")
    assert not offenders, (
        "--time-limit takes seconds; these look like milliseconds:\n" + "\n".join(offenders)
    )
