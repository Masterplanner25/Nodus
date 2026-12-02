# Language Vision

**Last reviewed:** 2026-11-11, against 5.15.1 (bootstrapping section). Direction, not a record of the
tree — read it for where the language is going and `LANGUAGE_SPEC.md` for where
it is.

## Overview

Nodus is a small, high-level scripting language built around a bytecode compiler and stack-based virtual machine. It is designed for automation and orchestration: readable scripts, predictable execution, and a runtime that can schedule work, track events, and integrate with tools.

The language favors a compact core with extensible runtime services (tools, agents, memory, task graphs) rather than a large surface area of syntax.

---

# Core Purpose

Nodus exists to provide:

- A lightweight scripting environment
- Readable and predictable control flow
- A compact execution runtime
- A practical orchestration layer (task graphs, workflows, events)

---

# Design Philosophy

### 1. Simplicity
Keep the core language small and learnable. Add power through libraries and runtime services rather than syntax bloat.

### 2. Explicit Control Flow
Control flow should be obvious. No hidden magic, no implicit behavior.

### 3. Small Core Language
The core stays compact. Features that can be libraries should be libraries.

### 4. Extensible Runtime
The runtime should allow new capabilities through:
- Bytecode instruction extensions
- Built-in functions and stdlib
- External tool adapters and event sinks

### 5. Predictable Behavior
Evaluation and scoping rules should be consistent. Errors should be explainable and localized.

### 6. Orchestration Composes; Capabilities Don't

Capabilities (HTTP, subprocess, file I/O, hashing, datetime) provide
narrow, focused operations. Orchestration concerns (retry, backoff,
parallelism, sequencing, error recovery, rate limiting, circuit breaking)
compose those operations through workflow primitives.

Nodus orchestrates retries via workflows; it doesn't bake them into every
call. This principle extends to all orchestration concerns: per-call
retry options, built-in backoff schedules, automatic fallback chains, and
rate-limiting decorators all belong to workflow code, not to the
capability's option surface.

The language's job is to make composition expressive. The capabilities'
job is to do one thing well.

---

# Language Architecture

Source Code
-> Tokenizer / Lexer
-> Parser
-> AST
-> Bytecode Compiler
-> Bytecode Optimizer (default since 5.17.0; `--no-opt`)
-> Stack-based VM, which runs eligible functions compiled to Python
   (default since 5.19.0; `--no-compile`)

---

# Current Capabilities

- Integers and floats as distinct types (`int` and `float`); integer arithmetic is exact
- Booleans, strings, nil
- Lists, maps, and records (map/record literal disambiguation shipped in v3.0)
- Error records as the standard error pattern (err records with `kind`, `message`, location fields)
- Functions, closures, and recursion
- If/else, while, for, for item in list
- Imports/exports with namespaced imports
- Deterministic formatter and static validation
- REPL and CLI tooling
- Coroutines, scheduler, and channels
- Task graph runtime with persistence and resume
- Workflows and goals (compiled to task graphs)
- Runtime events and trace tooling

---

# Near-Term Direction

