"""Closed-issue test for #1086: `sleep()` in an auto-run `main()` named a task graph.

`sleep`, `recv` and `yield` outside a coroutine refuse with their own message,
"sleep(ms) outside coroutine — wrap your code in spawn(coroutine(...))..." and
so on. In an auto-run `fn main()` each instead yielded and failed with "Task
yielded during graph execution", naming a graph the program did not have,
while the same body called explicitly as `main()` at the end of the file got
the right message.

The module loader runs `main()` through `VM.run_closure`, inside the temporary
coroutine used for module calls, callbacks and graph tasks (#1050). The three
checks asked `current_coroutine is None`, and that coroutine is not None.
`run_closure(..., as_top_level=True)` now marks it as standing in for top-level
code, and the three checks ask one question, `VM.outside_coroutine()`.

The comparison is against an explicit `main()` call rather than a pinned
string, so the claim tested is the one the fix makes: running `main()` for you
behaves like calling it.
"""

import os
import subprocess
import sys
import tempfile
import unittest

_SRC = os.path.join(os.path.dirname(__file__), "..", "..", "src")
sys.path.insert(0, _SRC)  # noqa: E402

from nodus import NodusRuntime  # noqa: E402

#: Bodies that suspend, and must refuse as they do at top level.
REFUSED = {
    "sleep": ("sleep(10i)", "sleep(ms) outside coroutine"),
    "recv": ("let ch = channel()\nprint(recv(ch))", "recv(channel) outside coroutine"),
    "yield": ("yield 1i", "yield outside coroutine"),
}

#: Bodies that already behaved alike, and must keep doing so.
CONTROLS = {
    "spawn and wait": "fn w() { sleep(5i)\nreturn 7i }\nlet t = spawn(coroutine(w))\nprint(wait(t))",
    "spawn and run_loop": 'fn w() { sleep(5i)\nprint("w") }\nspawn(coroutine(w))\nrun_loop()\nprint("after")',
    "throw": 'throw "boom"',
    "return": "return 3i",
}


def _program(body: str, explicit: bool) -> str:
    return f"fn main() {{\n{body}\n}}\n" + ("main()\n" if explicit else "")


def _outcome(result: dict) -> tuple:
    error = result.get("error") or {}
    return (result["ok"], result["stdout"], error.get("kind"), error.get("message"))


class AutoRunMainRefusesLikeTopLevel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, self._cwd)

    def _run(self, source: str) -> dict:
        return NodusRuntime(timeout_ms=None).run_source(source, filename="m.nd")

    # closes: #1086
    def test_each_suspension_refuses_with_its_own_message(self):
        for name, (body, expected) in REFUSED.items():
            with self.subTest(suspension=name):
                auto = self._run(_program(body, explicit=False))
                self.assertFalse(auto["ok"])
                message = (auto.get("error") or {}).get("message", "")
                self.assertIn(expected, message)
                self.assertNotIn("graph", message)

    # closes: #1086
    def test_auto_run_main_behaves_like_an_explicit_call(self):
        cases = {name: body for name, (body, _) in REFUSED.items()} | CONTROLS
        for name, body in cases.items():
            with self.subTest(body=name):
                self.assertEqual(
                    _outcome(self._run(_program(body, explicit=False))),
                    _outcome(self._run(_program(body, explicit=True))),
                )

    def test_nodus_run_gives_the_same_message(self):
        path = os.path.join(self._tmp.name, "m.nd")
        with open(path, "w", encoding="utf-8") as f:
            f.write(_program("sleep(10i)", explicit=False))
        result = subprocess.run(
            [sys.executable, "-m", "nodus", "run", "--time-limit", "5", path],
            # The message has an em dash; without this, Windows writes it in the
            # console code page and decoding as UTF-8 fails.
            env={**os.environ, "PYTHONPATH": os.path.abspath(_SRC), "PYTHONIOENCODING": "utf-8"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("sleep(ms) outside coroutine", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
