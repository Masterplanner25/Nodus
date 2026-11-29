"""Structured error types for Nodus execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from nodus.runtime.diagnostics import (
    LangRuntimeError,
    LangSyntaxError,
    format_stack_section,
)


@dataclass
class NodusError(Exception):
    error_type: str = "Error"
    message: str = ""
    line: int | None = None
    column: int | None = None
    filename: str | None = None
    stack: list[str] | None = None
    details: dict | None = None

    def __init__(
        self,
        message: str,
        *,
        line: int | None = None,
        column: int | None = None,
        filename: str | None = None,
        stack: list[str] | None = None,
        details: dict | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column
        self.filename = filename
        self.stack = stack or None
        self.details = details or None

    def to_dict(self) -> dict:
        payload: dict[str, Any] = {
            "type": self.error_type,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "filename": self.filename,
            "stack": self.stack,
        }
        if self.details:
            payload["details"] = self.details
        return payload


class NodusRuntimeError(NodusError):
    error_type = "RuntimeError"


class NodusCompileError(NodusError):
    error_type = "CompileError"


class NodusParseError(NodusError):
    error_type = "SyntaxError"


class NodusSandboxError(NodusError):
    error_type = "SandboxError"


class BytecodeVersionError(RuntimeError):
    pass


def coerce_error(err: Exception, *, stage: str | None = None, filename: str | None = None) -> NodusError:
    if isinstance(err, NodusError):
        if err.filename is None and filename is not None:
            err.filename = filename
        return err
    if isinstance(err, LangSyntaxError):
        return NodusParseError(
            str(err),
            line=err.line,
            column=err.col,
            filename=err.path or filename,
        )
    if isinstance(err, LangRuntimeError):
        cls = NodusSandboxError if err.kind == "sandbox" else NodusRuntimeError
        details = {"kind": err.kind}
        return cls(
            str(err),
            line=err.line,
            column=err.col,
            filename=err.path or filename,
            stack=err.stack,
            details=details,
        )
    if isinstance(err, SyntaxError):
        return NodusParseError(
            str(err),
            line=getattr(err, "lineno", None),
            column=getattr(err, "offset", None),
            filename=getattr(err, "filename", None) or filename,
        )
    if stage in {"compile", "check", "disassemble", "ast", "plan", "graph"}:
        return NodusCompileError(str(err), filename=filename)
    if stage == "parse":
        return NodusParseError(str(err), filename=filename)
    return NodusRuntimeError(str(err), filename=filename)


_LEGACY_TYPE_MAP = {
    "SandboxError": "sandbox",
    "RuntimeError": "runtime",
    "SyntaxError": "syntax",
    "CompileError": "error",
}


def legacy_error_dict(err: Exception, *, filename: str | None = None) -> dict:
    """Derive the legacy flat error dict from coerce_error (single parsing path).

    TypeError is handled before coerce_error because coerce_error collapses it
    to RuntimeError and loses the "type" prefix used by format_error_payload.
    """
    if isinstance(err, TypeError):
        return {
            "type": "type",
            "message": str(err),
            "path": getattr(err, "path", None) or filename,
            "line": getattr(err, "line", None),
            "column": getattr(err, "col", None),
        }
    e = coerce_error(err, filename=filename)
    d = e.to_dict()
    out: dict = {
        "type": _LEGACY_TYPE_MAP.get(d["type"], "error"),
        "message": d["message"],
        "path": d["filename"],
        "line": d["line"],
        "column": d["column"],
    }
    if d.get("stack"):
        out["stack"] = d["stack"]
    details = d.get("details") or {}
    if details.get("kind"):
        out["kind"] = details["kind"]
    return out


def _error_label(name: str) -> str:
    """The words a human reads for an error kind: `workflow_error` is
    "Workflow error", not "Workflow_error error"; `circuit_open` is "Circuit
    open error". Only the text changes: `error["kind"]` is the contract
    embedders match on, and it is untouched.
    """
    words = name.replace("_", " ").strip()
    if words.lower() == "error" or words.lower().endswith(" error"):
        return words[:1].upper() + words[1:]
    return f"{words[:1].upper()}{words[1:]} error"


def format_error_payload(payload: dict) -> str:
    err_type = payload.get("type")
    kind = payload.get("kind")
    message = payload.get("message", "")
    path = payload.get("path")
    line = payload.get("line")
    column = payload.get("column")

    if path and line is not None and column is not None:
        location = f"{path}:{line}:{column}"
    elif path:
        location = path
    elif line is not None and column is not None:
        location = f"line {line}, col {column}"
    else:
        location = None

    if err_type == "syntax":
        prefix = "Syntax error"
    elif err_type == "sandbox":
        prefix = "Sandbox error"
    elif err_type == "runtime":
        prefix = _error_label(kind) if kind else "Runtime error"
    elif err_type == "error":
        prefix = "Error"
    else:
        prefix = _error_label(str(err_type)) if err_type else "Error"

    if location:
        text = f"{prefix} at {location}: {message}"
    else:
        text = f"{prefix}: {message}"

    # Shared with diagnostics.format_error so the 20-frame cap applies on the
    # CLI path too — it did not, and `Call stack overflow` printed 1.5 MB of
    # stderr (#49).
    return text + format_stack_section(payload.get("stack"))
