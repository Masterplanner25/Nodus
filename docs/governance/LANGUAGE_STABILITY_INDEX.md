# Language Stability Index

**Last reviewed:** 2026-12-03, against 6.1.0. `nodus stability` prints a summary
of these tables, and `tests/closed_issues/issue_1098.py` fails if a tier it
prints differs from the row here, so change a first-column cell only together
with `src/nodus/cli/stability.py`.
**Status:** Governing document — supersedes `docs/governance/STABILITY.md`
**Maintainer:** Shawn Knight (Masterplanner25)

This is the surface-by-surface stability index for Nodus. It is meant to classify
every public surface. A surface with no row has no tier. Until 2026-12-03, 46 had
none, among them `extern`, the workflow step forms added in 5.x, 25 CLI commands and
13 `NodusRuntime` constructor parameters; each now has a row, with the release it
was added in and what has changed since, so a tier can be checked against its
history. Classifications apply to the current release only; changes between releases
are recorded in CHANGELOG.md and the relevant eval reports.

---

## Stability tiers

| Tier | Meaning |
|------|---------|
| **Stable** | Frozen behavior. Breaking changes require a major version bump and a COMPATIBILITY_MODEL.md policy exception. |
| **Mostly Stable** | Minor refinements may occur in minor releases. Breakage is avoided but not guaranteed. |
| **Experimental** | Behavior may change in any release. Do not take production dependencies on experimental surfaces without tracking CHANGELOG.md. |
| **Internal** | Not part of the public API. May change without notice. Do not reference from application code or library code. |

---

## 1. Language syntax

