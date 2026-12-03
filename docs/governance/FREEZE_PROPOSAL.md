# Nodus Opcode Freeze — v1.0

**Last reviewed:** 2026-12-03, against 6.1.0. The freeze declaration, decisions and
amendments below are dated records; the "Today" column, the stability tables, the
summary counts and the extension process are live, and `nodus_gate --opcodes` checks
the tables and counts against the VM dispatch table.

---

## ✅ FREEZE DECLARED — Nodus v1.0

**Date:** 2026-03-15
**Version:** Nodus v1.0
**BYTECODE_VERSION:** 5 (4 at the freeze; 5 since #969)

The Nodus opcode set is hereby frozen.

### Freeze Summary

| Metric | At v1.0 freeze | Today |
|---|---|---|
| Total opcodes (active) | **47** | **52** |
| Stable | **47** | **52** |
| Provisional | **0** | **0** |
| Removed | 1 (`LOAD_LOCAL`) | 1 (`LOAD_LOCAL`) |
| Total in opcode space | 48 | 53 |

Five opcodes were added after the freeze. Two (`MOD`, `RESET_LOCAL_IDX`) bypassed the
extension process and were recorded retroactively on 2026-08-07; three (the fused
instructions of #969) went through it in 5.17.0 and were promoted to stable in 5.19.0 —
see the amendments near the end of this document.

All opcodes previously classified as provisional have been resolved:

| Opcode | Resolved by | v1.0 Status |
|---|---|---|
| `GET_ITER` | Iterator protocol object (v1.0) | ✅ stable |
| `ITER_NEXT` | Iterator protocol object (v1.0) | ✅ stable |
| `SETUP_TRY` | finally implementation (v1.0) | ✅ stable |
| `POP_TRY` | finally implementation (v1.0) | ✅ stable |
| `FINALLY_END` | New opcode for finally termination (v1.0) | ✅ stable |
| `THROW` | `_op_throw` structured values (v1.0) | ✅ stable |
| `YIELD` | No new opcode needed — decision v0.9 | ✅ stable |
| `BUILD_MODULE` | Module system frozen (v1.0) | ✅ stable |

### What Freeze Means

- **Stable opcodes** are locked. Their names, operand formats, and stack effects will
  not change in any v1.x release.
- **Post-freeze additions** require a `BYTECODE_VERSION` bump, a new entry in
  `BYTECODE_REFERENCE.md`, and an amendment to this document via the extension
  process defined below.
- **Breaking changes** to stable opcode semantics require a major version increment
  (v2.0).
- **Deprecated opcodes** (`LOAD_LOCAL`) retain their tombstone handler permanently;
  the tombstone raises a clear `RuntimeError` directing users to recompile.

---

## Purpose

This document records the stability classification for all opcodes in the Nodus VM
dispatch table. The opcode set was formally frozen at v1.0. After freeze, adding or
removing an opcode requires a bytecode version bump and an amendment to this document.

The three stability classifications used here:

| Class | Meaning |
|---|---|
| **stable** | Behavior is frozen. No breaking changes permitted after v1.0. |
| **provisional** | Behavior may change before promotion (before v1.0 for the original set; after the freeze, until step 6 of the extension process). Embedders should not depend on this opcode's encoding or exact semantics. |
| **deprecated** | Will be removed (at v1.0 for `LOAD_LOCAL`, the only one). Use the replacement opcode listed. |

---

## Freeze Prerequisites

All items below must be resolved before the formal v1.0 freeze can be declared.
Items marked ✅ were completed in v0.8.

- [x] ✅ `LOAD_LOCAL_IDX` migration complete — LOAD_LOCAL_IDX and STORE_LOCAL_IDX are
  now the canonical forms. LOAD_LOCAL removed from VM dispatch table at v1.0;
  replaced with RuntimeError tombstone. BYTECODE_VERSION bumped to 3.
- [x] ✅ `GET_ITER` / `ITER_NEXT` — `pending_get_iter` / `pending_iter_next` flag
  mechanism replaced by a first-class `Iterator` protocol object in v1.0. Both
  opcodes now operate synchronously via `run_closure()`. Promoted to stable at v1.0.
  See `TECH_DEBT.md § "GET_ITER pending_get_iter cleanup"` and v1.0 Decision below.
- [x] ✅ `SETUP_TRY` / `POP_TRY` / `THROW` — `finally` block support implemented at v1.0.
  `SETUP_TRY` extended to two operands (`handler_ip`, `finally_ip`). `POP_TRY` updated to
  redirect to `finally_ip` on normal exit. New `FINALLY_END` opcode added. Handler stack
  extended to 4-tuple. Deferred-return mechanism added to `_op_return`. `BYTECODE_VERSION`
  bumped to 4. See v1.0 Decision below.
- [x] ✅ `BUILD_MODULE` — promoted to stable at v1.0. Module system (live bindings,
  re-exports, circular detection, `std:` stdlib) is feature-complete and frozen.
  See v1.0 Decision below.

---

## Opcode Stability Table

48 total opcodes as of v1.0 (`BYTECODE_VERSION = 4`). (v0.8.0 had 47; FINALLY_END added at v1.0; LOAD_LOCAL removed = net 47 active.) `MOD` and `RESET_LOCAL_IDX` were added later and are included in the tables below, as are the three fused instructions from #969 — 52 active today, 53 total, all stable since 2026-11-26.

### Constants / Literals

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `PUSH_CONST` | `→ val` | **stable** | Core atom. Operand is any Python primitive. |

### Frame Setup

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `FRAME_SIZE` | none | **stable** | Added v0.8. Pre-allocates `locals_array`. First instruction of every function body. |

### Variable Access — Globals / Module

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `LOAD` | `→ val` | **stable** | Walks 4-scope chain (locals→module_globals→functions→host_globals). |
| `STORE` | `val →` | **stable** | Writes to frame locals dict or module_globals. |

### Variable Access — Function Locals (slot-indexed)

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `LOAD_LOCAL_IDX` | `→ val` | **stable** | Added v0.8. Canonical fast path. Slot-indexed read from `frame.locals_array`. Handles Cell unwrapping. |
| `STORE_LOCAL_IDX` | `val →` | **stable** | Added v0.8. Canonical fast path. Slot-indexed write to `frame.locals_array`. Handles Cell boxing. |
| `RESET_LOCAL_IDX` | `→` (no stack effect) | **stable** | Detaches any `Cell` at a local slot so `MAKE_CLOSURE` allocates a fresh per-iteration Cell. Added post-freeze 2026-06-10 (`53da7f7`, PR #244) outside the extension process; recorded 2026-08-07. |
| `LOAD_LOCAL` | `→ val` | ⛔ **removed** | Name-keyed legacy path. Removed from VM dispatch table at v1.0. Handler replaced with RuntimeError tombstone. Replacement: `LOAD_LOCAL_IDX`. |

### Variable Access — Closures

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `LOAD_UPVALUE` | `→ val` | **stable** | Reads from `frame.closure.upvalues[index]` Cell. |
| `STORE_UPVALUE` | `val →` | **stable** | Writes to `frame.closure.upvalues[index]` Cell. |

### Frame / Call Mechanics

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `STORE_ARG` | `val →` | **stable** | Initialises one parameter at function entry. Syncs to both locals dict and locals_array. |
| `POP` | `val →` | **stable** | Discards top of stack. Emitted after statement expressions. |

### Arithmetic

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `ADD` | `a b → a+b` | **stable** | |
| `SUB` | `a b → a-b` | **stable** | |
| `MUL` | `a b → a*b` | **stable** | |
| `DIV` | `a b → a/b` | **stable** | Raises runtime error on division by zero. |
| `MOD` | `a b → a%b` | **stable** | Added post-freeze 2026-05-24 (`7520fc3`, BUG-010) outside the extension process; recorded 2026-08-07. |

### Comparison

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `EQ` | `a b → bool` | **stable** | |
| `NE` | `a b → bool` | **stable** | |
| `LT` | `a b → bool` | **stable** | |
| `GT` | `a b → bool` | **stable** | |
| `LE` | `a b → bool` | **stable** | |
| `GE` | `a b → bool` | **stable** | |

### Unary / Boolean

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `NOT` | `val → bool` | **stable** | Logical negation. |
| `NEG` | `val → -val` | **stable** | Arithmetic negation. |
| `TO_BOOL` | `val → bool` | **stable** | Coerces top of stack to bool. Used in short-circuit tails. |

### Control Flow

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `JUMP` | none | **stable** | Unconditional absolute jump. |
| `JUMP_IF_FALSE` | `val →` | **stable** | Pops and jumps if falsy. |
| `JUMP_IF_TRUE` | `val →` | **stable** | Pops and jumps if truthy. Used in `\|\|` short-circuit. |

### Iteration

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `GET_ITER` | `iterable → Iterator` | **stable** | Produces a first-class `Iterator` object. All paths (list, `__iter__`, `__next__`) resolved synchronously via `run_closure()`. `pending_get_iter` flag removed at v1.0. Promoted to stable at v1.0. |
| `ITER_NEXT` | `Iterator → val \| jump` | **stable** | Calls `iterator.advance()` → `(value, exhausted)`. Pops and jumps to operand on exhaustion; pushes value and advances otherwise. `pending_iter_next` flag removed at v1.0. Promoted to stable at v1.0. |

### Function Calls

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `CALL` | `args… → val` | **stable** | Named function call. Operands: name, arg_count. Handles functions, builtins, closures. |
| `CALL_VALUE` | `callee args… → val` | **stable** | Call a closure value already on the stack. |
| `CALL_METHOD` | `obj args… → val` | **stable** | Method call: pops receiver and args, dispatches by method name. |
| `MAKE_CLOSURE` | `→ closure` | **stable** | Wraps a compiled function with its captured upvalues into a Closure object. |
| `RETURN` | `val →` (frame) | **stable** | Pops return value, restores caller frame. |

### Exceptions

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `SETUP_TRY` | none | **stable** | Pushes a 4-tuple `(handler_ip, finally_ip, stack_depth, frame_depth)`. Two operand forms: `SETUP_TRY handler` (no finally) and `SETUP_TRY handler finally`. Encoding frozen at v1.0. |
| `POP_TRY` | none | **stable** | Pops the current exception handler on clean exit. If `finally_ip != 0`, redirects to finally block instead of advancing ip. Behavior frozen at v1.0. |
| `FINALLY_END` | none (or full return) | **stable** | End of finally block. Completes a deferred RETURN if pending; otherwise ip += 1. Added v1.0. Promoted to stable at v1.0. |
| `THROW` | `val →` | **stable** | Raises a Nodus-level exception. Non-string values preserved as structured payload (`err.kind="thrown"`, `err.payload=value`). Behavior frozen at v1.0. |

### Collections

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `BUILD_LIST` | `items… → list` | **stable** | Operand: item count. |
| `BUILD_MAP` | `k v … → map` | **stable** | Operand: pair count. |
| `BUILD_RECORD` | `k v … → record` | **stable** | Operand: field count. |
| `INDEX` | `seq idx → val` | **stable** | Subscript read. |
| `INDEX_SET` | `seq idx val →` | **stable** | Subscript write. Returns value. |

### Field Access

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `LOAD_FIELD` | `obj → val` | **stable** | Named field read on records and modules. |
| `STORE_FIELD` | `obj val →` | **stable** | Named field write on records. Returns value. |

### Module Construction

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `BUILD_MODULE` | `k v… → module` | **stable** | Constructs a `Record(fields, kind="module")` from key/value pairs on the stack. Module system (live bindings, re-exports, circular detection) is feature-complete and frozen. Promoted to stable at v1.0. |

### Coroutines / Lifecycle

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `YIELD` | `val →` (suspend) | **stable** | Suspends the current coroutine and returns a value to the scheduler. No YIELD_VALUE/SEND opcode needed — send-value path is implicit via `builtin_coroutine_resume()`. Promoted to stable at v1.0. |
| `HALT` | none | **stable** | Terminates the VM execution loop. Emitted once at end of module top-level code. |

### Fused Instructions (#969)

Emitted by the optimizer only. `--no-opt` and a debugged run execute the stable sequence each one replaces.

| Opcode | Stack effect | Classification | Notes |
|---|---|---|---|
| `LOAD_LOCAL_FIELD` | `→ val` | **stable** | `LOAD_LOCAL_IDX slot; LOAD_FIELD name`. Added 2026-11-21 through the extension process (#969); promoted 2026-11-26 after one release cycle. |
| `JUMP_IF_LOCAL_NE_CONST` | none | **stable** | `LOAD_LOCAL_IDX slot; PUSH_CONST c; EQ; JUMP_IF_FALSE t`. Added 2026-11-21 (#969); promoted 2026-11-26. |
| `ENTER` | `args… →` | **stable** | A function's `FRAME_SIZE n; STORE_ARG…` prologue. Added 2026-11-21 (#969); promoted 2026-11-26. |

---

## Summary Counts

| Classification | Count |
|---|---|
| **stable** | **52** |
| **provisional** | **0** |
| removed | 1 (`LOAD_LOCAL`) |
| **Total (active)** | **52** |

(47 at the v1.0 freeze, plus the two post-freeze additions `MOD` and
`RESET_LOCAL_IDX` and the three fused instructions from #969 — see the
amendments below.)

(Stable count — the 47 opcodes active at the v1.0 freeze:
PUSH_CONST, FRAME_SIZE, LOAD, STORE, LOAD_LOCAL_IDX, STORE_LOCAL_IDX,
LOAD_UPVALUE, STORE_UPVALUE, STORE_ARG, POP, ADD, SUB, MUL, DIV, EQ, NE, LT, GT, LE, GE,
NOT, NEG, TO_BOOL, JUMP, JUMP_IF_FALSE, JUMP_IF_TRUE, CALL, CALL_VALUE, CALL_METHOD,
MAKE_CLOSURE, RETURN, BUILD_LIST, BUILD_MAP, BUILD_RECORD, INDEX, INDEX_SET,
LOAD_FIELD, STORE_FIELD, HALT, BUILD_MODULE, YIELD, GET_ITER, ITER_NEXT,
SETUP_TRY, POP_TRY, FINALLY_END, THROW = **47 stable at freeze**.)

Plus two added after the freeze — `MOD` and `RESET_LOCAL_IDX` — and three fused
instructions through the extension process (#969), for **52 active today**, all stable.
See the amendment below.

Totals at freeze: **47 stable**, **0 provisional**, **1 removed** = 47 active + 1 removed = 48 total.
Totals today: **52 stable**, **0 provisional**, **1 removed** = 52 active + 1 removed = 53 total.
(v1.0: YIELD, BUILD_MODULE, GET_ITER, ITER_NEXT promoted to stable. LOAD_LOCAL removed.
 BYTECODE_VERSION bumped 2→3 (LOAD_LOCAL removal) then 3→4 (finally support).
 FINALLY_END added; SETUP_TRY/POP_TRY extended. SETUP_TRY, POP_TRY, FINALLY_END, THROW
 promoted to stable at freeze declaration.)

---

## Freeze Risks

1. ✅ **`LOAD_LOCAL` removal** — complete at v1.0. The three compiler fallback paths were
   confirmed unreachable via audit. The opcode was removed from the VM dispatch table and
   the handler replaced with a RuntimeError tombstone. `BYTECODE_VERSION` bumped to 3.

2. ✅ **`GET_ITER` / `ITER_NEXT` pending_get_iter** — resolved at v1.0. The
   `pending_get_iter` / `pending_iter_next` flags were replaced by a first-class
   `Iterator` protocol object. Both opcodes are now synchronous and stable. No
   observable stack/execution behavior change for correct programs.

3. ✅ **Exception model — finally blocks** — `finally` blocks implemented at v1.0. `SETUP_TRY`
   extended to two operands; `POP_TRY` updated; `FINALLY_END` opcode added; handler stack
   extended to 4-tuple; deferred return mechanism added. `BYTECODE_VERSION` bumped to 4.
   Typed/pattern-matched catches remain post-v1.0.

4. ✅ **`YIELD` coroutine resume** — decision made at v1.0. YIELD is frozen as-is.
   The send-value path via `builtin_coroutine_resume()` is not user-accessible from `.nd`
   source and does not require a dedicated opcode. A `YIELD_VALUE` / `SEND` opcode is
   deferred post-v1.0 if send-value coroutines become a user requirement.

5. **No known duplicate or redundant opcodes.** No merge candidates identified.

---

## v0.9 Opcode Decisions

These decisions were made as part of the v0.9 milestone. All 7 provisional opcodes
remain provisional. Each is targeted for promotion or redesign at v1.0.

### GET_ITER / ITER_NEXT — remains provisional

**v0.9 decision:** Leave `pending_get_iter` / `pending_iter_next` mechanism as-is.
Document the behavior in `INSTRUCTION_SEMANTICS.md`. Cleanup deferred to v1.0.

**Rationale:** The mechanism works correctly. The architectural smell (two execution
paths for the same opcode) does not affect observable behavior for correct programs.
A clean Iterator protocol object (wrapping builtins and closures uniformly, removing
the pending flags and the RETURN handler coupling) is the preferred v1.0 fix.
Estimated v1.0 scope: VM-only change, no compiler or `.nd` source impact.

### GET_ITER / ITER_NEXT — v1.0 Decision

**v1.0 decision:** Iterator protocol cleanup complete. `pending_get_iter` and
`pending_iter_next` VM flags fully removed. Both opcodes promoted to **stable**.

The cleanup introduced a first-class `Iterator` class in `vm.py` wrapping an
`advance_fn: () → (value, exhausted)` callable. All paths (list, `__iter__` closure,
`__next__` closure) produce an `Iterator` object synchronously using `run_closure()`.
The `_op_return` pending-flag post-processing blocks were removed. The `_NO_PENDING`
sentinel and the dead `elif rv is _NO_PENDING` branch in `execute()` were removed.
`Coroutine` dataclass fields `pending_get_iter` and `pending_iter_next` removed.
`save_execution_context()` / `restore_execution_context()` tuples reduced from 7 to 5
fields. 14 pending-flag sites removed across `vm.py`. VM-only change; no compiler or
`.nd` source impact. All 379 tests pass. Coroutine + iteration interaction tests added
(`test_coroutine_iteration_suspend_resume`, `test_coroutine_custom_iterator_suspend_resume`).

**Classification:** → promoted to **stable** at v1.0.

### SETUP_TRY / POP_TRY / FINALLY_END / THROW — v1.0 Decision

**v0.9 decision:** `finally` blocks NOT implemented before v1.0. Deferred to v1.0.

**v1.0 decision:** `finally` block support implemented. All four exception opcodes
promoted to **stable** at v1.0 freeze declaration. Typed/pattern-matched catch is post-v1.0.

**Changes at v1.0:**
- `SETUP_TRY` extended to two operands: `SETUP_TRY <handler_ip> [<finally_ip>]`.
  `finally_ip = 0` means no finally. Handler stack extended to 4-tuple
  `(handler_ip, finally_ip, stack_depth, frame_depth)`.
- `POP_TRY` updated: if `finally_ip != 0`, redirects execution to `finally_ip`
  on normal exit instead of advancing ip.
- New `FINALLY_END` opcode added. Completes a deferred RETURN if `_deferred_return`
  is set; otherwise `ip += 1`.
- `_op_return` updated: detects a pending finally in the current frame and defers
  the return by storing the value in `_deferred_return` and jumping to `finally_ip`.
- ✅ Structured value preservation in `throw` — `_op_throw` now preserves
  Records/lists as `err.payload` with `kind="thrown"`. Fixed in v1.0.
- Typed/pattern-matched catches: post-v1.0.

**BYTECODE_VERSION bumped to 4.** (3 → 4; previous bump 2 → 3 was for LOAD_LOCAL removal.)

### YIELD — remains provisional

**v0.9 decision:** Send-value path is not formalized. `YIELD` remains provisional.

**Current behavior:** `YIELD` suspends the current coroutine and returns a value to the
scheduler. `builtin_coroutine_resume()` can pass a value back into a resumed coroutine
via the stack, but there is no dedicated user-facing opcode for receiving the sent value.

**v1.0 scope:** Evaluate whether a `YIELD_VALUE` / `SEND` opcode is needed for the
coroutine model. If the send-value use case is required before v1.0, a new opcode will
be added via the Post-Freeze Extension Process defined in this document.

**v1.0 Decision:** YIELD frozen as-is. No `YIELD_VALUE` or `SEND` opcode needed.

The send-value mechanism is not user-accessible from `.nd` source. No `.nd` files,
examples, or tests use a `let result = yield expr` pattern. `LANGUAGE_SPEC.md` describes
`yield` only as a suspend mechanism. `builtin_coroutine_resume()` can pass values via the
Python embedding API, but this does not require a new opcode.

Send-value coroutines are deferred post-v1.0. If needed in a future version, a
`YIELD_VALUE` or `SEND` opcode will be added via the Post-Freeze Extension Process.

**Classification:** → promoted to **stable** at v1.0.

### BUILD_MODULE — remains provisional

**v0.9 decision:** Stability classification deferred to v1.0 module system freeze.

**Current behavior:** `BUILD_MODULE` pops `count` key-value pairs, constructs a
`Record(fields, kind="module")`, and pushes it. The `kind="module"` marker activates
module-export semantics in `LOAD_FIELD` and `CALL_METHOD`. The opcode's behavior has
been deterministic and stable since v0.7.

**Rationale:** `BUILD_MODULE`'s stability is coupled to the module system stability
declaration — specifically, whether live bindings, re-exports, or aliasing semantics
will change the Record structure before v1.0. Once the module system is declared
frozen at v1.0, `BUILD_MODULE` will be promoted to stable.

**v1.0 Decision:** BUILD_MODULE promoted to stable. Module system frozen.

The module system is feature-complete:
- ✅ Named exports (`ExportList`, `let x = ... export`)
- ✅ Re-exports (`ExportFrom`)
- ✅ Namespace imports (`import "mod" as ns`)
- ✅ Live bindings (named imports are live references)
- ✅ Circular import detection (`import_state` loading cycle check)
- ✅ `std:` stdlib imports

`BUILD_MODULE` behavior (pop count key-value pairs, construct `Record(fields, kind="module")`)
has been deterministic since v0.7.0. No planned module semantics changes for v1.0 or beyond.
The `Record` structure produced by `BUILD_MODULE` is frozen.

**Classification:** → promoted to **stable** at v1.0.

## Provisional Opcode Resolution (v1.0 complete)

All 7 opcodes that entered v1.0 planning as provisional have been resolved:

| Opcode | Resolved by | Final status |
|---|---|---|
| `GET_ITER` | Iterator protocol cleanup — first-class `Iterator` object | ✅ **stable** |
| `ITER_NEXT` | Iterator protocol cleanup — first-class `Iterator` object | ✅ **stable** |
| `YIELD` | Decision: frozen as-is — no send-value opcode needed | ✅ **stable** |
| `BUILD_MODULE` | Module system frozen at v1.0 | ✅ **stable** |
| `SETUP_TRY` | finally implementation — 2-operand form, 4-tuple handler stack | ✅ **stable** |
| `POP_TRY` | finally implementation — finally_ip redirect on normal exit | ✅ **stable** |
| `FINALLY_END` | New opcode added for finally block termination | ✅ **stable** |
| `THROW` | `_op_throw` structured value preservation (`err.payload`) | ✅ **stable** |

**Zero provisional opcodes remain. Freeze is complete.**

---

## Post-Freeze Extension Process

After v1.0 opcode freeze, new opcodes must follow this process:

1. **Open a GitHub issue** proposing the opcode with:
   - Name and proposed encoding
   - Stack effect (operands consumed, values produced)
   - Motivation and example Nodus source that requires it
   - Alternatives considered
2. **Add to `BYTECODE_REFERENCE.md`** as `provisional` with the same fields as
   existing entries.
3. **Bump `BYTECODE_VERSION`** so existing cached bytecode is invalidated. It is
   defined once, as `NODUS_BYTECODE_VERSION` in `src/nodus/runtime/module.py`; the
   compiler, the bytecode cache and the CLI read it from there (since #969).
4. **Implement the VM handler** (`_op_<name>`) and register it in
   `_build_dispatch_table()`.
5. **Update this document** with the new opcode in the stability table.
6. **After one full release cycle**, promote from `provisional` to `stable`.
7. **Update `BYTECODE_REFERENCE.md`** to reflect the stable classification.

Removing a stable opcode after freeze is not permitted. Deprecated opcodes must
survive at least one full release cycle after deprecation before removal.

### The gate enforces steps 2, 4 and 5

Steps 2, 4 and 5 are checked mechanically by the `--opcodes` phase of the
doc-vs-code gate, which runs in CI as part of `--all`:

```powershell
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --opcodes
```

It reads the dispatch table out of a constructed `VM` and requires
`BYTECODE_REFERENCE.md` §3, the appendix quick table, and the stability tables in
this document to name exactly the same opcodes — plus the declared counts and
`BYTECODE_VERSION` values in both files to match the live ones. It also reads
`INSTRUCTION_SEMANTICS.md`, `BYTECODE.md` and the opcode-set row of
`LANGUAGE_STABILITY_INDEX.md`; `CLAIM_ANCHORS` in `tools/nodus_gate/opcode_phase.py`
lists every sentence it polices, so reword one of them only together with that list. Registering a
handler without documenting it fails CI on the commit that does it, which is the
check that was missing when `MOD` and `RESET_LOCAL_IDX` went in (see the
amendment below).

Steps 1, 3, 6 and 7 remain human judgment. Step 3 in particular is not
mechanised: the gate verifies that the version claimed in the docs is the version
in the code, not that a bump was warranted.

---

## Amendment 2026-08-07 — two opcodes bypassed this process

A doc-vs-code sweep of `docs/runtime/` compared this document's inventory against the
VM dispatch table and found **49 active opcodes, not 47**. Two additions skipped all
seven steps above:

| Opcode | Added | Commit | Category |
|---|---|---|---|
| `MOD` | 2026-05-24 | `7520fc3` (BUG-010, modulo operator) | arithmetic — `%` |
| `RESET_LOCAL_IDX` | 2026-06-10 | `53da7f7` (PR #244) | variable access — detaches a `Cell` at a local slot so each loop iteration captures its own |

Both are stable, reachable, and behaviourally correct. What failed was the record: no
issue proposing them, no `BYTECODE_REFERENCE.md` entry, no `BYTECODE_VERSION` bump, no
amendment here. They are now documented in `BYTECODE_REFERENCE.md` §3 and counted above.

**Decision (2026-08-14): `BYTECODE_VERSION` stays at 4.** It was not bumped
retroactively for either addition and will not be. Bumping it now
would invalidate every cached bytecode file in the field to fix a window that has
already closed for anyone on current 4.x. The residual risk is a *downgrade*: an older
4.x nodus accepts a version-4 cache entry containing `MOD` and fails with
`Unknown opcode: MOD` instead of a clean version-mismatch message. Clearing
`.nodus/cache/` resolves it.

The process gap this exposes is that nothing enforced step 2 or 3 — the freeze was
declared in prose and checked by nobody. A gate comparing `_build_dispatch_table()`
against this document's inventory would have caught both additions the day they landed.
Filed as [#366](https://github.com/Masterplanner25/Nodus/issues/366).

**Closed 2026-08-14.** That gate now exists as `tools/nodus_gate/opcode_phase.py`
and runs in CI — see "The gate enforces steps 2, 4 and 5" above. Re-running it
against the tree as it stood on 2026-08-07 reports both `MOD` and
`RESET_LOCAL_IDX` as undocumented, plus every stale count they left behind.

---

## Amendment 2026-11-21 — three provisional opcodes through the process (#969)

The first additions since the freeze to go through the extension process above:

1. **Proposed** in [#969](https://github.com/Masterplanner25/Nodus/issues/969), with encodings, stack effects, motivation and alternatives.
2. **Documented** as provisional in `BYTECODE_REFERENCE.md` §3, each with a `- Stability: provisional` line.
3. **`BYTECODE_VERSION` bumped from 4 to 5**, so an older VM refuses this bytecode with a clean version mismatch instead of `Unknown opcode`. The version is now defined once, in `nodus/runtime/module.py`, and read by the compiler and the CLI.
4. **Handlers implemented** and registered.
5. **This document updated:** the "Fused Instructions" table above.

Steps 6 and 7 came after one full release cycle; see the next amendment.

**All three are emitted by the optimizer only, never by the compiler.** Their purpose is to run fewer instructions (#173): about 17–18% fewer on the self-hosted frontend.

**The gate changed with them.** `nodus_gate --opcodes` had required the stability tables' *stable* set to equal the dispatch table, and had treated any provisional opcode as a finding. That contradicted step 2 of the process it enforces. It now requires:
- stable plus provisional to equal the dispatch table;
- every provisional opcode to be marked provisional in its `BYTECODE_REFERENCE.md` §3 entry;
- each stable and provisional count stated in prose to match the tables.

---

## Amendment 2026-11-26 — the three fused instructions promoted to stable (#969)

Steps 6 and 7 of the extension process, after one full release cycle: the three
shipped in 5.17.0, and 5.18.0 went out with them unchanged. Each was a decision,
and each rests on the same three facts.

- **No change and no defect during the cycle.** No commit touched their handlers or
  the optimizer patterns that emit them between `v5.17.0` and the promotion, and no
  issue reported one. `tests/test_opcode_semantics_fused.py` compares each against
  the sequence it replaces.
- **Measured, as #969 asked before promotion.** The self-hosted frontend parsing
  `examples/selfhost/parser.nd`, on `main` after 5.18.0, fused and unfused alternately
  in one window, seven runs each, with the bytecode cache bypassed:

  | | instructions | median | best |
  |---|---|---|---|
  | unfused | 3,471,761 | 2.800 s | 2.776 s |
  | fused | 2,857,900 (−17.7%) | 2.648 s (−5.4%) | 2.615 s (−5.8%) |

  The issue's estimate of 17–18% fewer instructions holds. Time falls by less, as
  it predicted, since a fused handler does more work than any one instruction it
  replaces. That is less than the 8–9% measured when they landed (#970).
- **Compile-to-Python depends on `ENTER`.** It does not translate `STORE_ARG`, so
  with fusion off it compiled **0** of the frontend's functions, against 42 with it
  on (2.95 s against 1.48 s). Whatever fusion's own value, the Experimental compiler
  is built on it.

Promotion makes them **stable** in the sense this document gives the word: their
names, operands and stack effects are frozen, and a breaking change needs a major
version. `BYTECODE_VERSION` does not move, since nothing about the encoding changed.
They are still emitted by the optimizer only, so `--no-opt` and a debugged run
execute the stable sequences they replace.

## Version History

| Version | Event |
|---|---|
| v0.8.0 | Initial freeze proposal drafted. 47 opcodes classified. LOAD_LOCAL_IDX and STORE_LOCAL_IDX added. FRAME_SIZE added. LOAD_LOCAL deprecated. Bytecode version bumped to 2. |
| v1.0 | Formal freeze declared 2026-03-15. All 47 active opcodes are stable. Zero provisional opcodes. LOAD_LOCAL removed (tombstone). BYTECODE_VERSION = 4. GET_ITER, ITER_NEXT, BUILD_MODULE, YIELD, SETUP_TRY, POP_TRY, FINALLY_END, THROW all promoted to stable. FINALLY_END opcode added. SETUP_TRY/POP_TRY extended. |
| v4.0.x | `MOD` added 2026-05-24 (`7520fc3`) outside the extension process. Not recorded at the time. |
| v4.0.x | `RESET_LOCAL_IDX` added 2026-06-10 (`53da7f7`) outside the extension process. Not recorded at the time. |
| — | 2026-08-07 doc sweep found both. Inventory corrected to 49 active; amendment added above; #366 filed. BYTECODE_VERSION deliberately left at 4. |
| 5.17.0 | 2026-11-21: `LOAD_LOCAL_FIELD`, `JUMP_IF_LOCAL_NE_CONST`, `ENTER` added as **provisional** through the extension process (#969). BYTECODE_VERSION 4 → 5. 52 active. |
| 5.19.0 | 2026-11-26: the three promoted to **stable** after one release cycle (#969). 52 active, all stable. BYTECODE_VERSION stays 5. |
