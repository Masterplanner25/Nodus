"""Every function that carries authority, against every limit that applies to it.

The recurring defect here is a correct check that one path goes through and a
sibling path does not. Tests written with each fix cover the paths someone
remembered. These start from the full list instead, `BUILTIN_CAPABILITIES`, so a
builtin nobody thought about fails the suite: `subprocess_spawn` ignored
`allowed_commands` from the release that added it, because its tests named `run`
and `shell`.

Three parts:

1. each builtin against each limit, called directly and from an imported module,
   on `NodusRuntime` and on the server;
2. both routes to host code against the runtime-state floor, whatever the policy;
3. every line in the guest-reachable code that starts a process, opens a file,
   sends a request or builds a module loader, each tied to the check in front of it.
"""

from __future__ import annotations

import ast
import contextlib
import http.server
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from nodus.runtime.capability import (
    BUILTIN_CAPABILITIES,
    FS_READ,
    FS_WRITE,
    NETWORK,
    SUBPROCESS,
    AllowAll,
    DenyList,
)
from nodus.runtime.embedding import NodusRuntime
from nodus.services.server import RuntimeService

SRC = Path(__file__).resolve().parents[1] / "src" / "nodus"

try:
    import httpx  # noqa: F401
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False


def _builtins(capability: str) -> set[str]:
    return {name for name, cap in BUILTIN_CAPABILITIES.items() if cap == capability}


def _nd(text: str) -> str:
    return '"' + text.replace("\\", "/") + '"'


@contextlib.contextmanager
def _in_temp_dir():
    before = os.getcwd()
    path = os.path.realpath(tempfile.mkdtemp())
    os.chdir(path)
    try:
        yield path
    finally:
        os.chdir(before)
        shutil.rmtree(path, ignore_errors=True)


def _refused(result: dict) -> bool:
    """A sandbox refusal at the top level, which is what these programs hit."""
    errors = result.get("errors") or [{}]
    return not result["ok"] and (errors[0].get("details") or {}).get("kind") == "sandbox"


def _run_everywhere(call: str, runtime: dict, service: dict | None = None):
    """Yield (context, result) for *call* on each route a guest can take."""
    def embedded(source):
        return NodusRuntime(timeout_ms=20_000, **runtime).run_source(source)

    yield "embedded, direct", embedded(call)
    with open("m.nd", "w", encoding="utf-8") as handle:
        handle.write("export fn go() { return " + call + " }\n")
    yield "embedded, in a module", embedded('import "./m.nd" as m\nm.go()')
    svc = RuntimeService(timeout_ms=20_000, **(runtime if service is None else service))
    try:
        yield "server", svc.execute({"code": call})
    finally:
        svc.close()


# -- 1. each builtin against each limit ---------------------------------------

_PY = _nd(sys.executable)
SUBPROCESS_CALLS = {
    "subprocess_run": f'subprocess_run([{_PY}, "-c", "1"])',
    "subprocess_run_async": f'subprocess_run_async([{_PY}, "-c", "1"])',
    "subprocess_spawn": f'subprocess_spawn([{_PY}, "-c", "1"])',
    "subprocess_shell": 'subprocess_shell("echo hi")',
    "subprocess_shell_async": 'subprocess_shell_async("echo hi")',
    "subprocess_spawn_shell": 'subprocess_spawn_shell("echo hi")',
}
#: `{url}` is filled in. Nothing is sent: each must be refused first.
NETWORK_CALLS = {
    name: (f'{name}("GET", {{url}})' if name.startswith("http_request") else f"{name}({{url}})")
    for name in (
        "http_get", "http_post", "http_put", "http_delete", "http_patch", "http_head",
        "http_options_verb", "http_request", "http_get_async", "http_post_async",
        "http_put_async", "http_delete_async", "http_patch_async", "http_head_async",
        "http_options_async", "http_request_async", "http_stream", "http_sse",
    )
}
FS_READ_CALLS = {name: f"{name}({{path}})" for name in (
    "read_file", "read_file_bytes", "list_dir", "path_exists", "exists",
    "hash_md5_file", "hash_sha1_file", "hash_sha256_file", "hash_sha512_file",
    "hash_blake2b_file",
)}
FS_WRITE_CALLS = {
    "write_file": 'write_file({path}, "x")',
    "write_file_bytes": "write_file_bytes({path}, [1i])",
    "append_file": 'append_file({path}, "x")',
    "mkdir": "mkdir({path})",
    "fs_mkdir": "fs_mkdir({path})",
    "fs_ensure_dir": "fs_ensure_dir({path})",
    "fs_delete": "fs_delete({path})",
}


