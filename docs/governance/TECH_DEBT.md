# Technical Debt / Follow-ups

**Last reviewed:** 2026-12-05, against 6.3.0
**Status:** Working document

This document tracks known follow-ups and cleanup items that are not blocking current work.

**Most of it is now record, not backlog.** On 2026-12-05 every GitHub issue this file
names was closed, and the tracker's two open issues were #1138 (removing
`tooling.loader.run_source()` at 7.0.0) and #1160 (a tool schema's `"integer"`
refusing whole numbers from `.nd`), neither of which is in it. Entries
whose issue has since closed carry an inline *Closed* note with the release that shipped
the fix, rather than being deleted. For what is open now, read the issue tracker and
`CHANGELOG.md`'s `[Unreleased]` section; an item here with no issue is tracked nowhere else.

## CLI command-table follow-ups (2026-08-22, from #534)

Three limits shipped knowingly with the command-table work. All three are stated at
the site that has them — this section exists so they are findable without reading a
merged PR description.

### #535 — `nodus doctor` cannot yet diagnose the gap it exists for

> *Closed 2026-08-24.* `doctor` shipped in 5.2.0, so every release since carries it
> and the "not in any published release" premise below no longer holds.

`doctor` reports which tree `import nodus` resolved to, which is the answer to the
`.venv`-shadows-`src/` trap. It is not in any published release, so against an
installed package it answers `Unknown command: doctor` — unavailable in exactly the
environment where the problem appears.

**Do not rewrite `CLAUDE.md` § "Running code during development" to lead with
`nodus doctor` until it ships.** The current `.venv/Scripts/nodus.exe --version`
advice is correct for every environment that exists today; replacing it now would
hand a reader on a pinned-older build an unknown-command error instead of a
diagnosis. `docs/guide/debugging.md` §9 already documents `doctor` as the first
diagnostic step, which is right for the next release and premature today.

Verification belongs in the next Stage 5 post-publish eval: run `nodus doctor` from
the installed console script in a clean venv, and confirm `version sync` goes to
FAIL when an older `nodus-lang` is deliberately installed alongside a newer checkout.

### #536 — two of four completion shells are unverified beyond structure

