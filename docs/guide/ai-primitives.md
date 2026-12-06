# AI-Native Primitives

These seven stdlib modules are Nodus's answer to the infrastructure that every
production AI system needs: tool dispatch, distributed tracing, idempotency,
memory, and reliability patterns. They ship with `nodus-lang`. Two of them wrap
packages that are not installed by default: `std:retry`'s `retry.call` needs
`pip install 'nodus-lang[retry]'`, and `std:circuit_breaker` needs
`pip install nodus-circuit-breaker`.

All seven are **Experimental** (see
[LANGUAGE_STABILITY_INDEX.md](../governance/LANGUAGE_STABILITY_INDEX.md)).

---

## std:tool — Tool Registry

Registers callable functions as tools discoverable by agents in a local,
MCP-shaped namespaced registry — bridged to the MCP wire protocol by `nodus-mcp`.

```nd
import "std:tool" as tool

fn main() {
    tool.register({
        name: "myapp.search",
        description: "Search the knowledge base",
        handler: fn(args) {
            return "searching for: \(args.query)"
        },
        schema: {
            type: "object",
            properties: { query: { type: "string" } },
            required: ["query"]
        }
    })

    print(tool.invoke("myapp.search", { query: "nodus coroutines" }))
}
```

```
$ nodus run search_tool.nd
searching for: nodus coroutines
```

### A handler takes exactly one parameter: the args record

This is the part worth reading twice, because the natural thing to write is
wrong. The `schema` names the keys of **one record**, and the handler is called
with that whole record — not with one argument per schema key:

```
handler: fn(args) { return args.query }     // correct

handler: fn(query) { ... }                  // WRONG — `query` is the whole record
handler: fn(query, limit) { ... }           // WRONG — refused at registration
```

A handler declaring anything other than one parameter is **refused when you
register it**, naming the contract. The refusal is the *return value* of
`tool.register`, an error value; it is not raised, so a script that ignores the
return value carries on without the tool. Print or check it:

```
tool.register: tool 'myapp.search' handler declares 2 parameters ('query', 'limit'), but a handler is called with exactly one argument: the args record. Take one parameter and read the fields from it, e.g. `fn handler(args) { ... args.query ... }`.
```

A *single* misnamed parameter cannot be refused — `fn(query)` is a legal handler
that happens to receive the record under a misleading name — so it is worth
naming the parameter `args`.

**Tool names must be dotted** (`"myapp.search"`, not `"search"`). The dotted
namespace prevents collisions across modules and is required by the tool registry.
An undotted name is refused the same way, as a returned error value:
`tool.register: tool name 'search' must use dotted namespacing (e.g. 'myapp.tool_name')`.

Tools registered with `tool.register` are available to:
- Other Nodus code in the same run, including imported modules. A tool registered
  from `.nd` does not carry over to the next `run_source()` call on the same
  `NodusRuntime`; tools the host registers from Python do.
- The host Python application via `NodusRuntime.tool_registry`
  (`list_tools()`, `invoke(name, args)`, `has`, `lookup`, `register`, `unregister`)
- MCP servers built with `nodus-mcp` (when configured)

---

## std:identity — Trace and Session IDs

Provides propagation-aware identifiers that flow automatically through all
operations in a session.

```nd
import "std:identity" as identity

let trace = identity.trace_id()       // a UUID under `nodus run`; nil when embedded unless the host sets one
let session = identity.session_id()   // a UUID under `nodus run` and per `nodus serve` session; nil when embedded
let unit = identity.execution_unit_id() // always set; new for every run
```

Under `nodus run`, the trace and session IDs are generated for each run. An
embedding host sets the trace ID with `NodusRuntime.set_trace_id(id)` before
calling `run_source()`; it then stays set for later runs on that runtime. If the
host does not set it, `identity.trace_id()` returns `nil`. `NodusRuntime` has no
setter for the session ID, so `identity.session_id()` is `nil` in an embedded run.
Useful for correlating logs across distributed calls.

---

## std:effects — EXACTLY_ONCE Idempotency

Prevents duplicate side effects when a workflow is retried or replayed.

