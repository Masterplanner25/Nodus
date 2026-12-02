# Nodus Runtime Specification

**Last reviewed:** 2026-12-02, against 6.1.0

This document describes the internal runtime model of Nodus.

While other documents describe language design and architecture, this file defines the execution behavior of the virtual machine, including:

- memory model
- stack layout
- calling conventions
- object representations
- runtime value handling

This information is particularly important for:

- debugging the VM
- implementing new opcodes
- extending the runtime
- future FFI integrations

## 1. Runtime Overview

The Nodus runtime is a stack-based virtual machine implemented in Python.

Programs are compiled into bytecode and executed by the VM. By default an eligible
hot function is also compiled to a Python function (`vm/pycompile.py`, since
5.19.0), with the interpreter's results, errors and step counts. `--no-compile`
or `NODUS_COMPILE_FUNCTIONS=0` turns this off.

Execution state includes:

- value stack
- call frames
- globals table
- closure environments
- builtin registry

The runtime executes instructions sequentially unless control-flow instructions modify the instruction pointer.

## 2. Memory Model

Nodus currently relies on Python's memory management for object allocation and garbage collection.

All runtime values are Python objects wrapped by Nodus runtime abstractions.

Examples include:

- numbers
- strings
- lists
- maps
- records
- function objects
- module records

Because Python manages memory automatically, Nodus does not implement a custom garbage collector.

An embedder can bound a run's memory growth with `NodusRuntime(max_memory_mb=...)`.
The VM polls the process's resident size and aborts the run once growth since the
run started passes the bound. It is sampled, so a single large allocation can
overshoot before the next check.

However, runtime structures are designed so that a future custom memory system could replace Python-managed objects if necessary.

## 3. Runtime Values

Runtime value classes (`Record`, `Closure`, `Cell`, `Frame`) are defined in
`vm/types.py`; `Iterator` is in `vm/vm.py`. Numbers, strings, booleans, lists and
maps are plain Python values. (`vm/runtime_values.py` holds only JSON-copy helpers.)

The value system provides representations for:

- numbers
- booleans
- strings
- lists
- maps
- records
- functions
- modules
- iterators

Values are dynamically typed.

The VM performs runtime checks when executing instructions that require specific value types.

## 4. Value Stack

The value stack is the central execution structure of the VM.

The stack stores intermediate values produced by instructions.

Example operations:

- `PUSH_CONST`
- `POP`
- `CALL`
- `RETURN`
- `ADD`

Example stack evolution:

```
Initial stack: []

PUSH_CONST 2
Stack: [2]

PUSH_CONST 3
Stack: [2, 3]

ADD
Stack: [5]
```

The stack grows and shrinks as instructions execute.

## 5. Call Frames

Function execution is tracked using call frames.

Each frame contains:

- return address (`return_ip`; the instruction pointer itself is on the VM)
- local variable storage (`locals`, and the slot-indexed `locals_array`)
- closure references
- the call site's location, for stack traces

When a function is called:

- a new frame is created
- arguments are assigned to local slots
- execution begins at the function's entry instruction

When a function returns:

- the frame is removed
- the return value is pushed onto the previous stack

## 6. Calling Convention

Nodus uses a stack-based calling convention.

Example:

```
push argument1
push argument2
CALL function
```

The VM then:

- pops the arguments
- creates a new frame
- assigns arguments to parameter slots
- executes the function

The return value is pushed back onto the caller's stack.

## 7. Closures and Upvalues

Closures allow functions to capture variables from outer scopes.

Captured variables are stored as upvalues.

Upvalues allow nested functions to reference values defined outside their local scope.

Example structure:

```
outer function
   variable x
       ↓
inner function captures x
```

The VM supports this behavior through instructions such as:

- `LOAD_UPVALUE`
- `STORE_UPVALUE`
- `MAKE_CLOSURE`

This mechanism ensures that captured variables remain accessible even after the outer function returns.

## 8. Object Model

Nodus uses a dynamic object model.

Runtime values represent different object types.

Examples include:

- string
- list
- map
- record
- module
- function

Records represent structured objects with named fields.

Example:

```nd
user = {name: "Alice", age: 30}
```

Field access is implemented using:

- `LOAD_FIELD`
- `STORE_FIELD`

This model keeps object semantics simple while supporting structured data.

## 9. String Representation

Strings are immutable runtime values.

They are represented internally as Python strings.

Operations such as concatenation and slicing create new string values.

This design simplifies memory management and avoids mutation-related bugs.

## 10. Lists and Arrays

Lists are ordered collections.

Internally they map to Python list objects.

Example list operations:

- `BUILD_LIST`
- `INDEX`
- `INDEX_SET`

Lists support:

- indexing
- iteration
- mutation

Because they rely on Python lists, resizing and memory allocation are handled automatically.

## 11. Maps and Records

Maps are key-value dictionaries.

Internally they map to Python dictionary objects.

Example instructions:

- `BUILD_MAP`
- `INDEX`
- `INDEX_SET`

Records are structured objects implemented as dictionaries with field-style access.

Example:

```nd
let point = {x: 10, y: 20}
```

Records support:

- named fields
- field lookup
- field mutation

## 12. Iterators

Iteration is supported through the iterator protocol.

Relevant instructions:

- `GET_ITER`
- `ITER_NEXT`

