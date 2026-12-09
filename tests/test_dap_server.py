import io
import json
import os
import tempfile
import unittest

from nodus.dap.server import DebugAdapterServer


def _decode_messages(data: bytes) -> list[dict]:
    out: list[dict] = []
    stream = io.BytesIO(data)
    while True:
        header = stream.readline()
        if not header:
            break
        if not header.strip():
            continue
        length = int(header.decode("ascii").split(":", 1)[1].strip())
        blank = stream.readline()
        if blank not in {b"\r\n", b"\n"}:
            raise AssertionError("Invalid DAP framing")
        body = stream.read(length)
        out.append(json.loads(body.decode("utf-8")))
    return out


class _Client:
    def __init__(self):
        self.output = io.BytesIO()
        self.server = DebugAdapterServer(io.BytesIO(), self.output)
        self.offset = 0
        self.seq = 1

    def request(self, command: str, arguments: dict | None = None) -> list[dict]:
        self.server.handle_message(
            {
                "seq": self.seq,
                "type": "request",
                "command": command,
                "arguments": arguments or {},
            }
        )
        self.seq += 1
        return self.drain()

    def drain(self) -> list[dict]:
        data = self.output.getvalue()
        chunk = data[self.offset :]
        self.offset = len(data)
        return _decode_messages(chunk)


