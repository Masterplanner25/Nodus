# Nodus Architecture

**Last reviewed:** 2026-12-02, against 6.1.0

Nodus is an orchestration DSL and embedded runtime implemented in Python. Its execution model supports coroutines, task graphs, workflows, goals, and namespaced tool dispatch as language-level constructs. The tool registry is MCP-shaped and bridged to the MCP wire protocol by the `nodus-mcp` companion package; the core language ships no MCP protocol code.

The architecture is split into two layers:

runtime
- execution engine and VM
- module loader and module objects
- scheduler and coroutines/channels
- orchestration (task graphs, workflows, goals)
- runtime services (tools, agents, memory, event bus)

tooling
- project manifest parsing
- dependency resolution and installation
- formatter, AST tooling, disassembler
- LSP and DAP servers

The runtime never performs manifest parsing, registry access, or package resolution. Those actions live in tooling.

## Execution Pipeline

Source
  -> Lexer (`frontend/lexer.py`)
  -> Parser (`frontend/parser.py`)
  -> AST (`frontend/ast/ast_nodes.py`)
  -> Module Loader + Import Resolution (`runtime/module_loader.py`)
  -> Bytecode Compiler (`compiler/compiler.py`)
  -> Optimizer (`compiler/optimizer.py`)
  -> VM (`vm/vm.py`), plus compile-to-Python for hot functions (`vm/pycompile.py`)
  -> Scheduler (`runtime/scheduler.py`)
  -> Orchestration (task graphs + workflows/goals)
  -> Tooling / Services / Adapters (formatter, AST printer, disassembler, LSP, DAP)

The runtime executes bytecode instructions on a stack-based VM. Since 5.19.0, an
eligible function that gets hot is compiled to a Python function and run that way
by default. Eligible means no closures, cells or `try`, and only calls that never
suspend. Its results, errors and step counts are the interpreter's. `--no-compile`
or `NODUS_COMPILE_FUNCTIONS=0` turns it off; it is also off under `nodus profile`
and coverage. Workflows and goals lower to task graphs that are executed by the scheduler.

## Module System

Each module is compiled into its own bytecode unit and executed once per run: two
imports of one module in a run share one execution, and each new run (including a
second `run_source` on the same `NodusRuntime`) executes it again. Imports resolve through the runtime module loader, which:

- resolves module paths (project root, `.nodus/modules/`, stdlib)
- compiles or reuses cached bytecode units
- executes modules once and caches module objects
- links imports via live bindings or module objects

Modules have isolated globals, and named imports bind to live export bindings so updates are shared across importers.

## Bytecode Cache

Compiled module bytecode is cached under `.nodus/cache/` in the active project root.

