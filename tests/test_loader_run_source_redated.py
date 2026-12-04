"""`loader.run_source()`'s removal is re-dated to the next major, and registered (#1138).

Its warning said "will be removed in v4.0" from 3.0.1 through 6.1.0: a promise
missed at three majors. The removal now names the register's target, and the
register carries it, so the warning, `staged_flips.json` and
`nodus check --staged` cannot name different versions again.

Reported (open): #1138 -- the removal itself happens at 7.0.0.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))  # noqa: E402

from nodus.tooling.loader import run_source  # noqa: E402

_REGISTER = REPO / "src" / "nodus" / "support" / "staged_flips.json"


class RedatedRemovalTests(unittest.TestCase):
    def setUp(self):
        self.register = json.loads(_REGISTER.read_text(encoding="utf-8"))

    def _warning(self) -> str:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            run_source("let x = 1")
        messages = [str(w.message) for w in caught if issubclass(w.category, DeprecationWarning)]
        self.assertTrue(messages)
        return messages[0]

    def test_the_warning_names_the_registers_target(self):
        message = self._warning()
        self.assertIn(f"removed in {self.register['target']}", message)
        self.assertNotIn("v4.0", message)

    def test_the_removal_is_registered(self):
        entry = self.register["flips"].get("loader-run-source")
        self.assertIsNotNone(entry, sorted(self.register["flips"]))
        self.assertEqual(entry["issue"], 1138)

    def test_it_stays_a_plain_deprecation_not_a_staged_flip_warning(self):
        """A surface going away, not behaviour changing (support/staging.py)."""
        from nodus.support.staging import StagedFlipWarning

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            run_source("let x = 1")
        self.assertFalse([w for w in caught if issubclass(w.category, StagedFlipWarning)])

    def test_staged_lists_it_as_a_host_api_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ok.nd")
            Path(path).write_text('print("ok")\n', encoding="utf-8")
            env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
            done = subprocess.run(
                [sys.executable, "-m", "nodus", "check", "ok.nd", "--staged"],
                cwd=tmp, capture_output=True, text=True, env=env, timeout=120,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("[host API]    loader-run-source (#1138)", done.stdout)
        self.assertIn(self.register["flips"]["loader-run-source"]["host_api"], done.stdout)
        # Not a source flip: not "[not checked]", and no advice to collect a
        # run report, which could not observe a Python API either.
        self.assertNotIn("[not checked]", done.stdout)
        self.assertNotIn("NODUS_STAGED_FLIP_REPORT", done.stdout)
        self.assertIn("No behaviour changes are staged for", done.stdout)


if __name__ == "__main__":
    unittest.main()
