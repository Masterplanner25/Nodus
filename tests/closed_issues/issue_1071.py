"""Closed-issue test for #1071: a `nodus serve` refusal named only the embedding keyword.

Submitted code that called a withheld builtin on `nodus serve` was refused with

    Blocked: subprocess execution is not granted; pass allow_subprocess=True to NodusRuntime to allow it

A server operator never constructs a `NodusRuntime`; they grant with
`--allow-subprocess`. Found at 6.1.0's Stage 5 (F1).

There is one refusing stub for every context, so there is one message. It now
names the server flag *inside* the sentence: `allow_subprocess=True` is the
denial contract embedders and downstream confinement tests match on (pinned
by `tests/test_downstream_contracts.py`, and matched by aindy-runtime's
`test_guest_confinement.py`), so it stays.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.cli.commands import COMMANDS  # noqa: E402
from nodus.runtime.capability import DOMAIN_BUILTIN_GROUPS, GATED_BUILTINS  # noqa: E402
from nodus.services.server import RuntimeService  # noqa: E402

#: One program per gated group, through both routes: the builtin called
#: directly, and the stdlib module that wraps it.
PROGRAMS = {
    "allow_env": [
        'print(env_get("PATH"))',
        'import "std:env" as e\nprint(e.get("PATH"))',
    ],
    "allow_subprocess": [
        'print(subprocess_run(["x"]))',
        'import "std:subprocess" as sp\nprint(sp.run(["x"]))',
    ],
    "allow_network": [
        'print(http_get("http://127.0.0.1:9/"))',
        'import "std:http" as h\nprint(h.get("http://127.0.0.1:9/"))',
    ],
}


def _error(result: dict) -> dict:
    assert not result.get("ok"), f"ran when it should have been refused: {result}"
    return result.get("error") or {}


class ServeRefusalNamesTheServerFlagTests(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory(prefix="nodus1071-")
        os.chdir(self._tmp.name)
        self.service = RuntimeService()

    def tearDown(self):
        self.service.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_the_program_table_covers_every_gated_group(self):
        self.assertEqual(set(PROGRAMS), set(GATED_BUILTINS))

    def test_each_serve_grant_is_a_flag_nodus_serve_declares(self):
        serve_flags = COMMANDS["serve"].no_values
        for flag, group in GATED_BUILTINS.items():
            with self.subTest(flag=flag):
                self.assertIn(group.serve_grant, serve_flags)

    # closes: #1071
    def test_a_server_refusal_names_the_server_flag(self):
        for flag, sources in PROGRAMS.items():
            serve_flag = GATED_BUILTINS[flag].serve_grant
            for src in sources:
                with self.subTest(flag=flag, src=src):
                    error = _error(self.service.execute({"code": src, "filename": "r.nd"}))
                    self.assertEqual(error.get("kind"), "sandbox")
                    self.assertIn(f"nodus serve: {serve_flag}", error.get("message", ""))

    # closes: #1071
    def test_the_embedding_contract_is_unchanged(self):
        """Both contexts still carry `kind` and the `NodusRuntime` keyword."""
        runtime = NodusRuntime()
        for flag, sources in PROGRAMS.items():
            for src in sources:
                for label, result in (
                    ("embedded", runtime.run_source(src, filename="r.nd")),
                    ("serve", self.service.execute({"code": src, "filename": "r.nd"})),
                ):
                    with self.subTest(context=label, flag=flag, src=src):
                        error = _error(result)
                        self.assertEqual(error.get("kind"), "sandbox")
                        self.assertIn(f"pass {flag}=True to NodusRuntime", error.get("message", ""))

    def test_a_domain_extension_names_no_server_flag(self):
        """`nodus serve` has no flag for a domain extension, so none is invented."""
        for group in DOMAIN_BUILTIN_GROUPS.values():
            with self.subTest(group=group.name):
                self.assertIsNone(group.serve_grant)
        error = _error(
            NodusRuntime(extensions=[]).run_source(
                "workflow w { step a { return 1 } }\nprint(run_workflow(w))", filename="r.nd"
            )
        )
        self.assertIn('extensions=["workflow"]', error.get("message", ""))
        self.assertNotIn("nodus serve", error.get("message", ""))


if __name__ == "__main__":
    unittest.main()
