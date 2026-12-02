"""Closed-issue test for #1084: `nodus profile` did not see imported-module code.

A function imported from another file showed its call count and 0.0 ms, and
none of the instructions it executed were counted. Since 5.17.0 (#987) module
code runs on its own module VM, and the profiler was attached only to the entry
file's VM. `derive_child_vm` already handed the coverage observer down for the
same reason (#1015); it hands down the profiler now too.

Two smaller defects in the same command: `--json` dropped the program's own
output (it now travels in the payload's `stdout` field, so stdout stays one
JSON document), and `nodus profile --help` listed no options.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

import nodus as lang  # noqa: E402
from nodus.cli.commands import COMMANDS, command_help  # noqa: E402

ITERATIONS = 2000

HEAVY = f"""
export fn heavy() {{
    let total = 0i
    let i = 0i
    while (i < {ITERATIONS}i) {{
        total = total + i
        i = i + 1i
    }}
    return total
}}
"""

MAIN = """
import "./heavy.nd" as h
print("from the program")
print(h.heavy())
"""


class ImportedCodeIsProfiled(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, self._cwd)
        with open("heavy.nd", "w", encoding="utf-8") as f:
            f.write(HEAVY)
        with open("main.nd", "w", encoding="utf-8") as f:
            f.write(MAIN)

    def _profile(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = lang.main(["nodus", "profile", "main.nd", "--time-limit", "30", "--json", *extra])
        self.assertEqual(code, 0, out.getvalue())
        return json.loads(out.getvalue())

    # closes: #1084
    def test_an_imported_function_has_its_time_and_opcodes(self):
        payload = self._profile()
        heavy = next(f for f in payload["functions"] if f["name"] == "heavy")
        self.assertEqual(heavy["calls"], 1)
        self.assertGreater(heavy["time_ms"], 0.0)
        # Two ADDs per iteration of the imported loop; the entry file has none.
        self.assertGreaterEqual(payload["opcodes"].get("ADD", 0), 2 * ITERATIONS)
        self.assertGreaterEqual(payload["opcodes"].get("LT", 0), ITERATIONS)

    # closes: #1084
    def test_json_carries_the_programs_output(self):
        payload = self._profile()
        self.assertEqual(payload["stdout"], f"from the program\n{sum(range(ITERATIONS))}\n")

    def test_help_lists_every_flag_profile_takes(self):
        text = command_help("profile")
        with_values, no_values = COMMANDS["profile"].flags
        for flag in sorted(with_values | no_values):
            with self.subTest(flag=flag):
                self.assertIn(flag, text)


if __name__ == "__main__":
    unittest.main()
