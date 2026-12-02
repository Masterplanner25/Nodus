# Failure and Degradation Model

**Last reviewed:** 2026-12-02, against 6.1.0
**Status:** Governing document
**Maintainer:** Shawn Knight (Masterplanner25)

This document describes how the Nodus runtime fails, degrades, and what error shapes
it produces in each failure mode. It is the reference for host applications and
embedders designing error-handling strategies around Nodus.

---

## 1. Failure categories

| Category | What causes it | How it surfaces |
|----------|---------------|-----------------|
| Syntax error | Malformed source | `run_source()` returns `ok=false`, `error` has syntax details |
| Runtime error | Script throws, division by zero, nil dereference | `run_source()` returns `ok=false`, `error` has runtime details |
| Sandbox violation | Path access denied, input blocked, call stack overflow | `run_source()` returns `ok=false`, `kind="sandbox"` |
| Resource limit | `max_steps` or `timeout_ms` exceeded | `run_source()` returns `ok=false`, `kind="sandbox"`, `"Execution step limit exceeded"` or `"Execution timed out"` |
| Import error | Module not found, relative import escapes root | `run_source()` returns `ok=false`, `kind="import"` |
| Bytecode version mismatch | Cache from older version | Silent recompile; transparent to caller |
| Internal VM error | Bug in VM implementation | Python exception propagates (bug; should be reported) |

### 1.1 The `ok=false` contract

Since v2.1.0 (BUG-005), `NodusRuntime.run_source()` catches all expected failure modes
and returns `ok: false`. The result also carries `stage`, `filename`, `stdout`, `stderr`,
`result`, `errors` and `diagnostics`; `error` is a map, not a string:

```
{"type": "<syntax|runtime|sandbox>", "message": "...", "path": "...", "line": N, "column": M,
 "stack": [...], "kind": "<kind>"}
```

`stack` and `kind` are absent from a syntax error, and `line`/`column` are `None` where
there is no location (a resource limit). Callers should check `result["ok"]`, not wrap
`run_source()` in a `try/except`.

The only case where a Python exception propagates is an internal VM bug (unexpected
`AttributeError`, `TypeError`, etc. in the VM implementation itself). These should be
reported as bugs, not handled in application code.

---

## 2. Syntax errors

**Source:** Lexer (`frontend/lexer.py`) or Parser (`frontend/parser.py`).

**Shape:**
```
result["ok"] = False
result["stage"] = "parse"
result["error"] = {"type": "syntax", "message": "<message>", "path": "<file>", "line": N, "column": M}
result["stderr"] = ""
```

Syntax errors include location information (line, column). They are produced before
any execution begins — the VM is never started for a syntax-invalid program.

**Degradation behavior:** Complete. No partial execution. All side effects from module
loading prior to the parse failure are rolled back (modules are not committed to the
cache if their parse fails).

---

## 3. Runtime errors

**Source:** VM execution (`vm.py`).

**Shape:**
```
result["ok"] = False
result["stage"] = "execute"
result["error"] = {"type": "runtime", "kind": "<kind>", "message": "<message>",
                   "path": "<file>", "line": N, "column": M, "stack": ["at <main> (<file>:N:M)"]}
result["stderr"] = "<stderr captured before error>"
```

**Sub-categories:**

| Sub-category | Example | Err kind |
|---|---|---|
| Uncaught thrown value | `throw "oops"` without a surrounding `catch` | `"thrown"` |
| Nil dereference | Accessing `.field` on `nil` | `"type"` (*"Field access is only supported on records"*) |
| Type error | Arithmetic on a string | `"type"` (*"Cannot subtract string and int"*) |
| Division by zero | `1i / 0i` | `"math"` (*"Integer division by zero"*) |
| Stack overflow (uncaught) | Deep recursion past `max_frames` | `kind="sandbox"`, *"Call stack overflow"*. Never a Python `RecursionError` — VM frames are heap-allocated, so Python's stack is never consumed. `max_frames` defaults to `MAX_STACK_DEPTH` (10,000) in both CLI and embedded mode, so this fires even with `max_steps=None` and `timeout_ms=None`. Through v4.1.1 the embedded default applied no cap and that configuration grew until memory was exhausted (#350). |
| Index out of bounds | `list[100]` on a short list | `"index"` (*"List index out of range: 100"*) |

**Degradation behavior:** Execution stops at the point of the uncaught error. Stdout
captured before the error is available in `result["stdout"]`. Workflow state that was
checkpointed before the error survives in `.nodus/graphs/`.