class EveryBuiltinAgainstEveryLimit(unittest.TestCase):
    def test_every_builtin_with_this_authority_has_a_case(self):
        """A new builtin fails here until it is added, which is the point."""
        for capability, calls in (
            (SUBPROCESS, SUBPROCESS_CALLS), (NETWORK, NETWORK_CALLS),
            (FS_READ, FS_READ_CALLS), (FS_WRITE, FS_WRITE_CALLS),
        ):
            with self.subTest(capability=capability):
                self.assertEqual(_builtins(capability), set(calls))

    def _assert_refused(self, calls: dict, **runtime):
        with _in_temp_dir():
            for name, call in calls.items():
                for context, result in _run_everywhere(call, runtime):
                    with self.subTest(builtin=name, context=context):
                        self.assertTrue(_refused(result), f"{name} was not refused: {result}")

    def test_allowed_commands(self):
        self._assert_refused(
            SUBPROCESS_CALLS, allow_subprocess=True, allowed_commands=["only-this"])

    @unittest.skipUnless(HAS_HTTPX, "needs httpx")
    def test_allowed_hosts(self):
        calls = {n: c.format(url='"http://blocked.invalid/"') for n, c in NETWORK_CALLS.items()}
        self._assert_refused(calls, allow_network=True, allowed_hosts=["ok.invalid"])

    def test_allowed_paths(self):
        outside = _nd(os.path.join(os.path.realpath(tempfile.gettempdir()), "nodus-outside", "f"))
        calls = {n: c.format(path=outside) for n, c in {**FS_READ_CALLS, **FS_WRITE_CALLS}.items()}
        with _in_temp_dir() as root:
            for name, call in calls.items():
                for context, result in _run_everywhere(call, {"allowed_paths": [root]}):
                    with self.subTest(builtin=name, context=context):
                        self.assertTrue(_refused(result), f"{name} was not refused: {result}")

    def test_writable_paths(self):
        with _in_temp_dir() as root:
            for name, call in FS_WRITE_CALLS.items():
                limits = {"allowed_paths": [root], "writable_paths": []}
                for context, result in _run_everywhere(call.format(path='"f"'), limits):
                    with self.subTest(builtin=name, context=context):
                        self.assertTrue(_refused(result), f"{name} was not refused: {result}")


