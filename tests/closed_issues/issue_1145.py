"""Every hidden command is an alias of a visible one (#1145).

The hidden commands were described as legacy aliases, and four of them were
aliases of nothing: `workflow-plan`, `workflow-checkpoints`, `goal-plan` and
`goal-resume` had no visible form, and the guide told users to run them. Two
more, `package-list` and `test-examples`, were the only way to do what they do.

`nodus workflow plan` and `nodus workflow checkpoints` exist now, and the other
four are visible. A hidden command must name the visible command it is a legacy
form of, and that command must exist, so the next one cannot be hidden with
nothing in front of it.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus.cli.commands import COMMANDS  # noqa: E402

_LEGACY = re.compile(r"legacy form of '([^']+)'")

_FLOW = """workflow w {
    step a { return 1i }
    step b after a { return a + 1i }
}
"""


def _visible(target: str) -> bool:
    """`init`, or `workflow plan`: a visible command, or a subcommand of one."""
    head, _, sub = target.partition(" ")
    entry = COMMANDS.get(head)
    if entry is None or entry.hidden:
        return False
    return not sub or sub in entry.subcommands


def _nodus(*args, cwd):
    env = dict(os.environ, PYTHONPATH=str(_REPO / "src"))
    return subprocess.run(
        [sys.executable, "-m", "nodus", *args],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=120,
    )


# closes: #1145
class EveryHiddenCommandHasAVisibleForm(unittest.TestCase):
    def test_each_names_one_and_it_exists(self):
        problems = []
        for name, entry in COMMANDS.items():
            if not entry.hidden:
                continue
            found = _LEGACY.search(entry.summary)
            if found is None:
                problems.append(f"{name}: names no visible form")
            elif not _visible(found.group(1)):
                problems.append(f"{name}: '{found.group(1)}' is not a visible command")
        self.assertEqual(problems, [])

    def test_the_four_with_no_alias_are_visible(self):
        for name in ("goal-plan", "goal-resume", "package-list", "test-examples"):
            with self.subTest(command=name):
                self.assertFalse(COMMANDS[name].hidden)


class TheNewSubcommandsRunTheSameCode(unittest.TestCase):
    def test_workflow_plan_matches_workflow_dash_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "f.nd").write_text(_FLOW, encoding="utf-8")
            new = _nodus("workflow", "plan", "f.nd", cwd=tmp)
            old = _nodus("workflow-plan", "f.nd", cwd=tmp)
        self.assertEqual(new.returncode, 0, new.stderr)
        self.assertEqual(old.returncode, 0, old.stderr)
        strip = ("graph_id",)
        a, b = json.loads(new.stdout), json.loads(old.stdout)
        for key in strip:
            a.pop(key, None)
            b.pop(key, None)
        self.assertEqual(a["nodes"], ["a", "b"])
        self.assertEqual(a["edges"], b["edges"])
        self.assertEqual(a["levels"], b["levels"])

    def test_workflow_checkpoints_answers_like_its_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            new = _nodus("workflow", "checkpoints", "g_missing", cwd=tmp)
            old = _nodus("workflow-checkpoints", "g_missing", cwd=tmp)
        self.assertEqual((new.returncode, new.stdout, new.stderr), (old.returncode, old.stdout, old.stderr))

    def test_both_are_in_the_workflow_help(self):
        from nodus.cli.commands import command_help

        text = command_help("workflow")
        self.assertIn("  plan <file>", text)
        self.assertIn("  checkpoints <graph_id>", text)


if __name__ == "__main__":
    unittest.main()