Cache entries are *keyed* by absolute module path and source mtime (ns), but the
key is not the whole check. A cached entry is reused only when its recorded
fields all match -- the two above plus the bytecode format version, the
nodus-lang version that compiled it, a SHA-256 of the source bytes, and whether
it was optimized (#964), so a `--no-opt` run does not reuse an optimized entry.

The last two are not optional detail. Without the compiler version, a
compiler-level correctness fix silently did not apply to already-cached modules
([#411](https://github.com/Masterplanner25/Nodus/issues/411) follow-up); without
the source hash, two edits landing inside the platform mtime resolution collapse
to one key and the second run executes the first program
([#704](https://github.com/Masterplanner25/Nodus/issues/704)).

[`BYTECODE.md`](BYTECODE.md) §12 holds the field-by-field table and the on-disk
format; this section deliberately does not restate it.

## Incremental Compilation

The runtime maintains a dependency graph in `.nodus/deps.json` to skip reprocessing unchanged modules.

Each node stores:
- module path
- imported module paths
- last compiled source mtime

During module loading, the loader:
1. resolves the module path
2. consults the dependency graph
3. compares module and dependency mtimes
4. reuses cached bytecode and cached loader metadata if unchanged
5. recompiles and updates `.nodus/cache/` and `.nodus/deps.json` if changed

## Scheduler Fairness

The scheduler is round-robin and enforces a per-task instruction budget:

- `TASK_STEP_BUDGET = 1000` (`runtime/scheduler.py`)
- each coroutine runs until it yields, suspends, or consumes its budget
- when the budget is exhausted, the VM suspends and re-enqueues the task

This prevents CPU-heavy tasks from starving other coroutines or workflow steps.

## Workflow Orchestration

Workflows and goals are lowered to task graphs (`orchestration/workflow_lowering.py`) and executed by the runtime scheduler.

Graph persistence:
- `.nodus/graphs/<graph_id>.json` stores task status, outputs, pending queue, scheduler order, workflow/goal metadata, checkpoints, and `updated_at`
- `.nodus/graphs/<graph_id>.checkpoint.json` stores the latest checkpoint snapshot

Snapshots are written atomically (temp file -> fsync -> rename) and are used by `resume_workflow` / `resume_goal`.

## AST Attribute Convention

Every AST node class inherits from `Base` (defined in `src/nodus/frontend/ast/ast_nodes.py`),
which declares two optional metadata fields:

| Field     | Type             | Set by                   | Purpose                                              |
|-----------|------------------|--------------------------|------------------------------------------------------|
| `_tok`    | `Tok \| None`    | `Parser.mark()` in parser.py | Source token for error location (line/col). Typed as `Tok \| None` (not `object`) since v4.0. |
| `_module` | `str \| None`    | `set_module_on_tree()` in loader.py during import resolution | Absolute file path or `"<memory>"` of the defining module |

Both fields are excluded from `__repr__` and `__eq__` so that structural AST equality
checks (used in tests and the optimizer) are not affected by metadata.

When the compiler or analyzer needs the source location of a node, it reads `node._tok`.
When it needs the originating module (for name qualification and diagnostics), it reads
`node._module`.

## Workflow Lowering (_StateRewriter)

Workflows and goals are lowered to task graphs at compile time inside `compile_stmt`
(`compiler/compiler.py`). The lowering path is:

```
WorkflowDef / GoalDef AST node
  → lower_workflow_ast / lower_goal_ast  (orchestration/workflow_lowering.py)
  → _StateRewriter                       (orchestration/workflow_lowering.py)
  → MapLit AST node
  → Bytecode compiler (compile_expr)
  → Bytecode instructions
```

`_StateRewriter` rewrites `state`-variable references in step bodies to map-index
expressions on a hidden `__workflow_state` variable.  The VM therefore executes only
ordinary map-index opcodes — there are no workflow-specific VM instructions.

This is why workflow lowering does not appear as an explicit pipeline stage between
the compiler and VM in the execution pipeline diagram above: it is an internal
phase of `compile_stmt`, triggered by the node type.

See [`WORKFLOWS.md`](WORKFLOWS.md) for what a run persists, and
[`docs/guide/workflows-and-tasks.md`](../guide/workflows-and-tasks.md) for the
workflow language surface.

## VM Dispatch Model

`VM.execute()` uses a **dict-based dispatch table** (`self._dispatch`) built once
at construction time by `VM._build_dispatch_table()`.

```python
handler = self._dispatch.get(op)
rv = handler(instr)
```

This is O(1) per instruction.  The previous if/elif chain was O(n) across ~42 opcodes
and was replaced in Phase 3 (2026-03-15) with a 33% throughput improvement measured
on a tight integer loop benchmark (388 ms → 260 ms).

**To add a new opcode:**
1. Add a method `_op_OPNAME(self, instr)` on the `VM` class.
   - Advance `self.ip` explicitly before returning (most ops do `self.ip += 1`).
   - Return `None` for normal continuation, or a `(status, value)` tuple to signal
     YIELD / HALT to the scheduler. (The `_NO_PENDING` sentinel was removed at v1.0
     when the Iterator protocol cleanup eliminated all ip-redirect handler paths.)
2. Add `"OPNAME": self._op_OPNAME` to the dict returned by `_build_dispatch_table()`.
3. Add the opcode to `BYTECODE_REFERENCE.md` using the standard template.

## Tooling + Developer Interfaces

Tooling modules in `src/nodus/tooling/` provide:

- formatter (`tooling/formatter.py`)
- AST printer/serializer (`frontend/ast/`)
- bytecode disassembler (`compiler/compiler.py`)
- REPL (`tooling/repl.py`)
- diagnostics engine (`tooling/diagnostics.py`)

## LSP

The LSP server (`lsp/server.py`) provides:

- diagnostics (syntax, import/export, and semantic warnings)
- completion, hover, and go-to-definition
- dependency-aware incremental refresh based on `.nodus/deps.json`

## DAP

The DAP server (`dap/server.py`) reuses the runtime debugger and provides:

- breakpoints and stepping (stepIn, stepOver, stepOut, continue)
- stack traces and scope inspection
- variable inspection (locals and arguments)
- stdout/stderr forwarding
- `evaluate` — expression evaluation in the paused frame (debug console;
  #106, closed)

## Runtime Services

The runtime exposes builtins and adapters for:

**Core services**
- tools (`tool_call`, `tool_available`, `tool_describe`) — MCP-shaped namespaced tool registry (wire protocol via `nodus-mcp`)
- agents (`agent_call`, `agent_available`, `agent_describe`)
- memory (`memory_get`, `memory_put`, `memory_delete`, `memory_keys`)
- events (`emit`, runtime event bus)

**AI-native primitives (v4.0)**
- identity (`trace_id`, `session_id`, `execution_unit_id`) — auto-propagated trace correlation
- effects (`resolve`, `pending`, `complete`, `action_id`) — EXACTLY_ONCE idempotency
- sys (`sys.v1.*`) — versioned syscall dispatch with uniform `{status, data, error, trace_id}` envelope
- retry (`retry.call`) — configurable retry policy (wraps `nodus-retry`)
- circuit_breaker (`cb.create`, `cb.call`, `cb.state`, `cb.reset`) — three-state breaker (wraps `nodus-circuit-breaker`)

These services are explicit, JSON-safe, and kept separate from the core VM.

## Builtin Registry

Builtin functions are organised into category modules under `src/nodus/builtins/`:

| Module                   | Contents                                                                  |
|--------------------------|---------------------------------------------------------------------------|
| `io.py`                  | `print`, `input`, `read_file`, `write_file`, `append_file`, `exists`, `list_dir`, `mkdir` |
| `math.py`                | `math_abs`, `math_min`, `math_max`, `math_floor`, `math_ceil`, `math_sqrt`, `math_pow`, `math_round`, `math_random`, `math_is_*`, `math_bit_*`, conversions |
| `coroutine.py`           | `coroutine`, `resume`, `spawn`, `channel`, `send`, `recv`, `close`, `sleep`, `run_loop`, `coroutine_status` |
| `collections.py`         | `len`, string ops, `keys`/`values`, `list_push`/`pop`, `json_parse`/`stringify` |
| `http_module.py`         | `http_get`/`post`/`put`/`delete`/`patch`, async variants, SSE streaming  |
| `subprocess_module.py`   | `subprocess_run`, `subprocess_shell`, `subprocess_spawn`, async variants  |
| `hash_module.py`         | `hash_md5`/`sha1`/`sha256`/`sha512`/`blake2b`, their `_file` and `_builder` forms, `hash_hmac_*`, `hash_compare` |
| `encoding_module.py`     | `encoding_base64_encode`/`decode`, `encoding_base64_url_*`, `encoding_hex_*`, `encoding_url_encode`/`decode`, `encoding_url_*_form` |
| `time_module.py`         | `time_now`, `time_ms`, `time_format`, `time_parse`, ISO-8601/HTTP-date/epoch conversions, zone and calendar arithmetic |
| `secrets_module.py`      | `secrets_token_hex`/`base64`/`urlsafe`/`alphanumeric`, `secrets_random_bytes`, `secrets_random_int`, `secrets_uuid_v4`/`v7` |
| `tool_module.py`         | `tool_register`, `tool_unregister`, `tool_invoke`, `tool_has`, `tool_lookup`, `tool_list` (`tool_call`, `tool_available` and `tool_describe` are registered in `vm/vm.py`) |
| `identity_module.py`     | `runtime_trace_id`, `runtime_session_id`, `runtime_execution_unit_id`    |
| `effects_module.py`      | `effect_resolve`, `effect_pending`, `effect_complete`, `effect_action_id`, `effect_get_result`, `effect_store_size` |
| `memory_module.py`       | `memory_get`, `memory_put`, `memory_delete`, `memory_has`, `memory_keys`, `memory_share`, `memory_recall_from`, `memory_recall_all` |
| `retry_module.py`        | `retry_call` — wraps nodus-retry                                         |
| `circuit_breaker_module.py` | `cb_create`, `cb_call`, `cb_state`, `cb_reset` — wraps nodus-circuit-breaker |
| `test_module.py`         | `test_assert_eq`, `test_assert_err`, `test_flush_async`, `test_advance_clock` |
| `env.py`                 | `env_get`, `env_set`                                                     |

`BuiltinRegistry` (defined in `src/nodus/builtins/registry.py`, re-exported from `__init__.py`) is the aggregation point.

`VM.__init__` creates a `BuiltinRegistry`, calls `registry.register_all(self)`, then merges
the result into `self.builtins`.

**To add a new builtin:**
1. Implement it in the appropriate category module as a closure over `vm`.
2. Call `registry.add(name, arity, fn)` in that module's `register(vm, registry)` function.
3. Add the name to `BUILTIN_NAMES` in `builtins/nodus_builtins.py`.
4. Classify it in `runtime/capability.py`, in `BUILTIN_CAPABILITIES` or
   `NO_AUTHORITY_BUILTINS`. `tests/test_capability_coverage.py` fails on an
   unclassified builtin.
5. If creating a new category, call `module.register(vm, self)` inside `BuiltinRegistry.register_all`.

## Compilation Pipelines

There is one compilation pipeline, `ModuleLoader`; the second, `compile_source()`,
has been removed. (`src/nodus/tooling/loader.py` still holds older
import-resolution helpers: `resolve_imports`, and `resolve_import_path` /
`collect_module_info`, which the LSP and diagnostics engine import.)

### `ModuleLoader` — Canonical (preferred)
- Located in `src/nodus/runtime/module_loader.py`
- Used by `nodus run` and all new code; also used by `nodus check`, `nodus ast`, `nodus dis` since v0.8.0
- Entry point: `ModuleLoader(...).load_module_from_source(src)` or `.load_module_from_path(path)`
- For tooling commands that only need AST/bytecode: `ModuleLoader(...).compile_only(src, module_name=name)`

### `compile_source()` — Fully removed in v1.0
The public re-export from `nodus.__init__` was removed in v0.9.0.
The function body in `nodus.tooling.loader` was removed in v1.0.
- **All internal callers migrated to `ModuleLoader` in v0.8.0** (runner.py, vm.py, dap/server.py, all test files).
- **Public stub (`nodus.__init__`) removed in v0.9.0.**
- **Loader body (`nodus.tooling.loader`) removed in v1.0.**
- Migration: use `ModuleLoader(...).load_module_from_source(src)` or `NodusRuntime(...).run_source(src)`.

## Local Variable Access (v0.8.0+)

As of v0.8.0, local variable access inside functions uses slot-indexed list lookup
rather than name-keyed dict lookup.

**Compiler side:**
- `SymbolTable.define()` assigns `Symbol.index` (an integer slot) to every local variable.
- `FunctionInfo.local_slots: dict[str, int]` maps each local name to its slot.
- Compiler emits `FRAME_SIZE <n>` as the first instruction of every function. The
  optimizer fuses it with the parameter stores into `ENTER` (#969), so an optimized
  function that takes parameters starts with `ENTER`; `--no-opt` keeps `FRAME_SIZE`.
- Local variable loads emit `LOAD_LOCAL_IDX <slot>`; stores emit `STORE_LOCAL_IDX <slot>`.
- Applies to: let-bindings, assignments, parameters, loop variables, catch variables, destructuring targets, nested function definitions.

**VM side:**
- `FRAME_SIZE n` pre-allocates `frame.locals_array = [None] * n` at function entry.
- `LOAD_LOCAL_IDX slot` reads `locals_array[slot]` directly (no dict lookup; O(1), no hashing).
- `STORE_LOCAL_IDX slot` writes `locals_array[slot]`; if the slot holds a `Cell` (captured by a closure), updates `Cell.value` in-place so the closure sees the new value.
- `frame.locals_name_to_slot: dict[str, int]` is set from `FunctionInfo.local_slots` at call time; used by `STORE_ARG` to sync parameters and by the debugger/DAP for variable inspection.
- `frame.locals: dict` is still written for compatibility; DAP and debugger merge both views.

**Performance note:**
- Before v0.8.0: every local access was a dict lookup (hash + collision probe).
- After v0.8.0: every local access is a list index — significantly lower overhead in tight loops.

## NodeVisitor Pattern

`NodeVisitor` (`src/nodus/frontend/visitor.py`) is the base class for all AST
walkers.  It provides a `visit(node)` method that dispatches to
`visit_<ClassName>` based on the node's runtime type.  If no specific method
exists, `visit_default()` is called, which raises `NotImplementedError` by
default.

**Requirement for new AST nodes:** Any new node type added to `ast_nodes.py`
must have a corresponding `visit_<ClassName>` method added to every
`NodeVisitor` subclass that needs to handle it.  Failing to do so raises
`NotImplementedError` at runtime, surfacing the gap early.

Current NodeVisitor subclasses:
- `ModuleStamper` (loader.py) — recursively stamps `_module` on all nodes
- `InfoCollector` (loader.py) — collects module definition/export info
- `Analyzer` (tooling/analyzer.py) — optional static type inference

**Tooling drift policy:** Any PR that adds new AST node types must also update
`format_stmt`/`format_expr` in the formatter, the LSP analysis visitor, and (for
new control-flow constructs) the DAP stepping logic. The formatter has a CI gate
that catches drift automatically; the LSP and DAP rely on this policy rule.
See `docs/governance/LANGUAGE_STABILITY_INDEX.md §7` for the governing text.