class DapServerTests(unittest.TestCase):
    def test_initialize_handshake(self):
        client = _Client()
        messages = client.request("initialize")
        response = [message for message in messages if message["type"] == "response"][0]
        events = [message for message in messages if message["type"] == "event"]
        self.assertTrue(response["success"])
        self.assertEqual(response["command"], "initialize")
        self.assertTrue(response["body"]["supportsPauseRequest"])
        self.assertTrue(any(message["event"] == "initialized" for message in events))

    def test_breakpoint_registration_and_stop(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "main.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 1\nx = x + 1\nprint(x)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [2]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            messages = client.drain()

            self.assertIn((os.path.abspath(path), 2), debugger.breakpoints)
            stopped = [message for message in messages if message["type"] == "event" and message["event"] == "stopped"]
            self.assertTrue(stopped)
            self.assertEqual(stopped[-1]["body"]["reason"], "breakpoint")

            client.request("disconnect")

    def test_step_execution_emits_step_stop(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "step.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 1\nx = x + 1\nprint(x)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path, "stopOnEntry": True})
            client.request("configurationDone")

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("stepIn")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            messages = client.drain()

            stopped = [message for message in messages if message["type"] == "event" and message["event"] == "stopped"]
            self.assertTrue(stopped)
            self.assertEqual(stopped[-1]["body"]["reason"], "step")

            client.request("disconnect")

    def test_variable_inspection_exposes_arguments_and_locals(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "vars.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(
                    "fn foo(a) {\n"
                    "    let x = a + 1\n"
                    "    print(x)\n"
                    "}\n"
                    "foo(4)\n"
                )

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [3]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            client.drain()

            stack_messages = client.request("stackTrace", {})
            stack_response = [message for message in stack_messages if message["type"] == "response"][0]
            frame_id = stack_response["body"]["stackFrames"][0]["id"]
            self.assertEqual(stack_response["body"]["stackFrames"][0]["name"], "foo")

            scope_messages = client.request("scopes", {"frameId": frame_id})
            scope_response = [message for message in scope_messages if message["type"] == "response"][0]
            scopes = scope_response["body"]["scopes"]
            args_ref = [scope["variablesReference"] for scope in scopes if scope["name"] == "Arguments"][0]
            locals_ref = [scope["variablesReference"] for scope in scopes if scope["name"] == "Locals"][0]

            args_messages = client.request("variables", {"variablesReference": args_ref})
            args_response = [message for message in args_messages if message["type"] == "response"][0]
            local_messages = client.request("variables", {"variablesReference": locals_ref})
            local_response = [message for message in local_messages if message["type"] == "response"][0]

            args = {entry["name"]: entry["value"] for entry in args_response["body"]["variables"]}
            locals_ = {entry["name"]: entry["value"] for entry in local_response["body"]["variables"]}
            self.assertEqual(args["a"], "4.0")
            self.assertEqual(locals_["x"], "5.0")

            client.request("disconnect")


    def test_evaluate_expression_at_breakpoint(self):
        """evaluate command returns expression result in the paused VM context."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "eval.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 10\nlet y = x + 5\nprint(y)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [2]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            client.drain()

            messages = client.request("evaluate", {"expression": "x + 1", "frameId": 1, "context": "repl"})
            response = next(m for m in messages if m["type"] == "response")
            self.assertTrue(response["success"])
            self.assertEqual(response["body"]["result"], "11.0")
            self.assertEqual(response["body"]["variablesReference"], 0)
            self.assertEqual(response["body"]["type"], "float")

            client.request("disconnect")

    def test_evaluate_syntax_error_returns_error_response(self):
        """evaluate with a parse error sends an error response and does not crash the server."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "eval_syn.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 1\nprint(x)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path, "stopOnEntry": True})
            client.request("configurationDone")

            debugger = client.server.session.debugger
            assert debugger is not None
            # VM is paused at entry — evaluate an expression that cannot be parsed.
            messages = client.request("evaluate", {"expression": "1 + * 2", "frameId": 1, "context": "repl"})
            response = next(m for m in messages if m["type"] == "response")
            self.assertFalse(response["success"])
            self.assertIn("error", response.get("message", "").lower())

            # Server must still respond to further requests after the error.
            disconnect_messages = client.request("disconnect")
            disconnect_response = next(m for m in disconnect_messages if m["type"] == "response")
            self.assertTrue(disconnect_response["success"])

    def test_evaluate_undefined_variable_returns_error(self):
        """evaluate with an undefined variable sends an error response."""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "eval_undef.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 1\nprint(x)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path, "stopOnEntry": True})
            client.request("configurationDone")

            debugger = client.server.session.debugger
            assert debugger is not None
            messages = client.request("evaluate", {"expression": "undefined_var", "frameId": 1, "context": "repl"})
            response = next(m for m in messages if m["type"] == "response")
            self.assertFalse(response["success"])

            client.request("disconnect")

    # closes: #106
    def test_evaluate_sees_function_locals_not_just_globals(self):
        """The usual case at a breakpoint: a local or parameter, not a global.

        `DebugSession.evaluate` merges the paused frame's locals over module
        globals, but every existing evaluate test used a module-level `let`,
        which passes on globals alone. An implementation that ignored `frameId`
        and copied only `vm.globals` — the shape the DAP-001 plan described —
        would have looked correct.
        """
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "locals.nd")
            source = (
                "fn add(a, b) {\n"
                "    let total = a + b\n"
                "    return total\n"
                "}\n"
                "print(add(2, 3))\n"
            )
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(source)

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [3]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            client.drain()

            messages = client.request(
                "evaluate", {"expression": "total * 2", "frameId": 1, "context": "repl"}
            )
            response = next(m for m in messages if m["type"] == "response")
            self.assertTrue(response["success"], response)
            self.assertEqual(response["body"]["result"], "10.0")

            client.request("disconnect")

    # closes: #106
    def test_evaluate_cannot_modify_the_paused_program(self):
        """Evaluation runs against a copy; the debuggee must be unaffected.

        The implementation copies globals deliberately. Without a test, changing
        `dict(vm.globals)` to `vm.globals` would keep every other evaluate test
        green while letting the debug console mutate the program under the user.
        """
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "readonly.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 10\nlet y = x + 5\nprint(y)\n")

            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [2]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=1.0))
            client.drain()

            vm = client.server.session.vm
            assert vm is not None
            before = getattr(vm.globals.get("x"), "value", vm.globals.get("x"))

            messages = client.request(
                "evaluate", {"expression": "x + 1", "frameId": 1, "context": "repl"}
            )
            self.assertTrue(next(m for m in messages if m["type"] == "response")["success"])

            after = getattr(vm.globals.get("x"), "value", vm.globals.get("x"))
            self.assertEqual(before, after, "evaluation changed the paused program's state")

            messages = client.request(
                "evaluate", {"expression": "x", "frameId": 1, "context": "repl"}
            )
            response = next(m for m in messages if m["type"] == "response")
            self.assertEqual(response["body"]["result"], "10.0")

            client.request("disconnect")