class WhichProgramAnAllowedCommandIs(unittest.TestCase):
    """`allowed_commands` names programs the host means, not names a guest can reuse."""

    def _rt(self, *allowed):
        return NodusRuntime(timeout_ms=30_000, allow_subprocess=True, allowed_commands=list(allowed))

    def _program(self, folder: str) -> str:
        """A real program, under the name of an allowed one, where a guest could put it."""
        source = (r"C:\Windows\System32\whoami.exe" if os.name == "nt" else shutil.which("id"))
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, "git.exe" if os.name == "nt" else "git")
        shutil.copy(source, target)
        return target

    def test_a_guests_file_named_like_an_allowed_program_is_refused(self):
        with _in_temp_dir():
            name = os.path.basename(self._program("sub"))
            for call in ("subprocess_run", "subprocess_spawn"):
                for spelled in (f"./sub/{name}", f"sub/{name}", _nd(os.path.abspath(f"sub/{name}"))[1:-1]):
                    with self.subTest(call=call, spelled=spelled):
                        result = self._rt("git", "git.exe").run_source(f'{call}(["{spelled}"])')
                        self.assertTrue(_refused(result), result)

    def test_a_guests_path_variable_does_not_choose_the_program(self):
        with _in_temp_dir() as root:
            name = os.path.basename(self._program("sub"))
            folder = _nd(os.path.join(root, "sub"))
            source = f'let r = subprocess_run(["{name}"], {{"check": false, "env": {{"PATH": {folder}}}}})\nprint(r)'
            before = os.environ["PATH"]
            os.environ["PATH"] = os.path.dirname(sys.executable)  # no git here
            try:
                result = self._rt(name).run_source(source)
            finally:
                os.environ["PATH"] = before
            self.assertIn("is not on the host's PATH", result["stdout"], result)

    def test_a_guest_cannot_preload_a_library_into_an_allowed_program(self):
        name = os.path.basename(sys.executable)
        for variable in ("LD_PRELOAD", "ld_library_path", "DYLD_INSERT_LIBRARIES"):
            for call in ("subprocess_run", "subprocess_spawn"):
                with self.subTest(variable=variable, call=call):
                    result = self._rt(name, sys.executable).run_source(
                        f'{call}([{_PY}, "-c", "1"], {{"env": {{"{variable}": "x"}}}})')
                    self.assertTrue(_refused(result), result)

    def test_what_a_host_named_still_runs(self):
        folder, name = os.path.split(sys.executable)
        before = os.environ["PATH"]
        os.environ["PATH"] = folder + os.pathsep + before
        try:
            for allowed, program in ((name, name), (sys.executable, sys.executable), (name, sys.executable)):
                for call, finish in (("subprocess_run", "r.exit_code"), ("subprocess_spawn", "r.wait()")):
                    with self.subTest(allowed=allowed, program=program, call=call):
                        result = self._rt(allowed).run_source(
                            f'let r = {call}([{_nd(program)}, "-c", "print(1)"])\nprint({finish})')
                        self.assertTrue(result["ok"], result)
                        self.assertEqual("0", result["stdout"].strip())
        finally:
            os.environ["PATH"] = before

    def test_every_program_start_is_recorded(self):
        for name, call in SUBPROCESS_CALLS.items():
            with self.subTest(builtin=name):
                seen = []
                runtime = NodusRuntime(timeout_ms=30_000, allow_subprocess=True, event_sinks=[
                    lambda event: seen.append(event.type)])
                runtime.run_source(f"let r = {call}")
                self.assertEqual(1, seen.count("capability_use"), name)


@unittest.skipUnless(HAS_HTTPX, "needs httpx")
class EveryHopIsARequest(unittest.TestCase):
    """A redirect sends the guest's request somewhere the guest did not name."""

    @classmethod
    def setUpClass(cls):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                port = self.server.server_port
                target = {"/away": f"http://localhost:{port}/end",
                          "/near": f"http://127.0.0.1:{port}/end"}.get(self.path)
                if target:
                    self.send_response(302)
                    self.send_header("Location", target)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.server.reached.append(self.headers["Host"].split(":")[0])
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", "2")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(b"hi")

            do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = do_GET

        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.reached = []
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.server.reached.clear()

    def _call(self, name, path):
        return NETWORK_CALLS[name].format(url=f'"{self.base}{path}"')

    def test_a_redirect_to_another_host_is_refused(self):
        for name in NETWORK_CALLS:
            with self.subTest(builtin=name):
                runtime = NodusRuntime(timeout_ms=30_000, allow_network=True, allowed_hosts=["127.0.0.1"])
                result = runtime.run_source(self._call(name, "/away"))
                self.assertTrue(_refused(result), result)
                self.assertEqual([], self.server.reached)

    def test_the_same_from_inside_a_coroutine(self):
        runtime = NodusRuntime(timeout_ms=30_000, allow_network=True, allowed_hosts=["127.0.0.1"])
        result = runtime.run_source(
            "spawn(coroutine(fn() { let r = " + self._call("http_get_async", "/away")
            + "\nprint(r.ok) }))\nrun_loop()")
        self.assertEqual([], self.server.reached)
        self.assertNotIn("true", result["stdout"])

    def test_a_redirect_within_the_allowed_host_is_followed(self):
        runtime = NodusRuntime(timeout_ms=30_000, allow_network=True, allowed_hosts=["127.0.0.1"])
        result = runtime.run_source(f"let r = {self._call('http_get', '/near')}\nprint(r.status)")
        self.assertEqual("200", result["stdout"].strip(), result)

    def test_without_a_list_any_redirect_is_followed(self):
        runtime = NodusRuntime(timeout_ms=30_000, allow_network=True)
        result = runtime.run_source(f"let r = {self._call('http_get', '/away')}\nprint(r.status)")
        self.assertEqual("200", result["stdout"].strip(), result)


