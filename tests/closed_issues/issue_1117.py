"""`nodus run` exits 1 when a spawned coroutine fails unjoined (#1117).

A spawned coroutine's failure was printed to stderr and recorded on the
scheduler, and the program then finished: `nodus run` exited 0, so a script or
CI step testing the exit code read the failure as success. Only `NodusRuntime`
read the record (`spawned_errors`), and `run_loop()` emptied it each time it was
called, so a second loop erased the first loop's failures there too.

`Scheduler.spawned_failures()` is now the one record, cumulative for the run.
The runner reports it as `spawned_errors` the way the embedding does, and
`nodus run`, `profile` and `debug` exit 1 on it. A joined failure (`wait(t)`)
still goes only to the waiter, and an embedded `result["ok"]` is still true.
"""

import contextlib
import inspect
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.builtins import coroutine as coroutine_builtins  # noqa: E402
from nodus.cli.cli import main  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402

FAILS = 'spawn(fn() { throw "boom" })\nrun_loop()\n'
TWO_LOOPS = ('spawn(fn() { throw "a" })\nprint(run_loop())\n'
             'spawn(fn() { throw "b" })\nprint(run_loop())\n')
CLEAN = 'spawn(fn() { print("fine") })\nrun_loop()\n'
JOINED = ('let t = spawn(fn() { throw "joined" })\n'
          'try { wait(t) } catch e { print("caught " + e.message) }\nrun_loop()\n')
CAUGHT_INSIDE = 'spawn(fn() { try { throw "x" } catch e { print("handled") } })\nrun_loop()\n'
# A workflow step runs as a coroutine too. An attempt that is retried is not a
# failure, and a step's final failure is returned in `failed`: the program asked.
RETRIED_STEP = ('let c = {"n": 0i}\nworkflow w {\n'
                '    step s with { retries: 2, retry_delay_ms: 1 } {\n'
                '        c["n"] = c["n"] + 1i\n        if (c["n"] < 3i) { throw "flaky" }\n'
                '        return "ok"\n    }\n}\nprint(run_workflow(w)["statuses"])\n')
FAILED_STEP = 'workflow w {\n    step s { throw "bad" }\n}\nprint(run_workflow(w)["failed"])\n'


def _cli(command: str, source: str) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "prog.nd")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        out, err = io.StringIO(), io.StringIO()
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["nodus", command, "--time-limit", "30", path])
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()


# closes: #1117
class TheExitCodeReportsAFailedCoroutine(unittest.TestCase):
    def test_run_exits_1_and_says_why(self):
        code, _out, err = _cli("run", FAILS)
        self.assertEqual(code, 1)
        self.assertIn("boom", err)
        self.assertIn("Error: 1 spawned coroutine failed (reported above).", err)

    def test_profile_exits_1(self):
        code, _out, _err = _cli("profile", FAILS)
        self.assertEqual(code, 1)

    def test_every_loop_counts(self):
        code, out, err = _cli("run", TWO_LOOPS)
        self.assertEqual(code, 1)
        self.assertIn("Error: 2 spawned coroutines failed", err)
        # Each run_loop() still returns only the failures it saw.
        self.assertEqual(out.split(), ['["a"]', '["b"]'])

    def test_no_failure_exits_0(self):
        for name, source in (("clean", CLEAN), ("joined", JOINED), ("caught inside", CAUGHT_INSIDE),
                             ("step retried to success", RETRIED_STEP), ("failed step", FAILED_STEP)):
            with self.subTest(name):
                code, _out, err = _cli("run", source)
                self.assertEqual(code, 0, err)
                self.assertNotIn("spawned coroutine", err)


# closes: #1117
class EmbeddedSpawnedErrorsAreTheWholeRun(unittest.TestCase):
    def test_a_second_loop_keeps_the_first_failure(self):
        result = NodusRuntime().run_source(TWO_LOOPS)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result.get("spawned_errors", [])), 2)

    def test_a_retried_attempt_is_not_listed(self):
        # It was: two errors listed for a step that then completed.
        result = NodusRuntime(timeout_ms=None).run_source(RETRIED_STEP)
        self.assertTrue(result["ok"], result)
        self.assertIn('{"s": "completed"}', result["stdout"])
        self.assertEqual(result.get("spawned_errors", []), [])

    def test_a_failed_step_is_still_listed_embedded(self):
        # Unchanged: embedders have always seen a step's final failure here.
        result = NodusRuntime(timeout_ms=None).run_source(FAILED_STEP)
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(result.get("spawned_errors", [])), 1)

    def test_a_joined_failure_is_not_listed(self):
        result = NodusRuntime().run_source(JOINED)
        self.assertTrue(result["ok"])
        self.assertEqual(result.get("spawned_errors", []), [])

    def test_run_loop_no_longer_empties_the_record(self):
        # The behavioural tests above go red without this; the source check
        # names the line that did it.
        source = inspect.getsource(coroutine_builtins)
        start = source.index("def builtin_run_loop")
        body = source[start:source.index("\n    def ", start + 1)]
        self.assertNotIn("_coroutine_errors = []", body)


if __name__ == "__main__":
    unittest.main()