```nd
import "std:effects" as fx

fn notify(user_id) {
    let action_id = fx.action_id("send-notification", {"user_id": user_id}, "default")
    let status = fx.resolve(action_id)
    if (status.done) {
        return "skipped: already sent"
    }
    fx.pending(action_id, "")
    // ... perform the side effect here ...
    fx.complete(action_id, "success", {"sent_to": user_id})
    return "sent"
}

print(notify("u123"))
print(notify("u123"))
```

```
sent
skipped: already sent
```

The protocol, in order:

- `fx.action_id(action_type, payload, scope)` hashes the three into a string id.
  All three are required; `scope` must be a string.
- `fx.resolve(id)` returns a record `{done, cached}`. `done` is `true` only once
  the action has been completed with status `"success"`; `cached` is the stored
  result, as a record.
- `fx.pending(id, input_hash)` records the attempt. **It must come before
  `complete`**: `complete` on an id that was never marked pending is silently
  ignored, and `resolve` keeps answering `done: false`.
- `fx.complete(id, status, result)` stores the outcome. `result` must be a map
  or record to be kept; anything else is stored as `nil`.
- `fx.get_result(id)` returns the stored result, or `nil`. `fx.store_size()`
  counts the records in the store.

The effect store is injected by the host via `NodusRuntime.set_effect_store(store)`.
Without one, each run gets a fresh in-memory store, so nothing is remembered from
one `run_source()` call to the next. Inject a store to keep it: the same
in-memory store object across calls, or a durable one such as
`nodus_retry.SqliteEffectStore("effects.db")` (nodus-retry 0.2.0 or later).

### @exactly_once annotation

The `@exactly_once` annotation is syntactic sugar over `std:effects` that
automatically wraps a function with action-id generation and effect guards:

```nd
fn payment_api_charge(order_id, amount) {
    print("charging \(order_id)")
    return "charged \(order_id) \(amount)"
}

@exactly_once
fn charge_card(order_id, amount) {
    return payment_api_charge(order_id, amount)
}

// Safe to call multiple times with the same arguments — only runs once.
print(charge_card("order-42", 99.99))
print(charge_card("order-42", 99.99))  // returns cached result immediately
```

```
charging order-42
charged order-42 99.99
charged order-42 99.99
```

The key is the function name plus its arguments: `charge_card("order-43", 99.99)`
runs again. The cached value is whatever the function returned.

**Scope limitation:** by default `@exactly_once` deduplicates within a **single
run only**. Each `run_source()` call, even on the same `NodusRuntime`, starts with
a fresh in-memory effect store, and so does each `nodus run`. To deduplicate
across runs, the host injects a store with `runtime.set_effect_store(store)`;
passing the same store to two runtimes makes them share it. Across process
restarts, the state is lost unless that store is persistent.

This annotation does **not** provide distributed deduplication. For cross-process
or cross-restart idempotency, inject a persistent `EffectStore`:
nodus-retry's `SqliteEffectStore`, or your own object implementing the
`EffectStore` protocol (`resolve`, `pending`, `complete`). `nodus-store-sql`
does not provide one.

---

## std:memory — Shared Namespace Memory

Reads and writes named values across coroutines and workflow steps within
a single runtime session.

```nd
import "std:memory" as mem

// Store a value (values must be JSON-safe: use a map, not a record)
mem.share("session", "user_id", "u123")
mem.share("session", "context", {"topic": "onboarding"})

// Read it back (from any coroutine or step)
print(mem.recall_from("session", "user_id"))
print(mem.recall_all("session"))   // a list of the values, sorted by key

// The namespaced key is "<ns>::<key>"; tag and forget take that full key
mem.tag("session::user_id", ["active", "onboarding"])
mem.forget("session::user_id")
print(mem.recall_from("session", "user_id"))
```

```
u123
[{"topic": "onboarding"}, "u123"]
nil
```

`mem.share(ns, key, value)` stores under the key `ns::key` in one flat store, the
same store `mem.get`, `mem.put`, `mem.delete`, `mem.has` and `mem.keys` use.
`mem.forget(key)` deletes one key and returns whether it existed. `mem.tag(key, tags)`
only stores the tag list under `__nodus_tags__:<key>`; there is no lookup by tag.
A record value is refused with `Memory values must be JSON-safe`.

Namespaces are arbitrary strings that must not contain `::`. By convention:
`"session"` for per-request state, `"agent"` for agent-scoped state, `"workflow"`
for workflow-scoped state. In an embedded `NodusRuntime`, the store lasts across
`run_source()` calls on that runtime.