class DapImportsTests(unittest.TestCase):
    """#1179: a program with an import can be debugged.

    `launch` compiled the program with `ModuleLoader.compile_only`, which does
    not load imports, so the first use of an imported name failed with
    `Undefined variable` and the session ended. The program now loads through
    `load_module_from_source`, as `nodus run` and `nodus debug` load it.
    """

    HELPER = 'print("helper loaded")\nfn twice(x) {\n    return x * 2\n}\n'
    PROGRAM = (
        'import "std:strings" as s\n'      # 1
        'import "./helper.nd" as h\n'      # 2
        'let a = s.upper("abc")\n'         # 3
        "let b = h.twice(21)\n"            # 4
        "print(a)\n"                       # 5
        "print(b)\n"                       # 6
    )

    def _write(self, td: str) -> str:
        with open(os.path.join(td, "helper.nd"), "w", encoding="utf-8") as handle:
            handle.write(self.HELPER)
        path = os.path.join(td, "main.nd")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.PROGRAM)
        return path

    @staticmethod
    def _outputs(messages: list[dict], category: str) -> str:
        return "".join(
            m["body"]["output"]
            for m in messages
            if m["type"] == "event" and m["event"] == "output" and m["body"]["category"] == category
        )

    # closes: #1179
    def test_program_with_imports_runs_to_completion(self):
        with tempfile.TemporaryDirectory() as td:
            path = self._write(td)
            client = _Client()
            client.request("initialize")
            messages = client.request("launch", {"program": path})
            launch = next(m for m in messages if m["type"] == "response")
            self.assertTrue(launch["success"], launch)

            session = client.server.session
            messages += client.request("configurationDone")
            assert session.thread is not None
            session.thread.join(timeout=10.0)
            messages += client.drain()

            self.assertEqual(self._outputs(messages, "stderr"), "")
            self.assertEqual(self._outputs(messages, "stdout"), "helper loaded\nABC\n42.0\n")
            self.assertTrue(any(m.get("event") == "terminated" for m in messages))
            client.request("disconnect")

    # closes: #1179
    def test_breakpoint_after_imports_and_evaluate_sees_them(self):
        with tempfile.TemporaryDirectory() as td:
            path = self._write(td)
            client = _Client()
            client.request("initialize")
            client.request("launch", {"program": path})
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [5]})

            debugger = client.server.session.debugger
            assert debugger is not None
            previous = debugger.stop_count
            client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(previous, timeout=5.0))
            stopped = [m for m in client.drain() if m.get("event") == "stopped"]
            self.assertEqual(stopped[-1]["body"]["reason"], "breakpoint")
            self.assertEqual(stopped[-1]["body"].get("line"), 5)

            for expression, expected in (("a", '"ABC"'), ("b", "42.0"), ('s.lower("Q")', '"q"'), ("h.twice(5)", "10.0")):
                messages = client.request("evaluate", {"expression": expression, "frameId": 1, "context": "repl"})
                response = next(m for m in messages if m["type"] == "response")
                self.assertTrue(response["success"], (expression, response))
                self.assertEqual(response["body"]["result"], expected, expression)

            client.request("disconnect")

    # closes: #1179
    def test_entry_stop_is_in_the_program_not_an_import(self):
        # Imports run on the debug VM before the program. The entry stop used
        # to land on the first of them (inside std:strings, no line); it now
        # lands on the program, after every import's top level has run.
        with tempfile.TemporaryDirectory() as td:
            path = self._write(td)
            client = _Client()
            client.request("initialize")
            messages = client.request("launch", {"program": path, "stopOnEntry": True})
            messages += client.request("configurationDone")
            self.assertTrue(any(m.get("event") == "stopped" for m in messages))

            session = client.server.session
            assert session.vm is not None
            self.assertEqual(os.path.abspath(session.vm.source_path), os.path.abspath(path))
            self.assertEqual(self._outputs(messages, "stdout"), "helper loaded\n")
            frames = next(m for m in client.request("stackTrace", {"threadId": 1}) if m["type"] == "response")
            top = frames["body"]["stackFrames"][0]
            self.assertEqual(os.path.abspath(top["source"]["path"]), os.path.abspath(path))
            self.assertEqual(top["line"], 1)
            client.request("disconnect")

    def test_syntax_error_fails_the_launch(self):
        # Compiling moved onto the VM thread; a program that cannot compile must
        # still fail the launch request, as it did when launch compiled it.
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "bad.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = }\n")
            client = _Client()
            client.request("initialize")
            messages = client.request("launch", {"program": path})
            launch = next(m for m in messages if m["type"] == "response")
            self.assertFalse(launch["success"])
            self.assertIn("Unexpected", launch.get("message", ""))
            self.assertFalse(any(m.get("event") in ("terminated", "output") for m in messages))
            client.request("disconnect")

    def test_missing_import_fails_the_launch(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "main.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('import "./nope.nd" as n\nprint(1)\n')
            client = _Client()
            client.request("initialize")
            messages = client.request("launch", {"program": path})
            launch = next(m for m in messages if m["type"] == "response")
            self.assertFalse(launch["success"])
            self.assertIn("nope.nd", launch.get("message", ""))
            client.request("disconnect")


class EntryStopSkipsImportsTests(unittest.TestCase):
    """#1179, the sibling in `nodus debug`: its entry stop paused inside the
    first imported module (shown as `<unknown>`), before the program."""

    # closes: #1179
    def test_debug_source_entry_stop_is_in_the_program(self):
        from nodus.runtime.debugger import Debugger
        from nodus.runtime.module_loader import ModuleLoader
        from nodus.vm.vm import VM

        pauses: list[tuple[str, str | None]] = []

        class _Recorder(Debugger):
            def _pause(self, vm, frame, reason):
                pauses.append((reason, vm.source_path))
                self.resume_continue(vm)

        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "main.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write('import "std:strings" as s\nprint(s.upper("x"))\n')
            debugger = _Recorder(input_fn=lambda _p: "", output_fn=lambda _l: None, start_paused=True)
            vm = VM([], {}, code_locs=[], source_path=path, debug=True, debugger=debugger)
            loader = ModuleLoader(project_root=None, vm=vm, debugger=debugger)
            with open(os.devnull, "w") as sink:
                import contextlib

                with contextlib.redirect_stdout(sink):
                    loader.load_module_from_source(
                        open(path, encoding="utf-8").read(), module_name=path, base_dir=td
                    )

        starts = [source for reason, source in pauses if reason == "start"]
        self.assertEqual(len(starts), 1)
        self.assertEqual(os.path.abspath(starts[0]), os.path.abspath(path))


class StopOnEntryTests(unittest.TestCase):
    """#1176: a launch runs to the first breakpoint unless it asks for
    `stopOnEntry`.

    The adapter paused at entry on every launch and had no `configurationDone`,
    so VS Code (which sends breakpoints after `launch`) stopped on line 1 with
    reason `entry` and reached the breakpoint only after Continue. Now `launch`
    prepares the program, `configurationDone` runs it, and the entry stop
    happens only with `stopOnEntry: true`.
    """

    PROGRAM = 'print("one")\nlet total = 1 + 2\nprint("total is \\(total)")\n'

    def _launch(self, td: str, **extra) -> tuple["_Client", str, list[dict]]:
        path = os.path.join(td, "main.nd")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.PROGRAM)
        client = _Client()
        client.request("initialize")
        messages = client.request("launch", {"program": path, **extra})
        self.assertTrue(next(m for m in messages if m["type"] == "response")["success"])
        return client, path, messages

    @staticmethod
    def _stops(messages: list[dict]) -> list[dict]:
        return [m["body"] for m in messages if m.get("event") == "stopped"]

    @staticmethod
    def _stdout(messages: list[dict]) -> str:
        return "".join(
            m["body"]["output"] for m in messages
            if m.get("event") == "output" and m["body"]["category"] == "stdout"
        )

    def test_configuration_done_is_supported(self):
        response = next(m for m in _Client().request("initialize") if m["type"] == "response")
        self.assertTrue(response["body"]["supportsConfigurationDoneRequest"])

    # closes: #1176
    def test_launch_runs_to_the_first_breakpoint_without_an_entry_stop(self):
        with tempfile.TemporaryDirectory() as td:
            client, path, messages = self._launch(td)
            messages += client.request("setBreakpoints", {"source": {"path": path}, "lines": [2]})
            debugger = client.server.session.debugger
            assert debugger is not None
            messages += client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(0, timeout=5.0))
            messages += client.drain()

            stops = self._stops(messages)
            self.assertEqual([s["reason"] for s in stops], ["breakpoint"])
            self.assertEqual(stops[0].get("line"), 2)
            self.assertEqual(self._stdout(messages), "one\n")
            client.request("disconnect")

    # closes: #1176
    def test_launch_without_breakpoints_runs_to_the_end(self):
        with tempfile.TemporaryDirectory() as td:
            client, _path, messages = self._launch(td)
            session = client.server.session
            messages += client.request("configurationDone")
            assert session.thread is not None
            session.thread.join(timeout=10.0)
            messages += client.drain()

            self.assertEqual(self._stops(messages), [])
            self.assertEqual(self._stdout(messages), "one\ntotal is 3.0\n")
            self.assertTrue(any(m.get("event") == "terminated" for m in messages))
            client.request("disconnect")

    # closes: #1176
    def test_a_breakpoint_on_the_first_line_still_hits(self):
        # The first instruction is where the entry gate is; without an entry
        # stop it must still be checked for a breakpoint.
        with tempfile.TemporaryDirectory() as td:
            client, path, messages = self._launch(td)
            client.request("setBreakpoints", {"source": {"path": path}, "lines": [1]})
            debugger = client.server.session.debugger
            assert debugger is not None
            messages += client.request("configurationDone")
            self.assertTrue(debugger.wait_for_stop(0, timeout=5.0))
            messages += client.drain()

            stops = self._stops(messages)
            self.assertEqual([s["reason"] for s in stops], ["breakpoint"])
            self.assertEqual(stops[0].get("line"), 1)
            self.assertEqual(self._stdout(messages), "")
            client.request("disconnect")

    # closes: #1176
    def test_nothing_of_the_program_runs_before_configuration_done(self):
        with tempfile.TemporaryDirectory() as td:
            client, _path, messages = self._launch(td)
            session = client.server.session
            assert session.thread is not None and session.debugger is not None
            self.assertTrue(session.debugger.at_gate)
            self.assertTrue(session.thread.is_alive())
            messages += client.drain()
            self.assertEqual(self._stdout(messages), "")
            self.assertEqual(self._stops(messages), [])
            client.request("disconnect")
            session.thread.join(timeout=5.0)
            self.assertFalse(session.thread.is_alive(), "disconnect before configurationDone left the VM thread waiting")

    # closes: #1176
    def test_the_entry_instruction_is_checked_for_a_breakpoint_when_not_stopping(self):
        # In a compiled program the first instruction carries no line (which is
        # why the test above stops on line 1's second instruction), so this
        # drives `Debugger.before_instruction` directly with a first
        # instruction that has one. Declining the entry stop must fall through
        # to the breakpoint check rather than return.
        from types import SimpleNamespace

        from nodus.runtime.debugger import Debugger

        pauses: list[tuple[str, int]] = []

        class _NoEntryStop(Debugger):
            def _at_entry(self, vm, frame):
                return False

            def _pause(self, vm, frame, reason):
                pauses.append((reason, vm.ip))

        vm = SimpleNamespace(
            ip=0,
            frames=[],
            scheduler=SimpleNamespace(running_import=False),
            current_loc=lambda: ("main.nd", 1, 1),
            current_locals=lambda: {},
        )
        debugger = _NoEntryStop(start_paused=True)
        debugger.set_breakpoint("main.nd", 1)
        debugger.before_instruction(vm, ("NOP",))
        self.assertEqual(pauses, [("breakpoint", 0)])

    def test_stop_on_entry_pauses_on_the_first_line(self):
        # The behaviour every launch had before #1176, now on request.
        with tempfile.TemporaryDirectory() as td:
            client, path, messages = self._launch(td, stopOnEntry=True)
            messages += client.request("configurationDone")
            stops = self._stops(messages)
            self.assertEqual([s["reason"] for s in stops], ["entry"])
            frames = next(m for m in client.request("stackTrace", {"threadId": 1}) if m["type"] == "response")
            top = frames["body"]["stackFrames"][0]
            self.assertEqual(os.path.abspath(top["source"]["path"]), os.path.abspath(path))
            self.assertEqual(top["line"], 1)
            self.assertEqual(self._stdout(messages), "")
            client.request("disconnect")


