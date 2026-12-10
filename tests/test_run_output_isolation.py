"""GHSA-v7q6-mggc-hf2m: programs running at once received each other's output.

A run collected its output by replacing `sys.stdout`, which is one per process.
"""

import ast
import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

SRC = Path(__file__).parents[1] / "src"
sys.path.insert(0, str(SRC))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.orchestration.task_graph import set_default_dispatcher  # noqa: E402
from nodus.services.agent_runtime import register_agent, unregister_agent  # noqa: E402
from nodus.services.server import RuntimeService, start_http_server  # noqa: E402
from nodus.support.run_output import _Switch  # noqa: E402
from nodus.tooling.runner import run_workflow_code  # noqa: E402
from nodus.vm.vm import VM  # noqa: E402
from nodus_lang_workflow.runner import reset_default_workflow_runner  # noqa: E402


def _busy(tag):
    return (f'print("{tag} start")\nlet i = 0i\nwhile (i < 1000i) {{ i = i + 1i }}\nprint("{tag} end")\n')


def _together(count, work):
    """`work(n)` on *count* threads at once, and what each returned."""
    results, errors, gate = {}, [], threading.Barrier(count)

    def go(n):
        gate.wait()
        try:
            results[n] = work(n)
        except BaseException as err:
            errors.append(err)

    threads = [threading.Thread(target=go, args=(n,)) for n in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]
    return [results[n] for n in range(count)]


def _run(source, **host):
    rt = NodusRuntime(timeout_ms=None, max_steps=None)
    try:
        for name, (function, arity) in host.items():
            rt.register_function(name, function, arity=arity)
        return rt.run_source(source)
    finally:
        rt.shutdown()


class _Case(unittest.TestCase):

    def setUp(self):
        self.before = sys.stdout, sys.stderr

    def tearDown(self):
        # Whatever a test did, the process has its own streams back.
        self.assertIs(sys.stdout, self.before[0])
        self.assertIs(sys.stderr, self.before[1])


class EachRunGetsItsOwnTests(_Case):

    def test_runtimes_on_several_threads(self):
        def work(n):
            return [_run(_busy(f"{n}.{k}"))["stdout"].split("\n")[:2] for k in range(5)]

        self.assertEqual(_together(6, work), [
            [[f"{n}.{k} start", f"{n}.{k} end"] for k in range(5)] for n in range(6)])

    def test_workflow_run_by_the_runner(self):
        def work(n):
            code = f'workflow w {{\n    step a {{\n        print("{n}")\n        return 1i\n    }}\n}}\n'
            result, _vm = run_workflow_code(VM([], {}, code_locs=[]), code, workflow_name="w")
            return result["ok"], result["stdout"].strip()

        self.assertEqual(_together(4, work), [(True, str(n)) for n in range(4)])

    def test_what_a_host_function_prints(self):
        def work(n):
            def say():
                print(f"out {n}")
                print(f"err {n}", file=sys.stderr)
                time.sleep(0.05)
                print(f"out {n} again")

            result = _run("say()\n", say=(say, 0))
            return result["stdout"], result["stderr"]

        self.assertEqual(_together(4, work), [
            (f"out {n}\nout {n} again\n", f"err {n}\n") for n in range(4)])

    def test_one_runs_output_limit_does_not_stop_another(self):
        def work(n):
            rt = NodusRuntime(timeout_ms=None, max_steps=None, max_stdout_chars=100)
            try:
                return rt.run_source(("print(\"" + "x" * 30 + "\")\n") * (5 if n == 0 else 2))["ok"]
            finally:
                rt.shutdown()

        self.assertEqual(_together(5, work), [False, True, True, True, True])

    def test_a_run_inside_a_run(self):
        def inner():
            return _run('print("inside")\n')["stdout"].strip()

        result = _run('print("before")\nlet got = inner()\nprint("got \\(got)")\n', inner=(inner, 0))
        self.assertEqual(result["stdout"], "before\ngot inside\n")


