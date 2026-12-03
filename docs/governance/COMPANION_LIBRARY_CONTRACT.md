# Companion Library Contract

**Last reviewed:** 2026-12-03, against 6.1.0  
**Status:** Governing document  
**Maintainer:** Shawn Knight (Masterplanner25)

This document defines the exact surface a companion library (nodus-mcp, nodus-extension,
nodus-a2a, or any third-party library) may depend on when integrating with nodus-lang.
These APIs are stable for library authors. Everything not listed here is internal.

---

## 1. Discovery contract — how a library is found

A companion library declares itself importable by registering one entry point:

```toml
# In pyproject.toml:
[project.entry-points."nodus.nd"]
my-library = "my_package.nd:get_nd_root"
```

**Contract:**
- The entry-point group is `nodus.nd`. This name is frozen.
- The callable `get_nd_root()` takes no arguments and returns the absolute path to
  the directory containing the library's `.nd` source files.
- The returned path must exist and contain at least one `.nd` file (typically `index.nd`).
- The callable must not raise. If the library is misconfigured, return `None` or raise
  `ImportError` — both cause the import to fail with a clear error.
- After `pip install -e . --no-deps` the entry point is immediately active.

**What nodus-lang guarantees:**
- `import "my-library"` resolves by calling `get_nd_root()` and loading `index.nd`.
- `import "my-library:submodule"` loads `submodule.nd` from the same directory.
- Resolution happens via `importlib.metadata.entry_points(group="nodus.nd", name=name)`.
- The resolution logic is tested and stable (see `test_third_party_module_resolution.py`).

---

## 2. Tool registration contract — how a library exposes tools to Nodus scripts

A library registers Python callables as tools via `NodusRuntime.tool_registry`:

```python
from nodus import NodusRuntime

rt = NodusRuntime(timeout_ms=None)
rt.tool_registry.register({
    "name": "mylib.greet",     # must be dotted namespace
    "handler": my_python_fn,
    "description": "Greet a user",
    "schema": {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"]
    },
})
```

**Contract:**
- `NodusRuntime.tool_registry` is a `ToolRegistry` instance. The interface is:
  `register(metadata)`, `unregister(name)`, `invoke(name, args)`, `lookup(name)`,
  `list_tools()`, `has(name)`.
- Tool names must be dotted (`"mylib.greet"`, not `"greet"`). This is enforced.
- Python-registered tools persist across `run_source()` calls on the same runtime instance.
- Nodus scripts call tools via `std:tool`: `tool.call("mylib.greet", {name: "Alice"})`.
- The tool schema is validated at registration time, not at call time.