| Surface | Tier | Notes |
|---------|------|-------|
| Core declarations: `let`, `fn` | Stable | Frozen since v1.0 |
| Literals: numbers, ints, strings, booleans, `nil` | Stable | String escapes `\x`, `\u` finalized in v3.0.1 |
| Integer suffix `i` (e.g. `42i`) | Stable | Added in v3.0 |
| Arithmetic operators `+ - * / %` | Stable | |
| Compound assignment `+=, -=, *=, /=` | Mostly Stable | Added in v4.0.1 (#183). Works on an outer `let` from a function or closure, module top level included since v5.8.0 (#671); no map-mutation pattern is needed |
| Comparison operators `== != < > <= >=` | Stable | |
| Logical operators `&& \|\| !` | Stable | |
| Control flow: `if`, `while`, `for (init;cond;inc)` | Stable | |
| `for name in iterable` | Mostly Stable | Protocol stable; edge cases may be refined |
| `try / catch / finally` | Stable | `finally` finalized at v1.0 |
| `throw expr` | Stable | Structured payload preservation finalized at v1.0 |
| `return` | Stable | |
| List literals `[...]` | Stable | |
| Map literals `{"key": value}` | Stable | Quoted-string keys required |
| Record literals `{ key: value }` | Stable | Map/record disambiguation finalized in v3.0 |
| `record { ... }` explicit form | Stable | |
| Dot access on records | Stable | |
| Bracket access on maps | Stable | |
| Import syntax `import "path" as name` | Stable | |
| Export syntax | Mostly Stable | Visibility rules may be refined |
| String interpolation `"\(expr)"` | Stable | Implemented in v4.0; syntax frozen |
| `workflow`, `goal`, `step` | Mostly Stable | Graduated v4.0.5; WorkflowFrameworkRunner path unified; checkpoint API documented. Covers `after`, `checkpoint`, bare `state` cells and the step options `with { on, allow_failure, returns, retry }`. Two changes since graduation could break a working program: `state` cells own their values from 5.13.0 (#822), and from 6.0.0 two unordered steps losing an update to an undeclared cell fail the run (#547, a staged flip) |
| `step … each item in producer` (fan-out) | Mostly Stable | Added 5.6.0 (#480). Shape unchanged since; `nodus fmt` dropped it in 5.6.0 and keeps it from 5.7.0 (#656), pinned by the formatter round-trip test. Guide: `workflows-and-tasks.md` §3.4 |
| `step … when <expr>` (guard) | Mostly Stable | Added 5.1.0. Shown as a conditional edge in plans from 5.3.0 (#471/#537); last semantic change 5.11.0, where a `when`-guarded writer to a barrier cell is refused. Guide §5.3 |
| `step x compensates y` | Experimental | Added 5.7.0 (#577). The newest step form, with the fewest tests; `plan_workflow` does not show compensation handlers (guide finding F48), and its terminal-run semantics are still young |
| `state` options `with { merge: …, durable: … }` | Mostly Stable | `merge` added 5.1.0, fold merges 5.2.0 (#485); the vocabulary is unchanged since. 5.10.0 refused a partial read (#722); 6.0.0's #547 is the staged flip noted on the workflow row |
| `extern` declarations | Experimental | Added 5.7.0 (#489); a contextual word, usable as an identifier. 5.7.1 fixed `nodus check` rejecting correct programs (#662). Its signatures use the type annotations, which are Experimental, and the guide mentions it only in passing |
| `goal … over …` (stopping condition) | Experimental | New in 5.0.0 (#409 Part A) and **additive** — the `goal g { step … }` form above is unchanged. `until` accepts `reached("literal")` composed with `&&`/`\|\|`/`!`; `budget` is mandatory. Not yet frozen: state-at-checkpoint predicates, ordered history (*reached A then B*), a cost bound, and pursuing a workflow declared in another module are all unimplemented and would extend the surface. |
| `action` expressions in steps | Experimental | Step modifier; API not yet frozen |
| `yield expr` | Stable | Promoted v4.0.5; `YIELD` opcode stable since v1.0; no further changes planned |
| `spawn`, `coroutine`, `channel` | Mostly Stable | Graduated v4.0.5; SCHED-001/002, CHAN-001, CIRC-001 all resolved |
| `durable_spawn(key, fn, args)`, `checkpoint` in a function | Experimental | New in 5.16.0 (#180). A coroutine whose `checkpoint`s are persisted; a crash resumes it at the last one (at-least-once between checkpoints). Needs a store with cross-process claims: SQLite, the default store since 6.0.0 (#797). Not yet frozen: the run-record metadata layout and continuation format (`nodus-continuation/2`), checkpoints inside a `for` over a user-defined iterator (refused; over a list works, #911), and frames inside an imported module (refused). `checkpoint` stays a contextual word, not a reserved one. Guide: `docs/guide/durable-coroutines.md`. |
| Optional type annotations | Experimental | Syntax accepted and preserved in AST; **no runtime enforcement** — under `nodus run`, `let x: int = "hello"` succeeds silently. `nodus check` reports the mismatches it can infer, including that one, and exits 1; there is no `--strict` flag (`LANGUAGE_SPEC.md`, Static Types). An unknown type name is a syntax error since 6.0.0. |
| `break` / `continue` | Mostly Stable | Shipped v4.1.0 (#309) for `while`, C-style `for`, and `for … in`. Compile-time error outside a loop or across a `try`/`catch`/`finally` boundary. No new opcodes. |
| `match` expression | Mostly Stable | Shipped v4.1.0 (#308). Value-matching arms compared with `==`, first match wins, `_` catch-all must be last. **No destructuring or binding patterns** — those would extend the surface, so it is not yet Stable. |

---

## 2. Standard library modules

| Module | Tier | Notes |
|--------|------|-------|
| `std:json` | Stable | `json.parse` returns maps (v2.1.0); `json.stringify` stable |
| `std:math` | Mostly Stable | Extended in v4.0 with `is_numeric`, `is_nan`, etc. |
| `std:strings` | Mostly Stable | Core ops stable; further additions possible |
| `std:collections` | Mostly Stable | Map/list ops stable; additions possible |
| `std:fs` | Mostly Stable | Sandbox enforcement added in v2.1.1; API stable |
| `std:path` | Mostly Stable | |
| `std:http` | Experimental | Shipped in v4.0; async variants + SSE streaming |
| `std:env` | Experimental | Shipped in v4.0 |
| `std:time` | Experimental | Shipped in v4.0; `time.format()` strftime support added v4.0.3 |
| `std:hash` | Experimental | Shipped in v4.0; returns hash record with `.to_hex()` |
| `std:encoding` | Experimental | Shipped in v4.0; base64, URL encode/decode |
| `std:secrets` | Experimental | Shipped in v4.0; cryptographic random tokens |
| `std:subprocess` | Experimental | Shipped in v4.0; run, shell, spawn with async variants |
| `std:test` | Experimental | Shipped in v4.0; built-in assertion framework |
| `std:tool` | Experimental | Shipped in v4.0; MCP-compatible tool registry; dotted namespacing required |
| `std:identity` | Experimental | Shipped in v4.0; trace_id, session_id propagation; CLI propagation fixed v4.0.3 |
| `std:effects` | Experimental | Shipped in v4.0; EXACTLY_ONCE idempotency; `get_result()` added v4.0.3 |
| `std:sys` | Experimental | Shipped in v4.0; versioned syscall dispatch. `SyscallSpec.capability` is **enforced** as of v5.3.0 (#478) — it was published by `syscall_list()` and read by nothing from v4.0 to v5.2.0. `register_syscall` now refuses a spec whose capability is missing or outside `ALL_CAPABILITIES` |
| `std:memory` | Experimental | Shipped in v4.0; share/recall/forget across namespaces; `tag`/`forget` added v4.0.3 |
| `std:retry` | Experimental | Shipped in v4.0; configurable retry policies |
| `std:circuit_breaker` | Experimental | Shipped in v4.0; three-state breaker; map-form `create` added v4.0.3 |
| `std:async` | Experimental | All of `sleep`, `queue`, `parallel`, `series`, `worker_pool`, `pipeline` work (`parallel`/`series` fixed v4.1.1; `worker_pool`/`pipeline` after 4.1.1 — both were non-functional through that release, spawning onto a scheduler nothing drove, #339). Workers and stages may suspend. `channel`/`send`/`recv`/`close`/`spawn`/`coroutine` are VM builtins, not exports of this module. |
| `std:loop` | Experimental | Added v5.11.0 (#182). Timers a program drives itself: `now`, `deadline`, `at`, `run_after`, `every`, `until`. Written in Nodus over `sleep_until` and `runtime_time()`. Missing from this table until #1098 |
| `std:runtime` | Experimental | Introspection — `typeof`, `fields`, `fn_arity`, `stack_depth`, `tasks`, `scheduler` |
| `std:utils` | Experimental | `clamp`, `coalesce`, `get` |
| `std:tools` / `std:agent` | Experimental | `std:tools`: Nodus's four built-in tools (`nodus_execute`, `nodus_check`, `nodus_ast`, `nodus_dis`); host- and script-registered tools are `std:tool`'s. `std:agent`: agents registered by the embedding host; `agent.call_async` added v4.1.0 (#294) |
| `std:bool` | Experimental | Single export `equal(value, bool_value)` |
| Legacy `.tl` extension | Removed | Removed at 6.0.0 (D2); warned on use from 1.x. A `.tl` file or import is refused, naming the rename |

---

## 3. Embedding API (`NodusRuntime`)

| Surface | Tier | Notes |
|---------|------|-------|
| `from nodus import NodusRuntime` | Stable | Added to `nodus.__all__` in v1.0 |
| `NodusRuntime.new_vm()`, `NodusRuntime.sweep()` | Experimental | New in 5.16.0 (#908). A VM configured as `run_source`'s (host functions, confinement, policy, limits), and the workflow sweep run on it. Not yet frozen: the report shape is the runner's, plus `stdout`/`stderr`. |
| `NodusRuntime(...)` constructor params | Stable | Stable: `max_steps`, `timeout_ms`, `max_stdout_chars`, `project_root`, `allowed_paths`, `allow_input`, `max_frames`. Added v4.0: `on_error` (coroutine error hook) |
| `run_source(source, ...)` | Stable | Returns `{"ok", "stdout", "stderr", "error"}` |
| `run_file(path, ...)` | Stable | |
| `register_function(name, fn, arity)` | Stable | |
| Compile-to-Python: `compile_functions`, `nodus run --no-compile`, `NODUS_COMPILE_FUNCTIONS` | Mostly Stable | On by default since 5.19.0, after one release opt-in (5.17.0, #173, design decision 1). The **contract** is stable: a compiled function gives the same results, errors, stack traces, instruction counts and limits as interpreted code, and only speed differs. Which functions compile, the thresholds (a loop on first call, otherwise 32 calls) and the compiled-depth cap are not, and may change in any minor. `NODUS_COMPILE_FUNCTIONS=0` turns it off process-wide. |
| `agent_timeout_ms` constructor param | Mostly Stable | Added post-5.0.2 (#424). Default deadline for host agent handlers; `None` (unbounded) preserves prior behaviour. A step's `timeout_ms` wins when tighter. Bounds the *wait*, not the handler — an over-deadline handler keeps running on a daemon thread |
| `register_function` refusing builtin names | Stable | Raises `ValueError` for any builtin name. A security boundary for hosts installing fail-loud guards under a guest-reachable name; pinned by `tests/test_downstream_contracts.py`, not only documented |
| `active_vm()` | Mostly Stable | Added v5.0.1. The **accessor** is supported; the `VM` it returns is Internal and its attributes are not. `_get_active_vm()` retained as an alias for existing pinners |
| `NodusRuntime.__init__` taking no `**kwargs` | Stable | Deliberate: with a catch-all, a renamed confinement flag would be silently swallowed and the guest would run unconfined. A rename must raise `TypeError` so the embedder fails closed |
| Confinement flags keyword-only | Stable | `allow_subprocess`, `allow_network`, `allow_env`. Positional acceptance would let an argument reorder silently change which boundary is denied |
| `reset()` | Stable | |
| `shutdown()` | Stable | Added v4.0; kills subprocesses spawned on the runtime, clears the last-VM reference, host functions, tools |
| `set_trace_id(id)` | Mostly Stable | Added v4.0 |
| `set_effect_store(store)` | Mostly Stable | Added v4.0 |
| `run_source()` result shape | Stable | `ok`, `stdout`, `stderr`, `error` keys |
| `run_file()` result shape | Stable | Consistent with run_source (ok=False for missing files, v4.0) |
| Event subscription API | Experimental | Not yet implemented as of 6.1.0. The `event_sinks` constructor parameter (v4.0.1) attaches sinks to the event bus; there is no subscribe/unsubscribe API |
| Module loading hooks | Experimental | Not yet implemented as of 6.1.0 |
| `host_globals` parameter | Mostly Stable | |
| `extensions` parameter | Mostly Stable | Added 5.10.0 (#167). An unknown name is refused at construction; the set of known names may grow |
| `memory_store` parameter | Mostly Stable | Per-runtime since 5.0.3 (#185), unchanged since 5.0.4. The `MemoryStore` interface it accepts has no row of its own |
| `agent_registry` parameter | Mostly Stable | Added 5.0.3; documented in two guide pages, unchanged since 5.15.0 |
| `share_process_state` parameter | Mostly Stable | Added 5.0.3: an escape hatch back to the pre-5.0.3 process-wide state. Unchanged since; one test (`test_multitenant_isolation.py`). A candidate for deprecation rather than promotion |
| `workflow_runner` parameter | Mostly Stable | Added 5.0.3; fixes to the default runner in 5.5.0 and 5.7.0. The runner sits beside the Experimental persistence format, which this row does not promote |
| `worker_dispatcher` parameter | Experimental | Added 5.3.0 (#492). 6.0.0 made a `worker:` declaration with no dispatcher fail the run (#798), and the dispatcher protocol is documented by one table row |
| `capability_policy` parameter | Experimental | Added 5.0.0 (#405). Follows the policy types in §3.1, which are Experimental |
| `approval_channel` parameter | Experimental | Added 5.0.0. Gives the policy's `ask` someone to ask; the `ApprovalChannel` type has no row of its own |
| `allowed_commands`, `allowed_hosts` parameters | Mostly Stable | Added 4.0.1 (PR #198), enforcement fixed in 4.0.2 (#209), unchanged since; `nodus serve` gained the matching flags in 5.10.0. Security allowlists, tested in `test_sandbox_allowlists.py`; a candidate for Stable |
| `max_memory_mb` parameter | Mostly Stable | Added 5.10.0 (#160). 5.18.0 checks the ceiling before reporting success (#999, a "not additive" row); refused where memory cannot be measured |
| `coroutine_timeout_ms` parameter | Mostly Stable | Added 4.0.1 (PR #200), unchanged since |
| `persist_workflow_source` parameter | Mostly Stable | Added 5.4.0; documented in two guide pages, tested in `test_source_persistence_policy.py` |
| `initial_globals` parameter | Mostly Stable | |
| `nodus.tooling.loader.run_source()` | Internal | Low-level; no sandbox controls; prefer `NodusRuntime` |

### 3.1 Capability policy (`nodus.runtime.capability`)

Added in v5.0.0 (#405); this table added in v5.0.1, which is late — the surface
shipped a major release before it was indexed, and a downstream embedder scraped
our source for want of it.

| Surface | Tier | Notes |
|---------|------|-------|
| `SUBPROCESS`, `NETWORK`, `ENV`, `FS_READ`, `FS_WRITE` | Stable | Capability labels |
| `TOOL_INVOKE`, `SYSCALL`, `AGENT_CALL`, `MEMORY_READ`, `MEMORY_WRITE` | Stable | Added v5.3.0 (#473). Authority that is not a sandbox flag. Before these, a policy that denied everything could not see tool invocation, syscalls, agent dispatch or the memory store at all |
| `ALL_CAPABILITIES` | Stable | The closed set, as a frozenset. **Closed, not fixed** — it grew from 5 to 10 in v5.3.0. Membership changing is the list changing, not the contract; validate against it rather than against a copy |
| `NodusRuntime(writable_paths=...)` | Mostly Stable | Added v5.3.0 (#467). The subset of `allowed_paths` a guest may write; `None` means all of them, which is the pre-5.3.0 behaviour. CLI: `--writable-paths` |
| `NO_AUTHORITY_BUILTINS`, `NO_AUTHORITY_BUILTIN_NAMES` | Mostly Stable | Added v5.3.0. Every builtin that carries no authority, grouped by why. Exists so the classification is *total*: `BUILTIN_CAPABILITIES | NO_AUTHORITY_BUILTIN_NAMES == BUILTIN_NAMES` is pinned by test, so a new builtin cannot ship unclassified |
| `GATED_BUILTINS` | Mostly Stable | Added v5.0.1. Flag → `GatedBuiltinGroup(flag, capability, description, arity, names)`. The registry builds its refusing stubs from this, so the published list and the enforced gate cannot disagree. **Membership may change** as builtins are added — that is the list changing, not the contract |
| `GATED_BUILTIN_NAMES` | Mostly Stable | Added v5.0.1. All gated builtins, flattened |
| `BUILTIN_CAPABILITIES` | Mostly Stable | Which builtins consult the policy at call time. Distinct from `GATED_BUILTINS`; see the runbook §3.3.1 |
| `CapabilityRequest` fields | Mostly Stable | `capability`, `target`, `kind`, `args` |
| `CapabilityPolicy`, `DenyList`, `Floor` | Experimental | The three-valued cascade is stage 1–2 of the design; attenuation and layered rule sources are not implemented |
| `DEFAULT_FLOOR` | Mostly Stable | Unbypassable. Its one rule: a Nodus program cannot *write* into `.nodus/` |
| `inherit_authority()` | Experimental | |
| `capability_denied` event | Mostly Stable | Emitted at both chokepoints on refusal |
| Denial `error["kind"] == "sandbox"` | Stable | Classify on this |
| Denial message **naming the flag** | Stable | The flag name is contractual; the surrounding wording is not |

---

## 4. Bytecode format

| Surface | Tier | Notes |
|---------|------|-------|
| Opcode set (52 opcodes) | Stable | Frozen at v1.0 (2026-03-15) with 47; `MOD` and `RESET_LOCAL_IDX` added post-freeze — see [#366](https://github.com/Masterplanner25/Nodus/issues/366). All 52 stable. The 3 fused instructions from #969, emitted only by the optimizer, were added as provisional in 5.17.0 and promoted to stable in 5.19.0 (2026-11-26) |
| `BYTECODE_VERSION = 5` | Stable | 4 for `finally` support; 5 for the fused instructions (#969). Any change makes an older VM refuse the bytecode cleanly |
| Bytecode cache format | Mostly Stable | Uses `marshal` + SHA-256 + `NDSC` magic; invalidated on version change |
| `FunctionInfo` serialization | Internal | Cache format; may change without notice on `BYTECODE_VERSION` bump |
| Adding new opcodes | Extension process | Not a major-version change: a new opcode enters as provisional with a `BYTECODE_VERSION` bump, through the post-freeze extension process in `FREEZE_PROPOSAL.md` (#969 added three in 5.17.0, a minor). A breaking change to a stable opcode needs a major. Checklist: `RELEASE_CHECKLIST.md` § "Adding a new opcode" |

---

## 5. VM and runtime internals

| Surface | Tier | Notes |
|---------|------|-------|
| `VM.execute()` dispatch model | Internal | Dict-based dispatch table; internal implementation |
| `BuiltinRegistry` | Internal | Internal structure; subject to change |
| `ModuleLoader` | Internal (but stable path) | `load_module_from_source()` / `load_module_from_path()` used internally; no public API contract |
| `TASK_STEP_BUDGET = 1000` | Mostly Stable | Scheduler fairness parameter; may be tunable in future |
| Workflow persistence format (`.nodus/graphs/`) | Experimental | JSON format; may change between releases. Workflow run records are a separate store: SQLite (`.nodus/workflow_framework.sqlite3`) by default since 6.0.0 (#797), the JSON store with `NODUS_WORKFLOW_STORE_BACKEND=local` |
| Module cache (`.nodus/cache/`) | Internal | Invalidated by `BYTECODE_VERSION` change |
| Dependency graph (`.nodus/deps.json`) | Internal | |

---

## 6. CLI

| Surface | Tier | Notes |
|---------|------|-------|
| `nodus run <file>` | Stable | |
| `nodus run` (project mode) | Stable | |
| `nodus check` | Stable | |
| `nodus fmt` | Stable | |
| `nodus repl` | Stable | |
| `nodus test` | Mostly Stable | Built-in test runner; added v4.0 |
| `nodus --version` | Stable | |
| `nodus init` | Stable | |
| `nodus install` | Mostly Stable | Package manager; registry auth added in v0.9 |
| `nodus publish` | Mostly Stable | |
| `nodus login` / `nodus logout` | Mostly Stable | |
| `nodus add` / `nodus remove` | Mostly Stable | Added 0.4.0. 5.3.0 fixed the manifest rewrite; [Unreleased] honours the version constraint (#1064) and refuses extra arguments (#1077). Documented in `PACKAGE_MANAGER.md` |
| `nodus update` | Mostly Stable | Added 0.4.0, unchanged since |
| `nodus cache clear` | Mostly Stable | The supported way to clear the Internal `.nodus/cache/`; unchanged, documented in `--help` only |
| `nodus package-list` | Mostly Stable | Present since the first release; one `name: source` line per dependency. Hidden as a legacy command until #1145, though it is the only command that lists packages (`nodus deps` prints the module graph) |
| `nodus completion <shell>` | Mostly Stable | Added 5.2.0. Scripts are generated from the command table; the script text itself is not a format promise |
| `nodus docs [--json]` | Mostly Stable | Added 5.5.0 (#605). The command and its `--json` keys are steady; the URLs change with each version by design |
| `nodus test-examples` | Mostly Stable | Runs the example scripts bundled with the package; a way to check an install (`llms.txt`). Hidden until #1145. Which examples it runs is not a promise |
| `nodus doctor [--json]` | Mostly Stable | Added 5.2.0, unchanged since. The exit code and the `{ok, checks}` shape are the contract; the list of checks may grow |
| `nodus status` | Mostly Stable | Added 2.0.0, unchanged in substance |
| `nodus stability` | Mostly Stable | The command; its text is a summary of this index (#1098) and changes with it |
| `nodus goal-run <file>` | Mostly Stable | The goal counterpart of `nodus workflow run`. 5.14.0 added `--time-limit` and stopped running the flow twice (#858); [Unreleased] exits by the runner's answer (#1110) |
| `nodus goal-plan <file>`, `nodus goal-resume <graph_id>` | Mostly Stable | Present since the first release; hidden from `nodus --help` until #1145, though nothing else plans or resumes a goal and the guide named them. `goal-resume` exits by the runner's answer in [Unreleased] (#1110) |
| `nodus graph [run\|show]` | Mostly Stable | Shape settled since 5.4.0, where it stopped executing the file (#400). The plan and diagram text is not a format promise. Documented in `runtime/TASK_GRAPHS.md` |
| `nodus debug <file>` | Experimental | Interactive debugger, like `nodus dap`. [Unreleased] exits 1 when a spawned coroutine fails (#1117). Documented in `tooling/DEBUGGER.md` |
| `nodus profile <file>` | Experimental | Still changing: 5.20.0 stopped compiling while profiling, and [Unreleased] reshaped `--json` and added imported modules (#1084). The human-readable report is not a format promise |
| `nodus serve` | Experimental | See "Server mode" in §7. Changed in 5.10.0 (#754), 5.13.0 (#843) and 6.1.0 (#1070), each a "not additive" row |
| `nodus worker`, `nodus snapshot`, `nodus snapshots`, `nodus restore` | Experimental | Clients of the server protocol, which is not frozen (§7). With no server running they print one line, `Error: cannot reach a Nodus server at ...`, and exit 1 (#1142; a raw traceback before) |
| `nodus deps` | Internal | Prints the incremental-compilation dependency graph in `.nodus/deps.json`, which is itself Internal |
| `nodus tool-call`, `nodus agent-call`, `nodus memory-get` / `memory-put` / `memory-delete` / `memory-keys` | Experimental | Clients of a running `nodus serve` since #1141, like `nodus snapshot`, so they follow the server protocol's tier (§7). Before that they acted on the CLI process's own store, which ended with the process: `memory-put` then `memory-get` returned `null`, and `agent-call` could never reach an agent |
| `nodus workflow` subcommands | Mostly Stable | The list is `nodus workflow --help` (run, list, resume, runs, inspect, cancel, replay, sweep, deliver, migrate-store, cleanup and more, as of 6.1.0) |
| `nodus lsp` | Experimental | LSP server; hover, go-to-definition, completions |
| `nodus dap` | Experimental | DAP debug server; breakpoints, stepping, variable inspection, evaluate |
| `nodus dis` | Internal | Bytecode disassembler; output format not guaranteed |
| `nodus ast` | Internal | AST printer; output format not guaranteed |
| REPL inspection commands (`:ast`, `:dis`, `:type`) | Internal | REPL-only; output format not guaranteed |

---

## 7. Tooling servers (LSP, DAP) and companion tooling

| Surface | Tier | Notes |
|---------|------|-------|
| LSP server (`nodus lsp`) | Experimental | LSP 3.17; hover docs, go-to-definition, completions |
| DAP server (`nodus dap`) | Experimental | Breakpoints, stepping, variable inspection, evaluate (#106 closed v4.0.4) |
| Server mode (HTTP/FastAPI) | Experimental | Requires `nodus-lang[server]`; protocol not frozen |
| **nodus-vscode** extension | Experimental | VS Code Marketplace (`MasterplanInfiniteWeave`); first released 2026-06-15 |
| **nodus-jupyter** kernel | Experimental | `pip install nodus-jupyter`; first released 2026-06-15 |
| **nodus-mcp-server** | Experimental | Standalone MCP server on PyPI; first released 2026-06-15 |

Published versions and channels: `docs/ecosystem/COMPANION_REPOS.md`.

**Tooling drift policy:** The formatter has a CI gate that catches formatting
regressions automatically, plus tests that fail on a new AST node or field it
does not render (`tests/test_formatter_completeness.py`,
`tests/test_formatter_round_trip.py`). The LSP's document indexer has a
node-level guard too (`tests/test_lsp_step_bodies.py`, #597). The rest of the
LSP and the DAP have no equivalent — they implement AST visitor patterns that
must be manually updated when new syntax constructs are added to the language.

**Rule:** Any PR that adds new AST node types (new syntax) must update the
following tooling surfaces in the same PR or explicitly defer with a filed issue:
1. `src/nodus/tooling/formatter.py` — new node types in `format_stmt`/`format_expr`
2. `src/nodus/lsp/server.py` — new node types in the analysis visitor
3. `src/nodus/dap/server.py` — new control flow nodes that affect stepping behavior

The formatter CI gate (`python -m tools.check_nd_format`) catches formatter
drift on every commit. Outside the LSP indexer, LSP and DAP have no equivalent
gate. Until gated tests exist for those, this rule is the process guard against
drift.

---

## 8. Error types and shapes

| Surface | Tier | Notes |
|---------|------|-------|
| Err record shape `{kind, message, payload, path, line, column, stack}` | Stable | Standard error record shape |
| `kind="syntax"` | Stable | |
| `kind="runtime"` | Stable | |
| `kind="sandbox"` | Stable | |
| `kind="thrown"` | Stable | |
| `LangRuntimeError` Python exception | Internal | Python-level exception; internal detail |
| `LangSyntaxError` Python exception | Internal | |

---

## 9. Eval score and quality gates

| Surface | Tier | Notes |
|---------|------|-------|
| Eval score (composite weighted, 21 dimensions) | Informational | Per-version results in `docs/evals/vX.Y.Z/`. v4.0.3: 6.3/10 (Stage 5 independent eval, 2026-06-13); not a stability guarantee |
| Coverage gate (≥70%) | Internal quality gate | Raised from 60% on 2026-05-31; not a public API commitment |
| Ruff lint gate | Internal quality gate | |
| Doc-vs-code gate (nodus_gate) | Internal quality gate | |

---

## 10. Graduation criteria for experimental surfaces

An experimental surface graduates to Mostly Stable or Stable when:

1. Two consecutive eval cycles show no regressions in that surface
2. The surface has test coverage ≥ 70% for its implementation
3. A design decision record exists and is not provisional
4. The surface has been in production use (embedded or CLI) without reported breakage

**Graduated in v4.0.5:** `spawn`/`coroutine`/`channel` and `workflow`/`goal`/`step`
completed all four criteria after the v4.0.3 and v4.0.4 eval cycles. The primary
remaining experimental surfaces are the v4.0 stdlib modules (`std:http`, `std:tool`,
`std:identity`, etc.) — these need one more eval cycle before graduation is considered.

**Since then (as of 6.1.0):** compile-to-Python moved from Experimental to Mostly
Stable in 5.19.0 (#976). No other surface has changed tier; the v4.0 stdlib
modules are still Experimental.

---

## Related documents

- `docs/governance/STABILITY.md` — a pointer to this document; it holds no classification of its own
- `docs/governance/COMPATIBILITY_MODEL.md` — what breaks between versions
- `docs/governance/RELEASE_GATES.md` — release quality gates
- `docs/governance/VERSIONING.md` — versioning policy
- `docs/evals/` — eval reports that inform stability decisions
