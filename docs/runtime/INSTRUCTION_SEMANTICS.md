# Nodus Instruction Semantics

**Last reviewed:** 2026-12-02, against 6.1.0

> The opcode semantics in this document are frozen at v1.0 (2026-03-15).
> 52 active opcodes, 52 of them stable (the three from #969 were promoted 2026-11-26). See `docs/governance/FREEZE_PROPOSAL.md`
> for the freeze declaration and post-freeze extension process.

This document defines the precise behavior of each Nodus bytecode instruction.

While `BYTECODE.md` describes the instruction set, this document specifies how each instruction transforms the runtime state.

The goal is to provide an unambiguous reference for:

- VM implementation
- compiler correctness
- debugging
- tooling
- future optimizations

## 1. Runtime State Model

At any point during execution, the VM state consists of:

- Instruction Pointer (IP)
- Value Stack
- Call Frame Stack
- Global Environment
- Closure Environments

There is no separate constant table at run time: `PUSH_CONST` carries its value
as the instruction's operand.

Each instruction may modify one or more of these components.

Note: Opcode dispatch uses a dict-based table (`_dispatch`) built at VM
construction time by `_build_dispatch_table()`. This is O(1) per instruction
rather than O(n) for the previous if/elif chain. Each opcode is handled by
a dedicated `_op_XXX` method on the VM class.

## 2. Stack Notation

Instruction semantics are described using stack transition notation.

Format:

```
(before) → (after)
```

Example:

```
[a, b] → [a + b]
```

This means the instruction pops `a` and `b` and pushes their sum.

The rightmost element represents the top of the stack.

## 3. Stack Operations

### PUSH_CONST

Pushes a constant value. The value is the instruction's operand
(`PUSH_CONST 2`, `PUSH_CONST True`), not an index into a table.

```
[] → [value]
```

Operation:

```
stack.push(operand)
```

### POP

Removes the top value from the stack.

```
[value] → []
```

Operation:

```
stack.pop()
```

## 4. Variable Access

### FRAME_SIZE

Pre-allocates the frame's slot-indexed locals array. Emitted as the first
instruction of every compiled function body. Must appear before any
`LOAD_LOCAL_IDX` or `STORE_LOCAL_IDX` in the same function.

```
[] → []  (no stack change)
```

Operand: `n` (int) — total number of local variable slots in this frame.

Operation:

```
frame.locals_array = [None] * n
```

### LOAD_LOCAL_IDX

Fast-path slot-indexed local variable read. Emitted for all function-scope
locals where `Symbol.index` is set (the normal case since v0.8.0).

```
[] → [value]
```

Operand: `slot` (int) — index into `frame.locals_array`.

Operation:

```
value = frame.locals_array[slot]
if isinstance(value, Cell): value = value.value
if isinstance(value, LiveBinding): value = value.get()
stack.push(value)
```

### STORE_LOCAL_IDX

Slot-indexed local variable write. Handles Cell boxing in-place for correct
closure capture semantics.

```
[value] → []
```

Operand: `slot` (int) — index into `frame.locals_array`.

Operation:

```
value = stack.pop()
existing = frame.locals_array[slot]
if isinstance(existing, Cell):
    existing.value = value  // update in-place (captured closures see the new value)
else:
    frame.locals_array[slot] = value
```

### RESET_LOCAL_IDX

Detaches any `Cell` at a local slot by replacing it with a plain `None`, so the
next `MAKE_CLOSURE` boxes a fresh per-iteration `Cell` rather than reusing the
one from the previous iteration.

```
[] → []
```

Operand: `slot` (int) — index into `frame.locals_array`.

Operation:

```
frame.locals_array[slot] = None
```

No stack effect. The compiler emits it at the start of each `for`-loop iteration
for the loop variable, and before each `let` binding of a function-local slot,
inside a loop or not; the optimizer then drops the ones whose slot no closure
captures. This is what makes three closures created in one loop return `0`, `1`, `2`
rather than three copies of the final value.

**Added post-freeze** (2026-06-10, PR #244) without the extension process
required by [`FREEZE_PROPOSAL.md`](../governance/FREEZE_PROPOSAL.md) — no
`BYTECODE_VERSION` bump. See [`BYTECODE_REFERENCE.md`](BYTECODE_REFERENCE.md) §3.1.

### LOAD

Loads a variable from the current scope (global or module-level lookup).
Probes four sources in order: frame locals, module globals, functions dict, host globals.
Use `LOAD_LOCAL_IDX` inside functions — `LOAD` is reserved for global/outer scope access.

```
[] → [value]
```

Operation:

```
value = resolve_variable(name)
stack.push(value)
```

### LOAD_LOCAL

> ⛔ Removed in v1.0. The compiler emits `LOAD_LOCAL_IDX` for all local variable
> accesses inside functions. `LOAD_LOCAL` is deliberately not in the VM dispatch
> table, so executing it fails like any unknown instruction: a `runtime` error,
> `Unknown opcode: LOAD_LOCAL`. `nodus_gate --opcodes` (check 5) enforces that it
> stays undispatched.
> See [`DEPRECATIONS.md`](../governance/DEPRECATIONS.md).

(No stack semantics — opcode is a tombstone.)

### STORE

Stores the top stack value into a variable.

```
[value] → []
```

Operation:

```
value = stack.pop()
set_variable(name, value)
```

### STORE_ARG

Stores a function argument into a local. Also syncs to `locals_array`
via `locals_name_to_slot` when the frame has a slot-indexed array.

```
[arg] → []
```

Operand: `name` (str) — the parameter name.

Operation:

```
value = stack.pop()
if isinstance(frame.locals.get(name), Cell):
    frame.locals[name].value = value
else:
    frame.locals[name] = value
if frame.locals_array and name in frame.locals_name_to_slot:
    frame.locals_array[frame.locals_name_to_slot[name]] = value
```

## 5. Arithmetic Instructions

All arithmetic operations follow the same pattern.

Operands are popped from the stack and the result is pushed.

### ADD

```
[a, b] → [a + b]
```

Operation:

```
b = stack.pop()
a = stack.pop()
stack.push(a + b)
```

### SUB

```
[a, b] → [a - b]
```

### MUL

```
[a, b] → [a * b]
```

### DIV

```
[a, b] → [a / b]
```

Operation:

```
b = stack.pop()
a = stack.pop()
if int(a) and int(b):            // bool excluded from the int path
    if b == 0: runtime_error("math", "Integer division by zero")
    push(a // b)                 // floor division: -7 / 2 is -4
else if not numeric(a) or not numeric(b):
    binary_type_error("divide", a, b)   // "Cannot divide string and int"
else:
    if float(b) == 0.0: runtime_error("math", "Float division by zero")
    push(float(a) / float(b))
```

Two ints give an int, rounded toward negative infinity; any float operand gives
a float (`7.0 / 2` is `3.5`). `ADD`, `SUB`, `MUL` and `NEG` use the host
operator and raise a `type` error such as `Cannot add string and int` when it
has no meaning; `true + 1` is `2`.

### NEG

Unary negation.

```
[a] → [-a]
```

### MOD

Remainder. Follows `DIV`'s three-branch shape: an int path that excludes `bool`,
a float path, and a type error for anything else.

```
[a, b] → [a % b]
```

Operation:

```
b = stack.pop()
a = stack.pop()
if int(a) and int(b):            // bool excluded from the int path
    if b == 0: runtime_error("math", "Integer modulo by zero")
    push(a % b)
else if not numeric(a) or not numeric(b):
    binary_type_error("modulo", a, b)
else:
    if float(b) == 0.0: runtime_error("math", "Float modulo by zero")
    push(float(a) % float(b))
```

The sign follows the host, not C: `-7 % 3` is `2`, not `-1`. A reader arriving
from another language will assume the other answer.

**Added post-freeze** (2026-05-24, BUG-010) without the extension process
required by [`FREEZE_PROPOSAL.md`](../governance/FREEZE_PROPOSAL.md) — no
`BYTECODE_VERSION` bump. See [`BYTECODE_REFERENCE.md`](BYTECODE_REFERENCE.md) §3.1.

## 6. Comparison Operations

Comparison instructions evaluate relational expressions.

### EQ

```
[a, b] → [a == b]
```

An int and a float compare by value (`1 == 1.0` is `true`). A bool equals only
a bool (`true == 1` is `false`). `NE` is its negation. `LT`, `GT`, `LE` and `GE`
raise a `type` error such as `Cannot compare string and int` for operands with
no ordering.

### NE

```
[a, b] → [a != b]
```

### LT

```
[a, b] → [a < b]
```

### GT

```
[a, b] → [a > b]
```

### LE

```
[a, b] → [a <= b]
```

### GE

```
[a, b] → [a >= b]
```

## 7. Boolean Operations

### NOT

```
[a] → [not a]
```

### TO_BOOL

Converts a value to boolean truthiness.

```
[a] → [bool(a)]
```

## 8. Control Flow

Control flow instructions modify the instruction pointer.

### JUMP

Unconditional jump.

```
IP → target
```

Operation:

```
ip = target
```

### JUMP_IF_FALSE

Conditional jump.

```
[cond] → []
```

If `cond` is false:

```
ip = target
```

Otherwise execution continues.

### JUMP_IF_TRUE

```
[cond] → []
```

If `cond` is true:

```
ip = target
```

### HALT

Stops execution.

Operation:

```
terminate VM
```

## 9. Function Calls

### CALL

Invokes a named function.

Stack transition:

```
[arg1, arg2, ..., argN] → [result]
```

Operation:

```
create new call frame
assign arguments to parameters
execute function body
push return value
```

### CALL_VALUE

Calls a function object stored on the stack.

```
[func, arg1, arg2] → [result]
```

### CALL_METHOD

Invokes a method on an object.

```
[obj, arg1, arg2] → [result]
```

## 10. Closures

### MAKE_CLOSURE

Creates a closure object.

```
[] → [closure]
```

Captured variables become upvalues stored in the closure environment.

### LOAD_UPVALUE

Loads a captured variable.

```
[] → [value]
```

### STORE_UPVALUE

Stores a captured variable.

```
[value] → []
```

## 11. Function Return

### RETURN

Returns from the current function.

Stack transition:

```
[result] → []
```

Operation:

```
pop current frame
push result to caller stack
```

## 12. Coroutine Semantics

### YIELD

Suspends execution.

```
[value] → []
```

Operation:

```
store coroutine state (saved ip = ip + 1)
return control to scheduler
```

Execution resumes later at the instruction after the `YIELD`. Outside a
coroutine it is a `runtime` error, `yield outside coroutine`.

## 13. Collection Operations

### BUILD_LIST

Creates a list from stack values.

```
[a, b, c] → [[a, b, c]]
```

### BUILD_MAP

Creates a dictionary from key/value pairs.

```
[k1, v1, k2, v2] → [{k1: v1, k2: v2}]
```

### BUILD_RECORD

Creates a structured record object.

### INDEX

Accesses an indexed value.

```
[obj, index] → [value]
```

### INDEX_SET

Updates an indexed value and leaves the assigned value on the stack (an
assignment is an expression; the compiler follows it with `POP` in statement
position).

```
[obj, index, value] → [value]
```

### LOAD_FIELD

Loads a field from a record.

```
[obj] → [value]
```

### STORE_FIELD

Stores a record field and leaves the assigned value on the stack, like
`INDEX_SET`.

```
[obj, value] → [value]
```

## 14. Iteration Semantics

### GET_ITER

Creates an iterator from a collection.

```
[collection] → [Iterator]
```

Produces a first-class `Iterator` object (defined in `vm.py`) and pushes it. The
`Iterator` wraps an `advance_fn: () → (value, exhausted)` closure and exposes a
single `advance()` method consumed by `ITER_NEXT`. All paths are synchronous — ip
advances normally in every case.

Operation depends on the runtime type of *collection*:

- **List:** A `ListIterator` (index-based cursor) is wrapped in an `Iterator` whose
  `advance_fn` reads the next element or signals exhaustion.
- **Record with `__iter__` field:** `run_closure(__iter__, receiver)` is called
  synchronously (saves/restores full execution context). The return value is then
  handled as one of the two cases below.
- **Record with `__next__` field (directly iterable):** An `Iterator` is constructed
  whose `advance_fn` calls `run_closure(__next__, record)` on each advance. If
  `__next__` returns `None`, the iterator is considered exhausted.

`run_closure()` executes the closure via a nested `execute()` call, so `__iter__` and
`__next__` are resolved completely before `GET_ITER`/`ITER_NEXT` return. The `Iterator`
object is a plain stack value — it is saved and restored as part of coroutine context
automatically. A coroutine may be suspended between any two `ITER_NEXT` calls with no
special handling.

**Stable** as of v1.0: the `pending_get_iter` / `pending_iter_next` flag mechanism
was replaced by the `Iterator` protocol object in v1.0. See `TECH_DEBT.md §
"GET_ITER pending_get_iter cleanup"` and `FREEZE_PROPOSAL.md § "v1.0 GET_ITER/ITER_NEXT Decision"`.

### ITER_NEXT

Retrieves the next value from an iterator, or jumps to *end_ip* when exhausted.

Operand: `end_ip` (absolute) — address to jump to when the iterator is done.

```
[Iterator] → [value]   (advances; ip += 1)
[Iterator] →           (exhausted; Iterator popped, ip = end_ip)
```

Calls `iterator.advance()`, which returns `(value, exhausted)`:

- If exhausted: pops the `Iterator` from the stack and sets `ip = end_ip`.
- Otherwise: pushes *value* and advances ip normally (`ip += 1`).

The `Iterator` object remains on the stack between calls, preserving iterator state
across coroutine suspend/resume cycles with no additional bookkeeping.

**Stable** as of v1.0: see GET_ITER notes above.

If iteration ends, the VM triggers loop termination behavior.

## 15. Exception Handling

### SETUP_TRY

Registers an exception handler and optional finally block. Pushes a 4-tuple
`(handler_ip, finally_ip, stack_depth, frame_depth)` onto the handler stack.
When `finally_ip` is 0, no finally block is registered.

```
SETUP_TRY <handler_ip>
SETUP_TRY <handler_ip> <finally_ip>
```

```
push exception frame (4-tuple)
```

**Stable** as of v1.0 freeze.

### POP_TRY

Removes the exception handler. If the popped entry has a non-zero `finally_ip`,
redirects execution to the finally block rather than advancing ip by 1.

```
pop exception frame → if finally_ip != 0: jump to finally_ip; else ip += 1
```

**Stable** as of v1.0 freeze.

### FINALLY_END

Signals the end of a finally block. Three behaviors:

- If a deferred error is pending (the `catch` block raised and the finally ran
  on the way out, #361): resume propagating that error.
- If a deferred return is pending (`_deferred_return` is set): pop the current
  frame and complete the return with the deferred value.
- Otherwise: `ip += 1` (normal continuation after finally).

**Stable** as of v1.0.

### THROW

Raises a Nodus-level exception with the value on top of the stack.

Structured thrown values (records, lists, maps) are preserved as payload:

```
err.kind = "thrown"
err.message = <string form of the value>
err.payload = <original value>
```

String thrown values become `err.message` directly. Numbers and bools are
converted to their string form in `err.message` and carry no payload
(`err.payload` is `nil`).

Operation:

```
search call frames for handler
restore stack
jump to handler
```

**Stable** as of v1.0 freeze.

## 16. Module Construction

### BUILD_MODULE

Creates a module record containing exported values.

```
[k1, v1, k2, v2, ..., kN, vN] → [module_record]
```

Operation:

```
pairs = pop count (key, value) pairs in reverse order
module_record = Record(fields, kind="module")
stack.push(module_record)
```

Keys must be strings. The resulting Record has `kind="module"` and holds only the
exported names. `CALL_METHOD` checks that kind; `LOAD_FIELD` does not, so a
missing name is the ordinary `key` error `Missing record field: <name>`.

It is not emitted for user-authored source on the canonical path. The compiler
emits it only for the `ModuleAlias` statements that the legacy
`tooling/loader.resolve_imports` pipeline builds. A namespace import through
`ModuleLoader` (`nodus run`) binds a runtime module object instead, whose missing
names raise `key` errors reading `Missing module export: <name>`.

## 17. Fused Instructions (#969)

The optimizer emits these in place of common sequences; the compiler never does.
Each is defined as the sequence it replaces, and `--no-opt` runs that sequence.

### LOAD_LOCAL_FIELD

```
[] → [value]
```

Operands: `slot` (int), `name` (str). Operation: `LOAD_LOCAL_IDX slot` then
`LOAD_FIELD name`. The field read goes through `VM.read_field`, the method
`LOAD_FIELD` uses, so its errors are the same.

### JUMP_IF_LOCAL_NE_CONST

```
[] → []
```

Operands: `slot` (int), `const` (scalar), `target` (address). Operation:
`LOAD_LOCAL_IDX slot; PUSH_CONST const; EQ; JUMP_IF_FALSE target`:

```
if not nodus_eq(local[slot], const):
    ip = target
else:
    ip += 1
```

### ENTER

```
[arg_1 ... arg_k] → []
```

Operands: `size` (int), `params` (tuple of names, declaration order). Operation:
`FRAME_SIZE size`, then `STORE_ARG p` for each `p` in `reversed(params)`.

## Final Principle

Instruction semantics must remain:

- deterministic
- well-defined
- consistent across runtime implementations

If an opcode's behavior cannot be described clearly using stack transitions, its design should be reconsidered.