> *Closed 2026-08-29.* 5.7.0: the completion scripts are executed, not just inspected
> (`CHANGELOG.md` [5.7.0], #536). The table below is the state before that.

| Shell | Syntax | Behaviour |
|---|:---:|:---:|
| bash | ✅ in-suite | ✅ in-suite |
| powershell | ✅ **by hand only** | ✅ **by hand only** |
| zsh | ❌ | ❌ |
| fish | ❌ | ❌ |

`which zsh fish` returns nothing on the dev box or CI, so those two get structural
and quoting assertions only — every command present, no hidden alias, one unescaped
`:` per zsh `_describe` spec, every fish `-d` description quoted. That catches an
unescaped separator in a summary containing `(`, `)` or `|`; it does not prove
either script loads.

The PowerShell check was interactive during #534 and is **not in the suite**, so on
a machine without bash the completion tests verify nothing executable. A
`TabExpansion2` test guarded by `shutil.which("pwsh")` is the cheapest fix and
closes that hole on the Windows dev box.

Keep the structural tests when execution tests land — they are what runs where no
shell is installed.

### #537 — the plan does not record `on: [...]`, so `graph show` cannot draw it

> *Closed 2026-08-25.* 5.3.0: a conditional edge is carried in the plan and drawn in the
> diagram (`CHANGELOG.md` [5.3.0], #471 / #537).

`plan_graph()` returns `edges` as `[source, target]` pairs. A step's
`with { on: [...] }` dependency-outcome filter is validated against `JOIN_ON_STATES`
during lowering and then dropped, so a step that runs *only when its dependency
failed* renders identically to one that runs on success.

`graph_render` deliberately does not guess: an unconditional arrow for a
conditional edge is a lie a diagram tells convincingly, and a persuasive wrong
picture is worse than none. Carrying the filter on the edge — as a separate
`edge_conditions` key rather than by changing `edges`' arity, which several
consumers read — removes the reason for the caveat. Decide at the same time whether
the implicit `completed` default is labelled; labelling only non-default edges makes
the *absence* of a label meaningful, which has to be documented.

Affects any consumer of `plan_workflow()` output, not just the renderer.

## Future Improvements

- Add coroutine-aware profiler attribution (per-coroutine stacks and timing).
- Offer exclusive timing mode (subtracting callee time from caller).
- Aggregate profiling across module VM invocations when `ModuleFunction` spins up a new VM.
- Improve REPL multiline completeness beyond raw brace counting so braces inside strings/comments do not affect continuation.
- Expand REPL inspection commands beyond single-expression input and smooth over top-level map-literal parsing ergonomics.

## Review Backlog (Needs Validation)

Items below were raised in a third-party review and are now validated with concrete references.

## Phase 2 Fixes Applied (architecture)

- ✅ Builtin registry extracted from VM: `BuiltinRegistry` class in `src/nodus/builtins/__init__.py`; category modules (`io`, `math`, `coroutine`, `collections`) each expose a `register(vm, registry)` function called at VM construction time.
- ✅ `compile_source()` deprecated: marked `@deprecated` since v0.5; canonical path is `ModuleLoader(...).load_source(src)`. Internal src/ callers migrated in v0.8; public stub removed from `nodus.__init__` in v0.9.0. Loader body retained for internal use; removal target v1.0.
- ✅ AST `Base` dataclass: all AST node classes inherit from `Base` (`src/nodus/frontend/ast/ast_nodes.py`), which carries `_tok` (source token for error location) and `_module` (module path set by loader), both excluded from `__repr__` and `__eq__`.
- ✅ `NodeVisitor` base class: `src/nodus/frontend/visitor.py` provides automatic `visit_<ClassName>` dispatch. Missing visitor methods raise `NotImplementedError` at runtime to surface coverage gaps early.
- ✅ `_StateRewriter` documented: workflow lowering pass documented in `src/nodus/runtime/workflow_lowering.py`; rewrites workflow/goal ASTs into scheduler-compatible coroutine form.

## Validated Findings

- ✅ VM builtin extraction complete: I/O, math, coroutine, and collection builtins extracted into `src/nodus/builtins/` category modules and registered at VM construction time via `BuiltinRegistry` (`src/nodus/builtins/__init__.py`).
- ✅ Compiler unreachable `For`/`ForEach` branches: the duplicate `return`-only handlers at the old compiler.py:513/515 have been removed. A single handler per node type now exists: `For` at compiler.py:435, `ForEach` at compiler.py:454. Confirmed resolved in v0.9 code hygiene pass.
- ✅ VM execute() dispatch table implemented: if/elif chain replaced with dict dispatch (_dispatch) built at construction time; each opcode is handled by a _op_XXX method (src/nodus/vm/vm.py).
- Long `isinstance` dispatch chains remain in the compiler (`Compiler._compile_stmt` and `Compiler.compile_expr` in `compiler.py`; still so as of 6.1.0). Consider dispatch tables for maintainability.
- AST node type hints are overly broad (`object`) in `src/nodus/frontend/ast/ast_nodes.py` (e.g., `Unary.expr`, `Bin.a`, `Bin.b`, `Call.callee`, `Let.expr`, `If.cond`).
- ✅ Deadline checking batched in `record_instruction`: `time.monotonic()` is now called only every `_deadline_check_interval` instructions, not on every step. Check interval logic at `src/nodus/vm/vm.py` in `record_instruction`.
- ✅ Channel waiting queues converted to `collections.deque`: `waiting_receivers` and `waiting_senders` in `channel.py`; `pop(0)` replaced with `popleft()` in `builtins/coroutine.py`.
- ✅ `_op_throw` (`src/nodus/vm/vm.py:2142`) now preserves structured thrown values; fixed in v1.0. `handle_exception` (vm.py:310) is also correct. See Open Items for full resolution notes.
- ✅ Anonymous functions now have unique display names: `src/nodus/compiler/compiler.py:791` emits `f"__anon_{self.fn_counter}"`, giving each anonymous function expression a distinct, traceable name.
- ~~File I/O builtins are unrestricted by default.~~ **No longer true.** File access is confined by default in both contexts: `nodus run` refuses a path that escapes the project root, and `NodusRuntime` defaults to `allowed_paths=[os.getcwd()]` (EMBED-001, 4.0.1). Checked 2026-12-03 against 6.1.0 by reading a file outside the root both ways; both refused with `kind` `sandbox`. `allowed_paths=None` is the explicit opt-out.
- ✅ Relative import containment implemented: non-std, non-package relative paths are guarded by project-root containment checks in `src/nodus/tooling/loader.py` and `src/nodus/runtime/module_loader.py`. Error messages now name the offending path (`"Invalid import: path '../outside.nd' escapes the project root."`). Check applies in project mode, single-file mode, and the REPL — all using the same `resolve_import_path` code path (Phase 5, 2026-05-23).
- ✅ HTTP bearer-token auth implemented: `src/nodus/services/server.py` enforces token authentication. Non-local binding requires a token; local-only binding remains opt-in.
- ✅ VM call stack max depth check: enforced in `call_closure` and the `CALL` opcode path. The `self.max_frames` guard raises `sandbox / Call stack overflow` if exceeded. On by default in both contexts since the #350 fix — `None` resolves to `MAX_STACK_DEPTH` (10,000) via `configure_vm_limits`.
- `input()` uses `input_fn`, defaulting to Python `input()` in the VM. Server mode blocks `input()` by default, and **so does embedding now**: `NodusRuntime(allow_input=False)` is the default and installs a refusing `input_fn` (`embedding.py`, `_blocked_input`). The CLI still reads stdin.

## Additional Validated Items

- ✅ Optimizer fixed-point loop: `collect_jump_targets()` hoisted to once per outer iteration; O(n) list equality dirty-detection fallback removed from `fold_constants` and `remove_useless_stack_ops` (`src/nodus/compiler/optimizer.py`).
- ✅ Module qualification uses `__modN__` prefixes (`src/nodus/tooling/loader.py`). The scheme is now explained in that file's header comment.

## Phase 3 Fixes Applied (performance)

- ✅ Fix 12 — `LOAD_LOCAL` opcode: compiler now emits `LOAD_LOCAL name` instead of `LOAD name` for known function-local variables (both `Name` load expressions and the post-assign reload in `Assign` expressions), bypassing the 4-dict probe in `load_name()` (locals → module_globals → functions → host_globals). VM handler reads directly from `frame.locals[name]`. Measured VM-only improvement: ~21% on a tight integer loop benchmark (`examples/benchmark.nd`). Affects `src/nodus/compiler/compiler.py` and `src/nodus/vm/vm.py`. — Future: `LOAD_LOCAL_IDX idx` (slot-indexed list access) would reduce constant further at cost of Frame refactoring.
- ✅ Fix 13 — Channel waiting queues converted to `collections.deque`: `waiting_receivers` and `waiting_senders` in `src/nodus/runtime/channel.py`; all `pop(0)` (O(n)) replaced with `popleft()` (O(1)) in `src/nodus/builtins/coroutine.py`.
- ✅ Fix 14 — Bytecode cache migrated from `pickle` to `marshal`: `src/nodus/runtime/bytecode_cache.py` now writes `NDSC` magic (4 bytes) + format version byte + SHA-256 checksum (32 bytes) + `marshal.dumps()` payload. Eliminates pickle's arbitrary-code-execution risk and is faster for primitive-type payloads. Checksum verified on load; any mismatch silently invalidates the cache.
- ✅ Fix 15 — Optimizer `collect_jump_targets()` hoisted: previously called once inside `fold_constants()` and once inside `remove_useless_stack_ops()` per outer fixed-point iteration (2× O(n) scans). Now computed once per outer iteration and passed as a parameter; recomputed only if `fold_constants` changes code (address compaction). Also removed the O(n) list equality dirty-detection fallback from both functions — the boolean `changed` flag is sufficient.

## ✅ GET_ITER pending_get_iter cleanup

**Resolved at v1.0.** The `pending_get_iter` / `pending_iter_next` VM flags and all
associated RETURN handler post-processing were removed. A first-class `Iterator` class
(in `vm.py`) wraps an `advance_fn: () → (value, exhausted)` callable. All GET_ITER
paths (list, `__iter__` closure, `__next__` closure) produce an `Iterator` synchronously
using `run_closure()`. `_op_return` pending-flag blocks removed. `_NO_PENDING` sentinel
and dead dispatch branch removed. `Coroutine` dataclass fields `pending_get_iter` and
`pending_iter_next` removed. 14 flag sites removed across `vm.py`. All 379 tests pass.
Coroutine + iteration interaction tests added.

`GET_ITER` and `ITER_NEXT` are now **stable**. See `FREEZE_PROPOSAL.md §
"v1.0 GET_ITER/ITER_NEXT Decision"` and `INSTRUCTION_SEMANTICS.md § 14`.

## Exception model finalization

✅ `finally` block support implemented at v1.0. `SETUP_TRY` extended to two operands
(`handler_ip`, `finally_ip`). `POP_TRY` updated to redirect to `finally_ip` on normal
exit. New `FINALLY_END` opcode added. Handler stack extended to 4-tuple
`(handler_ip, finally_ip, stack_depth, frame_depth)`. Deferred-return mechanism added
to `_op_return`. `BYTECODE_VERSION` bumped to 4.

`SETUP_TRY` / `POP_TRY` / `FINALLY_END` / `THROW` promoted to **stable** at v1.0
freeze declaration (2026-03-15). See `FREEZE_PROPOSAL.md § "FREEZE DECLARED"`.

## Embedding API known limitations (v4.0.0, filed issues)

These were identified by a raw-path readiness probe before the MCP/A2A launch.
The nodus-mcp Phase 1 design decisions in `C:\dev\nodus-mcp\docs\design\06-embedding-runtime-blockers.md`
describe the workaround patterns used until these are fixed.

- **EMBED-001** (FIXED in v4.0.1 — #97 closed): `NodusRuntime()` now defaults to
  `timeout_ms=None` (no deadline) and `allowed_paths=[os.getcwd()]` (CWD jail). The
  200ms default that silently killed long-lived embedders was a security fix under
  §6 of COMPATIBILITY_MODEL.md. See v4.0-patch-notes.md §1 for the migration notes.

- **EMBED-002** (FIXED): `NodusRuntime` now exposes `on_error` as an `__init__`
  parameter and a `run_source()` per-call override. The callback is wired to
  `Scheduler.run_loop(on_error=...)` via `builtin_run_loop` and the VM's new
  `on_error` attribute. Callers can now detect and stop on coroutine errors.
  GitHub: #98.

- **EMBED-003** (FIXED): `subprocess_spawn` now registers each spawned process
  and its two pump threads in `vm._spawned_handles`. `NodusRuntime.reset()` and
  `NodusRuntime.shutdown()` kill live processes and join threads (500ms timeout)
  before releasing the VM reference.  Handles list is cleared after drain so no
  stale references accumulate.  GitHub: #99.

- **EMBED-004** (FIXED for direct builtin path): `http_get_async`, `http_post_async`
  and all `http_*_async` variants now run the HTTP request in a daemon thread and
  suspend the calling coroutine via the `_io_channels` mechanism (same pattern as
  `subprocess_spawn`). `subprocess_run_async` and `subprocess_shell_async` use the
  same thread+channel approach. Verified 3.3x speedup for 3 parallel 1s subprocesses
  (sequential: ~4.3s, async: ~1.3s).
  **ASYNC-MOD-001 (GitHub #105) — FIXED.** Previously, when an async builtin was
  called via the stdlib module wrapper (`http.get_async(...)`, `subprocess.run_async(...)`
  through `import "std:http"`), the `invoke_function` path ran the wrapper in a
  detached VM that cannot yield, so it silently fell back to **sync** — fan-out via
  the documented API was serial. (#105 was closed-as-completed when only the direct
  builtin path was fixed; the module-wrapper path it actually describes remained
  broken — caught by the new timing test `tests/test_async_concurrency_timing.py`.)
  Fix: when a module function is called from inside a scheduler-managed coroutine,
  `_op_call_method` now dispatches it **in the same VM** via `_try_enter_module_call`
  (swap the module's execution context onto a cross-module frame, restored on pop in
  `_op_return`/`handle_exception`), so a `ChannelRecvRequest` yield propagates and
  overlaps. The swapped context is tracked per-coroutine (`Coroutine.module_ctx`,
  saved on suspend / restored on resume) so a coroutine suspended mid-cross-module
  call never leaks its context to another coroutine on the shared VM. The
  `BuiltinMethod` branch of `_op_call_method` now also propagates `SleepRequest`/
  `ChannelRecvRequest` sentinels (this additionally makes `handle.wait_async()` truly
  async). Verified: `http.get_async` fan-out overlaps (~2x+) vs the prior serial
  baseline. NOTE: the async guards in `_do_async_request`/`_do_async_run` were
  deliberately **kept** — they correctly keep `run_closure`/graph contexts sync.
  GitHub: #100 (EMBED-004 parent), #105 (ASYNC-MOD-001).

- **ASYNC-MOD-002** (FIXED, GitHub: #294): Added the async agent builtin
  `agent_call_async` (`src/nodus/vm/vm.py` — `builtin_agent_call_async`), exposed as
  `agent.call_async` in `std:agent` (`src/nodus/stdlib/agent.nd`). It runs the agent
  handler on a daemon thread and suspends the caller via the same
  daemon-thread + `_io_channels` + `ChannelRecvRequest` pattern as `http_*_async` /
  `subprocess_run_async` (EMBED-004), so agent fan-out under `spawn()` now genuinely
  overlaps instead of serializing. It falls back to synchronous `call_agent` when not
  running inside the scheduler's own coroutine (same `current_task` guard as
  `_do_async_run`), and the module-wrapper path propagates the yield via the
  ASYNC-MOD-001 in-VM dispatch. Regression tests: `AsyncAgentConcurrencyTimingTests`
  in `tests/test_async_concurrency_timing.py` (raw builtin + `agent.call_async`
  wrapper both overlap vs a serial baseline). Before this, the only way to overlap
  agent work was to route it through an already-async transport (`http.post_async` /
  `subprocess.run_async`).

- **ASYNC-CAP-001** (PARTIALLY FIXED, severity: low, GitHub: #295): Async fan-out
  concurrency was capped well short of N×. **Root cause found + fixed:** a
  check-then-set **race in `_get_or_create_client`** (`src/nodus/builtins/http_module.py`).
  An async fan-out starts N worker threads that all called it concurrently on a VM with
  no client yet, so each worker built its **own** `httpx.Client` — each with a separate
  connection pool — and the requests could no longer share connections, serialising the
  fan-out toward ~2×. Double-checked locking now guarantees one shared client. Measured
  (6 × 300ms local GETs): raw fan-out improved from ~2.2× to ~3.3× (and the wrapper path
  moved together with it — on the tested host both paths were symmetric, not the
  asymmetry originally reported). Deterministic regression test
  (`test_concurrent_fanout_shares_one_http_client`) asserts exactly one client is
  created under an N-way fan-out. **Residual gap (still open):** even with the shared
  client, the scheduler path reaches ~3.3× vs ~6× for the same client driven by plain
  Python threads — a cooperative-scheduler + GIL interaction (the single-thread run-loop
  competes with the worker threads during response processing; the pure-sleep worker and
  subprocess fan-out both hit full N×, and `_do_sync_request` from plain threads hits
  full N×, so the residual is specific to real-HTTP-under-the-scheduler). Not blocking —
  the idiomatic wrapper path already overlaps and this only affects raw fan-out
  throughput ceilings. Closing the residual likely needs the run-loop to block on a
  worker signal instead of a 1ms busy-poll (a scheduler change, deferred).

- **DAP-001** (*closed 2026-06-06*; `evaluate` implemented in 4.0.1, #106) — was open, severity: high: The DAP server does not implement
  the `evaluate` command. When paused at a breakpoint, users cannot evaluate
  expressions in the debug console — VS Code and other DAP clients show an error.
  `evaluate` is the most-used debugger feature in interactive sessions. Fix direction:
  compile the expression string as a Nodus expression (via `Parser` + compiler),
  execute in the current frame's local/global context, return DAP `EvaluateResponse`.
  Skill: `/nodus-dap-evaluate`. GitHub: #106.

- **CHAN-001** (*closed 2026-06-06*; fixed in 4.0.0, #107) — was open: A coroutine blocked on `recv()` of an empty
  channel is silently orphaned — `run_loop` exits when it sees no pending work even
  though the channel has waiting receivers. Fix: `recv()` on an empty channel should
  register the channel in `scheduler._io_channels` so the scheduler stays alive.
  Phase B graduation blocker. Skill: `/nodus-scheduler-freeze`.

## Scheduler / coroutine execution-limit behavior

- **SCHED-001** (FIXED in v4.0.1 — #94 closed): Time spent in `sleep()` calls is
  now excluded from the `timeout_ms` deadline budget. Only active VM instruction
  execution counts against the deadline. A coroutine sleeping 4×100ms with
  `timeout_ms=500` completes cleanly.

- **SCHED-002** (*closed 2026-06-06*, #95; resolved for the 4.0.5 graduation of
  `spawn`/`coroutine`/`channel` to Mostly Stable — was a Phase B graduation blocker): A limit breach kills only the coroutine
  that tripped it; other coroutines continue running. Full session termination on
  limit breach is required for correct semantics. GitHub: #95.
  Skill: `/nodus-scheduler-freeze`.

- **SCHED-003** (covered in 4.0.0): Tests added in `test_scheduler.py::SchedulerSandboxLimitTests`
  to cover the `run_source` (sandbox-active) path. Pre-existing tests used raw VM
  with no limits. GitHub: #96.

## Open findings from the 2026-08-06 documentation sweep

Nine issues surfaced while verifying the docset against shipped behavior. All are
filed. #361 is fixed (2026-08-14, along with the sibling defects #370 and #371 it
exposed); the rest were open when this was written. *As of 2026-12-03 every issue in
this section is closed.* Ordered by severity.

- **#361 (HIGH, fixed 2026-08-14) — `finally` was skipped when `catch` rethrew.**
  The other four exit paths ran `finally` correctly. It contradicted
  `error-handling.md`, which claims all five paths do, so the
  acquire/`try`/`finally`-release idiom leaked on exactly the path where cleanup
  matters — silently, since it only manifests under error conditions. Found by
  running Gate 10 against the published 4.1.1 wheel.

  **The regression test for this path could not fail.**
  `test_finally_runs_when_inner_error_propagates` had a `catch` block printing the
  same string as its `finally` and asserted only membership, so the catch's output
  satisfied the assertion. `test_finally.py::test_exception_from_outer_try_still_caught`
  was worse: it asserted the buggy output — no `finally` line — as expected
  behavior. Both corrected; the new tests assert ordered sequences.

  Fixing it surfaced two more defects in the same single-slot deferral mechanism,
  both fixed in the same change:

  - **#370 (HIGH, fixed 2026-08-14)** — a `return` deferred to a `finally` that
    then raised stayed pending in the VM-wide slot and was applied by whatever
    unrelated `FINALLY_END` ran next, surfacing at module level as the internal
    error `FINALLY_END deferred return outside function`.
  - **#371 (HIGH, fixed 2026-08-14)** — the deferred slot was not part of the
    per-coroutine context that carries `stack`, `frames` and `handler_stack`, so
    two coroutines suspended inside a `finally` consumed each other's pending
    action.

  Regression tests: `tests/test_finally_rethrow.py`, 14 tests across CLI and
  embedded, of which 12 fail against the unfixed VM — checked, not assumed.

- **#350 (HIGH, fixed 2026-08-14) — `NodusRuntime` applied no `max_frames` cap**,
  despite its docstring stating `None` means `MAX_STACK_DEPTH`. Unbounded recursion
  hung the host instead of raising. `configure_vm_limits()` installs the cap and
  `embedding.py` overwrote it with `None` on the next line; that assignment is now
  conditional on the caller having passed a value, so the default lives in exactly
  one place and the two contexts cannot drift again. CLI was unaffected throughout.

  Per the security-boundary rule below, `tests/test_max_frames_default.py` covers
  both contexts (9 tests); the 4 that assert the embedded default fail against the
  unfixed code, and the recursion cases run in subprocesses with timeouts so a
  regression fails CI instead of hanging it. Note there is deliberately no
  "unlimited" setting — `max_frames` is the only guard left when `max_steps` and
  `timeout_ms` are both `None`, which is the recommended long-lived-host config.

- **#353 (HIGH, fixed 2026-08-14) — `--help` was unguarded across the
  package-manager commands.** `nodus logout --help` **performed the logout** and
  deleted the saved registry token; `publish --help` crashed with an unhandled
  traceback; `login --help` blocked on input; `install`/`add`/`remove`/`update`/
  `deps`/`test` all ran. `--help` must never mutate state.

  The per-command guard was the root cause — every new subcommand shipped
  unguarded and the fixes landed one at a time (#1/#2, #268, #345, this). `main()`
  now handles `--help`/`-h` centrally before any subcommand body runs, and the
  ten per-command guards were deleted so there is one place to get it right.
  Also closes #345, which was the same defect scoped to `nodus test`.

  `KNOWN_COMMANDS` is module-level so `tests/test_cli_help_guard.py` can be
  table-driven over the registry: a subcommand added tomorrow is covered without
  anyone remembering to add a test. That matters more than the fix itself — the
  one-command-at-a-time pattern is what made this recur four times.

  The sweep runs out of process with a timeout, because against the unfixed CLI
  `login --help` blocks on input even with stdin at `/dev/null` — an in-process
  table test would hang the suite rather than fail it.

- **#49 (fixed 2026-08-14, after being closed once already) — stack-overflow
  trace was not truncated on the CLI path.** 10,003 lines / 1,500,317 bytes of
  stderr, larger than the ~800 KB originally reported because stack entries now
  carry absolute paths. The 20-frame cap existed in `runtime/diagnostics.py` but
  not in `runtime/errors.py`, and `nodus run` uses the latter — a
  one-of-two-formatters split, same shape as ASYNC-MOD-001 and the `.nd`
  formatter writer-vs-checker case in `CLAUDE.md`.

  Both now call `diagnostics.format_stack_section`. Same program: 23 lines /
  3,195 bytes. Only the *rendered* text is capped; `err.stack` and the payload's
  `stack` field still carry every frame, so embedders can slice their own way.

  **The instructive part is why it was closed the first time.** The cap was
  implemented and verified — on the formatter that was not the one the CLI uses.
  The regression test asserted the error *message*, which was identical either
  way, so it was blind to the defect it was written for. The new test asserts the
  rendered line count and, more importantly, that both formatters produce a
  byte-identical stack section: a cap added to one renderer and not the other now
  fails.

- **#339 (fixed 2026-08-15; `parallel`/`series` in 4.1.1, `worker_pool`/`pipeline`
  now) — `std:async.worker_pool` and `pipeline` were non-functional.** They spawn
  onto the detached module VM's scheduler, which nothing drives, so work was
  silently dropped.

  The earlier note here said sharing the caller's scheduler was **not**
  sufficient and that the fix needed VM-agnostic builtins. The first half was
  right and the conclusion was wrong. Sharing the scheduler alone fails because
  the scheduler resumes on `self.vm`, so module coroutines ran on the caller's
  VM with the caller's builtins and `functions` table. The fix is to keep them on
  their own VM: `spawn` tags each coroutine with `owner_vm`, and the scheduler
  resumes it there. Builtins stay bound to the VM that registered them — no
  refactor of builtin registration, which is what made this look expensive.

  A second half was needed for the callbacks to be useful: a `worker_pool` worker
  calling `async.sleep` died with `Task yielded during graph execution`, because
  a foreign closure was invoked through `run_closure`, a *nested* execute loop
  with nowhere to put a yield. `_try_enter_foreign_closure` pushes a frame with
  the closure's origin context instead, keeping it in the current coroutine's
  loop, so callbacks suspend like any other code. An async primitive whose
  callbacks cannot await is worth little.

  Tests: `tests/test_async_worker_pool_pipeline.py` (11, CLI and embedded), of
  which 9 fail against the unfixed VM. The two that pass are the `parallel` /
  `series` must-not-regress guards.

  #157 (a library cannot return a value from a spawned coroutine) is **not**
  closed by this and remains the open design question. *Later: closed by `wait(t)` in
  5.8.0 (#395 / #157).*

- **#348 (LOW, fixed 2026-08-15) — `--trace-imports` emitted nothing once the
  on-disk bytecode cache was warm.** `_build_metadata()` returns early on a cache
  hit, before the loop that calls `resolve_import()` — the only site that emits
  the trace. So the flag worked only on the first run after `rm -rf .nodus`,
  which is the run you are least likely to be debugging. Not the same as #51
  (closed, in-memory cache within one run); that fix works.

  The early-return path now replays what the cached unit recorded, marked
  `Resolved (from bytecode cache)`. Nothing is re-resolved or re-parsed:
  a debug flag must not change what a run does, only what it reports — and a
  test asserts the program's stdout and exit code are identical with and without
  it.

  Tests run the CLI **twice** (`tests/test_import_trace_warm_cache.py`, 8 tests,
  5 failing before the fix). A cross-run bug is invisible to any test that looks
  at one run, which is why this sat as an unfiled finding (F27) for two releases.

- **#342 (LOW, fixed 2026-08-15) — runtime errors printed absolute paths, syntax
  errors printed the path as given.** Same command, same directory, two
  conventions; anything parsing stderr had to handle both. Now one: the resolved
  absolute path, from `run` and `check` alike, including the fallback used by
  errors that carry no path of their own (a sandbox limit).

  **Investigating it turned up a defect the issue had not.** A syntax error
  carried no path at all, so the reporter fell back to the path the CLI was
  given — meaning a syntax error inside an *imported* module was reported
  against the **entry file**, at the *module's* line and column. It named a file
  that did not contain the error, at a position that looked plausible in it.
  `ModuleLoader._parse_module` now stamps the module being parsed. That is a
  correctness bug, not the cosmetic one the issue was filed as.

  **This is the breaking-for-stderr-consumers change the issue predicted**, so it
  wants a minor release rather than a patch. Checked before landing: the VS Code
  extension passes `document.uri.fsPath` — already absolute — so its diagnostic
  regex is unaffected either way. Affected consumers are those that invoke nodus
  with a *relative* path and expect that exact string back.

- **#357 (LOW, closed 2026-08-15) — the VS Code grammar did not highlight
  `match`, `break`, or `continue`.** Neither the in-repo grammar nor the published
  `nodus-vscode` v0.1.0 did. The two had also diverged in opposite directions and
  neither was a superset. The release-checklist item this asked for exists now as
  `nodus_gate --consumers`, which flags nodus-vscode whenever the keyword set
  moves.

### Process gap: Gate 10 was skipped for 4.1.1

v4.1.1 was published without the adversarial program sweep that Gate 10
specifies before `twine upload`. The pre-publish checks that *were* run (full
suite, doc gate, clean-venv wheel install, functional check of the fix)
confirmed the intended change rather than probing unrelated surfaces — which is
precisely why they missed #361. The sweep was run afterwards and recorded in
`docs/evals/v4.1.1/CREATOR_VALIDATION.md`, including the sequencing failure.

**The recurring pattern across all of these:** a test or check that cannot fail.
`nodus run` on a test file exits 0 even when assertions fail; the `finally`
regression test asserts on a string its own `catch` prints; allowlisted doc
blocks hid a genuine syntax error in STYLE_GUIDE. When adding coverage, verify
the new test fails against the unfixed code before trusting it — the #361 fix
did exactly that (12 of its 14 new tests fail against the unfixed VM), and the
opcode gate (#366) was run against the pre-sweep tree to confirm it reports the
drift it was written for.

## Findings from the 2026-08-07 `docs/runtime/` sweep

- **#366 (MEDIUM, fixed 2026-08-14) — the frozen opcode set was not what the docs said it was.**
  The VM dispatch table has **49** opcodes; `BYTECODE_REFERENCE.md` and
  `FREEZE_PROPOSAL.md` both said 47. `MOD` (`7520fc3`, 2026-05-24) and
  `RESET_LOCAL_IDX` (`53da7f7`, 2026-06-10) were added after the v1.0 freeze with
  none of the three steps the freeze document mandates: no `BYTECODE_VERSION`
  bump, no reference entry, no amendment. Both opcodes are correct — the defect
  is in the record.

  Consequence of the missing version bump: the cache is keyed on
  `BYTECODE_VERSION`, which stayed `4`, so an older 4.x nodus accepts that
  bytecode and fails with `Unknown opcode: MOD` instead of the clean recompile
  path. (#969 moved it to 5 in 5.17.0, through the process this entry says was
  skipped.) Docs are
  now corrected and the bypass recorded rather than backfilled silently.

  **This is the same shape as the pattern above — a check that cannot fail.**
  Nothing compared the dispatch table to the inventory, so the freeze held by
  convention only, and both additions went unnoticed for months.

  **Resolved by the `--opcodes` gate phase** (`tools/nodus_gate/opcode_phase.py`),
  which runs in CI as part of `--all`. It reads the dispatch table from a
  constructed `VM` and requires `BYTECODE_REFERENCE.md` §3, its appendix table,
  and the `FREEZE_PROPOSAL.md` stability tables to name exactly the same opcodes,
  the compiler to emit only opcodes that have handlers, and the counts and
  `BYTECODE_VERSION` claimed in those docs to match the live values. Verified
  against the tree as it stood before the 2026-08-07 sweep: it reports `MOD` and
  `RESET_LOCAL_IDX` as undocumented plus 14 further stale claims. `BYTECODE_VERSION`
  stays at 4 by explicit decision, recorded in the `FREEZE_PROPOSAL.md` amendment.

  Prose counts are policed by a fixed anchor table rather than a general regex,
  because both documents legitimately state historical counts ("47 at the v1.0
  freeze"). Rewording a policed sentence is itself reported, so a claim cannot
  drop out of coverage silently — the failure the anchor design exists to prevent.

- **`EXECUTION_INVARIANTS.md` asserted a guarantee that #361 disproved.** I-VM-06
  ("`finally` blocks always execute") was stated unconditionally in the governing
  invariants document, which opens by saying a violated invariant is a bug. The
  violation was already filed. §8 listed I-VM-06 as a *coverage gap* rather than a
  live defect. Annotated inline on 2026-08-07; the invariant holds again as of the
  #361/#370/#371 fix, and §8 now points at the tests that hold it.

- **The embedding docs omitted every capability parameter.** `EMBEDDING.md` and
  `OPERATOR_OR_EMBEDDER_RUNBOOK.md` documented 8 of the 17 `NodusRuntime`
  constructor parameters, and the nine missing ones included
  `allow_subprocess`, `allow_network`, `allow_env`, `allowed_commands`, and
  `allowed_hosts` — **all defaulting to permissive**. The runbook's production
  checklist had no item for subprocess or network access. `EMBEDDING.md` §10
  meanwhile claimed the constructor surface was stable and documented. Both now
  list all parameters; the checklist covers the capability switches.

  **Re-opened and re-closed on 2026-09-04.** "Both now list all parameters" was
  true when written and had rotted twice over: `share_process_state` and
  `persist_workflow_source` were added later and documented in neither file, and
  the `allow_*` rows in both still said the pre-#405 permissive defaults — the
  runbook's *prose* was fixed at 5.3.0 and its *table*, three lines above, was
  not. A claim of the form "both documents now list all X" cannot stay true on
  its own, which is the actual lesson: `tests/test_documented_defaults_agree.py`
  now derives the list from `NodusRuntime.__init__` and fails when a document
  omits a parameter or states a default the constructor contradicts.

- **`max_frames`: root cause found.** The "`None` means `MAX_STACK_DEPTH`" claim
  originated in the **`embedding.py` docstring**, which is why five documents
  carried it — they were copying the source. At the time it was false:
  `MAX_STACK_DEPTH` had exactly one enforcement site, `tooling/sandbox.py:37`
  (CLI only). The docstring was corrected to describe the broken behavior on
  2026-08-07, and the behavior was fixed on 2026-08-14 (#350) — the docstring's
  original claim is now true, and all five documents have been swept back.

- **`FAILURE_AND_DEGRADATION_MODEL.md` described a `RecursionError` that never
  fires.** VM frames are heap-allocated, so Python's recursion limit is never
  reached. Corrected then to the two real outcomes, and again after the #350 fix:
  the outcome is now `sandbox / Call stack overflow` in every configuration.

- **The runbook documented an API that `pip install nodus-a2a` does not provide.**
  §7 described `A2AHttpServer.serve_in_thread()` and `token_validator` — the wire
  adapter, which is not on PyPI. Published `nodus-a2a` 0.1.0 is the
  AgentCoordinator (verified against PyPI 2026-08-07). Following the runbook
  produced an `ImportError`. The same misattribution was corrected in `CLAUDE.md`,
  which additionally claimed both `nodus-a2a` and `nodus-memory` are published
  from the adapter versions and that the local checkouts must not be published —
  backwards on both counts.

- Smaller corrections: `EXECUTION_INVARIANTS.md` cited `vm.py::_op_resume`, which
  does not exist (`resume` is a builtin); three `~line N` code references had
  drifted ~20 lines and were replaced with symbol names; `PROFILER.md` and
  `ROADMAP.md` used `LOAD_CONST`, not a Nodus opcode (`PUSH_CONST`);
  `TASK_GRAPHS.md` documented a `nodus resume` command that does not exist
  (`nodus workflow resume`); the runbook pinned `nodus-lang==4.0.Z` in a 4.1.1
  document; `EMBEDDING.md` pointed at closed #193 for a "planned" flag that was
  never implemented.

## Findings from external Architecture Audit 01 (2026-08-15)

Full verification record, including the audit's own errors, is in
[EXTERNAL_AUDIT_LEDGER.md](EXTERNAL_AUDIT_LEDGER.md). Only the debt is listed
here.

- **#392 (HIGH) — step-level `retries` were dropped on four of five entry points.
  FIXED.** #226 fixed this by adding `inline_retries=True` to `run_workflow_code`;
  exactly one caller passed it (`cli.py:1029`, serving `nodus workflow-run`). The
  embedding API — the path `nodus-mcp-server` uses — did one attempt, dropped the
  retry, and returned **`ok: True`**. Same success-shaped-failure signature as
  #376. The closing comment on #226 said "used by `nodus run`", which is not the
  command that was fixed.

  The guard was in a wrapper, so every entry point that did not go through that
  wrapper bypassed it — the recurring shape in this file. It now lives in the
  callee: `run_task_graph` defers a retry only when the run is durably tracked
  *and* a sweeper is registered on the runner owning that store
  (`register_retry_sweeper(runner)`, held by `RuntimeService` for its lifetime).
  Otherwise it retries in-process. `inline_retries` is removed; no caller opts
  in. Regression tests: `tests/test_retry_path_unification.py`, which assert on
  the *source* of the retry branch as well as its behaviour — a behaviour-only
  test passes on the goal side alone.

  The first attempt at this fix used a process-global flag and no durability
  check. Both were wrong, and the full suite is what said so: a bare
  `run_graph([...])` is in no store, so deferring one loses the retry outright —
  #392 reproduced one layer down — and a service sweeping one project's store
  must not change retry behaviour for a run in another.

- **#393 (HIGH) — `goal` and `workflow` were documented as identical and were
  not. FIXED.** `task_graph.py` branched on `execution_kind` for retry
  scheduling: a workflow deferred to a sweeper, a goal retried in-process.
  Measured, same source, one `nodus run`: workflow **1 attempt**, goal **3**. So
  `goal` was the *more* reliable of the two for retries, inverting the documented
  intuition. Introduced by `7367ef1` (2026-05-30) when durable retry was added
  for workflows only; `test_goal_dsl.py` had no retry test, so nothing caught it
  for ten weeks. Fixed with #392 — one retry decision, taken on sweeper presence
  rather than on which keyword was written.

  The result-shape half of the original report did not hold up on measurement:
  `status`/`retry` appear on both kinds when a run defers and on neither when it
  completes. A goal result is a workflow result plus a `goal` key. That was
  corrected on the issue before the fix landed.

  **Follow-on (#409, closed 2026-08-16; `goal … over …` shipped in 5.0.0):** after
  unification, `goal` was a workflow with different event names. Giving it a stopping
  condition is what would make it
  mean "an objective" rather than "a pipeline".

- **#394 — RESOLVED.** Step ordering is an invariant now, not a default. A
  step's compiled `FunctionInfo` carries `step_owner`, set by the lowering and
  unreachable from a program; the graph runner grants authorization for one
  entry once `ready_tasks()` has cleared it; and every site that builds a frame
  over a caller-supplied closure consults `VM.guard_step_entry`. There were
  **four** such sites, not the one the report implies —
  `call_closure`, `run_closure`, `_try_enter_foreign_closure`, and the
  coroutine's first resume in `builtins/coroutine.py`, which is the door the
  runner itself uses (I-WFLOW-03) and the one a `grep` confined to `vm.py`
  misses. `tests/test_step_entry_guard.py` enumerates them and fails on a fifth.

  Two shapes were rejected on the way, both instances of the recurring bug shape:
  gating on "is a workflow context active" would admit a step body calling a
  *sibling's* `fn`, and gating on `run_closure` vs `call_closure` mistakes the
  door for the authority — `run_closure` has two dozen callers, including
  `std:retry`, `std:test`, tool handlers and the iterator protocol, and a guest
  can hand a step closure to any of them. `EXECUTION_INVARIANTS.md` I-WFLOW-04
  now states the guarantee and what enforces it.

- **#395 (MEDIUM, design) — nothing can *request* cancellation.** Design record:
  `docs/design/v5/04-cancellation.md`. *Closed 2026-08-30: 5.8.0 added `cancel(t)` /
  `wait(t)` and `nodus workflow cancel <graph_id>`. The text below is the state before.*

  The unwind mechanism exists and is correct: `VM.unwind_cancelled_coroutine`
  resumes a timed-out coroutine with cancellation set, so pending `finally`
  blocks run and `catch` blocks are refused (#502). What is missing is a trigger
  — the scheduler's timeout check is the **only** caller, and there is no `cancel`
  builtin, no host API, no CLI subcommand and no route.

  Still absent: parent/child links, scoped cleanup, and error propagation to a
  parent — `_coroutine_errors` collects, and there is no parent to propagate to.
  What exists is a worker pool, not structured concurrency. **The docs now say
  so** (`FAILURE_AND_DEGRADATION_MODEL.md §9.0`, `LANGUAGE_SPEC.md`,
  `standard-library.md`), which was the docs-only half of this issue.

  `Coroutine.blocked_on`/`blocked_reason` are part of the state a fix builds on,
  but only part: every assignment is in `builtins/coroutine.py` and covers
  channels. Sleeping uses the timer heap, and a host agent call blocks on a
  thread join with nothing recorded on the coroutine — see the design doc's
  five-state table.

  An earlier revision of this entry said *"One `cancel` hit in `src/nodus/`, a
  CLI print"*, copied from the issue, which was filed before #502. It is 23 hits
  across six files.

- **#396 (LOW) — `nodus check` does not catch dependency cycles.** *Fixed in 5.0.3:
  `nodus check` reports a workflow dependency cycle.* #323 correctly
  moved detection ahead of the scheduler (`task_graph.py:549`); parse-time
  detection would additionally give CI and LSP diagnostics. The other two
  structural checks are already at parse time (`parser.py:528`, `:537`).

- **Process gap — no artifact states where a guarantee is enforced.** Four of the
  audit's five factual errors were "looked in the architecturally obvious place,
  missed the actual one": validation in the parser rather than the analyzer;
  `dis` rather than `disasm`; idempotency in a compiler lowering rather than the
  graph engine; `BYTECODE_VERSION` in the compiler rather than a bytecode header.
  A *guarantee → enforcement point → bypass → test* table in
  `EXECUTION_INVARIANTS.md` would have prevented them and makes "Nodus has no X"
  cheap to settle. Worth building before the next audit in the series lands.

- **Open decision — positioning.** *Since decided:* `NODUS_POSITIONING.md` now
  reads "an orchestration DSL and embedded runtime for building agentic hosts", the
  candidate below. As written: "For building agentic systems" is not
  supported (there is no model in the core, confirmed: 0 grep hits). This is a
  wording problem, not a capability gap — the absence of a model is what makes
  the semantic boundary unblurrable. Candidate reframing: **an ecosystem for
  building agentic hosts**. Deferred until more of the audit series is in, so the
  wording answers all of them at once.

## Findings from external Architecture Audit 02 (2026-08-15)

Second audit of the same commit (`3376702`) by a different auditor. Verification
record in [EXTERNAL_AUDIT_LEDGER.md](EXTERNAL_AUDIT_LEDGER.md); debt only here.

- **#398 (HIGH) — `action agent` serialised concurrent workflow steps. FIXED
  2026-08-16.** Two 1.0s agent calls in independent steps took **2.44s**; handler
  overlap −0.01s. `action agent` lowered to `__action_agent` →
  `builtin_agent_call`, the *synchronous* path. The audit called this the single
  most damaging gap relative to the stated purpose; measurement agreed.

  ```
  before   2.44s   overlap -0.01s  (serial)
  after    1.15s   overlap +1.01s  (parallel)
  ```

  **The diagnosis in the issue was wrong, and correcting it is what made the fix
  one line of wiring.** #398 said the async path was unavailable inside a step
  because "a workflow step **is** a graph context" and graph contexts cannot
  yield — reading that from `builtin_agent_call_async`'s own docstring. Measured,
  a step body *is* a scheduler coroutine (`spawn_task` → `Coroutine(task.function)`
  → `scheduler.spawn`), so calling `agent_call_async` from inside a step already
  overlapped by a full second before any change. Only `__action_agent`'s wiring
  was missing. The proposed remedy — dispatching agent steps onto the worker-thread
  path, or "making step bodies yieldable" — was not needed.

  **This is P4 (existence read as reachability) in its mirror form.** The ledger
  records audit 01 reading a capability's *existence* as its reachability. Here
  audit 02 read a docstring's *caveat* as an unreachability, and it went into the
  issue and this file unverified. Same root: a claim about behaviour taken from
  source without running it.

  The care went into events, not concurrency: `_run_goal_action` emits its
  completion around `fn()` returning, and an async `fn()` returns a suspension
  marker — so the obvious wiring fires `goal_action_complete` at suspend time
  carrying the marker. Completion is emitted from the worker instead; three tests
  fail against the naive version. `action tool` is unchanged and still serial.

- **#399 (HIGH) — cross-process resume fails whenever the script reads the
  `run_workflow` result.** Which is how every guide example is written. Rebuild
  suppression makes `run_workflow` return nil, the next line indexes nil, a bare
  `except Exception: return None` swallows it, and the caller reports
  `Unknown graph` for a run `nodus workflow runs` lists as `waiting`. *Fixed in 5.0.0
  (#399, closed 2026-08-16).* Discard the
  result and the identical workflow resumes fine. **Every failed attempt also
  re-runs the module's top-level side effects** — suppression covers
  `run_workflow`/`run_goal`/`print` and nothing else; five failed resumes produced
  five filesystem writes.

- **#400 — RESOLVED in 5.4.0.** `nodus graph` and `graph show` plan from the
  workflow/goal declarations alone; the file is not executed. `--execute`
  restores the old behaviour for a graph constructed at run time, and a file
  with no flow declaration is refused naming that flag rather than silently
  executed. The audit's `fs.write` probe is now a regression test
  (`tests/test_graph_static_plan.py`). Also closed #558 (a `plan_workflow`
  call inside `main()` renders) as a consequence.

- **#401 — RESOLVED in 5.4.0.** Both walkers enter step bodies now: the type
  analyzer (so `nodus check` type-checks them) and the workspace diagnostics
  engine (so `nodus lsp` reports undefined/unused/unreachable inside steps).
  Found and fixed with it: the diagnostics engine never bound *any*
  block-scoped `let`, so every function local was a false `Undefined variable`.
  The prior question — **what is `nodus check` contracted to catch?** — is
  answered in `nodus check --help`, including the half that deliberately stays
  open (an unknown free name may be a host function; that is #489).

- **#402 — RESOLVED in 5.4.0.** Blocking send implemented on the deque that was
  already there: a `send` in a coroutine onto a full channel parks, and a `recv`
  that frees a slot wakes it. The deadlock detector covers parked senders, and
  `close()` flushes their values into the still-drainable queue. Outside a
  schedulable context the raise remains, with wrap-in-`spawn` guidance.

**Cross-audit result, and the reason to keep running these.** Two independent
audits of the same commit disagreed twice, and **both disagreements marked a real
defect**: ordering bypassable (Audit 01 right, #394) and agent calls serialising
(Audit 02 right, #398). Where they *agreed*, they were both wrong twice —
`goal` ≡ `workflow` (#393) and the opcode count (43 vs 39; actual 49). Convergent
findings are unverified, not corroborated; divergent findings are the high-value
leads.

**New failure mode to design against (P4 in the ledger): existence read as
reachability.** A capability is present in the source and assumed to be on the
documented path. `agent_call_async` exists but `action agent` cannot reach it;
`ready_tasks()` gates dispatch but the step closure is reachable around it. This
compounds with the P3 pattern — #226 and #294 were both closed on one entry point
out of several. **Any capability closed on one entry point is a candidate to be
unreachable from the documented one.**

## Findings from external Architecture Audit 03 (2026-08-15)

Third audit of `3376702`, by a third auditor. Verification record in
[EXTERNAL_AUDIT_LEDGER.md](EXTERNAL_AUDIT_LEDGER.md).

- **#404 — CLOSED AS INVALID (2026-08-15). Not a defect; my error.** A waiting
  step completing with `nil` is the design: the resumed value reaches later steps
  through `workflow_resume_payload()`, a separate channel from the dependency
  edge, documented in `docs/guide/real-world-integration.md`. I filed it critical
  and called it release-blocking after reproducing a symptom without exercising
  the documented path. The "fix" broke 7 existing tests, which encode the correct
  design; it is reverted and the source is unmodified.

  Worth keeping the surrounding fact: **four independent readers reached four
  different wrong conclusions about this same area** — audits 01 and 02 both said
  the waiting step re-executes (it does not), audit 03 said dependents-see-nil is
  a bug (it is the design), and I said it was critical. No code defect, but
  nothing in the runtime distinguishes the two channels at use time, and a
  dependent that reads a waited step's value gets `nil` with no diagnostic.
  `tests/test_workflow_wait_resume.py` now pins the contract, including the
  mistake case.

- **#405 (HIGH, design) — the host-function chokepoint is built and ungoverned.**
  *Closed 2026-08-17. 5.0.0 shipped the capability policy at the host boundary and
  made `allow_subprocess`/`allow_network`/`allow_env` default to `False` for
  `NodusRuntime`; the defaults described below are the pre-5.0.0 ones.*
  `_invoke_host_function` (`embedding.py:878`) is 8 lines, is the single path for
  every host-function call, and cannot be bypassed by guest code — Nodus has no
  imports into the host, no `eval`, no cross-boundary attribute access. It
  performs no authorisation. `register_function` takes no permission metadata, and
  `allow_subprocess`/`allow_network`/`allow_env` all default to `True`.

  Design input extracted from Codex, Hermes and Claude Code — all three of which
  have built this layer — is in
  [CAPABILITY_POLICY_DESIGN.md](CAPABILITY_POLICY_DESIGN.md). The headline: all
  three gate *shell command strings* and pay enormously for it (Hermes's
  `approval.py` is 4,557 lines, much of it deobfuscation; Claude Code's
  `bashSecurity.ts` is 13,963). Nodus's chokepoint receives `(name, args)` —
  structured and compiler-produced — so the same guarantee costs orders of
  magnitude less code here.

  **All three audits independently name this the highest-leverage change
  available** — the only finding in the series with unanimous convergence. Both
  audit 01 §8 and audit 03 §8 separately conclude that in-process capability
  confinement is one of only two things Nodus offers that Python structurally
  cannot. The mechanism is built and unused.

- **Two orchestration engines (audit 03, F1).** `orchestration/task_graph.py`
  (1,375 lines) and `nodus_lang_workflow/` (~1,900) are separately maintained
  engines over the same domain. Audit 03: *"two engines is not a position you can
  defend."* Not filed — it needs a direction before it needs an issue, and it
  overlaps #390 (process-global workflow state with no owner). *#390 was fixed in
  5.0.3; both engines still exist as of 6.1.0, and no issue tracks the duplication.*

**Test-coverage pattern worth acting on (P5 in the ledger).** Every wait/resume
test has a downstream step returning a constant — `step finish after gate { return
"done" }`. The suite covers the transition, persistence, claim/lease, deadline
sweeper and replay, and never asserts what a dependent *receives*. #404 was
untestable by existing coverage, not merely untested. The rule this suggests: **a
feature's tests must exercise the reason the feature exists, not the mechanism it
uses.** Same family as #226 (fixed and tested on one entry point of five) and the
repo's long-running "a check that cannot fail" theme.

## Open Items (not yet complete)

- ✅ compile_source() fully removed in v1.0. Internal callers migrated to ModuleLoader in v0.8. Public stub removed from nodus.__init__ in v0.9.0. Loader body and last test caller (test_import_containment.py) removed in v1.0. 0 remaining references.
- ✅ `LOAD_LOCAL_IDX` slot-indexed fast path: Implemented in v0.8. Compiler now emits `FRAME_SIZE n`, `STORE_LOCAL_IDX slot`, and `LOAD_LOCAL_IDX slot` for all function-scope locals. Frame carries a pre-allocated `locals_array` (list) and `locals_name_to_slot` mapping. `capture_local` updated for Cell boxing via array. Cache serialization updated (`local_slots` in FunctionInfo). Bytecode version bumped to 2.
- ✅ compile_source() public stub removed in v0.9 from nodus.__init__. Loader body retained for internal use; removal target v1.0. test_import_containment.py uses loader directly and will need updating at v1.0.
- ✅ `LOAD_LOCAL` deprecated opcode: removed from VM dispatch table in v1.0. `_op_load_local` replaced with `RuntimeError` tombstone. `BYTECODE_VERSION` bumped from 2 to 3 to invalidate version-2 caches. See DEPRECATIONS.md.
- ✅ Registry publish and auth: `nodus publish` command and token management implemented in v0.9. `RegistryClient` now supports Bearer token auth. `get_registry_token()` in `package_manager.py` resolves tokens via CLI flag, `NODUS_REGISTRY_TOKEN` env var, or `~/.nodus/config.toml`. `nodus login`/`nodus logout` CLI commands added. See `docs/tooling/PACKAGE_MANAGER.md` Authentication section.
- ✅ Provisional opcode resolution: all 7 opcodes promoted to stable. `GET_ITER`, `ITER_NEXT`, `BUILD_MODULE`, `YIELD` promoted first; `SETUP_TRY`, `POP_TRY`, `FINALLY_END`, `THROW` promoted at v1.0 freeze declaration (2026-03-15). Zero provisional opcodes remain. See `FREEZE_PROPOSAL.md`.
- ✅ `GET_ITER`/`ITER_NEXT` Iterator protocol cleanup: complete at v1.0. `pending_get_iter`/`pending_iter_next` flags replaced by first-class `Iterator` protocol object. VM-only change; no compiler or `.nd` source impact. See section above and FREEZE_PROPOSAL.md v1.0 decisions.
- ✅ `finally` block implementation: complete at v1.0. `SETUP_TRY` extended to 2 operands; `POP_TRY` updated; `FINALLY_END` added; handler_stack to 4-tuple; `BYTECODE_VERSION` bumped to 4. See Exception model section above.
- ✅ `_op_throw` structured value preservation: `_op_throw` (vm.py:2142) now preserves structured values (Records, lists) as `err.payload` in the catch block rather than stringifying. Strings use the message directly; primitives are stringified; Records/lists are passed as `payload` with `kind="thrown"`. `LangRuntimeError` now carries an optional `payload` field. `handle_exception` includes `payload` in the error Record when present. Fixed in v1.0.
- ✅ `YIELD_VALUE`/`SEND` opcode evaluation: decision made. YIELD frozen as-is. No new opcode needed — no user-facing send-value use cases in `.nd` source. Recorded in FREEZE_PROPOSAL.md.
- ✅ `BUILD_MODULE` stability declaration: promoted to stable as part of v1.0 module system freeze. Module system feature-complete. Recorded in FREEZE_PROPOSAL.md and ROADMAP.md.
- ✅ `NodusRuntime` added to `__all__`: `src/nodus/__init__.py` now imports and exports `NodusRuntime` directly. `from nodus import NodusRuntime` works as of v1.0. EMBEDDING.md updated. Fixed in v1.0.
- ✅ `LOAD_LOCAL` compiler fallbacks: audited and fixed in v1.0. All three paths (compiler.py lines 584, 619, 731) confirmed unreachable — `SymbolTable.define()` always assigns `symbol.index` when `in_function_scope()` is True, making "local + in_function + index is None" a logical contradiction. Fallback emissions replaced with `assert symbol.index is not None` guards. See DEPRECATIONS.md.
- `vm.py` line count: ~2,500 lines as of v4.0.0 (5,735 as of 6.1.0) (Phase 6 added `secrets` import,
  `execution_unit_id`/`trace_id` attrs, `effect_store`, `circuit_breakers`, `builtin_syscall`,
  `builtin_syscall_list`, `_dict_to_record()`, and inlined 5 memory builtins were moved
  to `memory_module.py`). Further extraction of workflow/goal builtins and scheduler
  helpers is possible.

- **Phase 6 module.py propagation pattern:** `NodusModule.invoke_function` propagates
  the caller VM's host wiring and authority to each module VM. That used to be a block
  of attributes copied by hand in `module.py`, which missed `agent_registry` (#868); it
  is now one call, `derive_child_vm()` in `src/nodus/runtime/capability.py`. Any new
  VM-level shared state must be inherited there.

- **Phase 6 bridge return type:** `webhook_send` and `sql_query` host functions (in
  nodus-sdk) return Python dicts (maps), not Records. `.nd` code must use `r["key"]`
  not `r.key`. This is because `NodusRuntime._to_runtime_value()` converts dicts to
  dicts-of-dicts (maps), not Records. Intentional: Records are for host-constructed typed
  values, maps are for arbitrary JSON-shape returns.

- ✅ **@annotation syntax (`@retry`, `@exactly_once`):** Both annotations are implemented —
  lexer, parser, AST field, and compiler lowering are complete. `@retry` had a key-mapping
  bug (short-form keys `max`/`delay_ms` vs long-form `max_attempts`/`backoff_ms`) fixed in
  v4.0.6 (COMPILER-001, PR #267). `@exactly_once` scope limitation (per-`NodusRuntime`
  instance only) documented in `docs/guide/ai-primitives.md` and at the compiler call site.

- **Coverage baseline (pytest-cov 7.1.0, 2026-05-31):** Overall: 76% (19,126 stmts, 1,645 tests). Gate raised to `--cov-fail-under=70` (was 60%; actual coverage 76% makes 70% a meaningful safety net). Coverage run uses `--ignore=tests/test_scheduler_fairness.py` to exclude the timing-sensitive scheduler fairness tests. Known pre-existing flaky test (passes individually, timing-sensitive under full-suite load): `test_scheduler_fairness.py::test_long_running_task_rotates_with_budget`. Modules below 60%:
  - `src/nodus/__main__.py`: 0% (3 stmts — trivial entry point, not exercised by test suite)
  - `src/nodus/tooling/loader.py`: 48% (370 stmts — legacy pipeline; modern tests use ModuleLoader. Needs dedicated test pass.)
  - `src/nodus/tooling/tiny_vm_lang_functions.py`: 0% (4 stmts — demo/wildcard re-export helper, not a production code path; deleted at 6.0.0, D2)

- **mypy baseline (mypy 2.1.0, 2026-05-31 — Phase A+B+C+D: ZERO ERRORS):** *The table
  and "Next" line below predate Phase D and are history; mypy is clean and blocking in CI
  (root `CLAUDE.md`, "Lint gate").* CI gate is **blocking** (`continue-on-error` removed from ci.yml). Total: **0 errors across 114 source files** (down from 260 over 4 phases). Phase breakdown: A −70 (except-as-err, module-callable), B −42 (task_graph.py), C −60 (AST nodes, formatter, loader, dap, vm), D −88 (scatter across 37 files: scheduler, server/api, repl, lsp, optimizer, module_loader, module, workflow_lowering, testing/cli, ast_printer, 13 small files).

  | Module | Errors |
  |--------|--------|
  | `services/server.py` | 9 |
  | `tooling/repl.py` | 8 |
  | `runtime/module_loader.py` | 7 |
  | `lsp/server.py` | 7 |
  | `runtime/scheduler.py` | 6 |
  | `compiler/optimizer.py` | 5 |
  | `runtime/module.py` | 5 |
  | `services/api.py` | 5 |
  | `testing/cli.py` | 5 |
  | `orchestration/workflow_lowering.py` | 4 |
  | `tooling/analyzer.py` | 2 |
  | `frontend/ast/ast_printer.py` | 2 |
  | `frontend/lexer.py` | 2 |
  | `builtins/test_module.py` | 2 |
  | `builtins/http_module.py` | 2 |
  | `tooling/runner.py` | 2 |
  | `tooling/diagnostics.py` | 2 |
  | `cli/cli.py` | 2 |
  | (11 files with 1 error each) | 11 |

  **Phase A (2026-05-31):** except-as-err renames + module-callable fixes, −70 errors.
  **Phase B (2026-05-31):** `task_graph.py` — dict[str,Any] + checkpoint types + assert graph_id, −42 errors, now 0.
  **Phase C (2026-05-31):** formatter/dap/loader/vm/ast_nodes — AST `body: Block`, `_tok: Tok|None`, `import_error: NoReturn`, `BuiltinInfo.fn: Callable`, dict narrowing. −60 errors. All these modules now 0.
  **Next:** `services/server.py` (9), `tooling/repl.py` (8), `lsp/server.py`+`runtime/module_loader.py` (7 each). Goal: zero errors before promoting mypy to blocking. See `pyproject.toml [tool.mypy]` for configuration.

- `.ndignore` support: `nodus publish` currently excludes a hardcoded list (`.nodus/`, `__pycache__/`, `.git/`, `*.pyc`, `nodus.lock`, `.gitignore`). A `.ndignore` file would give package authors control over what is included in the published archive. Target: post-v0.9. *Still not built as of 6.1.0* (`docs/tooling/PACKAGE_MANAGER.md` lists it as a future consideration).

## Testing Methodology

### Security boundary cross-context test requirement

All security boundary tests (path traversal, sandbox escapes, allowed_paths
enforcement, resource limits) must exercise BOTH CLI mode and NodusRuntime
embedded mode. The same bug class can exist in one context and not the
other if the enforcement code path differs.

**Precedent:** BUG-016 (v2.0.1) was a path traversal vulnerability in CLI
mode. BUG-046 (v2.1.1) was the same vulnerability class in embedded mode,
discovered six weeks later. The v2.0.1 fix correctly built a shared
validation function but the embedded mode's module VM did not invoke it.
Two-line fix once located, but the gap existed in a shipped release.

**Rule:** Any test added for a security-boundary fix must include at least
one CLI mode case and one NodusRuntime case, even if the underlying
validation function is shared. The test exercises the call path, not
just the validator.

## Untracked Items (surfaced in v0.9 assessment, 2026-03-15)

- ✅ `compile_source()` removal-target doc contradiction: resolved in v0.9.0. Public stub removed from `nodus.__init__` at v0.9 (one version earlier than the `DeprecationWarning` message indicated). ROADMAP.md, DEPRECATIONS.md, TECH_DEBT.md, and CHANGELOG.md all updated to reflect v0.9.0 removal. The warning message discrepancy is noted in DEPRECATIONS.md and CHANGELOG.md.

- ✅ Stale `loader.py` header comment: resolved. The `compile_source()` function body was removed in v1.0. The file no longer claims the function is used by `nodus check`, `nodus ast`, or `nodus dis` (those use `ModuleLoader`).

- ✅ `INSTRUCTION_SEMANTICS.md` GET_ITER / ITER_NEXT documentation: updated at v1.0. Entries now document the `Iterator` protocol object, `run_closure()` synchronous resolution, and stable classification. The previous `pending_get_iter` / `pending_iter_next` descriptions were replaced. See `docs/runtime/INSTRUCTION_SEMANTICS.md` §14.

- ✅ `NODUS_SERVER_TOKEN` vs. `NODUS_REGISTRY_TOKEN` naming split: now documented in `docs/tooling/PACKAGE_MANAGER.md` (Authentication section, "NODUS_SERVER_TOKEN vs NODUS_REGISTRY_TOKEN" subsection). The two tokens are independent: `NODUS_SERVER_TOKEN` authenticates requests to a running Nodus server process; `NODUS_REGISTRY_TOKEN` authenticates package registry requests.

- ✅ `--registry` CLI flag wired: `nodus install` now accepts `--registry <url>` and `--registry-token <token>` flags. Both are parsed and passed to `install_dependencies_for_project()`. Closed as part of v0.9 registry auth work.

- ✅ `test_task_reassignment_after_worker_failure` flaky test: fixed in v0.9.1. Root cause: `_poll_job` was spinning on `WorkerManager.poll()` every 10ms with a 2-second window; under concurrency the VM thread occasionally missed the window. Fix: added `WorkerManager.wait_for_job()` which blocks on the existing `_cond` condition variable (already notified by `submit()`). `_poll_job` now delegates to `wait_for_job()`. No polling, no race. Test runtime: ~20ms (was up to 2s). See `src/nodus/services/server.py`.

- ✅ Formatter AST coverage audit complete: all 48 AST node types handled in format_stmt()/format_expr(). Added Yield, Throw, TryCatch, DestructureLet, VarPattern, ListPattern, RecordPattern handlers. See tests/test_formatter_coverage.py.
- ✅ Opcode set frozen: freeze declared 2026-03-15. 48 opcodes (47 active + 1 removed); **47 stable, 0 provisional, 1 removed** (`LOAD_LOCAL`). `BYTECODE_VERSION = 4`. See `FREEZE_PROPOSAL.md` for the formal declaration and post-freeze extension process.

## Phase 2 Code Hygiene Fixes Applied (2026-05-22)

- ✅ `nodus.py:23` F821 undefined name `main`: added `from nodus.cli.cli import main` inside the `if __name__ == "__main__":` block. Previously relied on `spec.loader.exec_module()` populating the namespace implicitly; now unconditionally resolved.
- ✅ `src/nodus/frontend/types.py` exec() pattern: replaced `exec(compile(_f.read(), _stdlib_types_path, "exec"), _stdlib_namespace)` block with explicit `from types import ...` statements covering all names in `types.__all__`. `FunctionType` from stdlib is intentionally omitted since the subsequent `from nodus.frontend.type_system import FunctionType` always overwrote it. `__all__` converted from dynamic construction to a static list. Module is now statically analysable.
- ✅ `src/nodus/runtime/project.py` unused imports: removed 9 unused imports from `nodus.tooling.project` (`DependencySpec`, `create_project`, `find_project_root`, `load_manifest`, `load_project`, `load_project_from`, `parse_dependencies`, `read_lockfile`, `write_lockfile`). Confirmed no consumer imports these names via `nodus.runtime.project`; all callers use `nodus.tooling.project` directly.

## Phase 1 CI & Safety Fixes Applied (2026-05-22)

- ✅ CI: Added `Pytest` step (`python -m pytest -q`) after `Unit tests`, before `Install build tooling`. `tests/test_formatter_foreach.py` was silently excluded from the `python -m unittest discover` runner because it uses bare pytest function style. Now run in CI.
- ✅ CI: Added `Lint` step (`pip install ruff && ruff check .`) as the first substantive step after `Set up Python`. The step fails the build on any lint error. No `--fix` flag; lint is check-only. Legacy backlog of 66 errors resolved in Phase 4A (2026-05-22); `ruff check .` now exits 0.
- ✅ CI: Removed auto-format + git-commit step pair (`Auto-format all .nd files` + `Commit formatted files`). These steps mutated branch history on every push with `permissions: contents: write`. Format enforcement is now check-only via the existing `nodus fmt --check` step.
- ✅ CI: `permissions: contents` downgraded from `write` to `read` now that the auto-commit step is gone.
- ✅ `pyproject.toml` `[server]` extras: `fastapi` and `uvicorn` now carry explicit version bounds (`>=0.111.0,<1` and `>=0.30.0,<1` respectively). Previously fully unpinned; a `pip install "nodus-lang[server]"` could pull `fastapi 0.136` or `uvicorn 0.47` against tested `0.111`/`0.30`.

## Phase 4 Fixes Applied (documentation completeness)

- ✅ Fix 16 — ARCHITECTURE.md completeness audit: added AST attribute convention
  (_tok/_module), workflow lowering (_StateRewriter) reference, and VM dispatch
  model (dict-based, how to add new opcodes).
- ✅ Fix 17 — VM execution model docstrings: added docstrings to VM.execute()
  (stack discipline, frame layout, coroutine protocol, pending flags, dispatch
  table), VM.load_name() (lookup order, why 4 scopes), VM.builtin_coroutine_resume()
  (pre-conditions, stack behavior, error propagation), VM.call_closure() (upvalue
  capture, Cell boxing, frame stack behavior).
- ✅ Fix 18 — SymbolTable documentation: added module-level docstring (scope types,
  two-pass design), docstrings for resolve_upvalue() (algorithm, Cell boxing, is_local
  semantics) and current_function_upvalues() (what it returns, runtime index relation).
- ✅ Fix 19 — Public API docstrings: full docstrings on NodusRuntime.__init__(),
  run_source(), run_file(), register_function(), reset(). Updated EMBEDDING.md to
  correct the initialization example (NodusRuntime vs. vm.register_builtin) and
  add module docstring to __init__.py public functions.
- ✅ Fix 20 — Bytecode reference completeness: added BUILD_MODULE opcode entry to
  BYTECODE_REFERENCE.md (was in dispatch table but missing from docs); updated
  opcode count from 42 to 43; added BUILD_MODULE semantics to INSTRUCTION_SEMANTICS.md.
  LOAD_LOCAL was already documented; LOAD_LOCAL_IDX is a future optimization not yet
  implemented (noted in TECH_DEBT).

## Phase 1 Fixes Applied (correctness)

- ✅ `decode_string_literal` now raises `LangSyntaxError` directly with line/col instead of bare `SyntaxError`; tokenize() re-raise workaround removed (`src/nodus/frontend/lexer.py`).
- ✅ String escape sequences expanded: `\r`, `\0`, `\xHH`, `\uXXXX` now supported. Column tracking corrected for strings containing literal newlines (`src/nodus/frontend/lexer.py`).
- ✅ Optimizer bool constant folding normalised: arithmetic ops convert bool operands to int before folding to prevent semantic divergence from VM runtime semantics (`src/nodus/compiler/optimizer.py`).
- ✅ `builtin_close` guards receiver wake-up with `state == "suspended"` check to prevent waking non-suspended coroutines (`src/nodus/vm/vm.py`).
- ✅ `resolve_imports` now enforces a configurable import chain depth limit (default 100, env `NODUS_MAX_IMPORT_DEPTH`) and raises `LangSyntaxError` instead of `RecursionError` (`src/nodus/tooling/loader.py`).

## Release Process Methodology (v4.0 additions)

Two new process documents address the class of problems where a bug either
reaches users before the maintainer knows about it, or sits unresolved:

- **`docs/governance/RELEASE_GATES.md §Gate 10`** — Pre-publish creator validation.
  Before every PyPI upload, the maintainer runs an adversarial validation session
  against the built wheel: writes programs targeting known complexity areas, triggers
  error categories, verifies every language quirk from `CLAUDE.md`. Any fixable bug
  gets fixed before the upload; any non-fixable bug gets filed immediately.
  This replaces the prior model where language bugs were discovered post-publish by
  the independent eval (Stage 5 / Playbook A).

- **`docs/governance/ISSUE_RESPONSE_POLICY.md`** — Issue response commitment.
  CRITICAL/HIGH bugs: response within 24h–1 week, fix within 1–2 weeks.
  AI-assisted development makes these timelines realistic (most clear-repro fixes
  take a single session). This policy is public and applies to all filed issues.

The specific incident that informed Gate 4 (closed-issue regression test gate) —
v3.0.1 shipping without a fix that was in source but not in the wheel — is already
documented in `RELEASE_GATES.md §Gate 4`. Gate 10 addresses the broader pattern
beyond that specific incident: catching unknown bugs before users encounter them,
not just verifying known fixes are present.

---

## Process Gaps (surfaced during v3.0 Phase 0, 2026-05-25)

- **Duplicate BUG-NNN:** BUG-029 was filed twice — [#27](https://github.com/Masterplanner25/Nodus/issues/27) (CLI `--help` grouping, no milestone, not in v3.0 scope) and [#30](https://github.com/Masterplanner25/Nodus/issues/30) (else-if syntax, v3.0 `phase:2-fix`). Root cause: the v2.1.1 handoff assigned the number from a running counter without checking existing issues. **Playbook action:** bug filing checklist must include a uniqueness check against open+closed issues before assigning a BUG-NNN. Capture in `RELEASE_PLAYBOOK.md` Phase 5.

- **Missing rubric eval for v2.1.0:** v2.1.0 shipped without a formal rubric eval. Guide-writing surfaced 23 issues but produced no composite score, leaving v2.0.0 (5.52) as the only comparable data point going into v3.0. **Playbook action:** every major/minor release must run the formal rubric eval and record the composite score before close. Guide-writing is supplementary, not a substitute. Capture in `RELEASE_PLAYBOOK.md` Phase 5.

## v4.0 Pre-publish Decisions (post-launch status)

These items were surfaced during the 2026-05-30 ecosystem verification pass. v4.0.0
shipped on 2026-06-10; items below are updated to reflect post-launch status.
Each has a GitHub issue for scope discussion.

- ✅ **WF-SCAN-001** (GitHub: #102): `LocalWorkflowStore` O(n) sweep scan — **CLOSED**.
  Fix: tests use SQLite temp store; documented in CLAUDE.md operational gotcha section.
  Skill: `/nodus-workflow-freeze`.

- **CIRC-001** (GitHub: #103): `nodus.vm.vm` imports `nodus_lang_workflow.runner`
  at module level. Fix: lazy import inside the function body. One-liner. *Closed
  2026-06-01: the import is lazy (`vm.py`, inside the workflow-runner accessor). Do
  not hoist it.*
  Skill: `/nodus-scheduler-freeze` (included as Phase A quick-win).

- **NAME-COL-001** (GitHub: #104): `nodus_lang_schema` / `nodus_lang_workflow` in-tree
  modules vs standalone `nodus-schema` / `nodus-workflow` PyPI packages. Resolved at
  4.0.0 via Option A rename (in-tree prefixed `nodus_lang_*`). Option C full
  consolidation tracked post-launch. *#104 closed 2026-06-06; Option C is deferred
  indefinitely, with no open work item (root `CLAUDE.md`).* Skill: `/nodus-name-col-consolidation`.

- ✅ **run_goal WorkflowFrameworkRunner bypass** (GitHub: #108): **CLOSED** (2026-06-05).

- ✅ **Workflow/goal path unification** (GitHub: #109): **CLOSED** (2026-06-05).

- ✅ **Checkpoint API completeness** (GitHub: #110): **CLOSED** (2026-06-05).

## Phase 4 Deferred Content: STDLIB_PHILOSOPHY.md

*`docs/governance/STDLIB_PHILOSOPHY.md` now exists; this section is the
input it was written from.*

The following principles surfaced during v4.0 Phase 1 design and need to
be captured in `docs/governance/STDLIB_PHILOSOPHY.md` when it is created
in Phase 4. The principles are already captured in
`docs/language/LANGUAGE_VISION.md` (positioning),
`docs/language/DESIGN.md` (architectural rationale),
`docs/language/STYLE_GUIDE.md` (idiomatic-code pattern), and
`docs/governance/LIBRARY_ECOSYSTEM.md` (ecosystem cross-reference); the
Phase 4 STDLIB_PHILOSOPHY.md draft consolidates them as one of the
foundational stdlib-design rules.

### Capabilities, not orchestration (principle)

Stdlib functions provide capabilities. They do not provide orchestration.
The boundary:

- **Capability:** make one HTTP call, run one subprocess, parse one JSON
  document, read one file.
- **Orchestration:** retry on failure, parallelize across inputs,
  sequence with conditional branches, recover from partial failure, rate
  limiting, circuit breaking, fan-out/fan-in patterns.

Orchestration concerns are workflow concerns. They compose capabilities;
they do not extend them. This means:

1. No `retries` option on capability functions
2. No automatic backoff schedules embedded in capability options
3. No fallback chains baked into stdlib calls
4. No rate-limiting decorators on stdlib functions

The orchestration layer (workflows, channels, future stdlib helpers in a
`std:retry` namespace if real demand surfaces) handles these concerns.
The capability layer stays narrow.

**Cross-references for STDLIB_PHILOSOPHY.md:**

- `docs/language/LANGUAGE_VISION.md` principle #6 — positioning framing
- `docs/language/DESIGN.md` § "Capability Surfaces Stay Narrow" — architectural rationale
- `docs/language/STYLE_GUIDE.md` § 18 "Retry, Backoff, and Recovery" — idiomatic pattern
- `docs/governance/LIBRARY_ECOSYSTEM.md` § "Not pursued: per-call orchestration options in stdlib" — ecosystem scope

**Source:** v4.0 Phase 1 design conversation for `01-http-api.md`,
specifically the rejection of per-request retry options in `std:http`.
The principle generalizes beyond HTTP; it applies to every stdlib
capability namespace (subprocess, future namespaces).

---

## v4.1 Candidates

### std:server (HTTP server namespace)

Surfaced by `nodus-a2a` v0.1 (webhook reception for push notifications)
and `nodus-mcp` v0.1 (server-side HTTP and Streamable HTTP transports).
Both libraries bundle their own HTTP servers in v0.1; the shared pattern
becomes visible once they ship.

`std:http` is a client. `std:server` would provide the listening side:
bind a port, handle incoming requests, dispatch to Nodus handlers, return
responses. Not in v4.0 scope. v4.1 candidate pending post-launch
evaluation of nodus-mcp and nodus-a2a server implementations. *Not built as of
6.1.0: there is no `std:server` module.*

**Source:** `docs/design/v4/01-http-api.md` § "Scope ceiling" and
§ "MCP and A2A consumer validation".

---

## Phase 3B Open Implementation Questions: std:http

> **The Phase 3B sections below are v4.0 design-time records.** Phase 3B ran for 4.0.0
> (2026-06-10), and these lists keep the *tentative* directions as they stood then; they
> were not updated as each question was settled. They are not an open backlog. The
> shipped behaviour is in `docs/guide/standard-library.md`, the spec and the
> `docs/design/v4/` documents they cite.

From `docs/design/v4/01-http-api.md` § "Open implementation questions
for Phase 3B". These are resolved during Phase 3B execution; they do
not affect the API surface (which is locked by 01-http-api.md).

1. **Asyncio loop strategy.** One loop per VM instance vs shared global
   loop. Tentative direction: per-VM loop, lazy start on first `_async`
   call.

2. **Thread-safety between Nodus VM and asyncio loop.** Tentative
   direction: document single-threaded usage as the supported model;
   multi-threaded embedding requires user-provided synchronization.

3. **Connection pool lifecycle.** Tentative direction: lazy creation,
   per-VM lifetime, closed on VM shutdown.

4. **Channel implementation for streaming.** Verify the existing channel
   primitive supports cancellation that maps to httpx stream cancellation;
   if gaps exist, file as a Phase 3B work item at that time.

5. **Memory bounds on buffered responses.** Tentative direction: no
   implicit limit (matches httpx default); users who care use `timeout_ms`
   and `http.stream` for large bodies.

6. **UTF-8 boundary buffering implementation.** httpx provides
   line-buffered iteration but not character-boundary-buffered iteration.
   Tentative direction: incremental decoder pattern
   (`codecs.getincrementaldecoder`).

---

## Phase 3B Open Implementation Questions: std:subprocess

From `docs/design/v4/04-subprocess-api.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 04-subprocess-api.md).

1. **Asyncio loop sharing with HTTP.** Both `std:http` and
   `std:subprocess` use the asyncio bridge. Tentative direction: shared
   per-VM loop; subprocess and HTTP asyncio tasks coexist on the same
   loop.

2. **Stream pump task lifecycle.** If the consumer doesn't read from
   `p.stdout`, the pump task keeps buffering. Tentative direction:
   bounded channel with backpressure; pump blocks when buffer fills,
   providing automatic backpressure into the OS pipe.

3. **Line buffer size limits.** A pathological process can emit a
   gigabyte-long line. Tentative direction: 1MB line limit; lines longer
   than that get split with a `line_truncated` flag on the channel
   record. Reconsider if real demand surfaces.

4. **Process group cleanup on VM shutdown.** Tentative direction: VM
   shutdown terminates all process groups it spawned with
   `process_group: true`, leaves others. Document explicitly.

5. **Windows job object inheritance.** Nested job objects have complex
   rules on Windows. Tentative direction: each spawn creates its own
   job; child jobs nest per Windows rules if Nodus itself is in a job.

6. **stdin write backpressure.** If user calls `p.stdin.send(...)`
   faster than the process consumes. Tentative direction: bounded write
   buffer; `send()` blocks (or yields in async context) when full.

---

## Phase 3B Open Implementation Questions: std:time

From `docs/design/v4/02-datetime-api.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 02-datetime-api.md).

1. **Year range support.** DST rules for years before 1900 or after
   2100 may be undefined for specific zones. Tentative direction:
   support 1900-2099 explicitly; outside that range return err with
   `category: "out_of_range"`.

2. **Zone lookup performance.** zoneinfo creates ZoneInfo objects on
   demand; the C implementation caches them. Verify caching behavior
   is sufficient for workloads that repeatedly create datetimes in the
   same zone.

3. **Thread safety of zoneinfo cache.** ZoneInfo objects are thread-safe
   to read but not to construct. The Nodus VM is single-threaded by
   default; verify no issues when embedded in a multi-threaded host.

4. **Format string caching.** Format strings should be tokenized once
   per unique string. Tentative direction: LRU cache or weakref dict,
   capped at ~100 entries to bound memory.

5. **Leap second handling.** Unix epoch ms assumes 86400 seconds per
   day always; leap seconds are not represented. Document the
   limitation; reconsider only if a concrete use case surfaces.

6. **`time.from_iso8601` sub-millisecond precision.** The spec allows
   arbitrary fractional-second precision. Tentative direction: truncate
   (don't round) to milliseconds. Document explicitly.

---

## Phase 3B Open Implementation Questions: std:hash / std:encoding / std:secrets

From `docs/design/v4/03-crypto-hashing-api.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 03-crypto-hashing-api.md).

1. **Builder state representation.** Internal flag or sentinel for
   "consumed" state. Tentative direction: boolean flag; subsequent
   update/finalize calls return err with `kind: "state_error"`.

2. **Streaming HMAC user demand.** Not in v4.0 scope. Track issues
   requesting it; reconsider for v4.x if 10+ distinct use cases surface.

3. **UUIDv7 entropy quality.** Verify Python `secrets` module provides
   sufficient entropy for the 74-bit random portion. Tentative direction:
   yes, `secrets.token_bytes(10)` provides 80 bits from the OS CSPRNG.

4. **`random_int` rejection sampling.** For uniform distribution without
   modulo bias. Tentative direction: use Python `secrets.randbelow()`
   pattern; well-tested.

5. **Hash record garbage collection.** Hash records hold a small bytes
   value (<=64 bytes for SHA-512). No special handling needed; standard
   Python GC suffices.

6. **`binascii` vs manual hex.** Tentative direction: use Python's
   `binascii.hexlify` (fast C code); manual implementation is ~3x slower.

---

## Phase 1 process improvement: bytecode-impact sections — RESOLVED 2026-05-27

**Surfaced by:** v4.0 Phase 1 design conversation for `05-string-
interpolation.md`. The frozen-bytecode constraint (`BYTECODE_VERSION = 4`
since v1.0, per LANGUAGE_VISION.md principle #4 which lists bytecode
instruction extensions as allowed but architecturally significant) was
not explicitly addressed in the first four Phase 1 design docs (HTTP,
subprocess, time, crypto). The omission was caught when string
interpolation surfaced the question.

**Process improvement:** every Phase 1 design doc going forward includes
a "Bytecode impact" section. The section states explicitly:

- Whether the feature requires new opcodes
- If yes: which opcodes, why they're needed, what `BYTECODE_VERSION`
  becomes, and what compatibility handling is required for older `.ndbc`
  files
- If no: explicitly state that `BYTECODE_VERSION` stays at 4 and the
  feature uses existing opcodes (typically `CALL_BUILTIN` for new
  stdlib functions)

The four prior docs (01-http-api, 02-datetime-api, 03-crypto-hashing-api,
04-subprocess-api) had bytecode-impact sections added retroactively in
the same commit that introduced `05-string-interpolation.md`.

**Rationale:** explicit bytecode-impact analysis forces every Phase 1
design to confront the frozen-bytecode contract rather than implicitly
assuming new opcodes are free. The four prior docs happened to not
require opcodes, but the omission was lucky rather than designed.

**Follow-up:** RESOLVED. PLAYBOOK_MAJOR.md Phase 1 guidance updated in
Phase 2 Session 2B (2026-05-27). The "Required sections in every Phase 1
design doc" block is now in the playbook's Phase 1 section. Requirement
enforced for all future Phase 1 design docs.

---

## Phase 3B Open Implementation Questions: string interpolation

From `docs/design/v4/05-string-interpolation.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 05-string-interpolation.md).

1. **Mode stack data structure.** Lightweight (list of mode enums) or
   richer structure (mode + per-mode state like paren_depth)? Tentative
   direction: richer structure for cleaner code; bounded memory cost
   (max 32 entries x constant per-entry).

2. **Recovery from unclosed forms.** When the lexer hits EOF inside a
   string or interpolation, recover for LSP or abort? Tentative
   direction: emit an error token with the partial content; LSP can use
   this for highlighting up to the error point.

3. **Multiline string interpolation.** Resolve via LANGUAGE_SPEC reading
   before lexer work begins; the mode-stack lexer handles multiline
   naturally if the feature exists.

4. **Empty interpolation diagnostic precision.** `"\()"` is a hard
   error; users who want a template placeholder write `"\(\"\")"`.

5. **Source position recording overhead.** Tentative direction: piggyback
   on existing source-position infrastructure; verify `.ndbc` file size
   impact is under ~5% for interpolation-heavy scripts.

6. **Migration tooling.** Tentative direction: not in v4.0; migration
   guide documents the manual `\(` -> `\\(` change. Reconsider if real
   users hit the breaking change frequently.

---

## Phase 3B Open Implementation Questions: IEEE 754 float division (doc 09)

From `docs/design/v4/09-ieee-754-division.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 09-ieee-754-division.md).

1. **Current integer division throw vs err.** Verify current v3.x
   integer div-by-zero behavior. If it throws, this doc's spec converts
   it to err record (consistent with v4.0 patterns). If it already errs,
   no change needed for integer path.

2. **Performance regression check.** Removing the zero-check in float
   division saves a comparison per division. Verify no performance
   regression elsewhere (Python's IEEE 754 path is implemented in C and
   should be as fast or faster than the explicit check).

3. **Bytecode disassembly output.** The disassembler should print `DIV`
   the same way; no opcode change. Verify disassembly tests don't need
   updates.

4. **Embedding API impact.** Python host code that catches Nodus's
   division-by-zero exception via the embedding API no longer sees it
   (because the exception isn't thrown). Document this in the embedding
   API migration notes.

---

## Phase 3B Open Implementation Questions: type() naming reconciliation (doc 10)

From `docs/design/v4/10-type-naming-reconciliation.md` § "Open
implementation questions for Phase 3B". These are resolved during Phase
3B execution; they do not affect the API surface (which is locked by
10-type-naming-reconciliation.md).

1. **Integer literals without suffix.** Verify that unadorned integer
   literals (e.g., `1`, `42`) are represented as Python `int` in the VM
   and that `type(42)` returns `"int"` and `type(42.0)` returns `"float"`.
   The type dispatch must be clean between the two.

2. **nan and infinity type.** Verify `type(math.nan)` returns `"float"`
   and `type(math.infinity)` returns `"float"`. These are Python floats;
   the type() implementation should naturally return `"float"` without
   special-casing.

3. **Grep tooling for migration.** Decide whether the migration guide
   should include a recommended `rg`/grep pattern for user codebases, or
   whether a `nodus migrate` subcommand is in scope for Phase 4. The
   grep pattern is low-effort; the subcommand is out of scope for v4.0.

4. **Type string stability contract.** Decide whether type() return
   strings are part of the stable public API (i.e., will never change
   again). If yes, document this in `LANGUAGE_SPEC.md` as a stability
   guarantee. Recommendation: yes, lock them as stable with v4.0.

---

## Phase 3B Open Implementation Questions: equality coercion narrowing (doc 11)

From `docs/design/v4/11-equality-coercion.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by 11-equality-coercion.md).

1. **Python bool/int subclass guard.** Verify the bool exclusion in the
   equality opcode handles all cases: `True`, `False`, bool variables,
   and bool results of expressions. Python's `isinstance(True, int)` is
   `True` — the guard must be in place or the coercion check fires.

2. **Current v3.x coercion implementation.** Audit `coerce_equal` (or
   equivalent) in the current VM to understand all active cross-type
   coercions. Only number↔number coercion survives; all others are
   removed. Create a test for each removed coercion to verify it's gone.

3. **`!=` operator consistency.** Verify `!=` is implemented as
   `not (a == b)` using the same narrowed equality logic — not as a
   separate coercion path. `0 != false` must return `true` in v4.0.

4. **List and record equality.** List equality (`[1, 2] == [1, 2]`) uses
   element-wise comparison. Verify that element comparisons within a list
   also use the narrowed equality — i.e., `[0] == [false]` is `false` in
   v4.0. The narrowing must propagate into recursive equality checks.

5. **Truthiness unchanged.** Confirm that narrowing `==` does not affect
   the `if` condition evaluation path. `if 0 { ... }` behavior is governed
   by truthiness rules, not the `==` opcode. These are separate code paths;
   verify they don't share the coercion logic being changed.

---

## Phase 3B Open Implementation Questions: err record location fields (doc 13)

From `docs/design/v4/13-err-record-location-fields.md` § "Open
implementation questions for Phase 3B". These are resolved during Phase
3B execution; they do not affect the API surface (which is locked by
13-err-record-location-fields.md).

1. **Source map completeness.** Verify that the compiler emits source map
   entries for every `CALL_BUILTIN` instruction — not just for some
   expressions. If the source map has gaps (no entry for a given PC), the
   augmentation produces `path: nil, line: nil, column: nil`. A gap
   analysis is needed during Phase 3B.

2. **REPL source map.** In REPL sessions, the `path` is not a real file
   path. Decide on the convention: `nil`, `"<repl>"`, or `"<stdin>"`.
   The `nil` convention is simplest; `"<repl>"` is more readable in
   error output.

3. **Performance of stack trace collection.** `build_stack_trace` walks
   the call stack on every err return. For deeply nested calls this may
   be non-trivial. Profile with a 100-deep call stack. If it's a
   regression, consider lazy stack collection (build on first access).

4. **User err literal — BUILD_ERR_RECORD opcode.** Verify the existing
   `BUILD_ERR_RECORD` opcode is the right place to hook augmentation.
   If user errs are built via a different path (e.g., via dict
   construction and a cast), find the correct interception point.

5. **Embedding API.** Python host code that creates Nodus err records
   directly (via the embedding API) should also have location fields.
   Decide whether the embedding API fills location fields or leaves them
   nil. Nil is acceptable for embedding; document the behavior.

6. **Err records in async context.** Verify that async builtin calls
   (e.g., `http.get_async`) go through the same `CALL_BUILTIN`
   interceptor and get location fields. If async builtins have a separate
   dispatch path, hook it separately.

---

## Phase 3B Open Implementation Questions: tool registry (doc 06)

From `docs/design/v4/06-tool-registry-library-handlers.md` § "Open
implementation questions for Phase 3B". These are resolved during Phase
3B execution; they do not affect the API surface (which is locked by
06-tool-registry-library-handlers.md).

1. **JSON Schema validator dependency.** Use Python's `jsonschema`
   package or implement a minimal validator? Tentative: `jsonschema`
   package; add to `pyproject.toml` if not already present.

2. **Warning emission mechanism.** Stderr write, or a more structured
   warning channel? Tentative: stderr write with library-overridable
   sink. Aligns with Python's `warnings` module pattern.

3. **Deprecated-warning state storage.** Per-VM dict of warned-tool
   names. Tentative: simple set; clears on VM shutdown.

4. **Registry capacity limit.** Should there be a maximum number of
   registered tools? Tentative: no hard limit; very large registries
   (10000+ tools) are unusual but not problematic.

5. **Thread-safety primitive.** RLock is the conservative choice; verify
   whether actual usage patterns warrant lighter-weight synchronization.
   Tentative: RLock initially; optimize if profiling shows contention.

6. **Function-value handler representation.** When a Nodus function value
   is registered as a handler, the registry stores a reference. Verify
   the reference doesn't prevent garbage collection of un-registered
   tools. Tentative: weak reference where possible; strong reference for
   tools currently invocable.

---

## Phase 3B Open Implementation Questions: test framework API (doc 07)

From `docs/design/v4/07-test-framework-api.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by
07-test-framework-api.md).

1. **Virtual clock semantics for nested async operations.** Tests that
   spawn coroutines that themselves spawn coroutines can have complex
   timing. Tentative: depth-first virtual time advancement when
   `test.advance_clock` is called.

2. **Filesystem watcher implementation.** Use `watchdog` Python package
   or implement minimal polling-based watcher? Tentative: `watchdog` for
   production; falls back to polling if not installed.

3. **Diff algorithm performance on very large values.** Records or lists
   with thousands of elements could produce huge diffs. Tentative:
   truncate diff to ~100 lines; show "N more changes omitted" indicator.

4. **Parallel execution thread safety.** Each worker runs in its own
   context, but shared resources (tool registry, env vars) need
   synchronization. Tentative: workers get independent VM instances;
   tests in parallel can't easily share state by design.

5. **Test discovery for nested suite-only files.** Files with
   `test.suite` but no `test.case` at top level (suites that group
   children). Tentative: recurse into nested suites; warn on suites with
   no test cases at all (likely a bug).

6. **Coverage integration point.** Connects to
   `08-test-framework-coverage.md`. Tentative: `--coverage` enables the
   line-execution event stream; the coverage collector subscribes and
   aggregates.

---

## Phase 3B Open Implementation Questions: test framework coverage (doc 08)

From `docs/design/v4/08-test-framework-coverage.md` § "Open
implementation questions for Phase 3B". These are resolved during Phase
3B execution; they do not affect the API surface (which is locked by
08-test-framework-coverage.md).

1. **Event bus implementation.** Does Nodus's existing event
   infrastructure (`--trace-errors`, debugger) support efficient per-line
   events? Tentative: extend existing event bus; profile overhead before
   committing.

2. **Source-position table size.** Adding executable_lines and
   excluded_lines per file to compiled modules adds memory. Tentative:
   small overhead; verify with realistic test suites.

3. **HTML report size for large codebases.** A project with 100K lines
   of source would produce a large coverage.html. Tentative: single file
   for v4.0; split into per-file pages if size becomes a problem.

4. **Coverage data merging across test runs.** Some workflows run tests
   multiple times with different configurations and want combined
   coverage. Tentative: not in v4.0; users merge JSON files externally.
   Add `--coverage-merge` flag in v4.x if demand surfaces.

5. **Line attribution for nested function definitions.** Anonymous
   functions defined inside other functions span multiple lines.
   Tentative: count the `fn` keyword line as executable; nested function
   body lines counted separately.

6. **Skip-comment parsing performance.** Parsing comments during
   compilation adds time. Tentative: only parse coverage comments when
   the compiler is invoked with coverage support enabled; falls back to
   non-coverage mode for production compilation.

---

## Phase 3B Open Implementation Questions: doc-vs-code gate (doc 12)

From `docs/design/v4/12-doc-vs-code-gate.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by
12-doc-vs-code-gate.md).

1. **Markdown parser choice.** `mistune` is fast and well-maintained;
   `markdown-it-py` is more spec-compliant. Tentative: start with
   `mistune`; switch if compliance issues surface.

2. **Symbol extractor sophistication.** Initial implementation uses
   regex-based patterns. May surface false positives or miss valid
   symbols. Tentative: ship with simple patterns; iterate based on
   real-world feedback in Phase 3B and beyond.

3. **Sandbox implementation.** Disabling network and subprocess in the
   Nodus VM during runtime-phase execution requires sandbox support that
   doesn't fully exist in v3.x. Tentative: use process-level isolation
   (run the example in a subprocess with restricted permissions)
   initially; in-process sandbox in v4.x.

4. **Wheel cache invalidation precision.** Git tree hash is coarse —
   any source change invalidates cache, even changes that don't affect
   the wheel. More precise tracking is possible but complex. Tentative:
   coarse invalidation initially; optimize if cache misses become a
   bottleneck.

5. **Output matching for non-deterministic outputs.** Some examples
   print timestamps, UUIDs, or other variable values. Tentative: gate
   supports a `nondeterministic` annotation that lets expected output
   include placeholders like `<TIMESTAMP>` that match any value.

6. **Parallel phase execution.** Static and runtime can run in parallel;
   closed-issues requires the wheel to be built first. Tentative:
   parallelize static + runtime; gate closed-issues on wheel
   availability.

---

## Phase 2 verification results

### finally-after-catch-return (verified 2026-05-26)

All 5 verification tests pass against v3.0.2 source. The v3.0.1 eval's
suggestion that this behavior works correctly is confirmed. No Phase 3
work required. Test file at `tests/test_finally_after_catch_return.py`
serves as a regression guard.

**Syntax observations recorded during verification (not bugs):**
- `try` is a statement, not an expression; `let r = try {...}` is a
  syntax error ("Unexpected 'try' in expression")
- `try { } finally { }` without a `catch` clause is a syntax error
  ("Expected 'catch', got 'finally'"); catch is required with finally
- `catch (e)` with parentheses is invalid; `catch e` is the correct form

All three are consistent with the language spec. The test file was
corrected to use valid syntax (try/catch/finally inside functions).

The existing `tests/test_finally.py` `FinallyCatchReturnTests` class
already covers this behavior comprehensively via the `run_program` API.

---

## Phase 3B Open Implementation Questions: len() returns int (doc 14)

From `docs/design/v4/14-len-returns-int.md` § "Open implementation
questions for Phase 3B". These are resolved during Phase 3B execution;
they do not affect the API surface (which is locked by
14-len-returns-int.md).

1. **Existing v3.x tests assuming float return.** Audit the test
   suite for tests that compare `len(x) == 5.0` (using float
   equality) versus `len(x) == 5i`. Update test assertions to use
   int.

2. **`range` boundary behavior with negative steps.** `range(10, 0,
   -1)` should produce ints 10, 9, ..., 1. Verify Python's `range`
   produces this naturally; if not, adjust the Nodus wrapper.

3. **`index_of` and `last_index_of` consistency.** Both should
   return `nil` for "not found"; verify no current code returns -1
   from one and nil from the other.

4. **`count(s, "")` edge case.** Counting empty substring in a
   string. Python's `str.count("")` returns `len(s) + 1` for non-
   empty strings and 1 for empty strings. Document this; users
   sometimes find it surprising.

5. **`range(0)` and `range(5, 5)`.** Both should produce empty
   iterables. Verify.

6. **Performance impact.** Returning `NodusInt` instead of `float`
   has a marginally different value-translation path. Verify no
   regression in hot loops using `len()` heavily.

---

## Phase 3B Open Implementation Questions: cyclic workflow err record (doc 15)

From `docs/design/v4/15-cyclic-workflow-err-record.md` § "Open
implementation questions for Phase 3B". These are resolved during
Phase 3B execution; they do not affect the API surface (which is
locked by 15-cyclic-workflow-err-record.md).

1. **Cycle detection algorithm.** Verify the current Python-side
   detection produces deterministic step ordering within a cycle.
   If non-deterministic, fix to ensure same output across runs.

2. **Self-cycle detection.** A step depending on itself (`step A
   after A`). Verify this is detected and reported with
   `cycle = ["A"]`.

3. **`workflow_name` for anonymous workflows.** What goes in the
   `workflow_name` field for workflows without explicit names?
   Tentative: `"<unnamed>"` string. Verify v3.x has a way to
   identify the workflow (file path? line number?) and include that.

4. **CALL_BUILTIN wrapping verification.** Ensure the err record
   returned by `run_workflow` properly receives location fields from
   the CALL_BUILTIN wrapper. This depends on
   `13-err-record-location-fields.md` being implemented first.

5. **Test for multi-cycle workflows.** Construct a workflow with
   two independent cycles; verify first cycle is reported, second
   is not.

6. **Migration audit.** Check the v3.x test suite and docs for any
   examples using the map-with-error-key pattern. Update to the
   err record pattern; ensure `nodus_gate --runtime` catches any
   examples in docs.