`GET_ITER` produces a first-class `Iterator` object (added in v1.0) wrapping an
`advance_fn: () → (value, exhausted)` callable. All GET_ITER paths (list, `__iter__`
closure, `__next__` closure) resolve synchronously via `run_closure()`. `ITER_NEXT`
calls `iterator.advance()` and either pushes the next value or jumps to the end
target on exhaustion.

Lists and records with `__iter__`/`__next__` are iterable. The `pending_get_iter`
and `pending_iter_next` VM flags were removed in v1.0 when the first-class `Iterator`
class replaced the deferred-flag mechanism.

## 13. Exception Handling

Exception support is implemented through a handler stack.

Instructions include:

- `SETUP_TRY`
- `POP_TRY`
- `FINALLY_END`
- `THROW`

`SETUP_TRY handler_ip [finally_ip]` pushes a 4-tuple
`(handler_ip, finally_ip, stack_depth, frame_depth)` onto `handler_stack`.
When `finally_ip` is non-zero, `POP_TRY` on normal try exit redirects execution
to the finally block instead of advancing ip.

`FINALLY_END` marks the end of a finally block. If a deferred return is pending
(set by `RETURN` executing while a finally-bearing handler is active), it completes
the return. Otherwise it advances ip.

`THROW` pops an error value and raises it with `err.kind="thrown"`. Strings become
`err.message` directly. Numbers and bools become their string form in
`err.message` with no payload. Records, lists and maps are also preserved as
`err.payload`.

When an exception occurs:

- the VM searches for the nearest handler on `handler_stack`
- control jumps to `handler_ip`; the stack is restored to `stack_depth`
- the error record is pushed for the catch variable binding
- finally blocks run on all exit paths (normal, caught exception, return)

## 14. Module Objects

Each module compiles to a separate bytecode unit and loads independently via the module loader.

During execution:

- Each module runs once per run and is cached by resolved path (execute-once semantics).
- Imported modules produce runtime module objects with isolated global namespaces.
- Named imports (`import { name } from "mod.nd"`) create live bindings — reads and writes reflect the current exported value.
- Namespace imports (`import "mod.nd" as mod`) bind `mod` to a runtime module object; field access reads the live exported state.

See `docs/runtime/ARCHITECTURE.md` for the full runtime pipeline overview.

## 15. Scheduler and Coroutines

Nodus includes runtime support for asynchronous execution.

Relevant modules:

- `coroutine.py`
- `scheduler.py`
- `channel.py`
- `time_source.py`

These components support:

- cooperative scheduling
- message passing
- asynchronous workflows

Coroutines may yield control using the `YIELD` instruction.

Channel waiting queues (`waiting_receivers`, `waiting_senders`) use `collections.deque` for O(1) enqueue and dequeue. Prior list-based `pop(0)` was O(n).

The scheduler resumes suspended coroutines when work becomes available.

**The scheduler takes its clock from a `TimeSource`** (`time_source.py`), not
from `time` directly. Reading the current instant and waiting until one are the
same object -- `HostTimeSource` for real execution, `VirtualTimeSource` for
tests that need to control the passage of time. The two operations are one seam
deliberately: an earlier design made only the clock injectable, so supplying one
was read but never waited on and `run_loop()` spun forever on a `now` that
never moved ([#182](https://github.com/Masterplanner25/Nodus/issues/182)).

Event timestamps, `created_time` and `last_resume` still read the host clock.
They answer *when did this really happen*, which a simulated clock would
falsify, and nothing subtracts them.

## 16. Event System

Runtime execution events are emitted through `runtime_events.py`.

Events may include:

- function call
- task execution
- workflow transition
- error

Host systems may subscribe to these events for monitoring or debugging.

## 16a. Optimizer Constant Folding Semantics

The optimizer folds constant arithmetic expressions (`PUSH_CONST + PUSH_CONST + ADD` etc.)
at compile time.

Folds are computed by running the VM's own handler for the opcode on a scratch
VM (`_evaluate` in `compiler/optimizer.py`, since #966), not by reimplementing the
arithmetic. So a folded result is the run-time result by construction:
`true + 1` folds to `2`, as the VM computes it. Foldable are `ADD`, `SUB`, `MUL`,
`DIV`, `MOD`, the six comparisons, `NEG`, `NOT` and `TO_BOOL`. A fold that would
raise, such as division by zero, or that would produce a non-scalar or NaN is left
to run time.

Optimizer fixed-point loop: `collect_jump_targets()` is called once per outer
fixed-point iteration and the result is passed to both `fold_constants()` and
`remove_useless_stack_ops()` rather than being recomputed inside each function.
If `fold_constants` compacts code (changes addresses), `jump_targets` is recomputed
before `remove_useless_stack_ops` runs to ensure correctness. The dirty flag is a
boolean set to True whenever any instruction is transformed; the former O(n) list
equality fallback check has been removed.

## 17. Future Runtime Evolution

Potential runtime improvements include:

- optional custom memory manager
- improved scheduler isolation
- optimized bytecode execution
- structured event sinks for host embedding

These changes should preserve the existing runtime semantics wherever possible.

Note: Bytecode versioning is complete as of v1.0. `BYTECODE_VERSION` is 5 since
5.17.0 (#969), 4 before that.
The embedding API is stable (`NodusRuntime` in `nodus.__all__`).

## Final Principle

The Nodus runtime is designed to remain predictable and inspectable.

While performance improvements may occur over time, the system should remain easy to reason about for contributors and users.
