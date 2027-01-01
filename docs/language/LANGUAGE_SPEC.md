# Nodus Language Spec

**Last reviewed:** 2026-12-02, against 6.1.0, by running each section's
claims; the first review this document has had. It corrected the type-checking
section (`nodus check` does check types; there is no `--strict`), the type-name
list, `try`/`finally`, thrown payloads, error kinds, import cycles, a removed
import-depth limit, task options, goal budgets and `std:async`, and added
interpolation, comments, record `==`, function annotations, `extern`, the
`run_loop()` rule and the newer workflow forms. It found two bugs, filed as
#1101 (top-level block scoping) and #1102 (`rt.typeof`). The built-in, stdlib and CLI lists are deliberately partial and say
where the full ones are.

## Language Identity

Nodus is an **orchestration DSL**. Every feature in this spec exists to serve one
primary use case: expressing workflows, goals, coroutines, and tool chains as
first-class language constructs.

The core language — types, functions, control flow, closures — is deliberately
minimal and conventional. It is not trying to be novel. Its job is to be a
familiar, reliable host for the orchestration primitives (coroutines, channels,
task graphs, workflows, goals, tools) that are the actual reason Nodus exists.

A Nodus script that does nothing but print strings and do arithmetic is valid
Nodus but not idiomatic Nodus. Idiomatic Nodus uses coroutines, spawns tasks,
wires tool calls, and expresses business logic as workflow steps with checkpoints.

**Design positions that will not change without a major version:**
- No implicit returns. All functions return nil unless `return expr` is used.
- No operator overloading.
- `{key: value}` is a record; `{"key": value}` is a map. This is intentional and
  unambiguous (disambiguated by key syntax, not value content).
- `42i` is an integer; `42` is a float. No automatic promotion from integer context.
- Type annotations do not change runtime behavior. This is a deliberate design
  position — Nodus is dynamically typed at runtime. Type checking lives in
  tooling: `nodus check` reports the mismatches it can infer (see Static Types),
  and `nodus run` does not consult annotations.

---

## Values
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Literals", "Integer suffix", "List literals", "Map literals", "Record literals".
- number (float; scientific notation `1e3`, `2.5e-4`, `1E10` supported; `type()` returns `"float"`)
- int (integer literal suffix `i`: `42i`, `0i`, `-1i`; `type()` returns `"int"`; large integers stay exact)
- bool (`true`, `false`)
- string (double-quoted with escapes: `\\`, `\"`, `\n`, `\t`, `\r`, `\0`, `\xHH`, `\uXXXX`)
  - `\(expr)` interpolates any expression: `"total: \(a + b)"`. Use it rather
    than `print`ing several values, since `print` takes one argument.
  - `\xHH` — hex byte (two hex digits, e.g. `\x41` → `A`)
  - `\uXXXX` — Unicode code point (four hex digits, e.g. `\u03B1` → `α`)
  - All escape errors (unterminated, unsupported, or malformed `\x`/`\u`) are reported as `LangSyntaxError` with source line and column.
- nil (`nil`)
- list (`[...]`)
- map (`{"key": value, ...}`) — keys must be **quoted strings**
- record (`record { key: value, ... }` or `{ key: value }` with bare-identifier keys)
- record methods: `record { greet: fn(self) { ... } }`, called as `obj.greet()`

**Record vs map literal disambiguation (v3.0):**
- `{ "key": value }` — **map** (quoted string key)
- `{ key: value }` — **record** (bare identifier key; shorthand for `record { key: value }`)
- `{ (expr): value }` — **map** with the runtime value of `expr` as the key
- Using a bare identifier as a map key is a **parse error** naming both correct forms.