class CompileOnlyCallersTests(unittest.TestCase):
    """#1179: `ModuleLoader.compile_only` compiles a module without loading its
    imports. Running its output is the defect, twice now: the workflow rebuild
    (`vm.py`) and the DAP launch each did it, and each failed with `Undefined
    variable` on an imported name. Every caller is named here with the reason
    it is safe, so a new one is a decision, not a default.
    """

    # (file, enclosing function) -> why running nothing it compiled, or running
    # it without imports, is correct there.
    ALLOWED = {
        ("tooling/runner.py", "run_source"): "--dump-bytecode: disassembles, never runs",
        ("tooling/runner.py", "disassemble_source"): "disassembles, never runs",
        ("dap/server.py", "evaluate"): (
            "one debug-console expression, which cannot contain an import, run "
            "with the paused program's globals (imported names included) copied in"
        ),
    }

    # closes: #1179
    def test_every_compile_only_caller_is_known(self):
        import ast

        import nodus.dap.server

        # The package directory, found from a module inside it: `import nodus`
        # from the repo root resolves to the root's `nodus.py` shim, not the
        # package, and walking its directory walks the whole checkout.
        root = os.path.dirname(os.path.dirname(os.path.abspath(nodus.dap.server.__file__)))
        self.assertTrue(os.path.isfile(os.path.join(root, "runtime", "module_loader.py")), root)
        found: set[tuple[str, str]] = set()
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                tree = ast.parse(open(path, encoding="utf-8").read())
                for func in ast.walk(tree):
                    if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for node in ast.walk(func):
                        if (
                            isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Attribute)
                            and node.func.attr == "compile_only"
                            and func.name != "compile_only"
                        ):
                            found.add((rel, func.name))
        self.assertTrue(found, "scanner found no compile_only callers at all")
        unknown = {site for site in found if site not in self.ALLOWED}
        self.assertEqual(unknown, set(), "a new compile_only caller: does it run what it compiles?")
        self.assertNotIn(("dap/server.py", "launch"), found)
        self.assertNotIn(("dap/server.py", "_run_vm"), found)