# -- 2. both routes to host code, whatever the policy --------------------------

class TheFloorHoldsOnBothRoutes(unittest.TestCase):
    def test_runtime_state_is_refused_with_and_without_a_policy(self):
        policies = {"none": None, "AllowAll": AllowAll(), "DenyList": DenyList("network")}
        for label, policy in policies.items():
            with _in_temp_dir():
                called = []
                runtime = NodusRuntime(timeout_ms=20_000, capability_policy=policy)
                runtime.register_function("save", called.append, arity=1, requires="fs.write")
                for route, call in (("builtin", 'write_file(".nodus/x", "x")'),
                                    ("host function", 'save(".nodus/x")')):
                    with self.subTest(policy=label, route=route):
                        self.assertTrue(_refused(runtime.run_source(call)))
                        self.assertEqual([], called)
                with self.subTest(policy=label, route="an ordinary path"):
                    self.assertTrue(runtime.run_source('save("x")')["ok"])
                    self.assertEqual(["x"], called)


# -- imports of code run on the guest's behalf ---------------------------------

class TheGuestDoesNotChooseTheImportRoot(unittest.TestCase):
    TOOLS = ("nodus_execute", "nodus_check", "nodus_dis")

    def _tree(self, base):
        root, outside = os.path.join(base, "root"), os.path.join(base, "outside")
        for folder in (root, outside):
            os.makedirs(folder)
            with open(os.path.join(folder, "helper.nd"), "w", encoding="utf-8") as handle:
                handle.write(f'export fn hi() {{ return "{os.path.basename(folder)}" }}\n')
        Path(root, "nodus.toml").touch()
        return root, outside

    @staticmethod
    def _call(tool, filename, path="./helper.nd"):
        code = f'import \\"{path}\\" as h\\nprint(h.hi())'
        name = "" if filename is None else f', "filename": {_nd(filename)}'
        return (f'let r = tool_call("{tool}", {{"code": "{code}"{name}}})\n'
                'print(r["ok"])\nprint(r["stdout"])\nprint(r["error"])')

    def _contexts(self, root, source):
        yield "default", NodusRuntime(timeout_ms=20_000).run_source(source)
        yield "project_root", NodusRuntime(timeout_ms=20_000, project_root=root).run_source(source)
        service = RuntimeService(timeout_ms=20_000)
        try:
            yield "server", service.execute({"code": source})
        finally:
            service.close()

    def test_a_filename_outside_the_project_reaches_nothing(self):
        with _in_temp_dir() as base:
            root, outside = self._tree(base)
            os.chdir(root)
            for tool in self.TOOLS:
                for filename in (os.path.join(outside, "t.nd"), "../outside/t.nd"):
                    for context, result in self._contexts(root, self._call(tool, filename)):
                        with self.subTest(tool=tool, filename=filename, context=context):
                            self.assertTrue(result["stdout"].startswith("false"), result)
                            self.assertEqual(["helper.nd"], os.listdir(outside))
            os.chdir(base)

    def test_no_server_route_that_takes_a_filename_moves_the_root(self):
        """Read from the source, so a route added later is included."""
        tree = ast.parse((SRC / "services" / "server.py").read_text(encoding="utf-8"))
        service_class = next(n for n in ast.walk(tree)
                             if isinstance(n, ast.ClassDef) and n.name == "RuntimeService")
        routes = sorted(
            method.name.replace("_graph_locked", "graph") for method in service_class.body
            if isinstance(method, ast.FunctionDef) and 'payload.get("filename")' in ast.unparse(method).replace("'", '"')
            and method.name not in ("ast", "_budget"))  # neither loads an import
        self.assertGreaterEqual(len(routes), 8, routes)
        with _in_temp_dir() as base:
            root, outside = self._tree(base)
            os.chdir(root)
            code = ('import "./helper.nd" as h\nprint(h.hi())\n'
                    "workflow w { step a { return 1i } }\ngoal g { step a { return 1i } }\n")
            for route in routes:
                for filename, reached in ((os.path.join(outside, "t.nd"), False), ("t.nd", True)):
                    service = RuntimeService(timeout_ms=20_000)
                    try:
                        result = getattr(service, route)({"code": code, "filename": filename})
                    finally:
                        service.close()
                    with self.subTest(route=route, filename=filename):
                        self.assertEqual(not reached, "escapes the project root" in str(result), result)
                        self.assertEqual(["helper.nd"], os.listdir(outside))
            os.chdir(base)

    def test_the_tools_still_import_from_the_project(self):
        with _in_temp_dir() as base:
            root, _ = self._tree(base)
            os.makedirs(os.path.join(root, "sub"))
            os.chdir(root)
            for tool in self.TOOLS:
                for filename, path in ((None, "./helper.nd"), ("t.nd", "./helper.nd"),
                                       ("sub/t.nd", "../helper.nd"), ("sub/t.nd", "helper")):
                    for context, result in self._contexts(root, self._call(tool, filename, path)):
                        with self.subTest(tool=tool, filename=filename, context=context):
                            self.assertTrue(result["stdout"].startswith("true"), result)
            os.chdir(base)

    def test_a_resume_imports_from_where_the_run_did(self):
        """The root was worked out again from the program's folder on a resume."""
        source = ('import "lib" as l\n'
                  "workflow w {\n  step gate { let p = workflow_resume_payload()\n"
                  '    if (p != nil) { return p }\n    return workflow_wait("go", "k") }\n'
                  "  step act after gate { return l.which() }\n}\n"
                  'fn main() { print(run_workflow(w)["graph_id"]) }\n')
        with _in_temp_dir() as base:
            inner = os.path.join(base, "inner")
            os.makedirs(inner)
            Path(base, "nodus.toml").touch()
            for folder, name in ((base, "outer"), (inner, "inner")):
                Path(folder, "lib.nd").write_text(
                    f'export fn which() {{ return "{name}" }}\n', encoding="utf-8")
            program = os.path.join(inner, "p.nd")
            Path(program).write_text(source, encoding="utf-8")
            runtime = NodusRuntime(timeout_ms=20_000, project_root=inner)
            started = runtime.run_file(program)
            self.assertTrue(started["ok"], started)
            graph_id = started["stdout"].split()[-1]
            from nodus.runtime.embedding import NodusRuntime as Fresh
            from nodus_lang_workflow.runner import get_default_workflow_runner
            vm = Fresh(timeout_ms=20_000, project_root=inner).new_vm()
            NodusRuntime.clear_shared_state()
            result = get_default_workflow_runner().resume_workflow(
                vm, graph_id, resume_payload={"ok": True}, rebuild_graph=vm._rebuild_workflow_graph)
            self.assertEqual("inner", (result.get("steps") or {}).get("act"), result)


