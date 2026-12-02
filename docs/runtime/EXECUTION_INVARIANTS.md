# Execution Invariants

**Last reviewed:** 2026-12-02, against 6.1.0
**Status:** Governing document
**Maintainer:** Shawn Knight (Masterplanner25)

This document states the invariants the Nodus runtime maintains during execution.
Each invariant is grounded in a specific code area or test. An invariant is a guarantee
the runtime makes to scripts and host applications; if an invariant is violated, that
is a bug, not a design decision.

---

## 1. VM correctness invariants

### I-VM-01: Value stack is balanced across any instruction

After every instruction completes, the net stack depth change matches the instruction's
defined stack effect. Stack underflow (popping from an empty stack) is a runtime error,
not undefined behavior.

**Code:** `vm.py` — each `_op_*` handler.

### I-VM-02: Instruction pointer advances are explicit

No instruction silently advances `self.ip` by more than one. Each instruction is a
single tuple carrying its operands, so every opcode handler either (a) does
`self.ip += 1`, whatever its operand count, or (b) explicitly sets `self.ip` for jumps.
There is no implicit IP advance outside the handler.

**Code:** `vm.py` — all `_op_*` methods.

### I-VM-03: Call frames are balanced

Every `CALL` instruction that pushes a new frame has exactly one corresponding `RETURN`
that pops it. Uncaught exceptions unwind frames deterministically via the handler stack.
There are no orphaned frames.

**Code:** `vm.py::call_closure`, `_op_return`.

### I-VM-04: Local variables are slot-indexed after v0.8.0

All local variable accesses in functions use `LOAD_LOCAL_IDX <slot>` and
`STORE_LOCAL_IDX <slot>`, which index directly into `frame.locals_array`. The old
`LOAD name` / `STORE name` dict-based path for locals is removed from the compiler
(the opcode `LOAD_LOCAL` was tombstoned in the dispatch table at v1.0). No function-scope
local access goes through the 4-dict probe path.

**Code:** `compiler.py` (LOAD_LOCAL_IDX emission), `vm.py::_op_load_local_idx`,
`_op_store_local_idx`.

### I-VM-05: Exception handler stack is consistent with call frame depth

When `SETUP_TRY` pushes a `(handler_ip, finally_ip, stack_depth, frame_depth)` tuple,
`frame_depth` matches the current call depth. On an exception, the VM unwinds to
exactly `frame_depth` before jumping to `handler_ip`. No frames between the try-block
entry and the handler are left alive.

**Code:** `vm.py::handle_exception`, `vm.py::_op_setup_try`.

### I-VM-06: `finally` blocks always execute

If a `try/finally` block is entered and control leaves (via `return`, `throw`, normal
exit, or exception), the `finally` block executes exactly once. The deferred-return
mechanism ensures `return` inside a `try` does not skip `finally`.

