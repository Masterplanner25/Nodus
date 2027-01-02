"""Tool wrapper for disassembling Nodus bytecode."""

from __future__ import annotations

from nodus.result import Result
from nodus.runtime.import_root import import_root, label_dir
from nodus.tooling.runner import disassemble_source


TOOL_SPEC = {
    "name": "nodus_dis",
    "description": "Disassemble Nodus source code into readable and structured bytecode.",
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
        stage="disassemble",
        filename=filename,
        stdout="",
        stderr="",
        errors=[{"type": "InputError", "message": message}],
        error={"type": "input", "message": message, "path": filename},
    ).to_dict()


def nodus_dis(code: str, filename: str = "<memory>", *, parent_vm=None) -> dict:
    """*parent_vm* is the calling program's VM, whose import root this keeps to.

    The filename is the guest's. Without the root, it chose the folder that
    imports were read from.
    """
    if not isinstance(code, str):
        return _input_error("code must be a string", filename)
    if filename is not None and not isinstance(filename, str):
        return _input_error("filename must be a string", filename)
    if parent_vm is None:
        return disassemble_source(code, filename=filename)
    root = import_root(parent_vm)
    return disassemble_source(code, filename=filename, import_limits=(root,), base_dir=label_dir(filename, root))