---

## 4. Sandbox violations

**Source:** Sandbox enforcement in VM builtin handlers.

**Shape:**
```
result["ok"] = False
result["error"] = {"type": "sandbox", "kind": "sandbox", "message": "<message>", ...}
result["stderr"] = ""
```

For example, `read_file(path) blocked for path: '<path>'` or
`input() is not available in embedded mode`.

The err record `kind` is `"sandbox"`. Sandbox violations are catchable by script code
via `try/catch` (they are thrown as runtime errors from inside the builtin).

**Sub-categories:**

| Violation | Trigger | Recoverable in script? |
|---|---|---|
| `allowed_paths` path denied | Script accesses path outside allowed set | Yes (try/catch) |
| `allow_input=False` | Script calls `input()` | Yes (try/catch) |
| `max_frames` exceeded | Call depth limit | Yes (try/catch) |

**Degradation behavior:** Execution stops at the violating builtin call. The script may
catch the sandbox error and continue if it wants.

---

## 5. Resource limits

**Source:** `vm.py::record_instruction`.

**Shape:**
```
result["ok"] = False
result["error"] = {"type": "sandbox", "kind": "sandbox", "message": "Execution step limit exceeded",
                   "line": None, "column": None, ...}
# or "message": "Execution timed out" for timeout_ms
```

The VM raises these internally as `RuntimeLimitExceeded`; that class name does not appear
in the result.

Resource limits are **not catchable** by script code. They kill the execution unconditionally.

| Limit | Parameter | Check interval |
|---|---|---|
| `max_steps` | `NodusRuntime(max_steps=N)` | Every instruction |
| `timeout_ms` | `NodusRuntime(timeout_ms=N)` | Every `_deadline_check_interval` instructions (~100) |

**Degradation behavior:** Execution stops. Stdout captured before the limit is available.
No cleanup code (finally blocks) runs after a resource limit fires — the VM is terminated.

> **v4.0.1 update — cooperative/coroutine code (SCHED-001 fixed):** Cooperative sleep
> time is no longer counted against the `timeout_ms` deadline. Only active VM instruction
> execution consumes the budget; time spent in `sleep()` calls is excluded. A coroutine
> sleeping 4×100 ms with `timeout_ms=500` now completes cleanly.

> **Important for embedders:** If scripts use `finally` blocks for cleanup (closing handles,
> releasing resources), those `finally` blocks will NOT run if a resource limit fires. Design
> host-side cleanup that does not depend on script `finally` blocks.

---

## 6. Import errors

**Source:** `runtime/module_loader.py`.

**Shape:**
```
result["ok"] = False
result["error"] = {"type": "runtime", "kind": "import", "message": "<message>", ...}
```

Messages observed: `Import not found: std:nonexistent (tried ...)`,
`Invalid import: path '../outside.nd' escapes the project root.`, and
`Circular import detected: <a> -> <b> -> <a>`.

**Sub-categories:**

| Import error | Cause |
|---|---|
| Module not found | `import "nonexistent.nd"` |
| Path escapes project root | `import "../outside.nd"` |
| Circular import (detected) | Module A imports B imports A (detected during load) |
| Stdlib module not found | `import "std:nonexistent"` |

Import errors occur during the module-loading phase, before VM execution of the importing
module begins.

---

## 7. Bytecode cache failure

**Source:** `runtime/bytecode_cache.py`.

**Failure mode:** Corrupt or mismatched cache entry is detected by SHA-256 checksum
verification. The cache entry is silently invalidated and the module is recompiled from
source. This is transparent to the caller.

**Failure mode (version mismatch):** Cache entries with a different `BYTECODE_VERSION`
are silently invalidated. The module is recompiled. Transparent to caller.

**Non-failure from attacker's perspective:** The cache cannot be used to inject arbitrary
code — the checksum verifies integrity, and `marshal` (not pickle) eliminates the
arbitrary-code-execution risk of the previous format.

---

## 8. Workflow failure modes

### 8.1 Step failure

A failing workflow step (step raises an uncaught error) transitions the task to
`failed` status in the task graph. Steps already running finish; steps that depend on
it are `upstream_failed`, and steps not yet dispatched are `cancelled` (§9.0), unless
the step declares `with { allow_failure: true }` or a dependent declares
`with { on: ["failed"] }`. The graph is persisted with the failed status.

### 8.2 Persistence failure