This held on every path except one through v4.1.1: a `catch` block that threw skipped
its own `finally` ([#361](https://github.com/Masterplanner25/Nodus/issues/361),
reproduced on published 4.1.1, on dev source, CLI and embedded alike). The
finally-gate entry that `handle_exception` leaves for a catch-with-finally was
skipped during propagation instead of being run. It now defers the exception the
way `return` is deferred and re-raises at `FINALLY_END`. Hosts on 4.1.1 or earlier
must not place cleanup on a re-throw path.

Two consequences of the same single-slot deferral were fixed with it: a deferred
`return` stranded by a raising `finally` was applied by an unrelated `finally`
later ([#370](https://github.com/Masterplanner25/Nodus/issues/370)), and the
deferred slot was VM-wide rather than per-coroutine, so two coroutines suspended
inside a `finally` consumed each other's pending action
([#371](https://github.com/Masterplanner25/Nodus/issues/371)).

An exception raised by the `finally` block itself replaces whatever was pending —
a re-thrown error or a deferred `return`. That is the intended precedence, not a
violation: `finally` still executed.

Resource-limit termination bypasses `finally` by design — that case is documented
separately in [`FAILURE_AND_DEGRADATION_MODEL.md`](FAILURE_AND_DEGRADATION_MODEL.md)
§5 and is not a violation of this invariant.

**Tests:** `tests/test_finally_rethrow.py` (14 tests, CLI and embedded for each
case, asserting ordered output rather than membership).

**Code:** `vm.py::_op_pop_try` (normal exit → `finally_ip`), `vm.py::_op_return`
(deferred-return path), `vm.py::handle_exception` (exception path → `finally_ip`).

### I-VM-07: Structured throw values are preserved

When a script throws a structured value (record, list), the catch block receives
the full structured value as `err.payload`, not a stringified version. Strings are
passed as `err.message`; primitives are stringified. No throw value is silently lost.

**Code:** `vm.py::_op_throw`, `vm.py::handle_exception`.

### I-VM-08: Dispatch table is O(1) per instruction

The VM uses a dict-based dispatch table `self._dispatch` built once at construction.
Instruction dispatch is O(1). There is no if/elif chain in the hot path.

**Code:** `vm.py::_build_dispatch_table`, `vm.py::execute`.

---

## 2. Scheduler invariants

### I-SCHED-01: Round-robin fairness with budget enforcement

The scheduler is round-robin. Each coroutine runs until it yields, suspends, or
exhausts its instruction budget (`TASK_STEP_BUDGET = 1000`). Budget exhaustion suspends
the coroutine and re-enqueues it. No coroutine can starve others by running indefinitely.

**Code:** `runtime/scheduler.py`.

### I-SCHED-02: Scheduler does not execute after deadline

If `timeout_ms` is set, the VM checks the deadline every
`_deadline_check_interval` instructions (batched, not on every step). When the deadline
fires, execution stops with `RuntimeLimitExceeded`. The check is bounded-late, not
exact, but the VM will not run indefinitely past the deadline.

**Code:** `vm.py::record_instruction`.

### I-SCHED-03: `max_steps` is a hard ceiling on total instructions

When `max_steps` is set, the VM counts total instructions across all coroutines.
When the count exceeds `max_steps`, execution stops with `RuntimeLimitExceeded`.
This prevents runaway programs from consuming unbounded compute in embedded use.

It is exact: execution stops on instruction `max_steps + 1`. The dispatch loop runs
the full `record_instruction` check only from `_next_check` on, the last count
before any check could fire, and otherwise only counts (#927). So every check
(this one, the deadline, the memory bound, the scheduler's slice and the batch
event) must still fire on the instruction it fired on when it ran every time.

**Code:** `vm.py::record_instruction`, `vm.py::_next_check_count`.
**Test:** `tests/test_dispatch_fast_path.py`, which runs one program through the
fast and the per-instruction loops and requires every check at the same count.

---

## 3. Module system invariants

### I-MOD-01: Each module is executed at most once per process

The module loader caches module objects by resolved path. If two imports resolve to the
same path, the second import receives the cached module object without re-executing the
module. Module-level side effects run at most once.

**Code:** `runtime/module_loader.py`.

### I-MOD-02: Relative imports cannot escape the project root

Relative import paths (non-std, non-package) are resolved relative to the importing
file's directory. The resolver checks that the resolved path remains inside the project
root. Paths that escape (e.g., `../outside.nd`) raise a parse/load error naming the
offending path.

**Code:** `runtime/module_loader.py::resolve_import_path`, `tooling/loader.py`.
**Test:** `tests/test_import_containment.py`.

### I-MOD-03: Named imports bind live export bindings

A named import (`import "mod" as m; m.x`) binds to the live export binding of `x`.
If the module updates its export, the importing module sees the updated value.
(In practice, modules rarely update exports after initialization, but the semantics
are live-binding, not value-copy.)

**Code:** `runtime/module_loader.py`.

---

## 4. Error handling invariants

### I-ERR-01: `run_source()` never propagates Python exceptions to the caller

Since v2.1.0 (BUG-005), `NodusRuntime.run_source()` catches all runtime and syntax
errors and returns `{"ok": false, "error": {...}, "stdout": "...", "stderr": "...", ...}`,
with `error` a map (shape in `FAILURE_AND_DEGRADATION_MODEL.md` §1.1).
Python exceptions do not propagate to the caller. The only failure modes the caller
sees are the `ok=false` result dict.

**Code:** `runtime/embedding.py::run_source`.

### I-ERR-02: Err records have a canonical shape

All err records produced by the runtime have the same shape:
`{kind, message, payload, path, line, column, stack}`. Some fields may be `nil` when
unavailable. Error records produced by the stdlib and companion libraries follow the same
shape (by convention; not enforced by the VM).

**Code:** `vm.py::handle_exception`, `runtime/errors.py`.

---

## 5. Sandbox invariants

### I-SAND-01: `allowed_paths` restricts filesystem builtins

When `allowed_paths` is set on `NodusRuntime`, all filesystem builtins (`read_file`,
`write_file`, `append_file`, `mkdir`, `list_dir`, `exists`) check that the requested path
is inside an allowed directory. Access outside the allowlist raises a sandbox error with
`kind="sandbox"`. This applies in both CLI mode and embedded mode.

**Code:** `vm.py` filesystem builtin handlers; `runtime/embedding.py`.
**Security test rule:** Any fix to `allowed_paths` enforcement must have tests for both
CLI mode and `NodusRuntime` embedded mode. See TECH_DEBT.md §Security boundary test rule.

### I-SAND-02: `allow_input=False` blocks `input()` in embedded mode

When `allow_input=False` (the default in embedded mode), calling `input()` from a script
raises a sandbox error rather than blocking on stdin. Host applications that do not control
stdin must use the default.

**Code:** `vm.py` input builtin.

### I-SAND-03: `max_frames` caps call stack depth

When `max_frames` is set, any function call that would exceed the limit raises a sandbox
error with `kind="sandbox"` before executing. The VM does not crash or overflow Python's
call stack; the sandbox error is catchable via `try/catch` in script code.

`max_frames` is always set: both entry paths default it to `MAX_STACK_DEPTH` (10,000).
Through v4.1.1 the invariant was conditional in embedded mode — `NodusRuntime` defaulted
`max_frames` to `None` and overwrote the cap `configure_vm_limits` had installed, so
embedded runs had no call-depth guard at all
([#350](https://github.com/Masterplanner25/Nodus/issues/350)). The overwrite is now
conditional on the caller passing a value.

There is deliberately no "unlimited" setting: this is the only limit still in force when
`max_steps` and `timeout_ms` are both `None`, the configuration `EMBEDDING.md` §2
recommends for long-lived hosts. A host that wants an effectively unbounded stack passes
a large integer.

**Tests:** `tests/test_max_frames_default.py` (embedded default, per-call override, and
the CLI paths, so the two contexts cannot drift apart again).

**Code:** `vm.py::call_closure`, `vm.py::_op_call`; `tooling/sandbox.py::configure_vm_limits`
(the single place the default lives, used by both CLI and embedded).

### I-SAND-04: Bytecode cache is checksum-validated

The bytecode cache format (`NDSC` magic + format version + SHA-256 + marshal payload)
verifies the checksum on load. A corrupt or tampered cache file is silently invalidated
and recompiled from source. The cache does not execute unvalidated bytecode.

**Code:** `runtime/bytecode_cache.py`.

---

## 6. Workflow and task graph invariants

### I-WFLOW-01: Workflow state writes are atomic

Workflow graph snapshots (`.nodus/graphs/<id>.json`) are written atomically via:
temp file → `fsync` → rename. Readers never see a partially-written snapshot.

**Code:** `orchestration/task_graph.py` (the atomic JSON write and `_fsync_directory`).

### I-WFLOW-02: Workflow lowering produces no workflow-specific VM instructions

Workflows and goals are lowered to ordinary map operations during compilation
(`_StateRewriter`). The VM executes only ordinary opcodes when running workflow steps.
There are no workflow-specific VM instructions.

**Code:** `orchestration/workflow_lowering.py`, `compiler/compiler.py::compile_stmt`.

### I-WFLOW-03: Task graph step execution is isolated per coroutine

Each workflow step runs in its own coroutine scheduled by the round-robin scheduler.
Step failures do not crash the scheduler. The task graph tracks per-step status
independently.

**Code:** `orchestration/task_graph.py`, `runtime/scheduler.py`.

### I-WFLOW-04: Steps do not execute until all declared dependencies are completed

A step is eligible to run only when every step listed in its `after` clause has reached
`completed` (or `done`) state, meaning its result has been recorded in the `results` map.
The `ready_tasks()` predicate enforces this:

```
task in pending AND all(dep.task_id in results for dep in task.dependencies)
```

No partial satisfaction is accepted. If a dependency fails, the dependent step is never
spawned (its status is `upstream_failed`); steps already running finish, steps not yet
dispatched are `cancelled`, and the workflow returns a failure result.

**The one declared exception is `with { on: [...] }`.** A step that lists the states it
accepts — any of `completed`, `failed`, `skipped` — becomes eligible when each dependency
has *settled* in one of them, rather than only on `completed`. `step b after a with { on:
["failed"] } { ... }` runs after `a` throws, and the run reports
`{"a": "failed", "b": "completed"}`. That is the step's own declaration, not partial
satisfaction: a dependency that has not settled still blocks it.

**And a step body cannot be entered any other way (#394).** This half was missing for as
long as the workflow DSL existed, and without it the invariant above described only the
routed path. A lowered flow
is an ordinary map, its `steps` an ordinary list, and each step's `fn` an ordinary
callable — so `build["steps"][1]["fn"](nil)` ran `test` with `lint` never having run, and
ordering was a very good *default* rather than a guarantee made to scripts, which is what
this document's preamble means by an invariant.

A step's compiled `FunctionInfo` now carries `step_owner`, set by the lowering and by
nothing a program can reach; the graph runner grants authorization for one specific entry
when `ready_tasks()` has already cleared it; and every site that enters a caller-supplied
closure consults `VM.guard_step_entry`. Authorization is a positive capability rather than
a property of the calling path, deliberately: gating on "is a workflow context active"
would admit a step body calling a *sibling's* `fn`, and gating on `run_closure` vs
`call_closure` would admit anything a guest can hand a closure to — `std:retry`,
`std:test`, tool handlers, the iterator protocol.

**Code:** `orchestration/task_graph.py::ready_tasks`, `orchestration/task_graph.py::spawn_task`,
`vm/vm.py::guard_step_entry`.

### I-WFLOW-05: A checkpoint snapshot captures the full workflow state at the moment of the `checkpoint` call

When a step executes `checkpoint "label"`, the runtime records an engine-side entry
containing: `label`, `step` (step name), `task_id`, `timestamp`, and a deep copy of the
current `workflow_state` map at that instant. The public API surface
(`workflow_checkpoints()`) returns the same entry with the internal `state` field stripped.
The snapshot is atomic: `_record_checkpoint` calls `_persist_graph_state` and
`persist_checkpoint_snapshot` before returning.

**Code:** `orchestration/task_graph.py::_record_checkpoint`,
`orchestration/workflow_state.py::checkpoint_public`.

### I-WFLOW-06: A plain resume does not re-execute already-completed steps

**Scope: `resume_workflow(id)`, the form with no label.** The engine loads the persisted
graph state and marks any step whose saved status is `completed` or `done` as already
finished — populating `results[task_id]` and removing the step from `pending`. Those steps
are never spawned again. Only steps still `pending` (or not recorded at all) are eligible
to run.

**`resume_workflow(id, "label")` is a different operation and this invariant does not
hold for it.** A label is a **re-entry point**, not a position marker (#486): the step that
recorded it runs again from its first line, and every step downstream of it runs again
too — whatever their saved status. Measured on three completed steps with the checkpoint
in the middle one:

| Step | Relative to the label | Ran again |
|---|---|---|
| `a` | upstream | no |
| `b` | **holds the checkpoint** | **yes**, from the top |
| `c` | downstream | **yes** |

An earlier revision of this invariant named both forms and claimed "exactly-once execution
of completed steps across a resume". That is true only of the plain form, and the labelled
form is the one a debugging loop reaches for. What a re-executed step may *observe* is
I-WFLOW-07.

**Code:** `orchestration/task_graph.py::_normalize_workflow_snapshot` and the resume
path in `orchestration/task_graph.py`.

---

### I-WFLOW-07: A re-executed step observes the world at replay time, not at first run

Resume works by **re-executing**, and nothing records what the original execution
observed. Checkpointed `state` is restored faithfully; every *fresh read* is taken again
and may return a different value — the clock, randomness, the environment, a file, an
HTTP response.

Measured: one step reading `time.now().epoch_ms`, resumed from its own checkpoint.

```
clock=1788019698706  state.first_seen=1788019698706     <- first run
clock=1788019698753  state.first_seen=1788019698706     <- resume
```

`first_seen` held because it was checkpointed into `state`. `clock` moved because it was
read fresh. The step's **return value is the replay's observation**, so a caller reading
`steps["observe"]` after a resume gets the second reading, not the first.

**This is a boundary, not a bug.** Re-execution is what makes checkpoint-restore cheap,
and Nodus has never claimed replay determinism. It is stated here because it was
previously undocumented, undetectable and unavoidable — and because #486 makes it more
reachable than it looks: everything before a mid-step checkpoint re-runs, including reads
an author placed there believing they were done.

**What holds across a replay:** anything written to workflow `state` before the
checkpoint. **What does not:** everything else. The supported way to make an observation
stable is to checkpoint it — see the guide's *Checkpoints* section.

There is deliberately **no** divergence detection and **no** replay-safe clock. Both are
open design questions on #494; this invariant records the position, not a mechanism.

**Code:** `orchestration/task_graph.py` resume path; `frontend/parser.py` checkpoint
lowering.

---

## 7. Coroutine and channel invariants

### I-CORO-01: Channel operations are FIFO

Sends and receives on a channel are ordered FIFO. `waiting_senders` and
`waiting_receivers` are `collections.deque` (not lists), and enqueue/dequeue at the
correct ends. No message is reordered within a channel.

**Code:** `runtime/channel.py`, `builtins/coroutine.py`.

### I-CORO-02: `yield` suspends, not terminates

`yield expr` suspends the current coroutine and returns the yielded value to the
`resume(coro)` caller. The coroutine retains all local state and resumes from the
instruction after `YIELD`. The coroutine is not terminated by `yield`.

**Code:** `vm.py::_op_yield`, `builtins/coroutine.py::builtin_coroutine_resume`
(`resume` is a builtin, not an opcode — there is no `_op_resume`).

---

## 8. Invariant coverage status

**The ledger is `tools/invariant_coverage.json`, and `nodus_gate --invariants`
checks it** (#179). One entry per invariant, naming the tests that cover it or
stating why none is recorded. Three things fail the gate: an invariant documented
here with no entry, an entry naming an invariant this document no longer has, and
a named test file that does not exist. The prose below is commentary; the ledger
is the record.

**Seven of the twenty-nine invariants name a covering test.** The other 22 are
recorded as `unrecorded`, which is deliberately not the same as *uncovered* — the
behaviour may well be tested, but nothing ties a test to the invariant, and an
untied test is one nobody will think to keep when the invariant changes.

This section previously opened *"Most of these invariants have direct test
coverage"*. That was not supported by the document that made the claim: it named
a test for six. The count is machine-derived now rather than asserted.

Known test gaps and notes:

- I-VM-06 (finally always runs): **holds on all five exit paths** (#361, #370, #371
  fixed on `main`; the last release affected is v4.1.1). Covered by `tests/test_finally_rethrow.py`, which asserts the
  ordered output of each path under CLI and embedded modes. The gap that let #361 ship
  is worth remembering: the regression test written for that exact path printed the
  same marker from its `catch` and its `finally` and asserted membership, so the catch
  alone satisfied it — it could not fail. It now asserts the ordered sequence.
- I-SAND-03 (max_frames caps stack depth): **holds unconditionally** as of the #350 fix —
  both CLI and embedded default to `MAX_STACK_DEPTH`. Covered by
  `tests/test_max_frames_default.py` in both contexts.
- I-MOD-02 (import containment): covered by `tests/test_import_containment.py`.
- I-SAND-01 (allowed_paths): requires CLI-mode and embedded-mode tests. See
  TECH_DEBT.md §Security boundary test rule.
- I-WFLOW-01 (atomic writes): not unit-tested; relies on filesystem semantics.
- I-WFLOW-03 (step isolation): covered by task graph tests.
- I-WFLOW-04 (dependency ordering): covered by task graph integration tests for the
  routed path, and by `tests/test_step_entry_guard.py` for the unroutable one — which
  asserts on the *source*, enumerating every site that builds a frame over a
  caller-supplied closure, so a fifth entry point fails the suite instead of silently
  reopening #394. Each of its assertions was checked against a deliberately broken tree
  and observed to go red.
- I-WFLOW-05 (checkpoint snapshot): partially covered; state-copy depth not explicitly asserted.
- I-WFLOW-06 (a plain resume skips completed steps): covered by workflow resume
  tests; see also #110. The **labelled** form's re-execution — the half this
  invariant used to get wrong — is pinned by
  `tests/test_resume_determinism_boundary.py`.
- I-WFLOW-07 (replay observes replay-time values): pinned by
  `tests/test_resume_determinism_boundary.py`, which asserts both halves — a
  fresh read moves, a checkpointed one does not. A test of the first alone
  would pass on a runtime that had frozen the whole step.

---

## Related documents

- `docs/governance/LANGUAGE_STABILITY_INDEX.md` — stability classifications
- `docs/runtime/FAILURE_AND_DEGRADATION_MODEL.md` — what happens when invariants are violated
- `docs/governance/TECH_DEBT.md` — open items that may affect invariants
- `docs/governance/TEST_GAP_BACKLOG.md` — invariant test gaps
- `docs/architecture/INFINITY_PATTERN_MAPPING.md` — structural analysis: `scheduler.run_loop()` is the execution-layer instantiation of the Infinity recurrence operator R; the full runtime maps to I→T→C→R→O→Feedback
