# Nodus Design Philosophy

**Last reviewed:** 2026-09-08, against 5.12.0. Rationale rather than reference —
it explains why decisions were made and is not expected to track the surface.
For what the language *is* today, read `LANGUAGE_SPEC.md`; for stability tiers,
`docs/governance/LANGUAGE_STABILITY_INDEX.md`.

This document explains the design motivations and tradeoffs behind Nodus.

While the architecture documentation explains how the system works, this document focuses on why the system was designed this way.

Understanding the reasoning behind design decisions helps maintain long-term consistency and prevents accidental regressions in the language's direction.

## 1. Core Philosophy

Nodus was designed around several guiding principles.

### Clarity Over Cleverness

The language prioritizes readability and predictable behavior.

Implementation decisions favor systems that are easy to understand over systems that are maximally optimized.

Example implications:

- a simple stack-based VM
- explicit AST structures
- no hidden compiler behavior: the optimizer and compile-to-Python keep a
  program's meaning, and each can be switched off
- deterministic formatting

The goal is that contributors should be able to understand the entire runtime without needing deep compiler theory.

### Inspectability

A core goal of Nodus is that the system should be easy to inspect.

This is why Nodus includes built-in tooling such as:

- AST viewing
- bytecode disassembly
- runtime tracing
- deterministic formatting

The ability to see what the language is doing internally improves debugging, learning, and reliability.

### Small Core, Extensible Runtime

The language itself remains relatively small, while more advanced capabilities live in runtime services.

This separation allows Nodus to evolve without expanding the language syntax unnecessarily.

Examples of runtime capabilities include:

- orchestration workflows
- task graphs
- asynchronous channels
- event tracing

These systems extend the runtime without increasing the complexity of the core language grammar.

### Capability Surfaces Stay Narrow

Stdlib namespaces provide capabilities, not orchestration. An HTTP
function makes one HTTP call. A subprocess function runs one process. A
hash function hashes one input. The retry/backoff/timeout-with-fallback
patterns belong to workflow code that composes capability calls.

This is a hard boundary. Per-request retry options are tempting because
they are easy to add and feel helpful. They are rejected because:

1. Option surfaces grow without bound. A retries option leads to
   retry_delay_ms, then retry_backoff, then retry_jitter, then
   retry_on, then retry_status_codes. Every option added invites more.
   The capability function becomes a small orchestration engine buried
   in its option surface.

2. Per-request retry does not compose with workflow-level retry. A
   workflow that wants "retry this whole segment if any step fails"
   cannot delegate to per-call retries inside individual steps. The
   two patterns conflict; the workflow-level pattern is more expressive.

3. It blurs the orchestration DSL identity. Nodus is an orchestration
   DSL with narrow capability primitives. If every capability ships its
   own retry surface, the orchestration layer becomes redundant and the
   identity blurs into "general-purpose language with retry built in
   everywhere."

The orchestrating layer (workflows, channels, and `std:retry`, which
shipped in 4.0.0) handles retry. The capability layer stays narrow.

This boundary applies to all orchestration concerns, not just retry:
rate limiting, circuit breaking, fan-out/fan-in patterns, conditional
execution, partial-failure recovery. All are workflow concerns. All
compose capabilities; none extend them.

See LANGUAGE_VISION.md principle #6 (Orchestration Composes; Capabilities
Don't) for the positioning framing, and
`docs/governance/STDLIB_PHILOSOPHY.md` for the stdlib-design rules.

## 2. Why a Bytecode VM

Nodus compiles to bytecode executed by a stack-based virtual machine.

This design was chosen because it balances several factors:

- implementation simplicity
- predictable execution
- portability
- tooling compatibility

A bytecode VM allows the language to:

- separate parsing from execution
- support tooling such as disassemblers and debuggers
- evolve instruction semantics without changing the syntax layer

### Why Stack-Based

The VM uses a stack execution model rather than a register-based architecture.

Advantages:

- simpler compiler implementation
- smaller instruction encoding
- easier debugging and inspection

Register VMs can achieve higher performance, but they introduce greater compiler complexity.

Given the goals of Nodus, a stack VM was the most appropriate choice.

## 3. Why the Language is Dynamically Typed

Nodus currently uses dynamic typing.

Reasons:

- reduces parser and compiler complexity
- improves scripting ergonomics
- aligns with automation and orchestration use cases
- allows rapid language evolution

Dynamic typing also reduces the amount of type inference infrastructure required in early development.

