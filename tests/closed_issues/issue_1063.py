"""Closed-issue test for #1063: the REPL ran only the first snippet of a session.

`nodus repl` reuses one `ModuleLoader` for the whole session, and resolved each
snippet's imports through `loader._build_metadata("<repl>", source=src)`. #571
(the fix for #457, 5.4.0) made a reused loader refuse different source under one
module name, so every snippet after the first failed:

    module '<repl>' was already compiled from different source by this loader

The refusal is right for the loader; the REPL was the caller still relying on
the old silent memo. Each snippet now resolves its imports under its own module
id. Compilation still uses `"<repl>"`, which the compiler special-cases for
REPL name resolution, so bindings and functions carry across snippets as before.

Nothing caught it because every REPL test ran one snippet on a fresh loader. A
REPL session is several snippets on one loader, so that is what these drive.
"""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus.runtime.module_loader import ModuleLoader  # noqa: E402
from nodus.tooling.repl import _execute_source, _make_fresh_state  # noqa: E402


class _Session:
    """One REPL session: one state, one loader, as `run_repl` holds them."""

    def __init__(self, project_root: str):
        self.state = _make_fresh_state()
        self.loader = ModuleLoader(project_root=project_root)

    def run(self, src: str) -> str:
        buf = io.StringIO()
        with redirect_stdout(buf):
            _execute_source(self.state, self.loader, src)
        return buf.getvalue()


class ASessionRunsEverySnippetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, self._cwd)
        self.session = _Session(self._tmp.name)

    # closes: #1063
    def test_a_binding_from_one_snippet_is_visible_in_the_next(self):
        self.session.run("let x = 1i\n")
        self.assertEqual(self.session.run("print(x)\n").strip(), "1")

    # closes: #1063
    def test_a_function_defined_at_the_prompt_can_be_called(self):
        self.session.run("fn add(a, b) { return a + b }\n")
        self.assertEqual(self.session.run("print(add(1i, 2i))\n").strip(), "3")

    # closes: #1063
    def test_many_distinct_snippets_in_one_session(self):
        self.session.run("let total = 0i\n")
        for i in range(1, 6):
            self.session.run(f"total = total + {i}i\n")
        self.assertEqual(self.session.run("print(total)\n").strip(), "15")

    # closes: #1063
    def test_a_later_snippet_imports_after_an_earlier_one_did_not(self):
        Path(self._tmp.name, "helper.nd").write_text(
            "export fn twice(n) { return n * 2i }\n", encoding="utf-8"
        )
        self.session.run("let base = 21i\n")
        self.session.run('import { twice } from "./helper.nd"\n')
        self.assertEqual(self.session.run("print(twice(base))\n").strip(), "42")

    def test_repeating_a_snippet_still_runs_it_again(self):
        """The memo used to match an identical snippet, so this one passed
        before the fix too. Kept so a fix that skipped re-execution would
        show."""
        self.session.run("let n = 0i\n")
        self.session.run("n = n + 1i\n")
        self.session.run("n = n + 1i\n")
        self.assertEqual(self.session.run("print(n)\n").strip(), "2")


class TheCommandRunsASessionTests(unittest.TestCase):
    """End to end, as the reproduction in the issue did it."""

    # closes: #1063
    def test_piped_session_defines_then_uses(self):
        env = dict(os.environ, PYTHONPATH=str(_REPO_ROOT / "src"))
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run(
                [sys.executable, "-m", "nodus", "repl"],
                input="let x = 1\nfn add(a, b) { return a + b }\nprint(add(x, 2))\n:quit\n",
                capture_output=True, text=True, cwd=td, env=env, timeout=60,
            )
        out = proc.stdout + proc.stderr
        self.assertNotIn("already compiled from different source", out)
        self.assertIn("3", out.split("nodus>")[-2] if out.count("nodus>") >= 3 else out)


if __name__ == "__main__":
    unittest.main()