All v1.0 near-term goals are complete as of v2.1.0:
- Runtime module objects and per-module bytecode caching ✅
- Stable bytecode versioning (`BYTECODE_VERSION` 4 at the time; 5 since 5.17.0, #969) ✅
- Stable embedding API (`NodusRuntime` in `nodus.__all__`) ✅
- Debugger (DAP), profiler, and LSP tooling ✅
- Package management (`nodus install`, `nodus publish`, registry auth) ✅
- Stability policy published (`docs/governance/STABILITY.md`) ✅

## Since 4.1

The current release is on PyPI (`pip install nodus-lang`; `nodus --version`
prints yours). `CHANGELOG.md` is the full record, and
`docs/migration/what-can-stop-working.md` lists each change since 5.0.0 that
can break a working setup. In outline:

- **5.0.0** made embedded runtimes deny subprocess, network and environment
  access unless granted.
- **5.x** added durable workflow state (a SQLite store, park and resume,
  `durable_spawn`), `goal ... over ...` with a budget and stopping condition,
  timers a program drives itself (`std:loop`, `sleep_until`), a bytecode
  optimizer, and compile-to-Python, on by default from 5.19.0. `let` became
  lexical in 5.17.0.
- **6.0.0** turned seven behaviours that warned through 5.x into errors and
  removed four deprecated surfaces, with no new features
  (`docs/migration/v6.0-staged-flips.md`).

## 4.x release history

Shipped on PyPI; v4.1.1 on 2026-08-05.

v4.0 cycle highlights:
- v4.0.0: AI-native stdlib (std:tool, std:identity, std:effects, std:sys, std:memory, std:retry, std:circuit_breaker), HandlerContract infrastructure, full ecosystem of 35 companion packages
- v4.0.1: NodusRuntime sandbox defaults hardened (SCHED-001 fixed, timeout_ms → None, allowed_paths → CWD), httpx optional, integer division returns int, div/zero raises error, compound assignment operators, multiline expressions, @annotation syntax
- v4.0.2: Bug fixes for @exactly_once, allowed_commands, @retry, event_sinks, trailing commas
- v4.0.3: All 18 Sentinel evaluation bugs fixed; stdlib contract test suite added
- v4.0.4: session_id propagation fix (#254), retry error trace suppression on eventual success (#255)
- v4.0.5: spawn/coroutine/channel and workflow/goal promoted to Mostly Stable; yield promoted to Stable; nodus-vscode v0.1.0, nodus-jupyter v0.1.0, nodus-mcp-server, nodus-adapter-base published
- v4.0.6: @retry annotation no-op fixed (COMPILER-001, #267), spurious "spawned task never executed" warning fixed (WARN-001, #268), `nodus serve`/`worker --help` print usage
- v4.0.7: cross-process workflow resume re-binds module imports (REHYDRATE-001, #285)
- v4.0.8: stdlib async wrappers (`http.get_async`, `subprocess.run_async`) overlap concurrently instead of falling back to sync (ASYNC-MOD-001, #105)

v4.1 cycle highlights:
- v4.1.0: `match` expression for value dispatch (#308) and `break`/`continue` loop control (#309) — the first new language syntax since v4.0; async agent calls (#294); workflow resume fixes (#322, #328)
- v4.1.1: closures passed to a module function inside a list, map, or record now run against the caller's bytecode instead of the module's (ASYNC-MOD-003, #339). This affected every `.nd` library taking callbacks in a container, not just the stdlib; `std:async.parallel`/`series` work as a result

Previous: v3.0.2 (shipped 2026-05-25; eval score 7.57/10).

## Library ecosystem

The roadmap for Tier 2 infrastructure libraries and Tier 3 agent runtime
libraries is in `docs/governance/LIBRARY_ECOSYSTEM.md`, which describes the
three-tier architecture. (This section was "v5.0 (planned)" until 5.0.0
shipped on 2026-08-17; milestones are no longer used, and open work is
tracked as issues.)

## Bootstrapping

Nodus compiles itself in itself. `examples/selfhost/` holds a lexer, parser,
compiler (with the workflow, goal and annotation lowerings) and optimizer
written in Nodus, 4,817 lines. They compile themselves to the bytecode the
Python pipeline produces, positions included, and the `selfhost_check` tool
compares the two on every tracked `.nd` file.

The goal shapes design, and that part has teeth. A feature that would stop
Nodus compiling itself, or that would need a separate "systems" subset to work
around, is treated as a signal that the abstraction level is wrong.

**Decided 2026-11-29, with the measurement below:**

- **The Python compiler stays the default.** The self-hosted pipeline is a
  proof and a check: it shows the language can express its own compiler, and
  `selfhost_check` holds it to the Python pipeline's output. It is not shipped
  as the compiler `nodus run` uses, because it costs about 10× the time.
- **The VM stays in the host.** Bootstrapping is the compiler pipeline: lexer,
  parser, lowering, bytecode generation and optimization. VM evaluation
  written in Nodus would run on the Python VM, one interpreter inside another,
  and no compiler-side work removes that cost. This section used to list "VM
  evaluation" among the parts to be rewritten in Nodus; it no longer does.

**Throughput no longer blocks it** ([#173](https://github.com/Masterplanner25/Nodus/issues/173),
closed 2026-11-29). The pipeline compiling its own four files, measured
2026-11-29 in one window, best of two, 26.15M instructions in every run:

| | Time |
|---|---:|
| CPython 3.11, compile-to-Python on (the default) | **7.7 s** |
| CPython 3.11, interpreted | 20.8 s |
| PyPy 7.3 (3.11), interpreted | 8.5 s |
| PyPy 7.3 (3.11), compile-to-Python on | 11.7 s |
| The Python frontend, compiler and optimizer | 0.81 s |

That is about 10× the Python pipeline, roughly 1.6 ms per line. Re-derive these
figures rather than quoting them; `examples/selfhost/README.md` has the
history.

The rest of this section is the throughput record that led there.

- **Throughput (the record).** Self-hosting means the compiler compiling itself, and the
  pipeline was then ~2,300 lines of lexer/parser/AST plus ~1,900 lines of
  compiler (today `examples/selfhost/` holds 4,817 lines, optimizer included).
  Measured 2026-11-11 on CPython 3.11 and PyPy 7.3 (3.11), best of three, with
  instruction counts from the VM's own counter:

  | workload | CPython | PyPy | ratio |
  |---|---:|---:|---:|
  | hot arithmetic loop (1M iterations, 17M instructions) | ~1.4M/s | ~23M/s | **~16×** |
  | `expr_compiler.nd`, 1,600 expressions (13M instructions) | ~0.7M/s | ~11M/s | **~16×** |
  | `expr_compiler.nd`, 25 expressions (0.2M instructions) | ~0.5M/s | ~0.6M/s | ~1.2× |

  **Do not quote these; re-derive them** with `python -m tools.benchmark_runtime`,
  under both interpreters. Every earlier figure in this section went stale, in
  both directions, and the history is on
  [#173](https://github.com/Masterplanner25/Nodus/issues/173).

  **Nodus runs on PyPy unmodified**, and on a long run it is worth ~16× on the
  compiler workload as well as the hot loop. This section used to say only ~4–5×
  on the compiler workload. That figure was measured while a PyPy-only
  regression was live: the VM had crossed PyPy's 80-instance-attribute cliff,
  costing ~9× for three releases
  ([#702](https://github.com/Masterplanner25/Nodus/issues/702)).
  `tests/test_vm_attribute_budget.py` now holds the line.

  What PyPy does not help is a *short* run. Its JIT needs a few million
  instructions to pay off, and importing Nodus's own modules makes `nodus run`
  start ~1.6× slower than on CPython. So the shape that fits is CPython for the
  CLI and PyPy for long runs, which is exactly what a compiler compiling itself
  is. The PyPy-only failures found so far are all fixed:
  - a cursor the SQLite workflow store left for CPython's refcounting to close
    ([#516](https://github.com/Masterplanner25/Nodus/issues/516));
  - a file handle held open in a test
    ([#701](https://github.com/Masterplanner25/Nodus/issues/701));
  - an order-sensitive resume refusal
    ([#704](https://github.com/Masterplanner25/Nodus/issues/704)).

  No open issue tracks a PyPy failure. Since #947 the whole suite runs under
  PyPy in CI, in the `pypy` job, so a PyPy-only break fails a pull request
  rather than waiting to be found.

  **How much PyPy helps depends on how long a run is.** Since #973 both CI jobs
  time the self-hosted frontend (`python -m tools.selfhost_check`), and there
  PyPy was **2.1–2.3×** faster on 2026-11-21. The jobs run on different
  runners, so the ratio is approximate. That workload is 190 short runs: each
  of 95 files is lexed in one and parsed in another, averaging about 57k
  instructions apiece. Most of them end before the JIT pays off. The ~16× above
  is one run of 13M instructions. A compiler compiling itself was expected to
  sit nearer the second figure than the first. **Measured on 2026-11-29, it does
  not:** PyPy compiled the self-hosted pipeline 2.4× faster than interpreted
  CPython, and slower than CPython with compile-to-Python (table above). Each
  of the four files is its own run of about 6.5M instructions, and the code
  compile-to-Python generates runs slower on PyPy than PyPy's interpretation.

  Two things already recovered on CPython: the VM no longer retains an event
  per call and return that nothing read, which was a third of throughput and
  ~23 bytes of live memory per instruction
  ([#522](https://github.com/Masterplanner25/Nodus/issues/522)), and the CLI no
  longer imports a web server on every command (#777). CPython 3.14 is within
  noise of 3.11; upgrading is not a free win.
Three gaps this list used to name are closed. **String slicing**: `substring`,
`str_span` and `str_span_until` are builtins (#961, #962), and the self-hosted
lexer uses them in place of indexing character by character. **Closure mutation** of an outer
`let` works, at function scope always and at module scope since 5.8.0
([#671](https://github.com/Masterplanner25/Nodus/issues/671); #156 had claimed
otherwise). **Module privacy** exists: `export { … }` restricts what a module
exposes ([#158](https://github.com/Masterplanner25/Nodus/issues/158)).

What *is* in place is the part usually hardest to retrofit: the semantics are
stable, and the opcode set has been frozen since v1.0. Three fused
instructions were added in 5.17.0 through the post-freeze extension process
(#969), which moved `BYTECODE_VERSION` from 4 to 5; all 52 are stable.

---

# What Nodus Is Not

- A general-purpose ecosystem language like Python or JavaScript
- A low-level systems runtime
- A heavy type-first language

Nodus is an automation scripting and orchestration runtime with a small, clear core.
