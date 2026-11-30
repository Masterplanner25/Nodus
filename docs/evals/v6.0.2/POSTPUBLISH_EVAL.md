# v6.0.2 — Stage 5 post-publish eval

**Package:** `nodus-lang==6.0.2` from PyPI (https://pypi.org/project/nodus-lang/6.0.2/),
installed into `.venv-postpublish` and upgraded in place from 6.0.1. The first
`pip install` after the upload did not resolve 6.0.2 (index lag); the second did.

**Date:** 2026-11-29. Everything below ran from fresh directories under `%TEMP%`,
outside the repo, with `PYTHONPATH` and every `NODUS_*` variable unset, against
`C:\dev\Coding Language\.venv-postpublish\Lib\site-packages\nodus`.

The question this stage answers: does the published package work as a new user
expects, and do the 6.0.2 fixes behave as the changelog says? One of them,
#1043, answers 6.0.1's Stage 5 finding, so it is checked the same way that eval
found it.

**`nodus.exe` in this venv is refused by Windows Application Control**
("Permission denied"), as CLAUDE.md records for some console-script launchers.
Every command below ran as `python -m nodus`, which is the same entry point.

## As a new user (the README's Quick Start)

| step | result |
|---|---|
| `nodus --version` | `Nodus 6.0.2` |
| `nodus init` then `nodus run` | `hello from nodus`, exit 0 |
| `nodus run hello.nd` | `hello` |
| `nodus check hello.nd` | `hello.nd: OK`, exit 0 |
| `nodus check hello.nd --staged` | `Staged for 7.0.0 ... No behaviour changes are staged for 7.0.0.` |

## Each 6.0.2 change

| change | what happened |
|---|---|
| #1052 `fmt` keeps annotations | `nodus fmt` on a file with `@retry(attempts: 3i, delay_ms: 1i)` over `@exactly_once`, and an `export @retry` function, kept both annotations in order with their arguments, and wrote `export @retry` above `fn bare()`. `fmt --check` then passed. An `@exactly_once` `charge` called twice, formatted and run, printed `1` |
| #1048 `fmt` keeps flow parameters | after `nodus fmt`, the headers read `workflow build(mode: string, label) {` and `goal reach(target) {`. The formatted workflow, run with `{mode: "x", label: "y"}`, printed `xy` |
| #1043 a refused workflow is stored `failed` | `worker: "gpu"` with no dispatcher printed `Workflow error at ...\w.nd:4:1: a step declares worker 'gpu', but no worker dispatcher is registered ...`, exit 1. `nodus workflow runs` then listed the run as **`failed`**, with that message as `last_error` and `claim: null`; the counts read `failed: 1, running: 0`. **6.0.1's finding is closed:** there the same run stayed `running` with `last_error: null` |
| #1050 dynamic functions in module calls | `lib.work(300000i, fn() { return 1i })`, a loop with a callback in an imported module, printed `899998` both ways. Best of 3 wall clock, including process start: 0.62 s by default, 2.46 s with `NODUS_COMPILE_FUNCTIONS=0`. The function runs compiled when another module calls it |

### A workflow end to end on the default store

A step returning `workflow_wait("approval.granted")` parked under `nodus run`.
`nodus workflow deliver approval.granted --payload '{"ok": true}'` matched it,
and the run finished `completed` with `resume_count: 1`. No store was
configured, so this ran on the SQLite default.

### Embedding

Under `warnings.simplefilter("error")`, `NodusRuntime().run_source(...)` compared
two record literals with equal fields and printed `true`, with `ok: True`. A bare
runtime still denies `std:subprocess` with `kind: "sandbox"`.

(The harness first wrote `record A { x }`, which is not Nodus syntax, and got
`Expected '{' after record`. That was the harness, not the package.)

## Findings

None.

## Verdict

**Works as published.** Every Quick Start step works, each 6.0.2 change behaves
as the changelog says, and 6.0.1's Stage 5 finding (#1043) is closed in the
published package.
