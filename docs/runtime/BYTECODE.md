# Nodus Bytecode Specification

**Last reviewed:** 2026-12-02, against 6.1.0

This document defines the bytecode instruction set used by the Nodus virtual machine.

Bytecode serves as the intermediate representation between the compiler and the runtime VM. The compiler emits bytecode instructions which are executed sequentially by the virtual machine.

This specification exists to ensure consistent behavior between:

- the compiler
- the VM
- debugging tools
- disassemblers
- future optimizers

## 1. Bytecode Overview

Nodus bytecode is currently represented as a sequence of instruction tuples.

Each instruction contains:

```
(opcode, operand1, operand2, ...)
```

Example instruction stream:

```
PUSH_CONST 1
PUSH_CONST 2
ADD
RETURN
```

The VM executes these instructions using a stack-based execution model.

## 2. Instruction Categories

The instruction set is divided into logical groups.

## 3. Stack Operations

These instructions manipulate the VM value stack.

### PUSH_CONST

Pushes a constant value onto the stack.

```
PUSH_CONST <value>
```

Example:

```
PUSH_CONST 5
```

Pushes the value `5`. The operand is the literal itself, not an index into a
constant table.

### POP

Removes the top value from the stack.

```
POP
```

## 4. Variable Access

These instructions load and store variables.

### FRAME_SIZE

Pre-allocates the slot-indexed locals array for the current frame.
The compiler emits it as the first instruction of every function body; the
optimizer then fuses it with the parameter `STORE_ARG`s into `ENTER` (§15), so
in optimized bytecode only a function with no parameters keeps it.

```
FRAME_SIZE <n>
```

where `n` is the total number of local variable slots. Sets `frame.locals_array = [None] * n`.

### LOAD

Loads a variable value and pushes it onto the stack (global/module scope).

```
LOAD <name>
```

### LOAD_LOCAL_IDX

Fast-path slot-indexed local variable read. Emitted by the compiler for all
confirmed function-local variables (`Symbol.index` is set). Bypasses all dict lookups.

```
LOAD_LOCAL_IDX <slot>
```

### LOAD_LOCAL

> ⛔ Removed in v1.0. `LOAD_LOCAL_IDX` is the canonical opcode for all local
> variable loads. The VM dispatch table no longer contains `LOAD_LOCAL`, so
> executing this opcode is a `runtime` error, `Unknown opcode: LOAD_LOCAL`.
> `BYTECODE_VERSION` bumped to 3. See
> [`DEPRECATIONS.md`](../governance/DEPRECATIONS.md).

```
LOAD_LOCAL <name>
```

### STORE

Stores the top stack value into a variable.

```
STORE <name>
```

### STORE_LOCAL_IDX

Slot-indexed local variable write. Complement of `LOAD_LOCAL_IDX`.

```
STORE_LOCAL_IDX <slot>
```

### STORE_ARG

Stores one function argument into the frame's locals under the parameter's
name. Also syncs to `locals_array` via `locals_name_to_slot`.

```
STORE_ARG <name>
```

### RESET_LOCAL_IDX

Detaches any `Cell` at a local slot by writing a plain `None` over it, so the
next `MAKE_CLOSURE` boxes a fresh per-iteration `Cell`. Emitted at the start of
each `for`-loop iteration for the loop variable, and before each `let` binding
in a function. The optimizer keeps only the resets of slots that a closure in
the same function captures; the rest cannot have an effect. No stack effect.

```
RESET_LOCAL_IDX <slot>
```

### LOAD_UPVALUE

Loads a captured variable from a closure.

```
LOAD_UPVALUE <index>
```

### STORE_UPVALUE

Stores a value into a closure variable.

```
STORE_UPVALUE <index>
```

## 5. Arithmetic and Logical Operations

These instructions operate on values from the stack.

Each operation pops its operands and pushes the result.

### ADD

```
a b → (a + b)
```

### SUB

```
a b → (a - b)
```

### MUL

```
a b → (a * b)
```

### DIV

```
a b → (a / b)
```

### MOD

```
a b → (a % b)
```

Remainder. Same three-branch shape as `DIV`, including the exclusion of `bool`
from the int path and two distinct zero errors (`Integer modulo by zero`,
`Float modulo by zero`). The sign follows the host, not C: `-7 % 3` is `2`.

### Comparison Instructions

```
EQ    a b → (a == b)
NE    a b → (a != b)
LT    a b → (a < b)
GT    a b → (a > b)
LE    a b → (a <= b)
GE    a b → (a >= b)
```

Each instruction compares two values and pushes a boolean result.

### Boolean Operations

```
NOT
TO_BOOL
```

