"""Tool wrapper for executing Nodus source."""

from __future__ import annotations

from nodus.result import Result
from nodus.runtime.import_root import import_root, label_dir
from nodus.tooling.runner import run_source


TOOL_SPEC = {
    "name": "nodus_execute",
    "description": "Execute Nodus source code and return stdout, result, and errors.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {"type": "string"},
            "filename": {"type": "string"},
        },
        "required": ["code"],
    },
}


def _input_error(message: str, filename: str | None) -> dict:
    return Result.failure(
        stage="execute",
        filename=filename,
        stdout="",
        stderr="",
        errors=[{"type": "InputError", "message": message}],
        error={"type": "input", "message": message, "path": filename},
    ).to_dict()


def nodus_execute(code: str, filename: str = "<memory>", *, parent_vm=None) -> dict:
    """Run *code* and return its result map.

    *parent_vm* is the VM whose program asked for this, when one did
    (`tool_call("nodus_execute", ...)`). The code then runs on a VM derived from
    it: the caller's capability flags, policy, filesystem jail, withheld
    surfaces and remaining bounds. Without it, a guest denied `subprocess_run`
    could pass the same call here as source and have it run with none of them
    (GHSA-q4rf-c4xg-8hf5). Called from the host with no caller, it runs with the
    CLI's defaults, as `nodus run` does.
    """
    if not isinstance(code, str):
        return _input_error("code must be a string", filename)
    if filename is not None and not isinstance(filename, str):
        return _input_error("filename must be a string", filename)
    base_dir = None if parent_vm is None else label_dir(filename, import_root(parent_vm))
    result, _vm = run_source(code, filename=filename, parent_vm=parent_vm, base_dir=base_dir)
    return result