If `.nodus/graphs/` write fails (disk full, permissions), the atomic write (temp →
rename) fails without corrupting the existing snapshot. The graph retains its previous
state. The step may be re-executed on resume, depending on the checkpoint state.

### 8.3 Resuming a failed workflow

A plain `resume_workflow(id)` / `nodus workflow resume <id>` does **not** re-run a
failed step. It loads the persisted graph state, skips completed steps, and when a
step's saved status is `failed` (and it does not allow failure) returns the stored
failure result unchanged — same `failed` list, same `error`. To run a failed step
again, resume from a checkpoint label the step recorded before failing
(`resume_workflow(id, "label")`, `--checkpoint LABEL`), which re-enters that step from
the top and re-runs everything downstream (EXECUTION_INVARIANTS I-WFLOW-06).

---

## 9. Coroutine failure modes

### 9.0 The concurrency model: a worker pool, not structured concurrency

Read this before the failure modes below, because it is what makes them what they
are.

`spawn` starts an **independent** coroutine. There is no parent/child
relationship: `Coroutine` carries no parent, and the scheduler keeps no tree. The
handle `spawn` returns is the coroutine itself, and it belongs to no scope. Three
consequences follow, and none of them is a bug:

- **A spawned coroutine outlives the scope that created it.** Nothing binds its
  lifetime to the function it was spawned from.
- **A failure does not stop its siblings.** The scheduler records the error and
  carries on with the other runnable coroutines.
