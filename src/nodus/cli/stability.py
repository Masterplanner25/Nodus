"""`nodus stability` -- a summary of `LANGUAGE_STABILITY_INDEX.md` (#1098).

The index is the authority. This module is a short summary of it, and every
line names the index rows it summarises, so a test can hold the two together:
`tests/closed_issues/issue_1098.py` parses the index's tables and fails if a row
named here is missing or carries a different tier.

It used to be prose in `cli.py`, written once on 2026-05-31 and never moved.
By 6.1.0 it said `break`/`continue` were not implemented (they shipped in
4.1.0), called coroutines, channels and the workflow DSL experimental (the index
graduated them in 4.0.5), left out `match`, and sent an installed user to three
`/nodus-*-freeze` commands that exist only in this repo's `.claude/`.

Output stays ASCII (BUG-131: an em dash printed as mojibake on cp1252).
"""

from __future__ import annotations

from nodus.cli.docs import _tag_base
from nodus.runtime.module import NODUS_BYTECODE_VERSION

INDEX_PATH = "docs/governance/LANGUAGE_STABILITY_INDEX.md"

#: The tier headings, in print order, with the index's word for each.
TIERS: tuple[tuple[str, str, str], ...] = (
    ("STABLE", "Stable", "frozen behavior; breaking changes require a major version bump"),
    ("MOSTLY STABLE", "Mostly Stable", "minor refinements may occur; breakage avoided but not guaranteed"),
    ("EXPERIMENTAL", "Experimental", "behavior may change in any release; track CHANGELOG.md"),
)

#: `(tier, label, detail, index rows)`. An index row is the exact text of the
#: first cell of a row in one of the index's tables.
SUMMARY: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    # -- Stable ------------------------------------------------------------
    ("Stable", "Core language", "let, fn, if, while, C-style for, try/catch/finally, throw, return, yield", (
        "Core declarations: `let`, `fn`",
        "Control flow: `if`, `while`, `for (init;cond;inc)`",
        "`try / catch / finally`",
        "`throw expr`",
        "`return`",
        "`yield expr`",
    )),
    ("Stable", "Values", "numbers, ints (42i), strings, bool, nil, lists, maps, records", (
        "Literals: numbers, ints, strings, booleans, `nil`",
        "Integer suffix `i` (e.g. `42i`)",
        "List literals `[...]`",
        "Map literals `{\"key\": value}`",
        "Record literals `{ key: value }`",
        "`record { ... }` explicit form",
        "Dot access on records",
        "Bracket access on maps",
    )),
    ("Stable", "Operators", "arithmetic, comparison, logical, string interpolation", (
        "Arithmetic operators `+ - * / %`",
        "Comparison operators `== != < > <= >=`",
        "Logical operators `&& \\|\\| !`",
        "String interpolation `\"\\(expr)\"`",
    )),
    ("Stable", "Imports", 'import "path" as name', (
        "Import syntax `import \"path\" as name`",
    )),
    ("Stable", "Error model", "err record {kind, message, payload, path, line, column, stack}", (
        "Err record shape `{kind, message, payload, path, line, column, stack}`",
    )),
    ("Stable", "VM", f"BYTECODE_VERSION={NODUS_BYTECODE_VERSION}, opcode set frozen", (
        "Opcode set (52 opcodes)",
        "`BYTECODE_VERSION = 5`",
    )),
    ("Stable", "Embedding API", "NodusRuntime(...), run_source, run_file, register_function, reset, shutdown", (
        "`from nodus import NodusRuntime`",
        "`NodusRuntime(...)` constructor params",
        "`run_source(source, ...)`",
        "`run_file(path, ...)`",
        "`register_function(name, fn, arity)`",
        "`reset()`",
        "`shutdown()`",
    )),
    ("Stable", "Standard library", "std:json", (
        "`std:json`",
    )),
    ("Stable", "CLI", "run, check, fmt, repl, init, --version", (
        "`nodus run <file>`",
        "`nodus check`",
        "`nodus fmt`",
        "`nodus repl`",
        "`nodus init`",
        "`nodus --version`",
    )),
    # -- Mostly Stable -----------------------------------------------------
    ("Mostly Stable", "Language", "for name in iterable, break/continue, match, += -= *= /=, export", (
        "`for name in iterable`",
        "`break` / `continue`",
        "`match` expression",
        "Compound assignment `+=, -=, *=, /=`",
        "Export syntax",
    )),
    ("Mostly Stable", "Concurrency", "spawn, coroutine, channel", (
        "`spawn`, `coroutine`, `channel`",
    )),
    ("Mostly Stable", "Workflow DSL", "workflow, goal, step", (
        "`workflow`, `goal`, `step`",
    )),
    ("Mostly Stable", "Standard library", "std:math, std:strings, std:collections, std:fs, std:path", (
        "`std:math`",
        "`std:strings`",
        "`std:collections`",
        "`std:fs`",
        "`std:path`",
    )),
    ("Mostly Stable", "CLI", "test, install, publish, login/logout, workflow subcommands", (
        "`nodus test`",
        "`nodus install`",
        "`nodus publish`",
        "`nodus login` / `nodus logout`",
        "`nodus workflow` subcommands",
    )),
    # -- Experimental ------------------------------------------------------
    ("Experimental", "Language", "goal ... over ..., action in steps, durable_spawn and checkpoint in a function", (
        "`goal … over …` (stopping condition)",
        "`action` expressions in steps",
        "`durable_spawn(key, fn, args)`, `checkpoint` in a function",
    )),
    ("Experimental", "Type annotations", "not enforced at run time; nodus check reports mismatches", (
        "Optional type annotations",
    )),
    ("Experimental", "Standard library", "every other std: module -- std:http, std:subprocess, std:env,", (
        "`std:http`",
        "`std:subprocess`",
        "`std:env`",
        "`std:time`",
        "`std:hash`",
        "`std:encoding`",
        "`std:secrets`",
        "`std:test`",
        "`std:tool`",
        "`std:identity`",
        "`std:effects`",
        "`std:sys`",
        "`std:memory`",
        "`std:retry`",
        "`std:circuit_breaker`",
        "`std:async`",
        "`std:loop`",
        "`std:runtime`",
        "`std:utils`",
        "`std:tools` / `std:agent`",
        "`std:bool`",
    )),
    ("Experimental", "", "std:time, std:hash, std:encoding, std:secrets, std:test, std:tool,", ()),
    ("Experimental", "", "std:identity, std:effects, std:sys, std:memory, std:retry,", ()),
    ("Experimental", "", "std:circuit_breaker, std:async, std:loop, std:runtime, std:utils,", ()),
    ("Experimental", "", "std:tools, std:agent, std:bool", ()),
    ("Experimental", "Tooling", "nodus lsp, nodus dap, nodus serve (HTTP server)", (
        "`nodus lsp`",
        "`nodus dap`",
        "Server mode (HTTP/FastAPI)",
    )),
)


def render() -> str:
    width = max(len(label) for _, label, _, _ in SUMMARY) + 2
    lines = ["Nodus Language Stability Index", "=" * 46, ""]
    for heading, tier, meaning in TIERS:
        lines.append(f"{heading} -- {meaning}")
        for row_tier, label, detail, _rows in SUMMARY:
            if row_tier == tier:
                lead = f"{label}:" if label else ""
                lines.append(f"  {lead:<{width}}{detail}")
        lines.append("")
    lines.append("A summary. Every surface, with notes and graduation criteria:")
    lines.append(f"  {_tag_base()}/{INDEX_PATH}")
    return "\n".join(lines)
