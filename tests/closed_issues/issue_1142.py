"""Server-client commands say "no server" in one line, not a traceback (#1142).

`nodus worker` and `nodus snapshots` (and `snapshot`, `restore`) made their own
HTTP requests, so a refused connection escaped as a Python traceback ending in
`ConnectionRefusedError`. #1141 gave the memory, tool and agent commands one
helper, `_server_call`, that turns no answer into a one-line error; these four
now use it too, and a source assertion keeps any command from opening its own
connection again.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

import nodus  # noqa: E402
from nodus.services.server import run_in_thread  # noqa: E402


def _env():
    env = dict(os.environ, PYTHONPATH=str(_REPO / "src"))
    env.pop("NODUS_SERVER_TOKEN", None)
    return env


def _cli(*args, port):
    return subprocess.run(
        [sys.executable, "-m", "nodus", *args, "--port", str(port)],
        cwd=tempfile.gettempdir(), env=_env(), capture_output=True, text=True, timeout=120,
    )


# closes: #1142
class WithNoServer(unittest.TestCase):
    def test_each_client_says_so_in_one_line_and_exits_1(self):
        port = 9  # discard: nothing listens there
        for args in (("worker",), ("snapshots",), ("snapshot", "s1"), ("restore", "snap1")):
            with self.subTest(command=args[0]):
                done = _cli(*args, port=port)
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("cannot reach a Nodus server", done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)


class WithAServer(unittest.TestCase):
    def test_snapshots_still_answers(self):
        server, _thread = run_in_thread("127.0.0.1", 0, allowed_paths=["."])
        try:
            done = _cli("snapshots", port=server.server_address[1])
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('"snapshots"', done.stdout)

    def test_a_worker_whose_server_goes_away_exits_1_without_a_traceback(self):
        server, _thread = run_in_thread("127.0.0.1", 0, allowed_paths=["."])
        port = server.server_address[1]
        proc = subprocess.Popen(
            [sys.executable, "-m", "nodus", "worker", "--port", str(port)],
            cwd=tempfile.gettempdir(), env=_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            # Read on a thread so a worker that never prints its id fails the
            # test instead of hanging it: before the id line was flushed, a
            # piped worker held it in its buffer and `readline` never returned.
            import threading

            lines = []
            reader = threading.Thread(target=lambda: lines.append(proc.stdout.readline()), daemon=True)
            reader.start()
            reader.join(timeout=60)
            self.assertTrue(lines and lines[0].startswith("worker_id="),
                            f"no worker_id line within 60 s: {lines}")
            server.shutdown()
            server.server_close()
            _out, err = proc.communicate(timeout=60)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        self.assertEqual(proc.returncode, 1, err)
        self.assertIn("cannot reach a Nodus server", err)
        self.assertNotIn("Traceback", err)


class OneDoorToTheServer(unittest.TestCase):
    def test_only_the_helper_opens_a_connection(self):
        """A source assertion: a command that opens its own connection would
        bring the traceback back, and a no-server test only covers the commands
        it names."""
        source = (Path(nodus.__file__).resolve().parent / "cli" / "cli.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("HTTPConnection("), 1)
        helper = source.split("def _server_call(", 1)[1].split("\ndef ", 1)[0]
        self.assertIn("HTTPConnection(", helper)


if __name__ == "__main__":
    unittest.main()