- **A task can be waited on and cancelled, but nothing happens automatically.**
  `spawn` returns the coroutine, `wait(t)` asks for its outcome and `cancel(t)`
  stops it (#395/#157) — but only where a program explicitly asks. Nothing
  propagates from a `spawn` on its own, and cancelling a waiter does not cancel
  the task it was waiting on.

This is the **worker pool** model — a bounded set of independent workers — and it
is a weaker guarantee than *structured concurrency*, whose defining property is
that a task cannot outlive its lexical scope and that a failing scope cancels its
children. Nodus has none of the three mechanisms that would require. Python's
`asyncio.TaskGroup` and Go's `context` are the comparison points; do not carry
intuitions from either across.

**Where the stronger property does exist is the workflow DSL.** A step failure
stops the run dispatching new work, `with { allow_failure: true }` opts a branch
out, and `step … each` fans out over a list computed at runtime. If you need
"first failure stops the rest", write a workflow, not a fan-out of `spawn`.

[#395](https://github.com/Masterplanner25/Nodus/issues/395) added the explicit
`wait` and `cancel` (closed 2026-08-30); scope-bound tasks are not tracked by any
open issue. The design record is `docs/design/v5/04-cancellation.md`.

### 9.1 Unhandled exception in a spawned coroutine

The scheduler catches it, records it, and **continues running other coroutines**.
Specifically, all of the following happen — verified by running the case, not
read off the code:

1. The formatted error, with stack trace, is written to **stderr immediately**.
2. The error is appended to the scheduler's error list — **not** to the coroutine
   object, which exposes nothing about it. `coroutine_status()` reports
   `finished`, the same as for a coroutine that returned normally.
3. If the host registered an `on_error` hook, it is called with the coroutine and
   the exception.
4. **`run_loop()` returns a list of error strings** (`["boom"]`), or `nil` when
   nothing failed. This is the only way a program can observe the failure.
5. Sibling coroutines still run to completion.
6. **`nodus run` exits `1`** once the program ends, after printing
   `Error: N spawned coroutine(s) failed (reported above).` It did so even if the
   program read `run_loop()`'s list. Embedded, `result["ok"]` stays `true` and
   the failure is listed in `result["spawned_errors"]`, cumulative across every
   `run_loop()` in the run. Through 6.1.0 the exit code was `0`, and a second
   `run_loop()` erased the first one's failures from `spawned_errors` (#1117).

To handle a failure so it does not fail the run, catch it inside the coroutine,
or `wait(t)` on the task: a joined failure is raised into the waiter and
reported only there.

A workflow step also runs as a coroutine, but its failure does not change the
exit code. `run_workflow` returns it in `failed`, so the program asked for it.
It is still listed in an embedded `spawned_errors`. An attempt that the step's
`retries` will repeat is not a failure, and is not listed (through 6.1.0 each
retried attempt was).

> An earlier revision of this section said the exception "is recorded on the
> coroutine object" and that "the spawning code receives the error when it
> resumes or waits on the coroutine." Both were wrong, and the second implied a
> parent/child await relationship that does not exist — there is no handle to
> wait on, and resuming a `finished` coroutine is itself a runtime error.

### 9.1a How a task's failure reaches you depends on how you drove it

Three answers, and the verb chooses. This is the one place they are written down
together; `resume`'s behaviour in particular was undocumented until 2026-08-30,
which is long enough for a design decision to be taken on the belief that it did
not exist.

| driving the work | failure arrives as |
|---|---|
| `resume(c)` | **raised into the caller**, catchable with `try`/`catch` |
| `wait(t)` | **raised into the caller**, and reported *only* there (#395/#157) |
| `spawn(c)` + `run_loop()` | **collected** — stderr trace, `run_loop()`'s return list, `spawned_errors`; `nodus run` exits 1 (§9.1) |
| `run_workflow(w)` | **returned** in the result map, under `failed` |

```nd
let c = coroutine(fn() { throw "task failed" })
try { resume(c) } catch e { print("caught: \(e.message)") }
```

```
caught: task failed
```

The raised value is an ordinary err record — `kind` is `"thrown"`, `origin` is
`"user"` — and this holds for a failure after a `yield` too, not only on the
first resume.

The distinction is not arbitrary: **`resume` is a call, so its failure returns to
the caller like any other; `spawn` is a hand-off, and there is nobody to return
to.** A program that wants a spawned task's outcome has to ask for it, and asking
is what makes propagation appropriate — the reasoning behind `join`'s semantics
in `docs/design/v5/06-task-handle.md` §D6.

### 9.2 Deadlock

If all coroutines are waiting on channels and no sender can unblock them, the run
fails. The embedding result is `ok=false` with `kind="deadlock"` and a message naming
the blocked coroutines, e.g.
`Deadlock: 1 coroutine(s) blocked on recv() with no possible sender: __anon_1`.
Stdout captured before the deadlock is kept.

### 9.3 Channel closed before receiver consumes

A `recv()` on a closed channel with remaining items succeeds. A `recv()` on an empty
closed channel returns `nil`; it does not raise.

### 9.4 Coroutine timeout — the one cancellation path

A coroutine with a deadline (`coroutine_timeout_ms`, or a step's `timeout_ms`)
that outlives it is **unwound, not dropped**: it is resumed once more with
cancellation set, so every pending `finally` block runs, and `catch` blocks are
refused so it cannot swallow its own deadline. The unwind is bounded by a step
budget, so a `finally` that loops forever cannot turn a timeout into a hang.

This unwind is [#502](https://github.com/Masterplanner25/Nodus/issues/502)'s
fix. It used to be the only cancellation path in the runtime, and it no longer
is. A program can stop a task with `cancel(task)`
([#395](https://github.com/Masterplanner25/Nodus/issues/395)), which likewise runs
its `finally` blocks and skips its `catch` blocks. A run can be cancelled with
`nodus workflow cancel` or the runner's `cancel_run`.

**A host agent handler is a separate case and cannot be preempted.** The deadline
stops the *wait*, not the handler: arbitrary Python keeps running on a daemon
thread and is recorded as abandoned — `abandoned_agent_calls()`,
`abandoned_agent_call_count()` (#424).

---

## 10. LSP and DAP server failure modes

The LSP and DAP servers are experimental and operate in a separate process from the VM.
Their failure modes (crash, protocol error, connection drop) are isolated from the main
VM. The main runtime is unaffected by tooling server failures.

---

## 11. Host application guidance

**For robustness:**
- Always check `result["ok"]`; never assume success
- Design host-side cleanup that does not depend on script `finally` blocks (resource limits bypass them)
- Use `max_steps` and `timeout_ms` for untrusted code; the defaults may be too generous
- Use `allowed_paths` for scripts that should not access the filesystem broadly
- Log `result["stderr"]` alongside `result["error"]` — stderr may contain diagnostic context

**For debugging:**
- Enable runtime event tracing to observe execution flow before failure
- Use `nodus.runtime.profiler` to identify slow operations
- The DAP server provides breakpoint debugging for interactive debugging sessions

---

## Related documents

- `docs/runtime/EXECUTION_INVARIANTS.md` — what the runtime guarantees
- `docs/runtime/EMBEDDING.md` — embedding API reference
- `docs/runtime/OPERATOR_OR_EMBEDDER_RUNBOOK.md` — operational guide
- `docs/governance/SECURITY_POSTURE.md` — security threat model
