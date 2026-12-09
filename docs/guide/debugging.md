# Debugging

Nodus provides several tools for finding and fixing problems. This guide
covers each one, what it tells you, and when to reach for it.

---

## 1. Error messages

When a script fails at runtime, Nodus prints the error to stderr before
exiting with code 1. The format is:

```
<kind> error at <file>:<line>:<col>: <message>
Stack trace:
  at <function> (<file>:<line>:<col>)
  called from <function> (<file>:<line>:<col>)
  ...
```

Example:

```nd
// runtime_err.nd
let x = 42
print(x)
let m = {}
print(m["missing"])
```

```
$ nodus run runtime_err.nd
42.0
Key error at /abs/path/runtime_err.nd:5:9: Missing map key: "missing"
Stack trace:
  at <main> (/abs/path/runtime_err.nd:5:9)
```

The output before the error (`42.0`) is printed — Nodus runs until the error
fires, not before. The exit code is 1. The `// runtime_err.nd` comment is
line 1, so the failing index is on line 5. Stack-trace paths are absolute.

**Error kinds and what they mean:**

| Kind | What triggers it |
|------|-----------------|
| `Syntax error` | Invalid syntax — caught before execution |
| `Name error` | Undefined variable or function |
| `Type error` | Wrong type for an operation |
| `Key error` | Missing map key or record field |
| `Index error` | List index out of range |
| `Call error` | Wrong argument count, or calling a non-function |
| `Math error` | Division or modulo by zero |
| `Runtime error` | VM failures with no more specific kind, e.g. `send on closed channel` |
| `Sandbox error` | Step limit, time limit, stdout limit, path restriction |
| `Import error` | Module not found or circular import |

---

## 2. Stack traces inside scripts

When you catch an error with `try/catch`, `err.stack` is a list of strings
with the same content as the printed stack trace. Use it to pinpoint where an
error originated across multiple call levels:

```nd
// err_fields.nd
fn outer() {
    inner()
}

fn inner() {
    let m = {}
    m["missing"]
}

try {
    outer()
} catch err {
    print(err.kind)
    print(err.message)
    print(err.line)
    print(err.stack[0])
    print(err.stack[1])
}
```

```
key
Missing map key: "missing"
8
at inner (/abs/path/err_fields.nd:8:7)
called from outer (/abs/path/err_fields.nd:3:5)
```