**What nodus-lang guarantees:**
- `ToolRegistry` interface is stable (Stable tier in LANGUAGE_STABILITY_INDEX.md).
- Tool calls from Nodus scripts reach the registered Python handler.
- Handler exceptions are caught and translated to Nodus error records (`kind: "runtime"`,
  the exception's message preserved), which the script can `catch`. A *host function*
  that raises behaves differently — see §7.

---

## 3. Host function registration contract — lower-level than tools

For library internals that should not be user-visible as `std:tool` tools:

```python
rt.register_function("_mylib_internal", handler_fn, arity=2)
```

**Contract:**
- `register_function(name, fn, arity)` is Stable. `arity` (and every parameter after
  `fn`) is keyword-only: `arity=2`, as above; a positional `2` is a `TypeError`.
- Host functions are called from Nodus scripts by name: `_mylib_internal(a, b)`.
- Cannot shadow builtin names. Raises `ValueError` if attempted.
- Arguments are marshaled Python→Nodus automatically (see §5).

---

## 4. Runtime invocation contract — what a library may call on the runtime

A companion library's Python code may call:

| API | Tier | Notes |
|-----|------|-------|
| `NodusRuntime(...)` constructor | Stable | All constructor params documented in LANGUAGE_STABILITY_INDEX.md |
| `rt.run_source(source, ...)` | Stable | Returns `{ok, stdout, stderr, error}` dict |
| `rt.run_file(path, ...)` | Stable | Returns same dict; ok=False for missing files |
| `rt.register_function(name, fn, arity)` | Stable | |
| `rt.tool_registry.register/invoke/...` | Stable | |
| `rt.set_trace_id(id)` | Mostly Stable | |
| `rt.set_effect_store(store)` | Mostly Stable | |
| `rt.reset()` | Stable | |
| `rt.shutdown()` | Stable | |
| `rt.active_vm()` | Mostly Stable | Added v5.0.1. The accessor is supported; the `VM` it returns is Internal — read-only inspection, do not modify. (This row named `rt.last_vm`, which was renamed `_last_vm` in 4.0.1 (PR #200) and removed in 6.0.0, D3.) |

**What a library must NOT do:**
- Import from `nodus.vm.vm` or `nodus.runtime.scheduler` directly for production code.
  These are internal. Anything accessed through them has no stability guarantee.
- Modify the state of the VM `rt.active_vm()` returns.
- Depend on `nodus.tooling.*` (tooling modules are CLI-facing, not library-facing).

---

## 5. Type marshaling contract — Python↔Nodus value translation

When Python and Nodus values cross the boundary:

| Python type | Nodus value | Notes |
|-------------|-------------|-------|
| `None` | `nil` | |
| `bool` | `bool` | |
| `str` | `string` | |
| `int` | `int` | |
| `float` | `float` | A whole float stays a float: `42.0` arrives as `42.0`, `type()` `"float"` |
| `list` | `list` | Elements recursively marshaled |
| `dict` | `map` | Keys stringified |

The other direction, a Nodus value passed to a host function: a record arrives as a
`dict` of its fields, and a **whole-number float arrives as `int`** (`42.0` → `42`).

Until 2026-12-03 this table said a whole Python float arrives in Nodus as `int`, and
listed the record row as if it ran Python → Nodus. Measured against 6.1.0: a host
function returning `42.0` gives `type()` `"float"`, as `docs/guide/embedding-nodus.md §7`
already said.

This marshaling happens automatically for host functions and tool handlers.
The full table is in `docs/guide/embedding-nodus.md §7`.

---

## 6. `.nd` module authoring contract — what a library's Nodus code may use

A library's `.nd` files ship inside the package and are importable as:
`import "my-library"` or `import "my-library:submodule"`.

**Contract:**
- `.nd` files may use any **Stable** language surface (see LANGUAGE_STABILITY_INDEX.md).
- `.nd` files may call host functions registered by the library's Python `attach_to_runtime()`
  or equivalent setup function.
- `.nd` files must not depend on internal builtins (names starting with `_`).
- `.nd` files should use the `_mylib_` prefix convention for host function names to avoid
  collision with the `std:` namespace and user-defined names.

---

## 7. Error translation contract

When a Python **host function** (`register_function`) raises, the exception is not
catchable by the script: the run ends, and the host gets a failed result.

```python
# Python:
def my_fn(arg):
    raise ValueError("bad input")

# run_source(...) returns ok=False, with
# error == {'type': 'runtime', 'message': 'bad input', 'path': ..., 'line': None, 'column': None}
```

This is deliberate (#56/#150: a host function's failure propagates to the host), and
is recorded as finding F32 in `docs/guide/embedding-nodus.md`. The error has no `kind`
key (it carries `type: "runtime"` and the exception's message), so read it with
`error.get("kind")`. A **tool handler** that raises is different:
the script receives a catchable err record (§2).

Until 2026-12-03 this section said the script receives an err record with
`kind="host_error"`. No such kind exists in `src/nodus/`; measured against 6.1.0.

Libraries should raise standard Python exceptions; the message is preserved. Stack
traces from Python are NOT forwarded to Nodus scripts.

---

## 8. Compatibility promises

| What | Promise |
|------|---------|
| `nodus.nd` entry-point group name | **Frozen.** Will not change. |
| `NodusRuntime` public API | **Stable.** Breaking changes require major version bump. |
| `ToolRegistry` interface | **Stable.** |
| `register_function` interface | **Stable.** |
| Type marshaling rules | **Stable.** |
| `.nd` stable language surface | **Stable.** |
| Host function name collision behavior | **Stable.** Raises `ValueError`. |
| Internal VM/scheduler APIs | **No promise.** Not part of the contract. |

**Versioning:** The companion library contract version matches the nodus-lang version
that introduced each stability guarantee. A library that depends only on this contract
will work on any nodus-lang version ≥ the version where the feature it uses became Stable.

---

## 8b. Naming rule — reserved construct names

**A first-party distribution named `nodus-<X>`, where `<X>` is a Nodus keyword or
core construct, must be the implementation of `<X>` or must not use the name.**

The reserved set is the language's own vocabulary — `workflow`, `goal`, `step`,
`task`, `state`, `checkpoint`, `agent`, `tool`, `channel`, `coroutine` — plus
anything `nodus <cmd>` names. A package that merely *works with* `<X>`, or
implements the same idea for a different host, needs a different word.

**Why this is a rule and not a preference.** A package name in this ecosystem is
read as *"the Nodus X"*. That reading caused a documented failure, recorded in
`EXTERNAL_AUDIT_LEDGER.md` as Audit 03 F1: an architecture audit of Nodus
attributed the standalone `nodus-workflow` package's design to the language core,
concluded the project had *"forked its own thesis"*, and made resolving it its top
recommendation of five. It entered the ledger as a **confirmed** finding and stood
for months.

Three things that failure teaches, and each rules out a cheaper fix:

- **Metadata does not reach the reader who matters.** The auditor never opened the
  PyPI page. They read directory names and file contents. A corrected `summary`
  field would have changed nothing.
- **Renaming the import does not either.** `nodus_workflow` → `nodus_lang_workflow`
  shipped on 2026-05-31 (NAME-COL-001) *specifically* to disambiguate these two.
  The audit was written two and a half months later and was still misled.
- **The reader is often an agent.** This project ships `llms.txt`,
  `llms-full.txt` and an `AUDIT_INDEX.md` of prompts for source-analysing agents;
  they are a deliberately courted audience. A collision that survives an
  import-level rename and still misleads one is aimed squarely at that audience,
  and it repeats — the next agent meets the same two names with nothing new to
  tell them apart.

**Resolved instance.** `nodus-workflow` → **`nodus-flow`** (0.2.0, 2026-08-26).
The old name is retained as a deprecation alias that depends on `nodus-flow`,
warns once on import, and whose project page's first line says it is not the
engine behind the `workflow` keyword. Holding the name also stops a third party
taking it — which is the second reason not to simply delete a misnamed project.

**When renaming under this rule:**

1. Publish under the new name.
2. Keep the old distribution as an alias that depends on the new one and ships a
   re-export module, so `import` keeps working and not only `pip install`. Verify
   both the top-level and the `from <old>.<sub> import ...` spellings against the
   built wheel — the latter needs the submodules registered in `sys.modules`, not
   merely bound as attributes.
3. Say on the old project page what the reader who guessed that name actually
   wants.

**Second resolved instance:** #477 (closed 2026-08-26) — the A2A wire protocol
had declared the taken name `nodus-a2a`. It is published as `nodus-a2a-wire`, with
the module `nodus_a2a_wire`: renaming the distribution alone would not have been
enough, because both projects shipped a module called `nodus_a2a` and installing
one over the other deleted the other's classes.

---

## 9. Minimum viable companion library structure

```
my-library/
  pyproject.toml          # declares nodus.nd entry point
  my_package/
    __init__.py
    nd.py                 # exports get_nd_root()
    nd/
      index.nd            # main .nd module
      submodule.nd        # optional
  tests/
    test_entry_point.py   # verifies entry point resolves
    test_integration.py   # verifies import + tool invocation
```

See `docs/guide/library-entry-points.md` for the full authoring guide.

---

## Related documents

- `docs/guide/library-entry-points.md` — entry-point authoring guide (how-to)
- `docs/guide/embedding-nodus.md` — NodusRuntime embedding guide
- `docs/guide/ai-primitives.md` — std:tool usage from Nodus scripts
- `docs/governance/LANGUAGE_STABILITY_INDEX.md` — stability tiers for all surfaces
- `docs/governance/ECOSYSTEM_BOUNDARY.md` — what the Nodus ecosystem is/isn't
- `docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md` — per-library readiness
