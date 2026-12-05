# v6.2.0 — Stage 5 post-publish eval

**Package:** `nodus-lang==6.2.0` from PyPI (https://pypi.org/project/nodus-lang/6.2.0/),
installed into `.venv-postpublish` and upgraded in place from 6.1.0 with
`--no-cache-dir`. The first `pip install` after the upload resolved it, and
`pip check` reports no broken requirements.

**Date:** 2026-12-04. Everything below ran with `python -I`, from fresh
directories under `%TEMP%`, outside the repo. `PYTHONPATH` and every `NODUS_*`
variable were unset. The package resolved to
`C:\dev\Coding Language\.venv-postpublish\Lib\site-packages\nodus`.

The question this stage answers: does the published package work as a new user
expects, and do 6.2.0's changes behave as the changelog says? Most of them change
what a command line or a CI step sees, so they were checked from the command
line, and the server-backed ones against a live `nodus serve`.

## As a new user (the README's Quick Start)

| step | result |
|---|---|
| `nodus --version` | `Nodus 6.2.0` |
| `nodus init` then `nodus run` | `hello from nodus`, exit 0 |
| `nodus run hello.nd` | `hello` |
| `nodus check hello.nd` | `hello.nd: OK`, exit 0 |

## Import confinement (GHSA-6qxw-vwfr-mxqv)

A project `proj/` with `outside.nd` beside it:

| import | `nodus run` | `NodusRuntime(project_root=proj)` |
|---|---|---|
| `"../outside.nd"` | exit 1, `Invalid import: path '../outside.nd' escapes the project root.` | — |
| `"sub/../../outside.nd"` | exit 1, the same refusal naming that path | `ok: false`, the same message |
| `"sub/../inside.nd"` | `inside`, exit 0 | — |
| `"lib/util.nd"`, calling an export | `hi from lib`, exit 0 | `ok: true`, `hi from lib` |

## Failures that used to exit 0

| check | result |
|---|---|
| `nodus run` of a program whose spawned coroutine throws, nobody waiting (#1117) | the program runs to its end (`after`), the trace is printed, then `Error: 1 spawned coroutine failed (reported above).`, **exit 1** |
| the same failure joined with `wait(t)` inside `try` | `caught: boom`, exit 0 |
| `nodus test` on a suite with that case and a waited one (#1119) | the unwaited case fails with `a spawned coroutine failed: boom`; the waited case passes; `2 total, 1 passed, 1 errors`, exit 1 |
| `nodus run hello.nd stray` (#1077) | exit 1, `Error: 'nodus run' takes at most 1 argument (usage: nodus run [file]); unexpected: 'stray'.` and the `--help` hint; the program did not run |
| `nodus check hello.nd stray` | exit 1, the same refusal for `check` |

## Language and library

| check | result |
|---|---|
| `rt.typeof(1.0)` (#1102) | `float` |
| `throw e` re-thrown from a `catch` of `1i + "a"` (#1109) | the outer handler sees `kind=type` |
| `let x = 1i`, then `if (true) { let x = 10i }`, then `print(x)` (#1101) | `1`; a following `x = 5i` still writes the global (`5`) |
| `nodus repl` with three snippets on stdin: a `fn`, a `let` calling it, a `print` (#1063) | `16.0`, exit 0. On 6.1.0 every snippet after the first failed |

## Against a live `nodus serve`

| check | result |
|---|---|
| `nodus memory-put k --json '"v"' --port N`, no server listening (#1141) | exit 1, `Error: cannot reach a Nodus server at 127.0.0.1:N (...). Start one with \`nodus serve\`, or pass --host/--port.`, no traceback |
| `memory-put k`, then `memory-get k` in a separate process, server running | `"v"`, then `"v"`: the value outlives the command |
| `POST /execute` of `env_get("PATH")` on a default server (#1071) | `ok: false`, `kind: sandbox`, *"... pass allow_env=True to NodusRuntime (nodus serve: --allow-env) to allow it"* |

The last row closes 6.1.0's Stage 5 finding F1, which noted that a server's
refusal named only the embedding API.

## Not findings

Three first attempts failed for reasons in the eval scripts, not the package,
and are recorded so a reader does not mistake them: an unsuffixed `42` is a
float, so `rt.typeof(42)` is correctly `float`; `if true { ... }` is a syntax
error because `if` takes a parenthesised condition; and `std:test` exports
`suite` and `case`, not `test`.

## Verdict

**The published 6.2.0 does what its changelog says.** Imports are confined in
both modes with every inside form still resolving; each failure that used to
exit 0 now exits 1, and its documented way out (`wait`, removing the word)
works; the language changes behave as described; and the server-backed memory
commands keep their values across processes.
