"""`nodus test` fails a case whose spawned coroutine failed unjoined (#1119).

A case that spawned a coroutine which failed, with nobody waiting on it, was
reported as passed and `nodus test` exited 0; the trace was printed above the
summary and nothing else noticed. #1117 made `nodus run` exit 1 on the same
condition, read from `Scheduler.spawned_failures()`. The runner now reads it
too: a failure that settles while a case runs (its hooks and fixtures
included) fails that case, and one that settles outside every case (the file's
top-level code, `before_all`, `after_all`) is reported against the file.
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.cli.cli import main  # noqa: E402
from nodus.testing.cli import _run_one_file  # noqa: E402

SUITE = '''import "std:test" as t
t.suite("s", fn() {
    t.case("spawns a failure", fn() {
        spawn(fn() { throw "lost" })
        run_loop()
        t.assert(true)
    })
    t.case("clean after it", fn() { t.assert(true) })
    t.case("joined", fn() {
        let k = spawn(fn() { throw "j" })
        try { wait(k) } catch e { t.assert(true) }
    })
    t.case("caught inside", fn() {
        spawn(fn() { try { throw "x" } catch e { } })
        run_loop()
    })
    t.case("already failing", fn() {
        spawn(fn() { throw "also" })
        run_loop()
        t.assert(false)
    })
})
'''

OUTSIDE = '''import "std:test" as t
spawn(fn() { throw "top-level" })
run_loop()
t.suite("s", fn() {
    t.before_all(fn() {
        spawn(fn() { throw "in before_all" })
        run_loop()
    })
    t.case("clean", fn() { t.assert(true) })
})
'''

ASYNC = '''import "std:test" as t
t.suite("a", fn() {
    t.case_async("body throws", fn() { throw "own" })
    t.case_async("spawns a failure", fn() {
        spawn(fn() { throw "child" })
        sleep(1)
    })
    t.case_async("clean", fn() { sleep(1) })
})
'''


def _results(source: str, **kw) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "x_test.nd")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        with contextlib.redirect_stderr(io.StringIO()):
            results = _run_one_file(path, **kw)
    return {" > ".join(r.suite_path + [r.case_name]): r for r in results}


# closes: #1119
class ASpawnedFailureFailsItsCase(unittest.TestCase):
    def test_each_case_answers_for_its_own(self):
        r = _results(SUITE)
        failed = r["s > spawns a failure"]
        self.assertEqual(failed.status, "error")
        self.assertEqual(failed.failure_kind, "spawned_coroutine_error")
        self.assertIn("a spawned coroutine failed: lost", failed.failure_message)
        for name in ("clean after it", "joined", "caught inside"):
            with self.subTest(name):
                self.assertEqual(r[f"s > {name}"].status, "pass", r[f"s > {name}"].failure_message)
        # A case that failed already keeps its own failure.
        self.assertEqual(r["s > already failing"].status, "fail")
        self.assertIn("assert failed", r["s > already failing"].failure_message)
        # Every failure was answered for by a case: nothing for the file.
        self.assertFalse([k for k in r if k.startswith("(spawned coroutines)")])

    def test_outside_every_case_is_the_files(self):
        r = _results(OUTSIDE)
        self.assertEqual(r["s > clean"].status, "pass")
        (outside,) = [v for k, v in r.items() if k.startswith("(spawned coroutines)")]
        self.assertEqual(outside.status, "error")
        self.assertIn("2 spawned coroutines failed outside any test case", outside.failure_message)
        self.assertIn("top-level", outside.failure_message)

    def test_a_filter_does_not_hide_the_files_failure(self):
        r = _results(OUTSIDE, filter_pattern="clean")
        self.assertTrue([k for k in r if k.startswith("(spawned coroutines)")])

    def test_an_async_case_reports_once(self):
        r = _results(ASYNC)
        self.assertEqual(r["a > body throws"].status, "error")
        self.assertEqual(r["a > spawns a failure"].status, "error")
        self.assertEqual(r["a > clean"].status, "pass")
        self.assertFalse([k for k in r if k.startswith("(spawned coroutines)")])

    def test_nodus_test_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "x_test.nd"), "w", encoding="utf-8") as fh:
                fh.write('import "std:test" as t\nt.suite("s", fn() {\n'
                         '    t.case("c", fn() {\n        spawn(fn() { throw "lost" })\n'
                         '        run_loop()\n    })\n})\n')
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = main(["nodus", "test", tmp])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