However, runtime values still follow explicit internal representations to maintain predictable behavior.

## 4. Function and Closure Model

Nodus supports functions and closures.

Closures capture external variables through upvalues.

Reasons for explicit closure support:

- enables functional-style composition
- supports higher-order programming
- allows task orchestration patterns

The closure system was designed to be explicit in the VM rather than implicit in the runtime to maintain predictable execution behavior.

## 5. Why Imports are Runtime Module Objects

Before 0.4.0, imports were resolved at compile time: the compiler flattened
every module into one program and rewrote identifiers to module-qualified
names. That kept the VM simple, with no module loader and every name resolved
before execution, but it gave poor module isolation, made incremental
compilation hard, and ruled out loading a module dynamically.

0.4.0 replaced it with a runtime module loader, and that is still the design:

- each module compiles and runs once, in its own global namespace, and is cached
- `import "./m.nd" as m` binds `m` to a module object; `m.name` reads its
  export at runtime, and a name the module does not export is a
  `Missing module export` error
- `export { ... }` decides what other modules can see; names are not rewritten

The cost is a loader in the runtime, and that names resolve at load time
rather than compile time. In exchange, a module is isolated from its importers,
its compiled bytecode can be cached on its own, and the same mechanism serves
the stdlib, project files and installed packages. `LANGUAGE_SPEC.md` (Imports)
has the details.

## 6. Why the Compiler is Simple

The compiler itself stays simple:

- simple AST lowering
- lightweight bytecode generation

This approach improves:

- compiler readability
- debugging clarity
- implementation stability

Speed is added after it, in stages that do not change what a program means,
and each can be switched off to compare:

- **The bytecode optimizer** (default since 5.17.0) folds constants using the
  VM's own operator handlers, fuses common instruction sequences, and removes
  dead code and redundant stack operations. `--no-opt` disables it.
- **Compile-to-Python** (default since 5.19.0) translates eligible functions to
  Python for the VM to call. Output, errors, stack traces, instruction counts
  and limits are the same either way. `nodus run --no-compile`,
  `NodusRuntime(compile_functions=False)` or `NODUS_COMPILE_FUNCTIONS=0` turns
  it off.

Keeping those stages separate from the compiler is what lets the simple
compiler stay simple: a program has one meaning, set by the compiler, and the
later stages are held to it.

## 7. Why Orchestration Exists in the Runtime

One of the distinctive features of Nodus is its orchestration layer.

This includes:

- workflows
- task graphs
- goals
- event tracing
- coroutine scheduling
- message channels

These systems exist because Nodus targets automation and coordination tasks, not just traditional scripting.

Instead of requiring external orchestration frameworks, the runtime can express complex execution patterns directly.

## 8. Why Workflow Syntax Lowers to Task Graphs

Workflow and goal constructs are not executed directly.

Instead, they are lowered into task graph structures during compilation.

Reasons:

- separates high-level intent from execution mechanics
- simplifies the runtime scheduler
- enables persistence and resume behavior

This model allows workflows to remain expressive while keeping runtime execution deterministic.

## 9. Tooling as a First-Class Concern

Many scripting languages treat tooling as an afterthought.

Nodus takes the opposite approach.

The system was designed from the beginning to support:

- AST inspection
- bytecode inspection
- deterministic formatting
- debugging tools
- runtime tracing

These tools make the language easier to learn and maintain.

## 10. Tradeoffs Considered

The Nodus design intentionally accepts several tradeoffs.

### Performance vs Simplicity

The Python-based VM limits maximum performance.

However, the implementation remains easy to understand and modify.

### Feature Growth vs Language Stability

The language syntax is intentionally conservative.

Advanced capabilities are implemented in runtime services rather than expanding the core grammar.

### Early Architecture vs Long-Term Scalability

Some early design decisions simplified initial development and then had to
evolve. Module flattening is the example: imports were resolved at compile
time until 0.4.0 replaced them with runtime module objects (section 5).

Documenting these decisions ensures future changes remain intentional rather than accidental.

## 11. Design Direction

The long-term direction of Nodus focuses on:

- improving module isolation
- stabilizing embedding APIs
- expanding orchestration capabilities
- improving runtime tooling

The core philosophy of clarity and inspectability should remain unchanged.

### Final Principle

The most important design rule of Nodus is:

The system should remain understandable.

If a new feature makes the language significantly harder to explain, it should be reconsidered.