### Numeric Negation

```
NEG
```

## 6. Control Flow

Control flow instructions modify the instruction pointer.

### JUMP

Unconditional jump.

```
JUMP <target>
```

### JUMP_IF_FALSE

Jump if the top stack value evaluates to false.

```
JUMP_IF_FALSE <target>
```

### JUMP_IF_TRUE

Jump if the top stack value evaluates to true.

```
JUMP_IF_TRUE <target>
```

### HALT

Stops VM execution.

```
HALT
```

## 7. Iteration

Iteration instructions support looping constructs.

### GET_ITER

Converts a value into an iterator.

```
GET_ITER
```

### ITER_NEXT

Advances an iterator.

```
ITER_NEXT
```

Pushes the next value or signals iteration completion.

## 8. Exception Handling

Exception support allows structured error handling.

### SETUP_TRY

Registers an exception handler, and optionally a finally block.

```
SETUP_TRY <handler_ip>
SETUP_TRY <handler_ip> <finally_ip>
```

When `finally_ip` is present and non-zero, `POP_TRY` on normal exit redirects
to `finally_ip` instead of the next instruction.

### POP_TRY

Removes the current exception handler. If the popped entry has a non-zero
`finally_ip`, redirects execution to the finally block (instead of advancing ip).

```
POP_TRY
```

### FINALLY_END

Signals the end of a finally block. If a deferred return is pending (set by a
`RETURN` instruction executed while a finally was active), completes the return.
Otherwise advances ip by 1.

```
FINALLY_END
```

### THROW

Raises an exception.

```
THROW
```

## 9. Function Calls and Closures

These instructions manage function execution.

### CALL

Calls a named function.

```
CALL <function> <arg_count>
```

Since 5.19.0 a function called often enough (32 calls, or one containing a
loop) is compiled to Python, and later `CALL`s run that instead: its body's
instructions no longer go through the dispatch table. `--no-compile` or
`NODUS_COMPILE_FUNCTIONS=0` turns this off, and `--trace` disables it.

### CALL_VALUE

Calls a function value on the stack.

```
CALL_VALUE <arg_count>
```

### CALL_METHOD

Calls an object method.

```
CALL_METHOD <method> <arg_count>
```

### MAKE_CLOSURE

Creates a closure object.

```
MAKE_CLOSURE <function>
```

Captured variables become upvalues.

### RETURN

Returns from the current function.

```
RETURN
```

The top stack value becomes the return value.

### YIELD

Suspends execution for coroutine scheduling.

```
YIELD
```

## 10. Collections and Records

These instructions construct and manipulate structured data.

### BUILD_LIST

Creates a list.

```
BUILD_LIST <count>
```

Consumes `count` stack values.

### BUILD_MAP

Creates a map (dictionary).

```
BUILD_MAP <count>
```

### BUILD_RECORD

Creates a structured record.

```
BUILD_RECORD <count>
```

### BUILD_MODULE

Creates a module object.

```
BUILD_MODULE
```

### INDEX

Accesses an indexed element.

```
INDEX
```

### INDEX_SET

Sets an indexed element.

```
INDEX_SET
```

### LOAD_FIELD

Loads a record field.

```
LOAD_FIELD <name>
```

### STORE_FIELD

Stores a record field value.

```
STORE_FIELD <name>
```

## 11. Constant Table

The bytecode dict has a `constants` field (`wrap_bytecode` in
`src/nodus/compiler/compiler.py`), but the compiler never fills it: it is
written as an empty list and no instruction reads it. Constants are inline
operands instead — `PUSH_CONST` carries the number, string, bool or `nil`
itself, and functions are referenced by name (`CALL`, `MAKE_CLOSURE`).

## 12. Bytecode Versioning

Two different version numbers meet in this file, and conflating them is easy.