# -- 3. every line that reaches outside ----------------------------------------

#: Code a guest's call runs directly.
GUEST_REACHABLE = ("builtins", "tools", "vm", "services/tool_runtime.py",
                   "services/agent_runtime.py", "services/syscall_runtime.py",
                   "services/memory_runtime.py")

#: sink -> the calls that must come before it, in the same function or in every
#: function of this file that calls it.
GATES = {
    "process": {"_authorize_program"},
    "file": {"_ensure_path_allowed", "_ensure_allowed"},
    "request": {"_check_allowed_host", "_send"},
    "loader": {"import_root"},
}

#: (file, function, sink) -> why it needs no gate of its own.
EXEMPT = {
    ("builtins/subprocess_module.py", "_open_redirect", "file"):
        "called only after `_check_redirect`, asserted below",
    ("vm/vm.py", "_rebuild_workflow_graph", "file"):
        "reads the path in a run record, which the floor keeps guests from writing",
    ("vm/vm.py", "reexecute_source_for_resume", "loader"):
        "uses the import root recorded with the run; "
        "`test_a_resume_imports_from_where_the_run_did`",
    ("vm/vm.py", "_warn_on_source_drift", "file"):
        "reads the path in a run record, to compare it with the stored source",
}


def _called_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        owner = func.value.id if isinstance(func.value, ast.Name) else ""
        return f"{owner}.{func.attr}"
    return func.id if isinstance(func, ast.Name) else ""


