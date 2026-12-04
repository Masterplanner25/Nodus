"""The memory, tool and agent commands are clients of a running server (#1141).

`nodus memory-put/get/delete/keys`, `tool-call` and `agent-call` acted on the
CLI process's own memory store and registries, which die with it. So
`memory-put k` then `memory-get k` printed `null`, and `agent-call` could never
reach an agent, since no CLI process can register one. The only test called the
commands several times inside one process, which is exactly where the store
survives, so it passed.

They now talk to `nodus serve`, which holds the store and the registries for its
lifetime and already answers each operation, as `nodus snapshot` does. These
tests run each command in its own process, which is how a user runs them.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

import nodus  # noqa: E402
from nodus.services.agent_runtime import AGENT_REGISTRY, register_agent  # noqa: E402
from nodus.services.memory_runtime import GLOBAL_MEMORY_STORE  # noqa: E402
from nodus.services.server import run_in_thread  # noqa: E402

_COMMANDS = ("tool-call", "agent-call", "memory-get", "memory-put", "memory-delete", "memory-keys")


def _cli(*args, port):
    env = dict(os.environ, PYTHONPATH=str(_REPO / "src"))
    env.pop("NODUS_SERVER_TOKEN", None)
    return subprocess.run(
        [sys.executable, "-m", "nodus", *args, "--port", str(port)],
        cwd=tempfile.gettempdir(), env=env, capture_output=True, text=True, timeout=120,
    )


# closes: #1141
class TheCommandsTalkToTheServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.thread = run_in_thread("127.0.0.1", 0, allowed_paths=["."])
        cls.port = cls.server.server_address[1]
        time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        AGENT_REGISTRY.clear()
        GLOBAL_MEMORY_STORE.load_snapshot({})

    tearDown = setUp

    def test_a_value_written_by_one_process_is_read_by_the_next(self):
        """The issue's reproduction: it printed `null`."""
        put = _cli("memory-put", "topic", "--json", '{"n": 1}', port=self.port)
        self.assertEqual(put.returncode, 0, put.stderr)
        got = _cli("memory-get", "topic", port=self.port)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(json.loads(got.stdout), {"n": 1})
        keys = _cli("memory-keys", port=self.port)
        self.assertEqual(json.loads(keys.stdout), ["topic"])

    def test_a_key_with_a_space_round_trips_through_delete(self):
        """The key travels in the URL, so the server must decode it: the stdlib
        server's DELETE route read the raw path, unlike FastAPI's."""
        _cli("memory-put", "a b", "--json", '"v"', port=self.port)
        deleted = _cli("memory-delete", "a b", port=self.port)
        self.assertEqual(deleted.returncode, 0, deleted.stderr)
        self.assertEqual(json.loads(deleted.stdout), True)
        self.assertEqual(json.loads(_cli("memory-keys", port=self.port).stdout), [])

    def test_agent_call_reaches_an_agent_the_server_has(self):
        """It could never succeed before: a CLI process cannot register one."""
        register_agent("echo", lambda payload: {"echoed": payload})
        done = _cli("agent-call", "echo", "--json", '{"q": 2}', port=self.port)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["result"], {"echoed": {"q": 2}})

    def test_tool_call_runs_on_the_server(self):
        done = _cli("tool-call", "nodus_check", "--json", '{"code": "print(1)", "filename": "x.nd"}', port=self.port)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(json.loads(done.stdout)["ok"])


class WithNoServer(unittest.TestCase):
    def test_every_command_says_so_in_one_line_and_exits_1(self):
        port = 9  # discard: nothing listens there
        argv = {
            "tool-call": ("tool-call", "t", "--json", "{}"),
            "agent-call": ("agent-call", "a", "--json", "{}"),
            "memory-get": ("memory-get", "k"),
            "memory-put": ("memory-put", "k", "--json", "1"),
            "memory-delete": ("memory-delete", "k"),
            "memory-keys": ("memory-keys",),
        }
        self.assertEqual(sorted(argv), sorted(_COMMANDS))
        for command, args in argv.items():
            with self.subTest(command=command):
                done = _cli(*args, port=port)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("cannot reach a Nodus server", done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(done.stdout, "")


class NoCommandActsOnItsOwnProcess(unittest.TestCase):
    def test_the_cli_does_not_call_the_in_process_operations(self):
        """A source assertion: behaviour alone passes whenever a test happens to
        run the commands in one process, which is how the old test passed."""
        source = (Path(nodus.__file__).resolve().parent / "cli" / "cli.py").read_text(encoding="utf-8")
        for name in ("tool_call_result", "agent_call_result", "memory_get_result",
                     "memory_put_result", "memory_delete_result", "memory_keys_result"):
            self.assertFalse(name in source, f"cli.py still uses {name}")

    def test_each_command_declares_the_server_flags(self):
        from nodus.cli.commands import COMMANDS

        for command in _COMMANDS:
            with self.subTest(command=command):
                self.assertLessEqual({"--host", "--port", "--auth-token"}, set(COMMANDS[command].with_values))


if __name__ == "__main__":
    unittest.main()