**`BYTECODE_VERSION` — the bytecode format.** Defined once, as
`NODUS_BYTECODE_VERSION` in `src/nodus/runtime/module.py` (currently `5`);
`src/nodus/compiler/compiler.py` imports it as `BYTECODE_VERSION`. It is
embedded in every compiled bytecode dict, checked on load, and recorded as the
disk cache's `cache_version`. It was `4` from v1.0 until #969's fused
instructions bumped it to `5`; it is governed by
[#366](https://github.com/Masterplanner25/Nodus/issues/366), which is also what
freezes the opcode set.

**The cache container format** — the byte at offset 4 below — is a property of
the file on disk and moves independently of `BYTECODE_VERSION`. It is `0x01`
and has never been bumped.

Disk cache file format (`src/nodus/runtime/bytecode_cache.py`):

```
Bytes 0–3   Magic: NDSC
Byte  4     Container format version: 0x01
Bytes 5–36  SHA-256 of the marshal payload (integrity check)
Bytes 37+   marshal.dumps() of the payload dict
```

The payload uses Python `marshal` (not `pickle`) for serialization: faster for
the primitive types a bytecode payload contains, and it avoids pickle's
arbitrary-code-execution risk.

### What invalidates a cache entry

A cached entry is reused only when **all six** fields match. Any mismatch is a
silent miss and the module is recompiled, so no user action is needed after an
upgrade.

| Field | Guards against |
|---|---|
| `cache_version` | a different bytecode format |
| `compiler_version` | a different nodus-lang — without it, a compiler-level correctness fix silently did not apply to already-cached modules ([#411](https://github.com/Masterplanner25/Nodus/issues/411) follow-up) |
| `module_path` | an entry written for a different file |
| `mtime_ns` | an ordinary edit |
| `source_sha256` | an edit the clock cannot see ([#704](https://github.com/Masterplanner25/Nodus/issues/704)) |
| `optimized` | an entry compiled with the other optimizer setting — optimized and `--no-opt` compiles of one file share a key (#964) |

> **An earlier revision of this section said mtime and the format version were
> the whole check.** They are not, and the gap was a real defect. The entry is
> *keyed* on path + mtime, so two edits landing inside the platform's timestamp
> resolution collapse to one key: measured over five rapid rewrites with
> different content each time, CPython 3.11 and PyPy 7.3.23 each produced **2
> distinct keys out of 5** on Windows, and the second run executed the first
> program. Comparing the source hash is what makes the answer depend on the file
> rather than on the clock.

`BYTECODE_VERSION` history (the container format's own introduction is the
v0.7.0 row; every row after it records a bytecode change):

```
0x01 — v0.7.0: initial marshal + NDSC magic format (replaced pickle)
0x02 — v0.8.0: FRAME_SIZE / LOAD_LOCAL_IDX / STORE_LOCAL_IDX opcodes added;
                FunctionInfo.local_slots field added to payload;
                bytecode compiled with version 0x01 is incompatible and is recompiled automatically
0x03 — v1.0:   LOAD_LOCAL removed from VM dispatch table; compiler fallback paths replaced
                with assertions; bytecode compiled with version 0x02 is incompatible and is
                recompiled automatically
0x04 — v1.0:   finally block support added; FINALLY_END opcode added; SETUP_TRY extended
                to two operands (handler_ip, finally_ip); handler_stack tuples extended to
                4-tuple; bytecode compiled with version 0x03 is incompatible and is recompiled
                automatically
0x05 — 5.17.0: fused instructions LOAD_LOCAL_FIELD / JUMP_IF_LOCAL_NE_CONST / ENTER
                added (#969, §15); bytecode compiled with version 0x04 is incompatible and is
                recompiled automatically
```

Tooling compatibility: the compiler, the VM and the disk cache must all agree
on this number, so that a program compiled by one is only executed by the
others when they match. They read the one constant named above.

## 13. Tooling Support

The bytecode format is used by several developer tools:

- disassembler (`nodus dis`)
- debugger
- runtime trace system
- static analysis tools

Maintaining a stable instruction set helps ensure these tools remain compatible.

## 14. Future Bytecode Evolution

Possible future improvements include:

- improved instruction encoding (compact binary format)
- register-based optimization passes
- specialized opcodes for common operations (e.g. `ADD_NUM`, `ADD_STR`)

These changes should preserve compatibility where possible.

(Note: bytecode version headers are already implemented as of v0.7.0; slot-indexed locals
are implemented as of v0.8.0. See the versioning section above.)

## 15. Fused Instructions (#969)

Three instructions the optimizer emits in place of common sequences, to run fewer
instructions per program (#173). The compiler never emits them; `--no-opt` and a
debugged run execute the sequences instead.

```
LOAD_LOCAL_FIELD <slot> <name>            # LOAD_LOCAL_IDX slot; LOAD_FIELD name
JUMP_IF_LOCAL_NE_CONST <slot> <c> <addr>  # LOAD_LOCAL_IDX slot; PUSH_CONST c; EQ; JUMP_IF_FALSE addr
ENTER <size> <params>                     # FRAME_SIZE size; STORE_ARG for each param, last first
```

They were provisional for one release cycle and were promoted to stable in
5.19.0; see `docs/governance/FREEZE_PROPOSAL.md`. They are why `BYTECODE_VERSION` is 5.

## Final Principle

The bytecode format should remain:

- simple
- inspectable
- stable enough for tooling

Complex optimizations should not compromise clarity of the instruction model.