def _sink(name: str) -> str | None:
    if name in {"subprocess.Popen", "subprocess.run", "subprocess.call", "subprocess.check_output",
                "subprocess.check_call", "os.system", "os.popen", "os.startfile"}:
        return "process"
    if name in {"open", "os.open", "os.makedirs", "os.mkdir", "os.remove", "os.unlink", "os.listdir",
                "os.scandir", "os.rename", "os.replace", "shutil.rmtree", "shutil.copy", "shutil.move"}:
        return "file"
    if name in {"client.request", "client.stream", "client.send", "_httpx.request", "_httpx.stream",
                "_httpx.get", "_httpx.post", "socket.socket", "socket.create_connection"}:
        return "request"
    if name in {"ModuleLoader", "_ModuleLoader"}:
        return "loader"
    return None


def _functions(tree: ast.AST):
    """Each outermost function, with everything nested in it."""
    stack = list(ast.iter_child_nodes(tree))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == "register":  # a bag of builtins: look at each one
                stack.extend(ast.iter_child_nodes(node))
            else:
                yield node
        elif isinstance(node, (ast.ClassDef, ast.If, ast.Try)):
            stack.extend(ast.iter_child_nodes(node))


def _unguarded(root: Path) -> list[tuple[str, str, str]]:
    found = []
    for entry in GUEST_REACHABLE:
        base = root / entry
        for path in sorted(base.rglob("*.py")) if base.is_dir() else [base]:
            relative = path.relative_to(root).as_posix()
            for function in _functions(ast.parse(path.read_text(encoding="utf-8"))):
                calls = [_called_name(n) for n in ast.walk(function) if isinstance(n, ast.Call)]
                bare = {name.rsplit(".", 1)[-1] for name in calls}
                for sink in {s for s in map(_sink, calls) if s}:
                    if not bare & GATES[sink]:
                        found.append((relative, function.name, sink))
    return found


class EveryWayOutHasACheckInFront(unittest.TestCase):
    def test_each_sink_is_gated_or_says_why_not(self):
        self.assertEqual([], [f for f in _unguarded(SRC) if f not in EXEMPT])

    def test_no_exemption_outlives_its_code(self):
        self.assertEqual(set(), set(EXEMPT) - set(_unguarded(SRC)))

    def test_a_redirect_is_opened_only_after_its_check(self):
        text = (SRC / "builtins" / "subprocess_module.py").read_text(encoding="utf-8")
        for function in _functions(ast.parse(text)):
            names = [_called_name(n) for n in ast.walk(function) if isinstance(n, ast.Call)]
            if "_open_redirect" in names:
                self.assertIn("_check_redirect", names, function.name)

    def test_the_scan_sees_an_unchecked_call(self):
        """The control: without this, a scan that finds nothing looks like a pass."""
        with tempfile.TemporaryDirectory() as folder:
            for entry in GUEST_REACHABLE:
                target = Path(folder) / entry
                (target.parent if target.suffix else target).mkdir(exist_ok=True)
                if target.suffix:
                    target.write_text("", encoding="utf-8")
            (Path(folder) / "builtins" / "new.py").write_text(
                "def register(vm, registry):\n    def go(argv):\n        return subprocess.Popen(argv)\n",
                encoding="utf-8")
            self.assertEqual([("builtins/new.py", "go", "process")], _unguarded(Path(folder)))


if __name__ == "__main__":
    unittest.main()
