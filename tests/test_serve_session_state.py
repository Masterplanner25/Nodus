"""GHSA-v7q6-mggc-hf2m: a session's memory and events are its own.

The routes that take no code used whichever VM ran last. When that was a
session's, any client could read, change or delete the memory made private to it.
"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))  # noqa: E402

from nodus.orchestration.task_graph import set_default_dispatcher  # noqa: E402
from nodus.services import server as server_module  # noqa: E402
from nodus.services.memory_runtime import GLOBAL_MEMORY_STORE  # noqa: E402
from nodus.services.server import RuntimeService, start_http_server  # noqa: E402
from nodus_lang_workflow.runner import reset_default_workflow_runner  # noqa: E402

KEY = "session-state-test"
SECRET = "only for this session"


class _Case(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict("os.environ", {"NODUS_RUN_STATE_ROOT": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        reset_default_workflow_runner()
        self.addCleanup(reset_default_workflow_runner)
        self.addCleanup(set_default_dispatcher, None)
        self.addCleanup(GLOBAL_MEMORY_STORE.delete, KEY)
        self.service = RuntimeService(timeout_ms=60_000)
        self.addCleanup(self.service.close)
        self.session = self.service.create_session()["session"]

    def run_in_session(self, code=f'memory_put("{KEY}", "{SECRET}")\n', **more):
        reply = self.service.execute({"code": code, "session": self.session, **more})
        self.assertTrue(reply["ok"], reply["error"])
        return reply


class ARequestThatNamesNoSessionTests(_Case):

    def test_cannot_read_it(self):
        self.run_in_session()
        self.assertNotIn(SECRET, json.dumps([
            self.service.memory_get(KEY), self.service.memory_get(),
            self.service.runtime_events(), self.service.runtime_info()]))

    def test_cannot_change_it(self):
        self.run_in_session()
        self.service.memory_put({"key": KEY, "value": "changed"})
        self.service.memory_delete(KEY)
        self.assertEqual(self.service.memory_get(KEY, self.session)["result"], SECRET)

    def test_whatever_the_session_did(self):
        flow = f'workflow w {{ step a {{ memory_put("{KEY}", "{SECRET}")\n return workflow_wait("go", "x", {{}}) }} step b after a {{ return 1i }} }}\n'
        calls = {
            "execute": {"code": "let a = 1i\n"},
            "graph": {"code": "let a = 1i\n"},
            "graph_run": {"code": "let a = 1i\n"},
            "graph_plan": {"code": "let p = plan_graph([task(fn() { return 1i }, nil)])\n"},
        }
        for route, payload in calls.items():
            with self.subTest(route):
                self.run_in_session()
                getattr(self.service, route)({**payload, "session": self.session})
                self.assertIsNone(self.service.last_vm)
        graph = self.run_in_session(flow + "let r = run_workflow(w)\nprint(r[\"graph_id\"])\n")["stdout"].strip()
        for route in ("workflow_resume", "workflow_replay", "goal_resume", "resume_graph"):
            with self.subTest(route):
                getattr(self.service, route)({"graph_id": graph, "session": self.session, "resume_payload": {}})
                self.assertIsNone(self.service.last_vm)

    def test_resuming_a_graph_the_session_built(self):
        plan = self.service.graph_plan({"session": self.session, "code": (
            f'memory_put("{KEY}", "{SECRET}")\nlet p = plan_graph([task(fn() {{ return 1i }}, nil)])\n')})
        self.service.resume_graph({"graph_id": plan["graph_id"]})
        self.assertNotIn(SECRET, json.dumps(self.service.memory_get(KEY)))
        # Nor once the session is gone and only its VM is left.
        self.service.sessions.sessions.clear()
        self.service.resume_graph({"graph_id": plan["graph_id"]})
        self.assertNotIn(SECRET, json.dumps(self.service.memory_get(KEY)))

    def test_still_shares_what_ran_outside_a_session(self):
        self.service.execute({"code": f'memory_put("{KEY}", "shared")\n'})
        self.run_in_session()
        self.assertEqual(self.service.memory_get(KEY)["result"], "shared")


class ARequestThatNamesItTests(_Case):

    def test_reads_and_changes_it(self):
        self.run_in_session()
        self.assertEqual(self.service.memory_get(KEY, self.session)["result"], SECRET)
        self.assertEqual(self.service.memory_get(None, self.session)["result"], [KEY])
        self.service.memory_put({"key": KEY, "value": "new", "session": self.session})
        self.assertEqual(self.run_in_session(f'print(memory_get("{KEY}"))\n')["stdout"], "new\n")
        self.service.memory_delete(KEY, self.session)
        self.assertEqual(self.service.memory_get(None, self.session)["result"], [])

    def test_gets_an_error_for_one_that_is_not_there(self):
        for session in ("nobody", 7, ["x"]):
            for reply in (
                self.service.memory_get(KEY, session),
                self.service.memory_put({"key": KEY, "value": 1, "session": session}),
                self.service.memory_delete(KEY, session),
                self.service.tool_call({"name": "x", "session": session}),
                self.service.agent_call({"name": "x", "session": session}),
                self.service.runtime_info(session), self.service.runtime_events(session),
            ):
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["error"]["message"], "Unknown session")


class OverHttpTests(_Case):

    def _check(self, port):
        def call(method, path, body=None):
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}", method=method,
                data=json.dumps(body).encode() if body is not None else None,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read())

        self.run_in_session()
        mine = f"session={self.session}"
        self.assertNotIn(SECRET, json.dumps([call("GET", "/memory"), call("GET", f"/memory?key={KEY}")]))
        self.assertEqual(call("GET", f"/memory?key={KEY}&{mine}")["result"], SECRET)
        call("DELETE", f"/memory/{KEY}")
        self.assertEqual(call("GET", f"/memory?key={KEY}&{mine}")["result"], SECRET)
        call("POST", "/memory", {"key": KEY, "value": "new", "session": self.session})
        self.assertEqual(call("GET", f"/memory?key={KEY}&{mine}")["result"], "new")
        call("DELETE", f"/memory/{KEY}?{mine}")
        self.assertEqual(call("GET", f"/memory?{mine}")["result"], [])
        self.assertEqual(call("GET", f"/runtime/events?{mine}")["ok"], True)
        self.assertGreater(call("GET", f"/runtime?{mine}")["event_count"], call("GET", "/runtime")["event_count"])

    def test_the_built_in_server(self):
        http = start_http_server(self.service, "127.0.0.1", 0)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            self._check(http.server_address[1])
        finally:
            http.shutdown()
            http.server_close()
            thread.join()

    @unittest.skipUnless(server_module.FASTAPI_AVAILABLE and server_module.UVICORN_AVAILABLE, "needs nodus-lang[http]")
    def test_fastapi(self):
        import time

        import uvicorn

        http = uvicorn.Server(uvicorn.Config(
            server_module.create_fastapi_app(self.service), host="127.0.0.1", port=0, log_level="error"))
        thread = threading.Thread(target=http.run, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if http.started:
                    break
                time.sleep(0.05)
            self._check(http.servers[0].sockets[0].getsockname()[1])
        finally:
            http.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    unittest.main()