`err.line`, `err.column`, `err.path`, and `err.stack` are always present on
caught errors. See
[error-handling.md §2](error-handling.md#2-try--catch--finally) for the full
field reference.

---

## 3. nodus check — syntax validation

`nodus check` parses and validates a script (or project) without executing it:

```
$ nodus check main.nd
main.nd: OK
```

On a syntax error, it prints the location and exits 1:

```
$ nodus check bad.nd
Syntax error at /abs/path/bad.nd:2:9: Unexpected '@' in expression
```

**`nodus check` does not run the script.** It catches syntax errors, import
resolution failures, violations of type annotations you wrote, and workflow
structure errors (`nodus check --help` lists them). It does not detect:
- References to a name defined nowhere — it could be a host-registered
  function. A file that declares its host surface with `extern` gets strict
  name resolution (see `nodus check --help`).
- Type errors in unannotated code (`1 + "a"`)
- Missing map keys

This means a script can pass `nodus check` and still fail at runtime. Use
`nodus check` to catch typos and malformed syntax in CI; rely on `nodus run`
to catch logic errors.

### Checking an entire project

`nodus check` with no argument checks the project in the current directory
(requires a `nodus.toml`). With a directory argument it checks that project.
The directory must hold the `nodus.toml`; a subdirectory such as `src/` is
refused with `No Nodus project in 'src/': no nodus.toml`:

```
$ nodus check myproject/
```

---

## 4. Print-based debugging

`print()` is the fastest debugging tool for most problems. Use `str()` and
`type()` to inspect values:

```nd
fn process(items) {
    let i = 0
    let total = 0
    while (i < len(items)) {
        print("item " + str(i) + ": " + str(items[i]) + " (" + type(items[i]) + ")")
        total = total + items[i]
        i = i + 1
    }
    return total
}
```

Called as `process([10, 20, 30, 40])`:

```
item 0.0: 10.0 (float)
item 1.0: 20.0 (float)
item 2.0: 30.0 (float)
item 3.0: 40.0 (float)
```

`type()` returns one of: `"string"`, `"float"`, `"int"`, `"bool"`, `"nil"`,
`"list"`, `"map"`, `"record"`, `"function"`, `"error"`, `"coroutine"`,
`"channel"`, `"task"`, `"graph"`, `"bytes"` — or `"unknown"` for anything
else, such as a module or a stdlib function (`type(math.sqrt)`).

For map inspection, `keys(m)` and `values(m)` let you dump the structure of
an unknown map without accessing specific fields.

---

## 5. --trace — VM instruction trace

`--trace` prints every VM instruction to stderr as it executes. Use it to
understand evaluation order, see which branch runs, or confirm a function
is being called:

For the `script.nd` shown in §6:

```
$ nodus run script.nd --trace
[trace] JUMP            line ?  target=6
[trace] PUSH_CONST      line 4  val=3.0
[trace] PUSH_CONST      line 4  val=4.0
[trace] CALL            line 4  fn=add
[trace] ENTER           line 1
[trace] LOAD_LOCAL_IDX  line 2
[trace] LOAD_LOCAL_IDX  line 2
[trace] ADD             line 2
[trace] RETURN          line 2
[trace] STORE           line 4  name=x
[trace] LOAD            line 5  name=x
[trace] CALL            line 5  fn=print
7.0
[trace] POP             line 5
[trace] HALT            line ?
```

`--trace` is high-volume on any non-trivial script. Use the filtering flags:

| Flag | Effect |
|------|--------|
| `--trace-filter STR` | Only show trace lines containing `STR` |
| `--trace-limit N` | Stop tracing after `N` instructions |
| `--trace-no-loc` | Omit line annotations from each trace line |

```
$ nodus run script.nd --trace --trace-filter CALL
[trace] CALL            line 4  fn=add
[trace] CALL            line 5  fn=print
7.0
```

```
$ nodus run script.nd --trace --trace-limit 5
[trace] JUMP            line ?  target=6
[trace] PUSH_CONST      line 4  val=3.0
[trace] PUSH_CONST      line 4  val=4.0
[trace] CALL            line 4  fn=add
[trace] ENTER           line 1
7.0
```

`--trace-imports` is a separate flag that shows import resolution at startup
time — it is not part of the instruction trace:

```
$ nodus run main.nd --trace-imports
[import] Resolved "./utils" -> /path/to/utils.nd
[import] Cache hit "/path/to/utils.nd"
```

Once the on-disk bytecode cache is warm the paths come from the cached unit
rather than the resolver, and the line says so:

```
$ nodus run main.nd --trace-imports
[import] Resolved (from bytecode cache) "./utils" -> /path/to/utils.nd
```

Either way the whole graph is reported, transitive imports included. Through
v4.1.1 the flag printed **nothing at all** on a warm cache — it fired only on
the first run after `rm -rf .nodus`, which is the run you are least likely to
be debugging ([issue 348](https://github.com/Masterplanner25/Nodus/issues/348)).

---

## 6. --dump-bytecode and nodus dis

`--dump-bytecode` prints the compiled bytecode before executing. `nodus dis`
does the same without executing:

```
$ cat script.nd
fn add(a, b) {
    return a + b
}
let x = add(3, 4)
print(x)
$ nodus dis script.nd --loc
Program init:
  0: JUMP 6
Function add:
  1: ENTER 2 ('a', 'b')  [1:1]
  2: LOAD_LOCAL_IDX 0  [2:12]
  3: LOAD_LOCAL_IDX 1  [2:16]
  4: ADD  [2:16]
  5: RETURN  [2:16]
Function main:
  6: PUSH_CONST 3.0  [4:13]
  7: PUSH_CONST 4.0  [4:16]
  8: CALL add 2  [4:9]
  9: STORE x  [4:9]
  10: LOAD x  [5:7]
  11: CALL print 1  [5:1]
  12: POP  [5:1]
  13: HALT  [script.nd]
```

`--loc` adds `[line:col]` annotations. Without it, only instruction indices
and operands are printed. The index is the instruction's position in the whole
program, which is what a jump operand names: `JUMP 6` goes to line `6:`.
Through 6.1.0 the listing printed every header first, numbered each section
from 0, and printed locations even without `--loc`
([#1083](https://github.com/Masterplanner25/Nodus/issues/1083)).

`nodus dis` is useful for confirming the optimizer did what you expected,
checking function boundaries, and understanding why a value is on the stack
in an unexpected order. It shows the optimized program, the one `nodus run`
executes. `nodus run --no-opt --dump-bytecode` shows the compiler's output
before optimization. A run under the debugger is never optimized.

---

## 7. --step-limit for infinite loop diagnosis

If a script hangs, use `--step-limit` to cut it short and see where it was:

```
$ nodus run loop.nd --step-limit 1000
Sandbox error at /abs/path/loop.nd: Execution step limit exceeded
```

The error message does not include the instruction pointer, but the `--trace`
flag combined with `--step-limit` shows the last instructions before the
limit fired:

```
$ nodus run loop.nd --trace --trace-limit 20 --step-limit 20
[trace] LOAD            line 2  name=i
[trace] PUSH_CONST      line 2  val=1.0
[trace] ADD             line 2
[trace] STORE           line 2  name=i
[trace] JUMP            line 2  target=...
...
Sandbox error at /abs/path/loop.nd: Execution step limit exceeded
```

---

## 8. Interactive debugger

`nodus debug` starts an interactive session paused before the program's first
instruction. Its imports are loaded first, so an imported module's top-level code
(a `print` in it, for example) has already run at that point:

```
$ nodus debug script.nd
```

Supported commands at the debug prompt:

| Command | Effect |
|---------|--------|
| `step` | Execute one instruction |
| `next` | Step over — execute until next source line |
| `out` / `stepout` | Step out of the current function |
| `continue` / `run` | Run until next breakpoint or end |
| `break <line>` | Set breakpoint at line in current file |
| `break <file>:<line>` | Set breakpoint in a specific file |
| `print <variable>` | Print a variable's current value |
| `locals` | Print all locals in the current frame |
| `stack` | Print the current call stack |
| `quit` | Exit the debugger |

For IDE integration via the Debug Adapter Protocol, use `nodus dap`. See
[docs/tooling/DEBUGGING.md](../tooling/DEBUGGING.md) for DAP configuration.

---

## 9. Common diagnostic patterns

### The behaviour contradicts the code you are reading

Before debugging anything else, check *which* Nodus is running. An installed
`nodus-lang` in a virtualenv can shadow a newer working copy, and nothing in
normal output says which tree was loaded — so a fix you just made appears to
have no effect, or a bug you already fixed appears to come back.

`nodus doctor` answers it directly:

```
$ nodus doctor
[  ok  ] nodus package: 6.1.0 from source checkout at /path/to/src/nodus
[  ok  ] version sync: installed nodus-lang==6.1.0 matches the imported module
[  ok  ] interpreter: CPython 3.11.9 at /path/to/.venv/bin/python
[  ok  ] optional extras: nodus-retry is installed (@retry uses the durable effect store)
[  ok  ] project: no nodus.toml in /path/to/project (running in script mode)
[  ok  ] workflow store: 41 recorded run(s) under /path/to/project/.nodus/workflow_framework/runs

No problems found.
```

A mismatch is reported as a failure and the command exits 1:

```
[ FAIL ] version sync: imported module is 6.1.0 but installed nodus-lang is 6.0.2
```

Other checks worth knowing:

- **optional extras** — `@retry` falls back to an in-memory effect store when
  `nodus-lang[retry]` is absent, which is why a suite can pass locally and fail
  on a clean machine.
- **workflow store** — warns past ~500 accumulated runs, because listing them
  scans every record. `nodus workflow cleanup` prunes.

`nodus doctor --json` emits the same report for scripting. The command performs
no writes: it will not create `.nodus/`, touch the bytecode cache, or migrate
anything, so it is safe to run against an installation you suspect is broken.

### "import statements must be at the top level"

Imports must be at the file's top level. An import inside a function or block
is a syntax error, reported before anything runs:

```nd
// WRONG
fn do_work() {
    import "./helpers" as h   // Syntax error at <file>:3:5
    return h.ping()
}
```

```
Syntax error at /abs/path/do_work.nd:3:5: import statements must be at the top level of a module; move this import to the top of the file
```

Older versions accepted this and left `h` undefined at call time. Fix: move
the import to the top of the file. See
[modules-and-imports.md §6](modules-and-imports.md#6-constraints).

### A caught error's `payload` is `nil`

`err.payload` is always present. It holds the thrown value only when you
`throw` a non-string value (a record or list). On runtime errors and string
throws it is `nil`, so check `err.payload != nil` before reading fields from
it. (`has_key` does not work here: `err` is a record, and `has_key` takes a
map.)

### Stack overflow error

Infinite recursion produces a stack trace capped at the innermost 20 frames,
followed by a count of the rest:

```
Sandbox error at /abs/path/deep.nd:1:24: Call stack overflow
Stack trace:
  at recurse (/abs/path/deep.nd:1:24)
  called from recurse (/abs/path/deep.nd:1:24)
  called from recurse (/abs/path/deep.nd:1:24)
  ... (9981 more frames)
```

(20 frame lines are printed; three are shown here.)

The call site in the trace is where the recursive call was made, not the
top of the function. The final count confirms unbounded recursion vs. expected
deep nesting — 9,981 elided frames is a runaway, 12 is not.

> **Through v4.1.1 this trace was not truncated** on the `nodus run` path — it
> printed one line per frame for all 10,000 frames, about **1.5 MB** of stderr
> ([#49](https://github.com/Masterplanner25/Nodus/issues/49)). Your terminal
> truncated it; Nodus did not. On 4.1.1 or earlier, redirect it with
> `nodus run deep.nd 2> trace.txt` and read the head of the file.
>
> With the default 200 ms deadline a slow machine can report
> `Execution timed out` instead, because the run dies before recursion reaches
> the stack limit. Pass `--time-limit 30` (seconds) to see the actual overflow.
>
> **The error payload is deliberately not capped** — only the rendered text is.
> `result["errors"][0]["stack"]` from `NodusRuntime` carries every frame, so you
> can slice it your own way before logging:
>
> ```python
> stack = result["errors"][0]["stack"]
> print("\n".join(stack[:20]), f"\n... ({len(stack) - 20} more frames)")
> ```
>
> Setting `max_frames` on the runtime bounds recursion depth, and therefore the
> trace: `NodusRuntime(max_frames=200)` yields 201 entries instead of 10,001.

---

## 10. See also

- [error-handling.md](error-handling.md) — `err.kind` reference, `try/catch`, throw patterns
- [modules-and-imports.md §6](modules-and-imports.md#6-constraints) — import placement constraints and their error messages
- [DEBUGGING.md](../tooling/DEBUGGING.md) — interactive debugger and DAP reference
- [REPL.md](../tooling/REPL.md) — REPL inspection commands (`:ast`, `:dis`, `:type`, `:modules`)

---

<!--
Revised 2026-11-11 for #921: an error raised by a call, and a "called from" frame,
now report the start of the callee rather than the last argument (or the `(`).
§2's "called from outer" 2:10 -> 2:5 and the stack-overflow trace's deep.nd 1:36
-> 1:24 (`fn recurse(n) { return recurse(n + 1) }`), each re-run on main and
with the fix.

TESTED COMMANDS (originally run against nodus-lang v2.1.1; reviewed for v3.0):

01: nodus check hello.nd                 → "OK"
02: nodus check syntax_err.nd            → "Syntax error at <abs>/syntax_err.nd:2:9: Unexpected character '@'"  exit 1
03: nodus check runtime_err.nd           → "OK" (confirms parse-only)
04: nodus run runtime_err.nd             → "Key error at ...:4:9: Missing map key: "missing"", stack trace, exit 1
05: nodus run trace_demo.nd --trace      → [trace] lines, output at end
06: nodus run trace_demo.nd --trace --trace-filter CALL    → 2 CALL lines
07: nodus run trace_demo.nd --trace --trace-limit 5        → 5 trace lines
08: nodus run trace_demo.nd --dump-bytecode                → bytecode + output
09: nodus dis trace_demo.nd --loc        → bytecode with [line:col] annotations
10: nodus run step_limit.nd --step-limit 100  → "Execution step limit exceeded", exit 1
11: nodus run deep_stack.nd              → "Call stack overflow", full stack trace, exit 1
12: nodus run import_trace.nd --trace-imports → "[import] Resolved ..." line
13: nodus run err_fields.nd              → err.line=7, err.stack[0] shows at inner, err.stack[1] shows called from outer
14: nodus run print_debug.nd             → per-item debug output with type annotations
15: nodus doctor                         → six checks, "No problems found.", exit 0
    (run 2026-08-22 against v5.1.0 dev source; paths in §9 are generalized from
     the real output, which printed Windows paths under C:\dev\Coding Language)
16: nodus doctor --json                  → {"ok": true, "checks": [...]}, exit 0

BEHAVIORAL FINDINGS:
F32: `nodus debug --help` outputs "File not found: --help" instead of help text.
     BUG-001/002 fixed --help for check/ast/dis in v2.1.0; debug was missed.
     Filed as BUG-047 (#48). RESOLVED in v3.0.

F33: RESOLVED 2026-08-14 (#49) — for real this time. The earlier "RESOLVED in
     v3.0" note was wrong and the issue was reopened on 2026-08-05.
     Why it looked fixed the first time: the 20-frame cap existed in only ONE of
     two stack-trace formatters. diagnostics.py had it; errors.py joined every
     frame, and that is the path `nodus run` uses. Measured on 4.1.1: 10,003
     lines / 1,500,317 bytes of stderr, LARGER than the ~800 KB originally
     reported because stack entries now carry absolute paths (#342).
     Both formatters now call diagnostics.format_stack_section. The same program
     produces 23 lines / 3,195 bytes.
     When re-verifying, pass --time-limit 30: at the default 200 ms deadline the
     run dies with "Execution timed out" before recursion reaches the stack
     limit, which makes the bug look absent whether or not it is.
     The error PAYLOAD stays uncapped by design — result["errors"][0]["stack"]
     carries every frame. Only rendering is capped.

F34: The §6 `nodus dis` output has the shape only the optimizer produces:
     `add` ends at its RETURN, with no trailing `PUSH_CONST None; RETURN`.
     It was most likely captured before v1.0. From v1.0 until #964 nothing ran
     the optimizer, so the real output carried that pair and the block was
     wrong. Re-run
     2026-11-21 with the optimizer reconnected, against the script now shown:
     verbatim. `JUMP 8` (the old block said 10) and the call columns differ
     from the original capture.

F27: FIXED — filed as #348, closed 2026-08-15. --trace-imports used to emit
     nothing once the on-disk bytecode cache was warm. Re-verified 2026-11-11: a
     warm second run prints `[import] Resolved (from bytecode cache) ...`. Not the same as #51 (closed/completed),
     which was the in-memory cache within a single run. See the
     modules-and-imports.md findings block for the mechanism.

RE-VERIFIED 2026-12-02 against nodus-lang 6.1.0 (main, dev source). Every
command and block re-run; changes made:
F35: §1/§2 outputs were computed as if the `// file.nd` comment line were not
     in the block. With it, the errors are at 5:9 and 8:7 / 3:5. Stack-trace
     entries are absolute paths. stdout (`42.0`) comes before the error.
F36: --trace output: the callee prologue is one ENTER now, not
     FRAME_SIZE + STORE_ARG x2 (those appear only with --no-opt). The program
     starts with `JUMP ... target=6`.
F37: `type()` returns "float", never "number"; the full set (vm.builtin_type)
     also has coroutine, channel, task, graph, bytes.
F38: an import inside a function is a syntax error, not a silent unbound
     alias. §9's "Undefined variable" section described older behaviour.
F39: `err.payload` is always present (nil for runtime errors and string
     throws). `has_key(err, "payload")` is a Type error (has_key takes a map).
F40: `nodus check src/` (a subdirectory with no nodus.toml) is refused:
     "No Nodus project in 'src/': no nodus.toml". `nodus check` also catches
     type-annotation violations and workflow structure; it is not parse-only.
F41: Division by zero is "Math error", not "Runtime error".
F42: deep recursion now reaches "Call stack overflow" inside the default
     200 ms deadline on this machine (3 of 3 runs, also with --no-compile).
     The timed-out note is kept as a possibility on slower machines.
F43: REPL has no `:trace` command.
F44: `--trace-imports` on a cold first run also prints
     `[import] Cache hit "<path>"` after the Resolved line.
F45: `@` is now a token, so the §3 syntax error reads
     "Unexpected '@' in expression"; "Unexpected character" is still the
     message for `$` or a backtick.
-->
