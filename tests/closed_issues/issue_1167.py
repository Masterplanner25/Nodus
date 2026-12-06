"""#1167: a syscall reads a record payload by its fields.

`{key: "a"}` is a record and `{"key": "a"}` is a map. The `syscall` builtin and
`call_syscall` each replaced any payload that was not a Python `dict` with `{}`,
so the record form, the one most Nodus code writes, reached the handler empty
and the syscall reported `Missing required field: 'key'`. A payload that was
neither a map nor a record was emptied the same way. Now `call_syscall` alone
decides: a record is read as a tool's args are (`schema_contract.as_dict`), and
anything else is refused by name.
"""

import inspect
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.services import syscall_runtime  # noqa: E402
from nodus.services.syscall_runtime import (  # noqa: E402
    SYSCALL_REGISTRY,
    call_syscall,
    register_syscall,
)
from nodus.vm.types import Record  # noqa: E402
from nodus.vm.vm import VM  # noqa: E402
from nodus_lang_schema.syscalls import SyscallSpec  # noqa: E402


def _run(src):
    result = NodusRuntime(timeout_ms=None).run_source(src)
    assert result["ok"], result
    return result["stdout"].strip().splitlines()


def _body(fn):
    return re.sub(r'"""(.|\n)*?"""', "", inspect.getsource(fn), count=1)


class ARecordPayloadIsRead(unittest.TestCase):

    # closes: #1167
    def test_builtin_memory_syscalls_take_a_record(self):
        out = _run(
            'syscall("sys.v1.memory.put", {key: "k1167", value: "v"})\n'
            'let r = syscall("sys.v1.memory.get", {key: "k1167"})\n'
            'print(r.status)\n'
            'print(r.data.value)\n'
        )
        self.assertEqual(out, ["ok", "v"])

    # closes: #1167
    def test_a_registered_syscall_receives_the_fields(self):
        name = "sys.v1.probe1167.echo"
        received = []
        register_syscall(
            SyscallSpec(name="probe1167.echo", version="v1", capability="memory.read",
                        description="test-only", input_schema={"a": "string", "b": "string"}),
            lambda payload, vm=None: received.append(payload) or {"ok": True},
        )
        self.addCleanup(SYSCALL_REGISTRY.pop, name, None)

        out = _run('print(syscall("%s", {a: "x", b: "y"}).status)' % name)
        self.assertEqual(out, ["ok"])
        self.assertEqual(received, [{"a": "x", "b": "y"}])
        self.assertIsInstance(received[0], dict)

    # closes: #1167
    def test_call_syscall_takes_a_record_from_python(self):
        envelope = call_syscall("sys.v1.memory.get", Record({"key": "absent1167"}))
        self.assertEqual(envelope["status"], "ok", envelope)

    def test_a_map_payload_still_works(self):
        # Control: the map form worked before the fix.
        out = _run('print(syscall("sys.v1.memory.get", {"key": "absent1167"}).status)')
        self.assertEqual(out, ["ok"])


class AnythingElseIsRefusedByName(unittest.TestCase):

    # closes: #1167
    def test_a_non_map_payload_is_refused(self):
        for literal, got in (("nil", "nil"), ("[1]", "list"), ('"k"', "string"), ("3", "float")):
            out = _run('print(syscall("sys.v1.memory.get", %s).error)' % literal)
            self.assertEqual(out, [f"Syscall payload must be a map or record, got {got}"], literal)

    # closes: #1167
    def test_refused_without_a_vm_too(self):
        envelope = call_syscall("sys.v1.memory.get", ["key"])
        self.assertEqual(envelope["status"], "error")
        self.assertIn("must be a map or record, got list", envelope["error"])


class OnePlaceDecides(unittest.TestCase):

    # closes: #1167
    def test_the_builtin_passes_the_payload_through(self):
        # Asserted on the source: both functions emptied the payload, so fixing
        # only call_syscall would have left the builtin dropping every record.
        builtin = _body(VM.builtin_syscall)
        self.assertNotIn("isinstance(payload", builtin)
        self.assertNotRegex(builtin, r"payload\s*=\s*\{\}")

        dispatch = _body(syscall_runtime.call_syscall)
        self.assertIn("as_dict(payload)", dispatch)
        self.assertNotRegex(dispatch, r"payload\s*=\s*\{\}")


if __name__ == "__main__":
    unittest.main()
