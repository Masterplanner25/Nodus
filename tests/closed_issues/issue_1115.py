"""A module's exports enumerate in one, sorted order (#1115).

`rt.module_fields(m)` listed a module's exports in a different order from one
run to the next: `["clamp", "get", "coalesce"]`, then
`["coalesce", "clamp", "get"]`. The exports dict was built by iterating a set
of names, and a set of strings is ordered by the process's hash seed.
`ModuleLoader._build_exports` now builds it sorted, so every enumeration of a
module's exports agrees, across runs and across processes.

The test runs separate processes with different `PYTHONHASHSEED` values: a
check inside one process could pass by luck.
"""

import os
import subprocess
import sys
import tempfile
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

PROGRAM = """
import "std:utils" as u
import "std:runtime" as rt
import "./lib.nd" as lib
print(rt.module_fields(u))
print(rt.module_fields(lib))
"""
LIB = "export fn zeta() { return 1i }\nexport fn alpha() { return 2i }\nexport fn mid() { return 3i }\n"


def _run_with_seed(directory: str, seed: str) -> str:
    env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONPATH=os.path.join(_REPO, "src"))
    proc = subprocess.run(
        [sys.executable, os.path.join(_REPO, "nodus.py"), "run", "--time-limit", "30", "main.nd"],
        cwd=directory, env=env, capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return proc.stdout


# closes: #1115
class ExportsHaveOneOrder(unittest.TestCase):
    def test_the_same_sorted_order_under_any_hash_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "main.nd"), "w", encoding="utf-8") as fh:
                fh.write(PROGRAM)
            with open(os.path.join(tmp, "lib.nd"), "w", encoding="utf-8") as fh:
                fh.write(LIB)
            outputs = {seed: _run_with_seed(tmp, seed) for seed in ("1", "2", "3", "4")}
        self.assertEqual(len(set(outputs.values())), 1, outputs)
        self.assertEqual(outputs["1"].splitlines(), [
            '["clamp", "coalesce", "get"]',
            '["alpha", "mid", "zeta"]',
        ])


if __name__ == "__main__":
    unittest.main()