For persistent memory across sessions, use the `nodus-memory` companion package
(provides vector search, scoring, and feedback).

---

## std:retry — Retry with Policy

Wraps a function call with configurable retry logic. The call is retried when
the function throws.

```nd
import "std:retry" as retry

let tries = {"n": 0i}
let result = retry.call(
    fn() {
        tries["n"] = tries["n"] + 1i
        if (tries["n"] < 3i) { throw "boom" }
        return "ok after \(tries["n"])"
    },
    {"max_attempts": 3i, "backoff_ms": 10i, "exponential_backoff": true}
)
print(result)
```

```
ok after 3
```

The policy must be a **map** (quoted keys). The keys it reads are
`max_attempts` (alias `max`, default 1), `backoff_ms` (alias `delay_ms`,
default 0), `exponential_backoff` and `high_risk_immediate_fail`. Other keys are
ignored without a warning. A string policy is refused:
`retry_call(fn, policy) expects a map as second argument`. When every attempt
fails, the last error is raised.

Instead of the fields, a policy can name one of nodus-retry's named policies:
`{"name": "flow_node_default"}`, or `@retry(name: "no_retry")` on a function.
The names are nodus-retry's, matched case-insensitively: `flow_node_default`
(3 attempts, 200 ms, exponential), `agent_low_medium` (the same),
`agent_high_risk` (1 attempt, fail immediately), `async_job_default` (1 attempt),
`nodus_scheduled_default` (3 attempts, 300 ms, exponential) and `no_retry`. An
unknown name is refused and the error lists the known ones. A name together
with other fields is refused too, rather than the fields being dropped. Through
6.1.0 every named policy failed with a Python error (#1111).

`retry.call` wraps the `nodus-retry` package, which is an optional extra:
`pip install 'nodus-lang[retry]'`. Without it the call fails with
`nodus-retry is required for @retry — install it with: pip install 'nodus-lang[retry]'`,
and `retry.available()` returns `false`. `retry.until` below is written in Nodus
and needs no extra.

### `retry.until` — retry on a *predicate*, not on failure

`retry.call` re-attempts when a call **errors**. A call that returns
successfully but returns something *wrong* — a malformed edit, a
schema-invalid payload, a plan that fails its own check — is not a retry
trigger for it. `retry.until` is that trigger.

```nd
import "std:retry" as retry

fn main() {
    let tries = {"n": 0i}
    let r = retry.until(
        fn() { tries["n"] = tries["n"] + 1i; return tries["n"] },
        fn(value) { return value >= 3i },
        {"max_attempts": 5i}
    )
    print("value=\(r["value"]) satisfied=\(r["satisfied"]) attempts=\(r["attempts"])")
}
```

```
value=3 satisfied=true attempts=3
```

**The failing result reaches the next attempt.** Give the function one parameter
and it receives the previous result — `nil` on the first attempt:

```nd
import "std:retry" as retry

fn main() {
    let seen = []
    retry.until(
        fn(previous) { list_push(seen, previous); return len(seen) },
        fn(value) { return value >= 3i },
        {"max_attempts": 5i}
    )
    print(seen)
}
```

```
[nil, 1, 2]
```

Without that carrier the retry is a blind re-roll, which is the thing the pattern
exists to avoid: re-sending the error is the whole point.

Returns `{value, satisfied, attempts}`. When the predicate never holds,
`satisfied` is `false` and `value` is the last result — exhaustion is a reported
outcome, not an error.

**Bounds.** `{max_attempts, deadline_ms}` mean what `budget { max_iterations,
deadline_ms }` means for a goal, so the two altitudes read alike. **A bound
always applies**: declare neither and an implicit cap of 10,000 attempts is
imposed, because a predicate that never holds is an unbounded loop and that is
precisely what this construct exists to prevent.

**Inside a step body**, which is where most uses of this belong — a step that has
to produce something valid before the steps after it can run:

```nd
import "std:retry" as retry

workflow draft {
    step compose {
        let tries = {"n": 0i}
        let r = retry.until(
            fn() { tries["n"] = tries["n"] + 1i; return tries["n"] },
            fn(value) { return value >= 2i },
            {"max_attempts": 4i}
        )
        return "attempts=\(r["attempts"]) value=\(r["value"])"
    }
}

fn main() {
    let result = run_workflow(draft)
    print(result["steps"]["compose"])
}
```

```
attempts=2 value=2
```

**Which altitude.** `goal … over … { until … }` re-runs a whole *workflow* until
a checkpoint is reached, carrying state across passes durably. `retry.until` is a
bounded in-process loop around a *single call* and persists nothing. Reach for
the goal when the work is a pipeline and you want it resumable; reach for
`retry.until` when it is one call you want validated.

---

## std:circuit_breaker — Three-State Breaker

Protects downstream services from being overwhelmed by failing calls.

```nd
import "std:circuit_breaker" as cb

// Create a named breaker: map form, or cb.create(name, threshold, timeout_secs)
cb.create_config("payment-service", {"failure_threshold": 2i, "recovery_timeout_ms": 30000})

// Call through the breaker. A failing call is returned, not raised.
print(cb.call("payment-service", fn() { throw "downstream failed" }))
cb.call("payment-service", fn() { throw "downstream failed" })

// Inspect state
print(cb.state("payment-service"))   // "closed" | "open" | "half_open"

// While open, a call is refused with an error you can catch
try {
    cb.call("payment-service", fn() { return "ok" })
} catch err {
    print(err)
}

cb.reset("payment-service")          // force back to closed
print(cb.call("payment-service", fn() { return "ok" }))
```

```
record {"kind": "circuit_error", "message": "downstream failed"}
open
Circuit 'payment-service' is open
ok
```

Each state change is also logged to stderr, e.g.
`[CircuitBreaker:payment-service] closed -> open`.

The map form reads `failure_threshold` (default 3) and `recovery_timeout_ms`
(default 60000, rounded down to whole seconds, at least 1). Other keys are
ignored without a warning. `cb.create(name, {...})` with a map as the second
argument does the same as `create_config`.

The circuit breaker is `CLOSED` (allowing calls) → trips to `OPEN` after
`failure_threshold` consecutive failures → the first call after
`recovery_timeout_ms` goes through as a `HALF_OPEN` probe → returns to `CLOSED`
if the probe succeeds, or back to `OPEN` if it fails.

Wraps the `nodus-circuit-breaker` package, which `nodus-lang` does not install:
`pip install nodus-circuit-breaker`. Without it `cb.available()` returns `false`,
`cb.state` returns `"unavailable"`, and `create`, `call` and `reset` return
`{"kind": "dependency_error", "message": "nodus-circuit-breaker package not installed"}`
instead of raising.

---

## std:sys — Versioned Syscall Dispatch

Provides a uniform versioned envelope for system operations, useful when
building APIs that need stable response shapes across versions.

```nd
import "std:sys" as sys

sys.memory_put("api_endpoint", "https://api.example.com")
let result = sys.call("sys.v1.memory.get", {"key": "api_endpoint"})
print(result.status)
print(result.data)
print(sys.call("read_config", {"key": "api_endpoint"}).error)
```

```
ok
record {"value": "https://api.example.com"}
Syscall name must start with 'sys.', got: 'read_config'
```

`sys.call(name, payload)` returns a record `{status, data, error, trace_id}`:
`status` is `"ok"` or `"error"`, and `error` is `nil` or a message string. The
full syscall name, with its version, is the first argument (`"sys.v1.memory.get"`).
The payload is a map or a record (`{"key": "a"}` and `{key: "a"}` both work);
anything else returns an error envelope.
`sys.list()` returns the registered syscalls with their schemas; the built-in ones
are `sys.v1.memory.get`, `.put`, `.delete` and `.recall_from`, and
`sys.memory_get`, `sys.memory_put` and `sys.memory_delete` are shorthands for the
first three. A Python host adds syscalls with
`nodus.services.syscall_runtime.register_syscall(spec, handler)`; that registry
is process-wide.

The version in the name (`v1`) is what lets callers depend on the `{status, data,
error, trace_id}` envelope shape staying stable even as underlying
implementations change.

---

## Combining Primitives

A realistic agent step using several primitives together (needs
`nodus-lang[retry]`):

```nd
import "std:tool" as tool
import "std:retry" as retry
import "std:effects" as fx

fn search_once(query) {
    let action_id = fx.action_id("call-tool", {"tool": "myapp.search", "query": query}, "default")
    let prior = fx.resolve(action_id)
    if (prior.done) {
        return prior.cached.result
    }
    fx.pending(action_id, "")
    let result = retry.call(
        fn() { return tool.invoke("myapp.search", { query: query }) },
        {"max_attempts": 3i, "backoff_ms": 200i, "exponential_backoff": true}
    )
    fx.complete(action_id, "success", {"result": result})
    return result
}

fn main() {
    tool.register({
        name: "myapp.search",
        description: "Search the knowledge base",
        handler: fn(args) {
            print("searching")
            return "results for: \(args.query)"
        },
        schema: { type: "object", properties: { query: { type: "string" } }, required: ["query"] }
    })
    print(search_once("nodus"))
    print(search_once("nodus"))
}
```

```
searching
results for: nodus
results for: nodus
```

The second call does not reach the tool: the effect store already holds the
result. `fx.complete` keeps only a map or record, so the string result is wrapped
in `{"result": ...}` and unwrapped with `prior.cached.result`.

---

## See also

- [standard-library.md](standard-library.md) — full stdlib reference including I/O modules
- [workflows-and-tasks.md](workflows-and-tasks.md) — how goals and workflows use checkpoints
- [embedding-nodus.md](embedding-nodus.md) — set_trace_id, set_effect_store from Python
- [ecosystem.md](ecosystem.md) — nodus-memory, nodus-circuit-breaker, nodus-retry packages

<!-- TESTED 2026-12-02 against nodus-lang 6.1.0 (main, working tree), Windows.
Every nd block run with `nodus.py run`; embedded claims run with NodusRuntime.
Optional packages present: nodus-retry 0.2.0, nodus-circuit-breaker 0.1.0;
their absence simulated by blocking the imports.

F1  std:effects example used fx.action_id with two arguments (scope is required:
    "effect_action_id: scope must be a string"), compared fx.resolve() to strings
    (it returns a record {done, cached}) and called fx.complete(id) (it takes
    id, status, result). Rewritten.
F2  fx.complete on an id never marked pending is silently ignored; resolve keeps
    answering done: false. The pending step is now in the example.
F3  The default effect store is per run, not per NodusRuntime: @exactly_once
    ran again on a second run_source() of the same runtime. NodusRuntime has no
    effect_store= constructor argument; set_effect_store() is the way.
F4  nodus-store-sql provides no EffectStore. nodus-retry's SqliteEffectStore
    does, and deduplicated across two runtimes in a test.
F5  std:identity: embedded, trace_id() is nil unless set_trace_id() was called,
    and session_id() is always nil (no setter). Both are UUIDs under nodus run.
F6  std:memory: a record value is refused ("Memory values must be JSON-safe");
    recall_all returns a list of values, not a map; tag and forget take one full
    key ("session::user_id"), not (ns, key) - the old 3-argument call failed with
    "tag expected 2 args, got 3". tag only stores a list; nothing reads by tag.
F7  std:retry: retry.call refuses a string policy and silently ignores unknown
    map keys (backoff, initial_delay_ms, jitter, retry_on). The named policies
    the page listed (aggressive/standard/conservative/fixed) do not exist.
    {"name": "standard"} failed: "retry_call: invalid policy:
    resolve_retry_policy() takes 0 positional arguments but 1 was given".
    Fixed in #1111: a name selects one of nodus-retry's named policies
    (flow_node_default, no_retry, ...); "standard" is refused by name.
F8  nodus-retry is an optional extra (nodus-lang[retry]), not a required
    dependency; nodus-circuit-breaker is not a dependency of nodus-lang at all.
F9  std:circuit_breaker: the config key is recovery_timeout_ms, not
    reset_timeout_ms; half_open_max_calls is ignored. A failing call is
    returned as {"kind": "circuit_error", ...}, not raised; an open circuit
    raises. State changes log to stderr.
F10 std:sys has no `v1` export ("Missing module export: v1"); the version goes
    in the syscall name. error is a string, not a map.
F11 tool.register refusals (wrong handler arity, undotted name) are returned
    error values, not raised. .nd-registered tools do not survive to the next
    run_source() on the same runtime; Python-registered ones do.
F12 The retry.until-in-a-step example timed out once at the 200 ms nodus run
    default on a cold first run (import + workflow), then passed 3/3.
-->