**Equality.** `==` on two records compares their fields (since 6.0.0, #545):
two distinct records with equal fields are `==`. To test identity, compare a
unique field. Lists and maps compare by contents as before.

**Comments** are line comments, `// ...` or `# ...`.

**Record vs map access:**
- **record** — dot-access only: `r.name`, `r.field = value`. Methods called as `obj.method()`.
- **map** — bracket access: `m["key"]`, `m["key"] = value`. `has_key(m, "key")`, `keys(m)`, `values(m)` available. Returned by `json.parse` and certain stdlib calls.

## Variables and Assignment
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Core declarations", "Compound assignment".
- Declare: `let x = expr`
- Optional annotation: `let x: int = expr`
- Destructuring list: `let [a, b] = expr`
- Destructuring record: `let {name, age} = expr`
- Reassign variable: `x = expr`
- Index assignment:
  - list: `xs[0] = value`
  - map: `m["key"] = value`
- Record assignment:
  - `rec.field = value`

Scope (#957):
- A `let` is visible from the statement after it to the end of its block.
  Before it, the name means what it meant outside: an outer local, a
  parameter, or a global.
- So the right-hand side sees the outer binding. `let x = x + 1i` reads the
  outer `x`, and `let [a, b] = [b, a]` swaps.
- A `let` inside a block shadows the outer name for the rest of that block
  only. After the block, the outer binding is visible again, unchanged. This
  holds at module top level as in a function; through 6.1.0 a top-level
  block's `let` of an existing global overwrote it
  ([#1101](https://github.com/Masterplanner25/Nodus/issues/1101)). Assignment
  without `let` (`x = 10i`) inside a block still writes the outer `x`.
- A closure cannot capture a local of a top-level block, which has no frame
  ([#416](https://github.com/Masterplanner25/Nodus/issues/416)): naming one,
  shadowing or not, is the compile error `Cannot capture 'x'`. Move the block
  into a function.
- A function literal bound by `let` can call itself by that name:
  `let fact = fn(n) { ... fact(n - 1i) ... }`.
- Two such closures cannot call each other, because the second is not
  declared yet when the first is compiled. The call fails with
  `Undefined function`. For mutual recursion, use top-level `fn` declarations.

## Operators
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Arithmetic operators", "Comparison operators", "Logical operators", "String interpolation".
- Arithmetic: `+ - * / %` (`%` is modulo; works for integer and float values)
- Comparison: `== != < > <= >=`
- Logical: `&& || !`
- Compound assignment: `+=`, `-=`, `*=`, `/=` (lower to expanded form at compile time)
- Truthiness: `nil` is falsey; booleans use natural value; others use Python-like truthiness.

## Control Flow
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Control flow", "`for name in iterable`", "`break` / `continue`", "`match` expression".
- `if (...) { ... } else { ... }`
- `while (...) { ... }`
- `for (init; cond; inc) { ... }` lowered to while behavior.
- `for name in iterable { ... }`
- `break` / `continue` — exit or skip an iteration of the innermost loop (compile error outside a loop or across a `try` boundary).
- `try { ... } catch err { ... }`
- `try { ... } catch err { ... } finally { ... }`
- `throw expr`
- `yield expr` suspends the current coroutine and returns the yielded value to `resume(...)`
- `match scrutinee { pattern => body, _ => body }` — value-matching expression

### match expressions
`match` dispatches on a value against value-matching arms, replacing stacked
`if/else` chains for tag dispatch. Each arm is `pattern => body`; the body is an
expression, a `{ … }` block (whose final expression is the arm's value), or a
bare `throw`/`return`. Arms compare with `==` and the first match wins. `_` is
the catch-all and must be the last arm; a value matching no arm with no `_`
raises at runtime. `match` is an expression, so it composes as a `let` RHS, a
`return` value, a call argument, or nested inside another `match`.

```nodus-expect=binary
fn classify(kind) {
    return match kind {
        "num" => "number",
        "bin" => "binary",
        _ => "unknown",
    }
}
print(classify("bin"))
```

Value-matching only — no destructuring/binding patterns or exhaustiveness
checking yet.

## Functions
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Core declarations", "`return`".
- Define: `fn name(args...) { ... }`
- Typed define: `fn add(a: int, b: int) -> int { ... }`
- Anonymous: `fn(args...) { ... }` (returns a function value)
- `return expr` or bare `return` (`nil`)
- Recursion supported.

**Function annotations.** `@exactly_once` and `@retry(max_attempts: 3)` go on
the line above `fn` and lower to `std:effects` / `std:retry` calls the compiler
injects; a user `fn` of the same name as that machinery cannot redirect them
(#411). See [ai-primitives.md](../guide/ai-primitives.md).

**`extern` declarations** name the host functions a program needs (#489):

```
extern delegate(who: string, task: string) -> string
```

A file with any `extern` gets strict name resolution, so `nodus check` reports
an undeclared unknown name as a typo. `NodusRuntime` refuses before executing
anything if a declared function is not registered. Under `nodus run`, which
registers no host functions, calling one is a name error that says it was
declared `extern`.

## Coroutines
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "`spawn`, `coroutine`, `channel`", "`yield expr`", "`durable_spawn(key, fn, args)`".
- Create: `let c = coroutine(fn_name)`
- Resume: `resume(c)`
- Status: `coroutine_status(c)` returns `created`, `running`, `suspended`, or `finished`
- Coroutines are cooperative, single-threaded, and preserve their own call stack between yields.
- Resuming a `running` or `finished` coroutine is a runtime error.
- **A failure inside the coroutine is raised into the resumer** and is catchable
  there, as an ordinary err record (`kind = "thrown"`). This holds for a failure
  after a `yield`, not only on the first resume. `resume` is a call, so its
  failure returns to the caller like any other — unlike `spawn`, which hands the
  coroutine to the scheduler and has nobody to return to (see `run_loop` below).
- `spawn(coroutine)` schedules a coroutine to run on the event loop and **returns the
  coroutine**, so it can be waited on or cancelled. (It returned `nil` before #157.)
  `spawn(fn() { ... })` accepts a zero-argument function directly and wraps it in
  a coroutine for you (#718); `coroutine(fn)` is still the form to use when you
  want the handle before spawning. Either way the function must take no
  arguments.
- `wait(task)` returns the task's value, driving or suspending as needed (below).
- `cancel(task)` stops a task, running its `finally` blocks and skipping its `catch`
  blocks. Returns whether it actually stopped something; cancelling a finished or
  never-spawned task is a no-op, not an error.

**`wait` has two contexts.** Inside a coroutine it *suspends*, like `recv`. At top level
it *drives* the scheduler until the task settles. The top-level form still runs other
coroutines — a task can depend on its siblings — so it is a **bounded** drive, not an
isolated one: what it bounds is the stopping condition, returning when the task settles
rather than when the queue empties.

**`wait` raises the task's failure into the caller**, and that failure is then reported
only once — not also to stderr and `run_loop()`'s list. An *unwaited* failure is
unchanged. This matches `resume`, which has always propagated (above); a task's outcome
reaches whoever asked for it.

`wait` on a task that was never spawned is an error — it is asking for a value and there
is none to invent. That is deliberately asymmetric with `cancel`'s no-op.
- `run_loop()` runs the scheduler until there are no runnable coroutines or timers.
  It returns a **list of error strings** for any spawned coroutine that failed, or
  `nil` if none did. That return value is the only way a program can observe such
  a failure.
- **`run_loop()` belongs to the entry file.** Called from code in an imported
  module it is a runtime error (since 6.0.0, #1021), because it would drain every
  coroutine the program has spawned, not only the library's own. A library
  waits for its own work with `wait(task)`.

**The model is a worker pool, not structured concurrency.** A spawned coroutine
is independent: there is no parent/child relationship, a spawned coroutine
outlives the scope that created it, and its failure does not stop its siblings.
It does fail the run's exit code: `nodus run` exits `1` when a spawned coroutine
failed with nobody `wait`ing on it (through 6.1.0 it exited `0`, #1117). Embedded,
`result["ok"]` stays `true` and the failure is in `spawned_errors`. The handle `spawn` returns can be
`wait`ed on or `cancel`led (above), but only where the program asks: nothing is
joined when a scope ends, and nothing is cancelled when a sibling fails. Do not
carry intuitions from Python's `asyncio.TaskGroup` or Go's `context` across.

Where "first failure stops the rest" *does* exist is the workflow DSL, which has
declared failure semantics (`allow_failure`) and dynamic fan-out (`step … each`).
See `docs/runtime/FAILURE_AND_DEGRADATION_MODEL.md §9` for the full model.
[#395](https://github.com/Masterplanner25/Nodus/issues/395) added the explicit
`wait` and `cancel`; scope-bound tasks are not tracked by any open issue.

## Channels
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), row "`spawn`, `coroutine`, `channel`".
- Create: `let ch = channel()`
- Send: `send(ch, value)` enqueues a value or wakes a waiting receiver.
- Receive: `recv(ch)` returns the next value, or blocks if none are available.
- Close: `close(ch)` stops future sends. `recv(ch)` on a closed empty channel returns `nil`. Any coroutines blocked in `recv(ch)` at the time of the close are woken and receive `nil`; only coroutines in `suspended` state are eligible to be woken.

## Static Types
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "Optional type annotations", "`extern` declarations". Annotations are not enforced at runtime; `nodus check` reports mismatches.

Type annotations are optional. They do not change runtime behavior — this is
intentional. Nodus is dynamically typed at runtime: `nodus run` executes a
program whatever its annotations say.

Checking is tooling-layer, the same model as TypeScript or Python `mypy`.
`nodus check` infers what types it can and reports the first mismatch as a
`Type error`, exiting 1:

- a `let` whose annotation disagrees with its value (`let s: string = 5`);
- a `return` that disagrees with the function's declared return type;
- a call argument that disagrees with the declared parameter type
  (`f("x")` for `fn f(a: int)`);
- an assignment of a different type to a variable whose type it knows, which
  includes an **unannotated** one inferred from its initializer:
  `let a = 1i` then `a = "s"` is reported, though `nodus run` accepts it. An
  unannotated variable may be given `nil`, start as `nil`, or change between
  `int` and `float` (#1200).

Where a type cannot be inferred it is `any`, and nothing is reported. There is
no `--strict` flag. The LSP uses annotations for hover and completion hints.

Supported type names:
- `int`, `float`, `string`, `bool`, `list`, `map`, `record`, `function`, `nil`, `any`

Since 6.0.0 any other name is a syntax error that suggests the near miss:
`fn f(a: strng)` gives `Unknown type name 'strng' -- did you mean 'string'?`.

```nd
fn greet(name: string) -> string {
    return "Hello, " + name
}
```

Programs without annotations are fully valid and run identically to annotated
programs.

## Iteration Protocol
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), row "`for name in iterable`".
- `for name in iterable { ... }` uses a simple protocol:
  - Lists are iterable by default.
  - Records can implement `__iter__(self)` and `__next__(self)`.
  - `__iter__` should return a list or a record that provides `__next__`.
  - `__next__` returns the next value or `nil` to signal completion.

## Imports
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), row "Import syntax".
- `import "path/file.nd"`
- `import { name, add } from "path/file.nd"`
- `import "path/file.nd" as mod`
- `import "std:strings"`
- `import "utils:strings"`
- Namespaced member access: `mod.name`, `mod.fn(...)`
- Namespace imports produce runtime module objects, so aliases can be passed to reflection helpers and retain live exported state.
- Named imports are live bindings to the exporting module rather than copied values.
- Imported modules execute once per run and are cached by resolved module path.
- Each module maintains its own isolated global namespace.

Import behavior:
- `import "mod.nd" as mod` binds `mod` to a runtime module object.
- `mod.name` reads the current exported value from the module.
- `mod.name = expr` writes back to the exported binding when `name` is exported.
- `import { name } from "mod.nd"` binds `name` as a live import. Reassigning `name` updates the exported binding in the source module.

Import resolution:
- `std:` prefix resolves to built-in `std/` modules (e.g. `std:strings`).
- `package:module` resolves under `.nodus/modules/<package>/...` (e.g. `utils:strings` -> `.nodus/modules/utils/strings.nd`).
- Relative paths (`./` or `../`) resolve from the importing file's directory. A relative path that would resolve outside the project root (or, in single-file execution, outside the entry file's directory) is always rejected **before any filesystem access** with: `Invalid import: path '<path>' escapes the project root.` This rule applies equally in the CLI and the REPL.
- Bare paths (no leading `.`, no `:` prefix) resolve in this order:
  1. `<project_root>/<path>` (project-root-relative)
  2. `<project_root>/.nodus/modules/<path>` (installed packages)
  3. `<stdlib>/<path>` (built-in stdlib modules)
  - If none found: error naming all candidates tried.
  - If no project manifest is found, `<project_root>` falls back to the importing file's directory.
- If no extension is provided, resolution checks in order: `.nd`, then `<path>/index.nd`. `.tl` is not resolved since 6.0.0; an import naming a `.tl` file is an import error.
- Cyclic imports are detected and reported as an import error (`kind = "import"`):
  `Circular import detected: a.nd -> b.nd -> a.nd`.
- `nodus run --trace-imports` prints one `[import] Resolved "path" -> /abs/path` line to stderr per resolved import, and `[import] Cache hit ...` for a module already loaded. Failed imports print `[import] Failed "path" — <reason>` before the error.

## Projects And Packages
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "`nodus install`", "`nodus publish`", "`nodus login` / `nodus logout`", "`nodus add` / `nodus remove`". Dependencies install from git or a local
path; `nodus publish` / `login` and `NODUS_REGISTRY_URL` talk to a registry.
- Manifest file: `nodus.toml`
- Lock file: `nodus.lock`
- Installed dependencies live under `.nodus/modules/`
- Minimal manifest example:
  
  ```
  [package]
  name = "example"
  version = "0.1.0"
  
  [dependencies]
  utils = "1.0.0"
  ```
  
- CLI:
  - `nodus init` creates `nodus.toml`, `src/main.nd`, and `.nodus/modules/`
  - `nodus install` installs manifest dependencies into `.nodus/modules/` and writes `nodus.lock`
  - `nodus deps` prints the runtime module dependency graph from `.nodus/deps.json`
  - `nodus package-list` lists declared dependencies and resolved lock entries

**A named import cannot bind a builtin's name (#680).** `import { sleep } from
"std:async"` is refused, because `sleep` is a builtin and the builtin is resolved
first — the binding would never be reached, and the program would fail later with
an arity error naming neither. Use the namespace form, which binds the module
rather than the name:

```
import "std:async" as async
async.sleep(50i)
```

Fourteen stdlib functions share a builtin name (`sleep`, `len`, `exists`,
`keys`, `spawn`, `task`, …), and the namespace form is how all of them are meant
to be reached. A module-level `fn` of the same name in your own file is a
different question and is unaffected: it is resolved *before* builtins.

The refusal is not a preference. `register_function` refuses to override a
builtin so that a host can rely on a builtin name meaning the builtin; an import
that could take the name would defeat the same guarantee.

### Re-exports
- `export { name } from "./module.nd"`
- Re-exported names must already be exported by the target module.
- Re-exports do not grant access to private names.

## Exports
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), row "Export syntax".
- `export let name = expr`
- `export fn add(a, b) { ... }`
- `export { name, add }`

Module visibility rules:
- If a module uses any `export` declaration, **only** explicitly exported names are visible to importers.
- Modules without any `export` declarations export all top-level `let`/`fn`/assignment names (legacy compatibility).
- Accessing a non-exported name from another module is an error.
- Exported bindings remain live after import, so later writes are visible through namespace aliases and named imports.

## Built-ins
Stability: built-ins have no row of their own in [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md); each follows the row of the surface it belongs to (core language, coroutines, workflows, tools).

The list below is the core set, not every builtin. Others are documented where
they belong: `wait`, `cancel`, `sleep_until`, `spawn_after` and `durable_spawn`
under Coroutines and [std:loop](../guide/standard-library.md); the `str_*`,
`math_*` and list helpers (`range`, `copy`, `count`, `index_of`, `chr`, `ord`, ...)
through their stdlib modules in
[standard-library.md](../guide/standard-library.md). The authoritative set is
`BUILTIN_NAMES` in `src/nodus/builtins/nodus_builtins.py`.
- `clock()`
- `type(x)` — returns `"float"` for floats, `"int"` for integer values (`42i`), `"bool"`, `"string"`, `"nil"`, `"list"`, `"map"`, `"record"`, `"function"`, `"error"`, and for runtime objects `"channel"`, `"coroutine"`, `"task"`, `"graph"`, `"bytes"`. Use `rt.typeof(x)` from `std:runtime` for the internal runtime type name.
- `str(x)`
- `len(x)` for list/map/string
- `substring(s, start, end)` — the characters from `start` up to, not
  including, `end`. `end` defaults to `len(s)`. Bounds are refused, not
  clamped: a negative bound, `start` after `end`, or `end` past the length is
  an index error, as `s[i]` is. Also available as `std:strings.substring`.
- `str_join(items, sep)`: the items of a list, each through `str()`, with
  `sep` (a string) between them. A string's characters are its items. Also
  available as `std:strings.join`.
- `str_span(s, start, chars)`: the index after the run of characters in
  `chars` that starts at `start`, which is `start` itself if the character
  there is not in `chars`.
- `str_span_until(s, start, chars)`: the index of the first character from
  `start` that is in `chars`, or `len(s)` if there is none.
- Both return an index for `substring`: `substring(s, i, str_span(s, i, digits))`
  takes a run of digits. `start` follows `substring`'s rule and may equal
  `len(s)`. They are also `std:strings.span` and `std:strings.span_until`.
- `print(x)`
- `input(prompt)`
- `keys(map)`
- `values(map)`
- `has_key(map, key)` — O(1) map membership test; returns `true` if `key` exists in `map`
- `read_file(path)`
- `write_file(path, content)`
- `append_file(path, content)`
- `exists(path)`
- `mkdir(path)`
- `path_join(a, b)`
- `path_dirname(path)`
- `path_basename(path)`
- `path_ext(path)`
- `path_stem(path)`
- `coroutine(fn)` for zero-argument function values
- `resume(coroutine)`
- `coroutine_status(coroutine)`
- `spawn(coroutine)`
- `run_loop()`
- `sleep(ms)`
- `channel()`
- `send(channel, value)`
- `recv(channel)`
- `close(channel)`
- `task(fn, deps)` creates a task node (deps can be a task, list, or a map like `{"deps": [...], "timeout_ms": 50, "worker": "gpu", "worker_timeout_ms": 1000}`; the keys must be quoted, since `{deps: ...}` is a record and is refused)
  - **`name` names the step (#679).** A named generated step is indistinguishable
    from a declared one: it appears in the run result's `steps` map and in
    `plan_graph` output by name. Without a name the step has **no entry** in
    `steps` — a name is either meaningful or absent, and a synthetic `task_N`
    key would put an unstable VM-counter id into a map programs read by name.
    Two tasks in one graph sharing a name is refused at graph construction,
    since one result would silently overwrite the other.
- `graph(tasks)` builds a task graph
- `run_graph(graph_or_tasks)` executes a task graph
- `run_workflow(workflow)`
- `plan_workflow(workflow)`
- `resume_workflow(graph_id, checkpoint=nil)`
- `run_goal(goal)`
- `plan_goal(goal)`
- `resume_goal(graph_id, checkpoint=nil)`
- `workflow_state()` returns the current workflow state map or `nil`
- `workflow_checkpoints(graph_id)` returns checkpoint metadata for a workflow run
- `current_workflow_id()` returns the active workflow graph id or `nil`
- `emit(name, payload={})` emits a runtime event and returns the payload
- `tool_call(name, args)` dispatches a registered runtime tool and returns a structured result
- `tool_available()` returns registered tool names
- `tool_describe(name)` returns tool metadata or `nil`
- `memory_get(key)` reads a local runtime memory entry or `nil`
- `memory_put(key, value)` stores a JSON-safe value and returns it
- `memory_delete(key)` removes a memory entry and returns `true` if it existed
- `memory_keys()` returns memory keys
- `agent_call(name, payload)` dispatches a registered agent handler and returns a structured result
- `agent_available()` returns registered agent names
- `agent_describe(name)` returns agent metadata or `nil`
- `runtime_tasks()`
- `runtime_task(id)`
- `runtime_scheduler_stats()`
- `runtime_time()`
- `runtime_events()`
- `runtime_clear_events()`
- `runtime_event_count()`

## Standard Library Modules

The functions below are the ones whose behaviour the language depends on, not
every export. [standard-library.md](../guide/standard-library.md) is the full
reference and covers every module in `src/nodus/stdlib/`.

- `std:strings`
  - `upper(string)`
  - `lower(string)`
  - `trim(string)`
  - `split(string, delimiter)`
  - `join(list, delimiter)`
  - `contains(string, substring)`
  - `repeat(string, count)`
  - `replace(s, old, new)` — returns a new string with all occurrences of `old` replaced by `new`
- `std:collections`
  - `len(collection)`
  - `map(list, fn)`
  - `filter(list, fn)`
  - `reduce(list, fn, initial)`
  - `push(list, value)` mutates the list and returns it
  - `pop(list)` mutates the list and returns the removed value
- `std:json`
  - `parse(string)` decodes JSON values
  - `stringify(value)` encodes lists, maps, records, strings, booleans, numbers, and `nil`
  - **JSON objects decode to Nodus `map` values** (breaking change from v2.0.0, which returned `record`). Use `[]` for field access, not dot-notation.
  - `map["key"]` — field access
  - `has_key(map, "key")` — membership test (top-level builtin, no import required)
  - `keys(map)` — list of keys
  - `values(map)` — list of values

  ```nd
  import "std:json" as json
  let obj = json.parse("{\"name\": \"ada\"}")
  print(obj["name"])          // "ada"
  print(has_key(obj, "name")) // true
  print(keys(obj))            // ["name"]
  ```

  > **Migration note:** Code using `obj.name` on `json.parse` results will break. Replace dot access with `obj["name"]`.
- `std:math`
  - `abs(x)`
  - `min(a, b)`
  - `max(a, b)`
  - `floor(x)`
  - `ceil(x)`
  - `sqrt(x)`
  - `random()`
- `std:fs`
  - `read(path)`
  - `write(path, content)`
  - `exists(path)`
  - `listdir(path)`
  - `append(path, content)`
  - `ensure_dir(path)`
- `std:runtime`
  - `fn_name(fn)`
  - `fn_arity(fn)`
  - `fn_module(fn)` returns the defining module path
  - `fields(record)`
  - `has(record_or_module, name)`
  - `module_fields(module)`
  - `stack_depth()` returns the current function call depth
  - `stack_frame(index)` returns a record with `name`, `module`, `path`, `line`, and `column`
  - `typeof(value)` returns what `type(value)` returns, and `module` for a module object, which `type()` does not name. Through 6.1.0 it reported a whole-number float such as `1.0` as `int` ([#1102](https://github.com/Masterplanner25/Nodus/issues/1102))
  - `tasks()` returns a list of tracked coroutine tasks
  - `task(id)` returns task metadata or `nil`
  - `scheduler()` returns scheduler counters and queue sizes
  - `time_ms()` returns the runtime clock in milliseconds
  - `events()` returns collected runtime events
  - `clear_events()` clears the event buffer
- `std:tools`
  - `execute(name, args)` wraps `tool_call(...)`
  - `available()` returns registered tool names
  - `describe(name)` returns tool metadata or `nil`
- `std:memory`
  - `get(key)`
  - `put(key, value)`
  - `delete(key)`
  - `keys()`
  - `has(key)` — returns true if key exists in memory store (key-existence check, not value check)
- `std:agent`
  - `call(name, payload)` wraps `agent_call(...)`
  - `available()` returns registered agent names
  - `describe(name)` returns agent metadata or `nil`
- `std:async`
  - `sleep(ms)` suspends the current coroutine for the given milliseconds
  - for an **absolute** deadline, the global builtin `sleep_until(deadline_ms)` waits
    until the scheduler's clock reaches an instant, and `spawn_after(ms, fn)` defers a
    spawn. `std:loop` builds `every`/`until`/`run_after` on top of them (#182)
  - `parallel(tasks)` spawns all tasks (functions or coroutines) and returns when
    they have all settled
  - `series(tasks)` runs tasks one after another
  - Neither runs the whole event loop (since 5.21.0, #1021): other coroutines the
    caller spawned may still be pending when they return; `wait(task)` or
    `run_loop()` in the entry file finishes those
  - `queue()` returns a new channel
  - `worker_pool(worker, count)` returns a jobs channel serviced by `count` workers
  - `pipeline(stages)` returns `{input, output}` channels connected by stage functions
  - `worker_pool` and `pipeline` **work**; both were verified by running them at
    5.7.1. They were entirely non-functional **through v4.1.1** — they spawned
    onto the module's own scheduler, which nothing drove, so the work was
    silently dropped, with no error and no output
    ([#339](https://github.com/Masterplanner25/Nodus/issues/339), fixed
    2026-08-15). This entry still said "currently non-functional" three releases
    after the fix, while `docs/guide/standard-library.md` had it in the past
    tense — the two disagreed, and the spec was the wrong one.

### Remaining modules

The modules above are specified here because their shapes are load-bearing for
the orchestration primitives. The rest ship in the same distribution and are
imported identically; full signatures live in
[docs/guide/standard-library.md](../guide/standard-library.md) and
[docs/guide/ai-primitives.md](../guide/ai-primitives.md).

| Module | Surface |
|--------|---------|
| `std:http` | `get`/`post`/`put`/`delete`/`patch`/`head`/`options`/`request`, an `_async` variant of each, plus `stream` and `sse`. Requires the `nodus-lang[http]` extra. |
| `std:subprocess` | `run`, `shell`, `spawn`, `spawn_shell`, `run_async`, `shell_async`, `shell_quote` |
| `std:fs` | `read`, `write`, `append`, `exists`, `exists_path`, `listdir`, `mkdir`, `ensure_dir`, `delete` |
| `std:path` | `join(parts)` (takes a **list**), `dirname`, `basename`, `ext`, `stem`, `relative`, `absolute` |
| `std:env` | `get`, `get_or`, `set`, `unset`, `delete`, `has`, `list`, `list_keys` |
| `std:time` | `now`, `now_in`, `from_epoch_ms`, `to_epoch_ms`, `parse`, `format`, ISO-8601 and HTTP-date conversion, duration builders (`ms`/`seconds`/`minutes`/`hours`/`days`/`weeks`), and calendar arithmetic (`add_days`, `start_of_month`, `to_zone`, …). There is no `now_ms()`; `sleep` lives in `std:async`. **This module is wall-clock time and is not the scheduler's clock** — for a deadline to hand to `sleep_until`, use `runtime.time_ms()` (#778). |
| `std:hash` | `sha256`, `sha512`, `blake2b`, `sha1`, `md5` — each with `_builder` and `_file` variants — plus `hmac_*` and `compare`. All return a **hash record**; call `.to_hex()`. |
| `std:encoding` | `base64_encode`/`_decode`, `base64_url_encode`/`_decode`, `hex_encode`/`_encode_upper`/`_decode`, `url_encode`/`_decode`, `url_encode_form`/`_decode_form` |
| `std:secrets` | `random_bytes`, `random_int`, `randbelow`, `token_hex`, `token_base64`, `token_urlsafe`, `token_alphanumeric`, `uuid_v4`, `uuid_v7` |
| `std:loop` | `now`, `deadline`, `at`, `run_after`, `every`, `until` — timers over the scheduler's own clock, written in Nodus (#182). `every`/`until` hold a **fixed period**: a loop of relative `sleep`s drifts by whatever the body cost. `run_after` rather than `after`, which is a reserved word. |
| `std:utils` | `clamp`, `coalesce`, `get` |
| `std:bool` | `equal(value, bool_value)` |
| `std:test` | `suite`, `case`, `case_async`, `skip`, the `assert*` family, `before_all`/`after_all`/`before_each`/`after_each`, `fixture`, `cleanup`, `parameterize`, `advance_clock`, `flush_async`. Run with `nodus test` — `nodus run` on a test file exits 0 without reporting failures. |
| `std:tool` | `register`, `unregister`, `invoke`, `call`, `lookup`, `list_tools`, `has`, `execute`, `available`. Tool names must be dotted (`"myapp.greet"`). |
| `std:identity` | `trace_id`, `session_id`, `execution_unit_id` |
| `std:effects` | `action_id`, `resolve`, `pending`, `complete`, `get_result`, `store_size` |
| `std:sys` | `call`, `list`, `memory_get`, `memory_put`, `memory_delete` |
| `std:retry` | `call(fn, policy)`, `available()` |
| `std:circuit_breaker` | `create`, `create_config`, `call`, `state`, `reset`, `available` |

## Task Retry Policies

Task graphs support retries via the options map:

```
let A = task(fn() {
    throw "fail"
}, { "retries": 3, "retry_delay_ms": 5 })
```

- `retries` is the maximum retry attempts after the first failure.
- `retry_delay_ms` delays each retry using the scheduler timer.
- Failures propagate once retries are exhausted.

## Task Result Caching

Tasks can cache results by enabling `cache` in the options map:

```
let A = task(fn() { return 5 }, { "cache": true })
```

Optional custom cache key:

```
let A = task(fn() { return 5 }, { "cache": true, "cache_key": "custom" })
```

- Cached results are reused on subsequent `run_graph` calls within the same process.
- Cache keys default to a stable hash of the function identity and dependency results.
- Cache hits skip execution and emit `task_cache_hit`.

## Task Graph Planning

`plan_graph(tasks)` analyzes task dependencies without executing tasks.

It returns:

- `nodes`: task ids
- `edges`: dependency edges `[from, to]`
- `levels`: dependency levels
- `parallel_groups`: tasks runnable in parallel per stage

## Workflow DSL

Nodus workflows are syntax sugar over the existing task graph runtime.

```
workflow publish_article {
    step research {
        return 2
    }

    step outline after research {
        return research + 1
    }

    step draft after outline {
        return outline * 3
    }
}
```

- `workflow <name> { ... }` defines a reusable workflow value.
- `step <name> { ... }` defines a task node.
- `after` declares symbolic dependencies by step name.
- Dependency names become function parameters inside the step body.
- Step names must be unique within a workflow.

Run and plan workflows with:

- `run_workflow(workflow)`
- `plan_workflow(workflow)`
- `resume_workflow(graph_id, checkpoint=nil)`

Workflow execution returns the usual graph result plus a `steps` map:

```
{
  "graph_id": "...",
  "tasks": { "task_1": 2, "task_2": 3 },
  "steps": { "research": 2, "outline": 3 },
  "state": { "topic": "AI SEO" },
  "checkpoints": [{ "label": "after_research", "step": "research" }],
  "failed": []
}
```

Workflows can declare durable workflow state and checkpoints:

```
workflow publish_article {
    state topic = "AI SEO"
    state draft = nil

    step research {
        checkpoint "after_research"
        return topic
    }

    step write after research {
        draft = research + " draft"
        checkpoint "after_write"
        return draft
    }
}
```

- `state <name> = <expr>` declares a workflow-scoped, durable state variable.
- `checkpoint "label"` records a durable checkpoint inside a step.
- State variables are readable/writable inside steps and persist across resume.
- Checkpoints record label, step, timestamp, and a snapshot of workflow state.

Step options use the compact `with` form and lower directly into task options:

```
workflow demo {
    step research with { timeout_ms: 1000, retries: 2, worker: "gpu" } {
        return 2
    }
}
```

Supported step options:

- `timeout_ms`
- `retries`
- `retry_delay_ms`
- `cache`
- `cache_key`
- `worker`
- `worker_timeout_ms`
- `returns` — the step's declared output type, as a quoted name
  (`returns: "int"`), checked by `nodus check`
- `on` — the upstream outcomes the step runs on, e.g.
  `on: ["completed", "failed"]` for a rollback that runs either way
- `allow_failure` — the run tolerates this step failing

An unknown key is a syntax error naming it.

### More workflow forms

Each is specified, with examples, in
[workflows-and-tasks.md](../guide/workflows-and-tasks.md) (section in brackets).

- **Parameters** (§3.2): `workflow build(mode) { ... }` makes one workflow
  with several variants; steps read `mode` like any name.
- **Mapped steps** (§3.3): `step render each page in discover { ... }` runs the
  body once per item of a dependency's list.
- **Conditional steps** (§4.2): `step fetch after gate when reached("fresh") { ... }`.
- **Compensation** (§8.1): `step refund compensates charge { ... }` runs to undo
  `charge` when the run fails.
- **State options** (§4.0): `state total = 0i with { merge: "sum" }`.
  - `merge` says how concurrent writes combine: `"sum"`, `"append"`, `"union"`,
    `"once"` (a second concurrent writer is an error), or `"any"` for
    deliberate last-write-wins. Since 6.0.0, two unordered steps writing one
    cell without a `merge`, losing an update, fail the run.
  - `durable: false` leaves the cell out of checkpoints, for a value such as a
    client handle that cannot be saved.
  - `barrier: true` makes readers of the cell wait for every step that writes it.

The result's `statuses` map gives each step one of `completed`, `failed`,
`upstream_failed`, `skipped`, `omitted`, `cancelled` or `abandoned`.

### `worker` requires a dispatcher

`worker` names *where* a step runs. It is honoured by a **worker dispatcher** —
registered by `nodus serve`, or passed to an embedded runtime as
`NodusRuntime(worker_dispatcher=…)`. With one registered, a name no worker
advertises fails the step: `No workers registered with capability: gpu`.

With **no** dispatcher registered, there is nowhere to send the step, so the
workflow is refused before any step runs (`kind: "workflow_error"`). Under
`nodus run`, with the path shortened:

```
Workflow error at w.nd:8:13: a step declares worker 'hardened-sandbox', but no worker dispatcher is registered, so it cannot run with the isolation it asked for. Run under `nodus serve` with a registered worker, pass `worker_dispatcher=` to NodusRuntime, or remove the declaration to run in-process.
```

Through 5.2.0 that case was silent, so a step declaring an isolation intent got
none and said nothing (#492). From 5.3.0 through 5.x it ran in-process with a
warning, and it has been refused since 6.0.0 (#798). Treat `worker` as a
requirement that must be satisfied, not a hint. `nodus check` warns about every
`worker:` declaration, since only the deployment knows whether a dispatcher will
be registered.

## Goal DSL

`goal` has two forms.

**`goal NAME over WORKFLOW { ... }`** — a stopping condition (Experimental,
#409). The goal owns the criteria; the workflow it names owns the work:

```nd
workflow tune {
    state score = 0
    step adjust {
        score = score + 40
        let s = workflow_state()
        checkpoint "adjusted"
        if (s["score"] >= 100) { checkpoint "good_enough" }
        return s["score"]
    }
}

goal reach_quality over tune {
    until reached("good_enough")
    budget { max_iterations: 5, deadline_ms: 30000 }
    retry from "adjusted"
}
```

- `over <workflow>` names a workflow **declared in the same module**.
- `until <predicate>` — `reached("literal")` composed with `&&`, `||`, `!` and
  parentheses. The label is a string literal, matching `checkpoint`'s own rule;
  that is what makes the check below exact.
- **A checkpoint the workflow never records is a compile error.**
- A `budget { ... }` is **mandatory**, and must set at least one of
  `max_iterations`, `deadline_ms` and `limits` (a map of named resource bounds,
  e.g. `limits: { tokens: 100 }`). Exhausting it returns an err record with
  `payload.category: "budget_exhausted"`, never a result map.
- Each pass resumes the workflow from a checkpoint, so `state` carries forward.
- `over`, `until`, `budget`, `reached` and `retry` are contextual keywords —
  still valid identifiers elsewhere.

**`goal NAME { step ... }`** — the original form, below. Since the retry paths
were unified (#393) this is a `workflow` with a different event prefix, and is a
naming convention rather than a distinct construct.

Goals are a semantic wrapper over the same durable workflow/task graph runtime.

```nd
goal publish_article {
    state topic = "AI SEO"

    step research {
        action tool "nodus_check" with {
            code: "print(1 + 1)",
            filename: "inline.nd"
        }
    }

    step summarize after research {
        action agent "summarize" with {
            input: research
        }
    }

    step store after summarize {
        action memory_put "article_summary" summarize
    }
}
```

- `goal <name> { ... }` defines a reusable goal value.
- `step <name> { ... }` and `step <name> after a, b { ... }` build the dependency graph.
- Goal step names must be unique within the goal.
- Goal state uses the same durable state/checkpoint behavior as workflows.
- `run_goal(goal)`, `plan_goal(goal)`, and `resume_goal(graph_id, checkpoint=nil)` are goal-oriented wrappers over workflow/task graph execution.

Goal execution returns the usual graph result plus goal metadata:

```
{
  "goal": "publish_article",
  "graph_id": "...",
  "steps": { "research": {...}, "summarize": {...}, "store": null },
  "state": { "topic": "AI SEO" },
  "checkpoints": [],
  "failed": []
}
```

### Action Primitives

Actions are only valid inside workflow/goal steps and lower into existing runtime builtins.

- `action tool "name" with { ... }` -> tool dispatch
- `action agent "name" with { ... }` -> agent dispatch
- `action memory_put "key" expr` -> local runtime memory write
- `action memory_get "key"` -> local runtime memory read
- `action emit "event" with { ... }` -> runtime event emission

Action rules:
- Actions return values when appropriate, so a step can `return action memory_get "notes"` or bind `let x = action memory_get "notes"`.
- If a step ends with an action expression and does not explicitly `return`, the action result becomes the step result.
- Tool and agent actions preserve structured result objects unless later transformed by normal code.
- Goal/workflow state and runtime memory remain distinct.

## Persistent Workflows

Task graphs persist state to `.nodus/graphs/<graph_id>.json` during execution.
Workflow graphs also persist workflow metadata, including workflow name, workflow state,
checkpoint entries, and enough workflow source metadata for `resume_workflow(...)` to
rebuild the workflow graph after process restart.

Use `resume_graph(graph_id)` to resume pending tasks after interruption.

Workflow checkpoints can be queried with `workflow_checkpoints(graph_id)`.
`resume_workflow(graph_id, checkpoint)` restores workflow state from the latest matching checkpoint label and rolls back the checkpointed step plus downstream steps to `pending` before resuming. Completed tasks upstream of the checkpoint are preserved.

## Memory API

Nodus exposes an in-process key/value memory store through both top-level builtins and the `std:memory` module.

### Top-level builtins

```nd
memory_put("key", value)   // store a JSON-safe value; returns the stored value
memory_get("key")          // retrieve value; returns nil if key not found
memory_delete("key")       // remove key; returns true if existed, false otherwise
memory_has("key")          // returns true if key exists regardless of stored value
memory_keys()              // returns sorted list of all keys
```

### `std:memory` module (recommended)

```nd
import "std:memory" as memory

memory.put("key", value)   // store value
memory.get("key")          // retrieve; nil if not found
memory.delete("key")       // remove; no-op if absent
memory.has("key")          // boolean existence check
memory.keys()              // sorted key list
```

### Rules

- Keys must be non-empty strings. Passing any other type is a `type` error (`Memory keys must be non-empty strings`).
- Values must be JSON-safe (strings, numbers, booleans, nil, lists, maps of the above).
- `memory.get` on a missing key returns `nil` — it is not an error.
- `memory.has` checks key existence; it returns `true` even when `nil` is stored under the key.
- `memory.delete` on a missing key is a no-op (returns `false`).
- Memory is process-local by default. In server sessions it is session-local and snapshot-aware.
- Workflow state and runtime memory are distinct: `memory_*` / `std:memory` are ephemeral per-process; workflow state is durable per-workflow-execution.

## Agent, Tool, And Memory Primitives

Nodus keeps integration behavior out of the language core syntax and exposes it through explicit built-ins plus standard-library modules.

Example:

```nd
import "std:agent" as agent
import "std:memory" as memory
import "std:tools" as tools

let checked = tools.execute("nodus_check", {
    "code": "print(1 + 1)",
    "filename": "inline.nd"
})
memory.put("notes", checked)
let result = agent.call("summarize", {
    "input": memory.get("notes")
})
```

Phase 1 semantics:
- Tools dispatch through the local runtime registry and currently expose `nodus_execute`, `nodus_check`, `nodus_ast`, and `nodus_dis`.
- Agents dispatch through a local handler registry. Unregistered agents return a structured `agent_call` failure.
- Memory stores JSON-safe values. Outside sessions it is process-local. In server sessions it is session-local and snapshot-aware.
- Advanced memory systems, including A.I.N.D.Y., may be connected by the host as external integrations. They are not core runtime memory primitives.

Workflow state and memory stay distinct:
- Workflow state is durable per-workflow execution state managed by the workflow runtime.
- `memory_*` and `std:memory` are local runtime lookup/storage primitives outside workflow state.

Runtime events are emitted for:
- `tool_call_start`, `tool_call_complete`, `tool_call_fail`
- `memory_put`, `memory_get`, `memory_delete`
- `agent_call_start`, `agent_call_complete`, `agent_call_fail`
- `goal_start`, `goal_complete`, `goal_fail`
- `goal_step_start`, `goal_step_complete`, `goal_step_fail`, `goal_retry_scheduled`
- `goal_action_start`, `goal_action_complete`, `goal_action_fail`

Task states:

- `pending`
- `running`
- `completed`
- `failed`
- `retrying` — a retry being taken in-process; the run continues
- `retry_scheduled` — a retry handed to a sweeper; the run ends here and is
  resumed later. Only reachable while a retry sweeper is registered, which
  `nodus serve` does for its lifetime. Both `workflow` and `goal` follow the
  same rule (#392, #393).

## Distributed Workers

Workers can register and execute task graph work via HTTP:

- `POST /worker/register` with `{ "capabilities": ["cpu", "gpu", "io"] }`
- `POST /worker/poll`
- `POST /worker/heartbeat` with `{ "worker_id": "worker_1" }`
- `POST /worker/result`

The runtime assigns runnable tasks to available workers and requeues on failure.
Tasks can target specific worker capabilities using the `worker` option on `task(...)`.
If no worker is specified, the task can be dispatched to any available worker.
If no worker with the required capability registers within the timeout, the graph fails with a diagnostic error.
Workers are considered dead if they stop heartbeating for longer than the heartbeat timeout, and their in-flight tasks are requeued.

## Files and CLI
- Primary source extension: `.nd`
- Legacy `.tl` is not accepted since 6.0.0: `nodus run x.tl` exits 1 asking for the rename to `.nd`.
- CLI: `nodus run script.nd`, `nodus run`, `nodus repl`, `nodus check script.nd`.
  This section covers the commands that bear on the language; `nodus --help`
  lists every command, and `nodus <command> --help` every flag it takes.
- **`nodus run` has a 200 ms default deadline and a 10,000,000-instruction step
  budget.** `--time-limit N` (seconds) and `--step-limit N` raise them; a program
  that stops early with `Execution timed out` usually needs `--time-limit`.
- Dependency graph inspection: `nodus deps`
- Cache maintenance: `nodus cache clear`
- Bytecode optimization runs automatically during compilation. It folds constant
  expressions by running the VM's own operation on them, so a folded result is
  always what the VM would compute, and an expression that would fail is left to
  fail at run time. It also drops instructions that cannot run or have no effect.
- `nodus run --no-opt script.nd` disables the optimizer for debugging or comparison.
  A run under the debugger is never optimized, so every statement keeps the
  instructions a breakpoint binds to.
- Between v1.0 and #964 the optimizer was disconnected, and `--no-opt` changed
  nothing.
- `nodus run` compiles hot functions to Python, by default since 5.19.0 (#976).
  `nodus run --no-compile` runs everything interpreted, as do
  `NodusRuntime(compile_functions=False)` and `NODUS_COMPILE_FUNCTIONS=0`; the
  variable, when set, decides for every VM in the process. `--compile` is still
  accepted and asks for the default; given with `--no-compile`, it is refused. A compiled function behaves
  as interpreted code does, with the same results, errors, stack traces,
  instruction counts, limits and capability checks. Closures compile, and so do
  functions that make them. Functions that can suspend or use `try` stay
  interpreted: a call to a builtin that can suspend (`MAY_SUSPEND_BUILTINS`,
  such as `sleep` or `http_get_async`) keeps a function interpreted, and a
  function that calls a value (`f(x)`) or another module runs compiled only
  where nothing can suspend: outside a coroutine, or in the temporary one a
  module call or a builtin's callback runs in (#1050).
  Design: `docs/design/throughput/01-compile-to-python.md`.
- Service mode: `nodus serve [--port <n>] [--trace]` exposes HTTP endpoints for executing code.
  - `--worker-sweep-interval-ms <ms>` sets the background worker expiry sweep interval.
  - `POST /session` -> `{ "session": "id" }`
  - `POST /execute` with `{ "session": "id", "code": "..." }` for stateful execution
  - `POST /graph` with `{ "session": "id", "code": "..." }` for task graph runs
  - `POST /tool/call` with `{ "name": "nodus_check", "args": { ... } }`
  - `POST /agent/call` with `{ "name": "summarize", "payload": { ... } }`
  - `GET /memory` returns memory keys; `GET /memory?key=topic` returns one value
  - `POST /memory` with `{ "key": "topic", "value": "AI SEO" }`
  - `DELETE /memory/<key>`
- `POST /workflow/run` with `{ "code": "...", "filename": "inline.nd", "workflow": "optional_name" }`
- `POST /workflow/plan` with `{ "code": "...", "filename": "inline.nd", "workflow": "optional_name" }`
- `POST /workflow/resume` with `{ "graph_id": "g_...", "checkpoint": "optional_label" }`
- `GET /workflow/checkpoints/<graph_id>`
- `POST /goal/run` with `{ "code": "...", "filename": "inline.nd", "goal": "optional_name" }`
- `POST /goal/plan` with `{ "code": "...", "filename": "inline.nd", "goal": "optional_name" }`
- `POST /goal/resume` with `{ "graph_id": "g_...", "checkpoint": "optional_label" }`
  - `GET /sessions` for active session metadata
  - `POST /snapshot` -> `{ "snapshot": "id" }`
  - `POST /restore` -> `{ "session": "id" }`
  - `GET /snapshots` list stored snapshots
  - `DELETE /snapshot/<id>` delete a snapshot
- Workflow CLI: `nodus workflow run script.nd`, `nodus workflow plan script.nd`, `nodus workflow resume <graph_id> [--checkpoint <label>]`, `nodus workflow checkpoints <graph_id>` (the hyphenated forms `workflow-run`, `workflow-plan`, `workflow-resume`, `workflow-checkpoints` are hidden aliases)
- Goal CLI: `nodus goal-run script.nd [--goal <name>]`, `nodus goal-plan script.nd [--goal <name>]`, `nodus goal-resume <graph_id> [--checkpoint <label>]`
- Agent/tool/memory CLI, clients of a running `nodus serve` (`--host`, `--port`,
  `--auth-token`, as for `nodus snapshot`; #1141). Each acts on the server's store
  and registries, which last as long as the server does. With `--session <id>` it acts
  in that session instead of the server's shared memory (#1210):
- `nodus tool-call <tool> --json <payload>`
- `nodus agent-call <agent> --json <payload>`
- `nodus memory-get <key>`
- `nodus memory-put <key> --json <value>`
- `nodus memory-delete <key>`
- `nodus memory-keys`
- Project inspection: `nodus status` — prints the project root, entry file, and working directory that `nodus run` would use from the current directory; prints `No project found in current directory` when no `nodus.toml` is reachable; always exits 0.
- Debugger: `nodus debug script.nd`
  - Commands: `break <line>`, `step`, `next`, `continue`, `locals`, `stack`, `quit`
  - Breakpoints pause on source lines using compiler-provided location metadata
  - `step` pauses after the next instruction
  - `next` steps over function calls and pauses when control returns to the current frame
  - `locals` shows current frame locals, or top-level globals when paused in main
  - `stack` shows the current call stack with line information
- AST inspection: `nodus ast script.nd` (parse only, no execution)
  - `--compact` prints a denser tree for large files.
- Bytecode disassembly: `nodus dis script.nd` (compile only, no execution)
  - `--loc` includes source locations when available.
- Run mode flags: `--strict` (disables project auto-discovery; requires an explicit file path — exits non-zero with an error if no file argument is provided), `--trace-imports` (prints one `[import] Resolved "path" -> /abs/path` line to stderr per resolved import; failed imports print `[import] Failed "path" -- <reason>`)
- Debug flags: `--dump-bytecode`, `--trace`
- Trace controls: `--trace-no-loc`, `--trace-filter <text>`, `--trace-limit <n>`
- Scheduler tracing: `--trace-scheduler`
- Runtime event tracing: `--trace-events`, `--trace-json`, `--trace-file <path>`
- Formatting: `nodus fmt script.nd` (see `FORMAT.md` for rules)

## Exception Handling
Stability: see [the stability index](../governance/LANGUAGE_STABILITY_INDEX.md), rows "`try / catch / finally`", "`throw expr`".

`try/catch/finally` provides structured error handling.

```nd
try {
    risky()
} catch err {
    print(err.message)
} finally {
    print("always runs")
}
```

### Exit paths

All five exit paths are handled correctly:

1. **Normal (no exception):** try body completes, finally (if present) runs, execution continues after.
2. **Caught exception:** exception raised in try, catch binds `err`, catch block runs, finally runs.
3. **Uncaught exception:** exception raised in try with no matching handler, finally runs, exception propagates.
4. **`return` inside try:** finally runs before the function returns; the return value is preserved.
5. **`return` inside catch:** finally runs before the function returns; the return value is preserved.

### The error object

Inside a `catch` block, the caught error record has these fields:

| Field | Type | Description |
|-------|------|-------------|
| `err.message` | string | Human-readable error description (always present). |
| `err.kind` | string | Error category. VM kinds: `"type"`, `"key"`, `"index"`, `"name"`, `"call"`, `"runtime"`, `"math"` (e.g. `1i / 0i`), `"value"`, `"sandbox"`, `"thrown"`; from the scheduler, `"timeout"`, `"deadlock"` and `"cancelled"` (`wait` on a cancelled task); from the loader, `"import"` (e.g. a circular import) and `"compile"`; `"circuit_open"` from `std:circuit_breaker`. Stdlib kinds (v3.0): `"io_error"`, `"parse_error"`, `"type_error"`, `"value_error"`, `"math_error"`, `"path_error"`, `"internal_error"`. Workflow and goal failures use `"workflow_error"` / `"goal_error"`. |
| `err.payload` | any | The original thrown value for a structured throw (record, list, map); `nil` for runtime errors and for a thrown string, int, float or bool. **Always present** (never absent). |
| `err.path` | string | Source file path where the error occurred; empty string if unavailable. |
| `err.line` | int | Source line number; `0` if unavailable. |
| `err.column` | int | Source column number; `0` if unavailable. |
| `err.stack` | list | Stack trace as a list of strings (one entry per frame). |

All explicit `throw` statements set `err.kind = "thrown"`, regardless of value type,
with one exception: throwing the error a `catch` handed you (`catch e { throw e }`)
raises that error again, with its own kind, message, payload, line and stack, as the
record holds them when it is thrown. `try`/`finally` without `catch` re-raises the
same way. Through 6.1.0 a re-throw became a new `"thrown"` error at the `throw` line,
with the caught record as its payload (#1109). A copy of the record (`copy(e)`) is an
ordinary value and is thrown as one.
The difference is in `err.payload`:
- String throw (`throw "msg"`): `err.message` contains the string; `err.payload` is `nil`.
- Int, float or bool throw (`throw 5i`): `err.message` is its string form (`"5"`); `err.payload` is `nil`.
- Structured throw (`throw record { ... }`, a list or a map): `err.message` is the value's string form; `err.payload` contains the original value.

**Stdlib-returned vs VM-thrown err records.** The table above describes err records
caught inside a `try/catch` block (VM-thrown errors). Stdlib functions like
`json.parse`, `math.sqrt`, and `fs.read` can also *return* err records as values
rather than throwing them — these can be inspected without `try/catch`. Returned err
records have the same `kind`, `message`, and `payload` fields and are always reliable.
The `path`, `line`, `column`, and `stack` fields are also present on returned err
records, but they may point to stdlib internals rather than the user call site. Use
`err.kind` and `err.message` as the primary error-handling signal; treat `path`/`line`
on returned err records as best-effort diagnostic information.

```nd
try {
    throw record { code: 404, reason: "not found" }
} catch err {
    print(err.kind)        // "thrown"
    print(err.payload.code)  // 404
}
```

### `finally` without `catch`

`try { ... } finally { ... }` is valid: the `finally` block runs, and an error
from the `try` block continues to propagate after it. A `try` needs at least one
of `catch` and `finally`.

## Errors
- Lex errors (unexpected characters, malformed string escapes): `LangSyntaxError` with line/col, raised directly from the lexer.
- Parse errors: `LangSyntaxError` with line/col.
- Runtime errors: `LangRuntimeError` with kind + line/col + stack trace.
- `try/catch/finally` can intercept runtime errors; the caught error record exposes `message`, `kind`, `payload`, `path`, `line`, `column`, and `stack` fields.

## Stack Traces
Runtime errors include a compact stack trace with function name, file path, line, and column:

```
Index error at examples/data.nd:42:9: List index out of range: 9
Stack trace:
  at process_data (examples/data.nd:42:9)
  called from main (scripts/run.nd:10:5)
```

## Bytecode Dump
Use `--dump-bytecode` to print the compiled bytecode before execution:

```
nodus run script.nd --dump-bytecode
```

## Trace Mode
Use `--trace` to print each executed instruction:

```
nodus run script.nd --trace
```