class StopIsAnnouncedBeforeItIsCountedTests(unittest.TestCase):
    """#948: `wait_for_stop` returning True must mean the client has been told.

    It did not. `_pause` counted the stop and woke waiters, and only then sent
    the `stopped` event, so `launch` could answer ahead of the first stop and a
    test draining the output could find nothing. That failed once on #173's
    PyPy CI job. These tests check the ordering and the wait directly, so they
    do not depend on catching the race."""

    # closes: #948
    def test_the_stopped_event_is_sent_before_the_stop_is_counted(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "order.nd")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("let x = 1\nx = x + 1\nprint(x)\n")

            client = _Client()
            client.request("initialize")
            session = client.server.session
            counts_when_announced: list[int] = []
            announce = session.on_paused

            def recording_on_paused(reason, state):
                counts_when_announced.append(session.debugger.stop_count)
                announce(reason, state)

            session.on_paused = recording_on_paused
            client.request("launch", {"program": path, "stopOnEntry": True})
            client.request("configurationDone")
            previous = session.debugger.stop_count
            client.request("stepIn")
            self.assertTrue(session.debugger.wait_for_stop(previous, timeout=5.0))

            # Each announcement saw the count *before* its own stop: 0, then 1.
            self.assertEqual([0, 1], counts_when_announced[:2])
            client.request("disconnect")

    def test_wait_for_stop_is_not_cut_short_by_an_unrelated_wakeup(self):
        """A single `condition.wait(timeout)` returned False on the first
        `notify_all`, such as a resume, long before its timeout."""
        import threading
        import time

        from nodus.dap.server import ProgrammaticDebugger

        debugger = ProgrammaticDebugger(session=None)

        def other_activity():
            time.sleep(0.05)
            with debugger.condition:
                debugger.condition.notify_all()  # not a stop
            time.sleep(0.2)
            with debugger.condition:
                debugger.stop_count += 1
                debugger.condition.notify_all()

        worker = threading.Thread(target=other_activity)
        worker.start()
        try:
            self.assertTrue(debugger.wait_for_stop(0, timeout=5.0))
        finally:
            worker.join(timeout=5.0)


if __name__ == "__main__":
    unittest.main()