class ServeTests(_Case):

    def test_each_client_gets_its_own_programs_output(self):
        # Not the default budget of 200 ms, which a busy machine can use up.
        service = RuntimeService(timeout_ms=60_000)
        self.addCleanup(service.close)
        # The built-in server, which answers on threads; FastAPI may be installed here.
        with mock.patch.dict(sys.modules, {"fastapi": None, "uvicorn": None}):
            server = start_http_server(service, "127.0.0.1", 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def work(n):
                out = []
                for k in range(4):
                    request = urllib.request.Request(
                        f"http://127.0.0.1:{server.server_address[1]}/execute",
                        data=json.dumps({"code": f'let i = 0i\nwhile (i < 300i) {{ i = i + 1i }}\nprint("{n}.{k}")'}).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(request, timeout=60) as response:
                        reply = json.loads(response.read())
                    out.append(reply["stdout"].strip() if reply["ok"] else reply["error"]["message"])
                return out

            self.assertEqual(_together(6, work), [[f"{n}.{k}" for k in range(4)] for n in range(6)])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


class ServeResumeTests(_Case):
    """Resumes ran on whichever VM ran last, so two at once ran each other's steps."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict("os.environ", {"NODUS_RUN_STATE_ROOT": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        reset_default_workflow_runner()
        self.addCleanup(reset_default_workflow_runner)
        self.addCleanup(set_default_dispatcher, None)
        self.service = RuntimeService(timeout_ms=60_000)
        self.addCleanup(self.service.close)

    def _start(self, tag):
        return self.service.workflow_run({"workflow": "w", "code": (
            f'workflow w {{\n    state who = "{tag}"\n'
            f'    step a {{ return workflow_wait("go", "{tag}", {{}}) }}\n'
            '    step b after a {\n        let i = 0i\n        while (i < 300i) { i = i + 1i }\n'
            f'        print("{tag}")\n        return who\n    }}\n}}\n')})["graph_id"]

    def _resume(self, route, graph_id, **more):
        reply = getattr(self.service, route)({"graph_id": graph_id, "resume_payload": {}, **more})
        return reply["result"]["steps"]["b"], reply["stdout"]

    def test_runs_resumed_at_once(self):
        for route in ("workflow_resume", "workflow_replay"):
            with self.subTest(route):
                ids = [self._start(f"c{n}") for n in range(5)]
                self.assertEqual(_together(5, lambda n: self._resume(route, ids[n])),
                                 [(f"c{n}", f"c{n}\n") for n in range(5)])

    def test_a_resume_does_not_use_the_vm_that_ran_last(self):
        graph_id = self._start("mine")
        self.service.execute({"code": 'let i = 1i\n'})
        theirs = self.service.last_vm
        with mock.patch.object(theirs, "run_closure", side_effect=AssertionError("their VM")):
            self.assertEqual(self._resume("workflow_resume", graph_id), ("mine", "mine\n"))
        self.assertIsNot(self.service.last_vm, theirs)

    def test_requests_for_one_session_take_turns(self):
        session = self.service.create_session()["session"]
        self.service.execute({"session": session, "code": "let n = {\"v\": 0i}\n"})

        def work(k):
            return [self.service.execute({"session": session, "code": _busy(f"{k}.{j}")})["stdout"] for j in range(4)]

        self.assertEqual(_together(4, work), [
            [f"{k}.{j} start\n{k}.{j} end\n" for j in range(4)] for k in range(4)])

    def test_a_refused_request_is_not_told_about_another(self):
        graph_id = self._start("theirs")
        for bad in ({"session": "nobody"}, {"timeout_ms": -1}):
            reply = self.service.graph_run({"code": "print(1i)", **bad})
            self.assertFalse(reply["ok"])
            self.assertNotIn(graph_id, json.dumps(reply))
            self.assertEqual(reply["tasks"], {})

    def test_nothing_resumes_on_the_vm_that_ran_last(self):
        # The source, because a new route would be the same mistake.
        tree = ast.parse((SRC / "nodus" / "services" / "server.py").read_text(encoding="utf-8"))
        service = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RuntimeService")
        readers = {f.name for f in service.body if isinstance(f, ast.FunctionDef) for n in ast.walk(f)
                   if isinstance(n, ast.Attribute) and n.attr == "last_vm" and isinstance(n.ctx, ast.Load)}
        self.assertEqual(readers, {"tool_call", "agent_call", "memory_get", "memory_put", "memory_delete",
                                   "runtime_info", "runtime_events"})


class TheProcessKeepsItsOwnTests(_Case):

    def test_runs_that_end_out_of_order(self):
        # The second to start ends last: it used to put back the first's buffer.
        def start():
            started, finish = threading.Event(), threading.Event()

            def hold():
                started.set()
                finish.wait(10)

            thread = threading.Thread(target=_run, args=("hold()\n",), kwargs={"hold": (hold, 0)})
            thread.start()
            self.assertTrue(started.wait(10))
            return lambda: (finish.set(), thread.join())

        end_first, end_second = start(), start()
        self.assertIsInstance(sys.stdout, _Switch)
        end_first()
        end_second()
        # tearDown checks that the process's own streams are back.

    def test_a_thread_in_no_run_writes_to_the_real_stream(self):
        # A host's log line used to be returned to whichever guest was running.
        real = io.StringIO()
        with contextlib.redirect_stdout(real):
            def log_elsewhere():
                thread = threading.Thread(target=print, args=("the host's own",))
                thread.start()
                thread.join()

            result = _run('print("a")\nlog()\nprint("b")\n', log=(log_elsewhere, 0))
        self.assertEqual(result["stdout"], "a\nb\n")
        self.assertEqual(real.getvalue(), "the host's own\n")

    def test_a_tool_may_redirect_its_own_output(self):
        inner = io.StringIO()

        def quiet():
            with contextlib.redirect_stdout(inner):
                print("hidden")
            print("shown")

        self.assertEqual(_run("quiet()\n", quiet=(quiet, 0))["stdout"], "shown\n")
        self.assertEqual(inner.getvalue(), "hidden\n")

    def test_streams_look_like_the_one_written_to(self):
        seen = {}

        def look():
            seen["inside"] = hasattr(sys.stdout, "getvalue")
            thread = threading.Thread(target=lambda: seen.update(outside=sys.stdout.encoding))
            thread.start()
            thread.join()

        real = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        with contextlib.redirect_stdout(real):
            _run("look()\n", look=(look, 0))
        self.assertEqual(seen, {"inside": True, "outside": "cp1252"})

    def test_no_stdout_at_all(self):
        # pythonw has none, and a run there has always worked.
        with mock.patch.object(sys, "stdout", None):
            self.assertEqual(_run('print("x")\n')["stdout"], "x\n")
            self.assertIsNone(sys.stdout)

    def test_a_run_that_fails(self):
        self.assertFalse(_run('print("x")\nthrow "boom"\n')["ok"])


class ThreadsNodusStartsTests(_Case):
    """An agent's handler runs on a thread when it has a deadline, or in a step."""

    def setUp(self):
        super().setUp()

        def handler(_payload):
            print("from the agent")
            return "ok"

        register_agent("chatty", handler)
        self.addCleanup(unregister_agent, "chatty")

    def test_a_call_with_a_deadline(self):
        rt = NodusRuntime(timeout_ms=None, max_steps=None, agent_timeout_ms=10_000)
        try:
            result = rt.run_source('agent_call("chatty", {})\n')
        finally:
            rt.shutdown()
        self.assertIn("from the agent", result["stdout"])

    def test_a_call_in_a_workflow_step(self):
        result = _run('workflow w {\n    step a { return action agent "chatty" with {} }\n}\nrun_workflow(w)\n')
        self.assertTrue(result["ok"], result["error"])
        self.assertIn("from the agent", result["stdout"])

    def test_a_handler_that_outlives_its_run(self):
        release, done = threading.Event(), threading.Event()

        def slow(_payload):
            release.wait(10)
            print("too late")
            done.set()

        register_agent("slow", slow)
        self.addCleanup(unregister_agent, "slow")
        real = io.StringIO()
        with contextlib.redirect_stdout(real):
            rt = NodusRuntime(timeout_ms=None, max_steps=None, agent_timeout_ms=50)
            try:
                result = rt.run_source('agent_call("slow", {})\nprint("moved on")\n')
            finally:
                rt.shutdown()
            release.set()
            done.wait(10)
        self.assertNotIn("too late", result["stdout"])
        self.assertIn("too late", real.getvalue())


class SourceTests(unittest.TestCase):

    def test_nothing_else_replaces_the_process_streams(self):
        # A second place doing it is this defect again. These two are a process that
        # runs one program: a debugger, and a CLI command.
        found = set()
        for path in SRC.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                name = getattr(getattr(node, "func", None), "id", None) or getattr(getattr(node, "func", None), "attr", None)
                replaced = isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Attribute) and t.attr in ("stdout", "stderr")
                    and isinstance(t.value, ast.Name) and t.value.id in ("sys", "_sys") for t in node.targets)
                if replaced or (isinstance(node, ast.Call) and name in ("redirect_stdout", "redirect_stderr")):
                    found.add(path.relative_to(SRC).as_posix())
        self.assertEqual(found, {"nodus/dap/server.py", "nodus/cli/cli.py"})

    def test_every_thread_that_may_run_a_handler_is_told_its_run(self):
        # The rest start a server, a sweeper, or a worker that only does I/O.
        told = {}
        for path in SRC.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "Thread":
                    target = next(k.value for k in node.keywords if k.arg == "target")
                    if isinstance(target, ast.Call):
                        told[path.name] = told.get(path.name, 0) + 1
        self.assertEqual(told, {"agent_runtime.py": 1, "vm.py": 1, "task_graph.py": 1})


if __name__ == "__main__":
    unittest.main()
