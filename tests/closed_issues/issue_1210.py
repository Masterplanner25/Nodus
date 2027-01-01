"""The memory, tool and agent commands can name a session (#1210).

Since 6.7.0 the server uses a session's memory only for a request that names the
session, and these six commands had no way to. So they could not reach one.
"""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus.cli import cli  # noqa: E402
from nodus.services import server as server_module  # noqa: E402
from nodus.services.memory_runtime import GLOBAL_MEMORY_STORE  # noqa: E402

_ARGS = {
    "tool-call": ["nodus_check", "--json", '{"code": "print(1)", "filename": "x.nd"}'],
    "agent-call": ["nobody", "--json", "{}"],
    "memory-get": ["k"],
    "memory-put": ["k", "--json", "1"],
    "memory-delete": ["k"],
    "memory-keys": [],
}


# closes: #1210
class SessionFlag(unittest.TestCase):
    def setUp(self):
        GLOBAL_MEMORY_STORE.load_snapshot({})
        self.addCleanup(GLOBAL_MEMORY_STORE.load_snapshot, {})
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("NODUS_SERVER_TOKEN", None)
        self.server, self.thread = server_module.run_in_thread("127.0.0.1", 0, allowed_paths=["."])
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.service = self.server.service
        self.session = self.service.create_session()["session"]

    def _cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["nodus", *args, "--port", str(self.server.server_address[1])])
        return code, out.getvalue(), err.getvalue()

    def _value(self, *args):
        code, out, err = self._cli(*args)
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_each_memory_command_acts_in_the_session_it_names(self):
        self._value("memory-put", "a b", "--json", '"shared"')
        self._value("memory-put", "a b", "--json", '"mine"', "--session", self.session)
        self.assertEqual(self._value("memory-get", "a b"), "shared")
        self.assertEqual(self._value("memory-get", "a b", "--session", self.session), "mine")

        self._value("memory-put", "only here", "--json", "1", "--session", self.session)
        self.assertEqual(self._value("memory-keys"), ["a b"])
        self.assertEqual(sorted(self._value("memory-keys", "--session", self.session)), ["a b", "only here"])

        self.assertEqual(self._value("memory-delete", "a b", "--session", self.session), True)
        self.assertEqual(self._value("memory-get", "a b"), "shared")
        self.assertEqual(self._value("memory-keys", "--session", self.session), ["only here"])

    def test_it_reaches_what_the_sessions_program_stored(self):
        ran = self.service.execute({
            "code": 'import "std:memory" as memory\nmemory.put("from", "the program")',
            "filename": "s.nd", "session": self.session})
        self.assertTrue(ran["ok"], ran)
        self.assertEqual(self._value("memory-get", "from", "--session", self.session), "the program")
        self.assertIsNone(self._value("memory-get", "from"))

    def test_every_command_sends_it(self):
        """An id the server does not have is an answer only a request that
        carried it can get. All six, so a seventh has to be added here."""
        self.assertEqual(set(_ARGS), set(cli._SERVER_CLIENT_COMMANDS))
        for command, args in _ARGS.items():
            with self.subTest(command=command):
                code, out, err = self._cli(command, *args, "--session", "no such&one")
                self.assertEqual(code, 1, out)
                self.assertIn("Unknown session", out + err)

    def test_an_empty_id_is_refused_rather_than_read_as_none(self):
        for command, args in _ARGS.items():
            with self.subTest(command=command):
                code, out, err = self._cli(command, *args, "--session", "")
                self.assertEqual((code, out), (1, ""))
                self.assertIn("--session needs a session id", err)


if __name__ == "__main__":
    unittest.main()
