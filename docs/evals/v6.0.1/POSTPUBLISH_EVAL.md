# v6.0.1 — Stage 5 post-publish eval

**Package:** `nodus-lang==6.0.1` from PyPI (https://pypi.org/project/nodus-lang/6.0.1/),
installed into `.venv-postpublish` and upgraded in place from 6.0.0. The first
`pip install` after the upload did not resolve 6.0.1 (index lag); the second did.

**Date:** 2026-11-28. Everything below ran from fresh directories under `%TEMP%`,
outside the repo, with `PYTHONPATH` and every `NODUS_*` variable unset, against
`C:\dev\Coding Language\.venv-postpublish\Lib\site-packages\nodus`.

The question this stage answers: does the published package work as a new user
expects, and do the 6.0.1 fixes behave as the changelog says? Two of them answer
findings from 6.0.0's Stage 5, so those are checked against what that eval saw.

## As a new user (the README's Quick Start)

| step | result |
|---|---|
| `nodus --version` | `Nodus 6.0.1` |
| `nodus init` then `nodus run` | `hello from nodus`, exit 0 |
| `nodus run hello.nd` | `hello` |
| `nodus check hello.nd` | `hello.nd: OK`, exit 0 |
| `nodus check hello.nd --staged` | `Staged for 7.0.0 ... No behaviour changes are staged for 7.0.0.` |

**6.0.0's finding 1 is closed:** there, `--staged` named the running version,
`6.0.0`, as the next major.

## Each 6.0.1 change

| change | what happened |
|---|---|
| error prefix | `worker: "gpu"` with no dispatcher printed `Workflow error at ...\w.nd:4:1: a step declares worker 'gpu', but no worker dispatcher is registered ...`, exit 1. **6.0.0's finding 2 (`Workflow_error error at`) is closed.** `Syntax error at ty.nd:1:8: Unknown type name 'itn' ...` is unchanged |
| #1035 deleted store | a `RuntimeService` with a SQLite store, sweeping every 20 ms, had its file deleted. The sweeper thread stayed alive, no thread died, the last sweep recorded no error, one warning said the file `was missing, so it was re[created empty]`, and the store then listed `[]` |
| auto-sweep failure | three sweeps against a store raising `OSError` gave **one** warning: `the workflow auto-sweep failed (OSError: store unreadable); wait deadlines will be settled late until it succeeds. It keeps retrying every 30s; later failures are not reported.` |
| register target | `Staged for 7.0.0`, above |

### A workflow end to end on the default store

A step returning `workflow_wait("approval.granted")` parked under `nodus run`.
`nodus workflow deliver approval.granted --payload '{"ok": true}'` matched it,
and the run finished `completed`. No store was configured, so this ran on the
SQLite default.

### Embedding

Under `warnings.simplefilter("error")`, `NodusRuntime().run_source(...)` compared
two records and printed `true`, with `ok: True`. A bare runtime still denies
`std:subprocess` with `kind: "sandbox"`.

## Findings

1. **A workflow refused for its `worker:` is left in the store as `running`**
   (#1043, filed). The refusal exits 1 with the right message, but its run record
   stays `running` with `last_error: null`. `cleanup` removes only terminal runs,
   so the record stays for good. The refusal raises (`vm.runtime_error`). The
   cycle check beside it returns an error value, and the runner records that run
   as `failed`, which was checked side by side. The code is identical in 6.0.0, so
   this arrived with the #798 flip and is not a 6.0.1 regression. Found here
   because this eval lists the runs after the refused program, which 6.0.0's
   eval did not.

Not a finding: the `--staged` header's em dash came through this harness as
`â€”`. That is `subprocess` decoding UTF-8 output as cp1252. It is not the
package's output.

## Verdict

**Works as published.** Every Quick Start step works, each 6.0.1 fix behaves as
the changelog says, and both 6.0.0 Stage 5 findings it addressed are closed. The
one new finding is a 6.0.0 defect, filed as #1043.
