# Embedding Nodus

`NodusRuntime` is the Python API for running Nodus scripts from a host
application. Use it to execute scripts, sandbox filesystem access, inject
host-side functions, and enforce resource limits.

For the full constructor and method reference, see
[EMBEDDING.md](../runtime/EMBEDDING.md).

---

## 1. Installation

```
pip install nodus-lang
```

```python
from nodus import NodusRuntime

rt = NodusRuntime()
result = rt.run_source('print("hello from nodus")')
print(result["stdout"])   # hello from nodus
```

---

## 2. run_source() and the result dict

Every `run_source()` call returns a plain dict. The keys are always present
regardless of whether the script succeeded or failed:

```python
# test_01_happy.py
from nodus import NodusRuntime

rt = NodusRuntime()
result = rt.run_source('print("hello from nodus")')
print("Keys:", sorted(result.keys()))
print("ok:", result["ok"])
print("stdout:", repr(result["stdout"]))
print("stderr:", repr(result["stderr"]))
print("stage:", result["stage"])
print("filename:", result["filename"])
print("result:", result["result"])
print("errors:", result["errors"])
print("error:", result["error"])
```

```
Keys: ['diagnostics', 'error', 'errors', 'filename', 'ok', 'result', 'stage', 'stderr', 'stdout']
ok: True
stdout: 'hello from nodus\n'
stderr: ''
stage: execute
filename: <memory>
result: None
errors: []
error: None
```

### Result dict fields

| Field | Type | Description |
|-------|------|-------------|
| `ok` | `bool` | `True` if the script completed without error |
| `stdout` | `str` | Everything printed by `print()` |
| `stderr` | `str` | Diagnostic output (usually empty) |
| `stage` | `str` | Where it ended: `"parse"` or `"execute"`; `"check"` when the program declares an `extern` the runtime has not registered; `"load"` when `run_file` could not read the file |
| `filename` | `str` | Source path (`"<memory>"` for `run_source`) |
| `result` | `any` | Always `None` today; read output from `stdout` |
| `errors` | `list` | Structured errors, one per failure (populated for a parse or run failure; empty when `run_file` cannot read the file, `stage: "load"`) |
| `diagnostics` | `list` | Warnings and hints (usually empty) |
| `error` | `dict\|None` | First fatal error; `None` on success (see below) |

When a spawned coroutine dies with an uncaught error, the dict also carries a
`spawned_errors` list (see §11); the run itself can still be `ok`.

The `ok` field is the primary success indicator. Always check `result["ok"]`
before accessing `result["stdout"]` — on failure, `stdout` captures whatever
the script printed before it died.

`stdout` and `stderr` hold what this run printed, and what a host function printed while
the run was calling it. Runs on different threads each get their own. A thread that a host
function starts is not part of the run, so what it prints goes to your process's stdout.
(Through 6.6.1, runs on different threads could receive each other's output:
GHSA-v7q6-mggc-hf2m.)

### Passing a filename

The `filename` keyword argument labels errors with a useful path instead of
`<memory>`:

```python
result = rt.run_source(source, filename="myscript.nd")
```

It is a label. `run_source` always runs the string you passed, whether or not a
file of that name exists — to run a file's contents, use `run_file`. The one
extra thing a real path buys is import resolution: relative imports in `source`
resolve against that file's directory rather than the process CWD.

> **Before 5.1.0 this was not true.** If `filename` named an existing file, the
> loader read that file and discarded `source`, returning `ok=True` with the
> other program's output ([#521](https://github.com/Masterplanner25/Nodus/issues/521)).
> Which program ran depended on the process CWD. If you are pinned to an older
> release, pass a label that cannot exist on disk — `"<memory>"` or a name with a
> prefix you control.

---

## 3. Handling errors

### Parse errors vs. runtime errors

```python
# test_02_errors.py
from nodus import NodusRuntime

rt = NodusRuntime()

r1 = rt.run_source('let x = @@@')
print("=== Syntax error ===")
print("ok:", r1["ok"])
print("stage:", r1["stage"])
print("error:", r1["error"])

r2 = rt.run_source('let x = nil\nprint(x["key"])')
print("\n=== Runtime error ===")
print("ok:", r2["ok"])
print("stage:", r2["stage"])
print("error:", r2["error"])

r3 = rt.run_source('print(1 / 0)')
print("\n=== Division by zero ===")
print("ok:", r3["ok"])
print("error:", r3["error"])
```

```
=== Syntax error ===
ok: False
stage: parse
error: {'type': 'syntax', 'message': "Unexpected '@' in expression", 'path': '<memory>', 'line': 1, 'column': 9}

=== Runtime error ===
ok: False
stage: execute
error: {'type': 'runtime', 'message': 'Indexing is only supported on lists, maps, and strings', 'path': '<memory>', 'line': 2, 'column': 9, 'stack': ['at <main> (<memory>:2:9)'], 'kind': 'type'}

=== Division by zero ===
ok: False
error: {'type': 'runtime', 'message': 'Float division by zero', 'path': '<memory>', 'line': 1, 'column': 11, 'stack': ['at <main> (<memory>:1:11)'], 'kind': 'math'}
```

### The `error` dict

Two shapes depending on `type`:

**Parse errors** (`type: "syntax"`, `stage: "parse"`):

| Field | Description |
|-------|-------------|
| `type` | `"syntax"` |
| `message` | Human-readable description |
| `path` | Source filename |
| `line` | Line number |
| `column` | Column number |

**Runtime errors** (`type: "runtime"`, `stage: "execute"`):

| Field | Description |
|-------|-------------|
| `type` | `"runtime"` |
| `kind` | Error category: `"type"`, `"key"`, `"index"`, `"name"`, `"call"`, `"math"`, `"runtime"`, `"sandbox"`, `"thrown"`, `"import"` |
| `message` | Human-readable description |
| `path` | Source filename |
| `line` | Line number |
| `column` | Column number |
| `stack` | List of stack-trace strings |

The `kind` field mirrors `err.kind` in Nodus's own `catch` blocks. See
[error-handling.md §4](error-handling.md#4-errkind-reference).

**Import errors** (`type: "runtime"`, `stage: "execute"`) have `kind: "import"`
and are not catchable from inside the script: an `import` must be at the top
level, so it cannot sit inside a `try`.

**An exception raised by a registered function** (§6) has `type: "runtime"` and
no `kind` key, and `line` and `column` are `None`. Read `kind` with
`e.get("kind")`, as the pattern below does.

### Standard error-check pattern

```python
def run_safe(rt, source, filename="<memory>"):
    result = rt.run_source(source, filename=filename)
    if not result["ok"]:
        e = result["error"]
        if e and e["type"] == "syntax":
            raise ValueError(f"Syntax error at {e['path']}:{e['line']}: {e['message']}")
        elif e:
            raise RuntimeError(f"[{e.get('kind', e['type'])}] {e['message']}")
    return result
```

---

## 4. Execution limits

`NodusRuntime` enforces three independent limits. All three can be set at
construction time and overridden per call.

| Limit | Constructor param | Default |
|-------|------------------|---------|
| CPU steps | `max_steps` | 10,000,000 |
| Wall-clock time | `timeout_ms` | `None` (no deadline) |
| Output size | `max_stdout_chars` | 20,000 chars |

> **`timeout_ms` defaults to `None`.** No deadline is applied to a bare `NodusRuntime()`.
> For sandboxed short-lived scripts, pass an explicit `timeout_ms` value at construction time.

Two more limits exist. `max_frames` caps call depth (default 10,000;
overflow fails with `Call stack overflow`), and `max_memory_mb` caps resident
memory (off by default; refused at construction on a platform that cannot
measure it).

```python
# test_04_limits.py
from nodus import NodusRuntime

# Step limit
rt = NodusRuntime(max_steps=1000)
r = rt.run_source("let i = 0\nwhile (true) { i = i + 1 }")
print("=== Step limit ===")
print("ok:", r["ok"])
print("error:", r["error"])

# Timeout
rt2 = NodusRuntime(timeout_ms=50)
r2 = rt2.run_source("let i = 0\nwhile (true) { i = i + 1 }")
print("\n=== Timeout ===")
print("ok:", r2["ok"])
print("error:", r2["error"])

# Stdout cap
rt3 = NodusRuntime(max_stdout_chars=100)
long_line = "x" * 80
r3 = rt3.run_source(f'let i = 0\nwhile (i < 1000) {{ print("{long_line}")\ni = i + 1 }}')
print("\n=== Stdout cap ===")
print("ok:", r3["ok"])
print("error:", r3["error"])
print("stdout length:", len(r3["stdout"]))
```

```
=== Step limit ===
ok: False
error: {'type': 'sandbox', 'message': 'Execution step limit exceeded', 'path': '<memory>', 'line': None, 'column': None, 'kind': 'sandbox'}

=== Timeout ===
ok: False
error: {'type': 'sandbox', 'message': 'Execution timed out', 'path': '<memory>', 'line': None, 'column': None, 'kind': 'sandbox'}

=== Stdout cap ===
ok: False
error: {'type': 'sandbox', 'message': 'stdout limit exceeded', 'path': '<memory>', 'line': None, 'column': None, 'kind': 'sandbox'}
stdout length: 81
```

All three produce `kind: "sandbox"`. They carry no `stack` key and no line,
because these errors originate outside the Nodus VM. The `stdout` field
captures whatever was printed before the limit fired.

### Per-call overrides

Any limit can be overridden for a single call without changing the runtime's
defaults:

```python
# One-off expensive computation
result = rt.run_source(source, max_steps=50_000_000, timeout_ms=5000)
```

Per-call limits do not change the `NodusRuntime` object's defaults; the next
call uses the original construction-time values.

---

## 5. Sandboxing

### Capabilities are denied by default

A `NodusRuntime()` **cannot** run subprocesses, open sockets, or read the process
environment. Grant what the script you are hosting actually needs:

```python
rt = NodusRuntime(allow_subprocess=True, allow_network=True)
```

If you forget, the error names the flag:

```
Blocked: subprocess execution is not granted; pass allow_subprocess=True to NodusRuntime (nodus serve: --allow-subprocess) to allow it
```

The parenthesis is for the same refusal on `nodus serve`, which is granted by a
flag. Match on `error["kind"] == "sandbox"` and the keyword, never the whole
sentence: the parenthesis was added after 6.1.0.

Grant the narrowest set that works — a script that only fetches URLs does not
need `allow_subprocess`.

> **This is embedding-only.** `nodus run` is unchanged: a script you wrote and
> chose to run is not the threat model, hosting code you did not author is. The
> two are separate code paths.
>
> Changing from a previous version? See
> [the migration note](../migration/v5.0-deny-by-default.md).

These three flags are all-or-nothing per category. For per-call decisions — permit
`sp.run(["echo", …])` and refuse `sp.run(["hostname"])` — pass a
`capability_policy`; see
[`docs/design/v5/02-capability-policy.md`](../design/v5/02-capability-policy.md).

**A Nodus program can never write into `.nodus/`**, regardless of flags or
policy. That directory holds the workflow store and graph state, and a guest that
can write there can forge run records.

### Restricting paths with allowed_paths

Pass `allowed_paths` to restrict which directories the script can access:

```python
rt = NodusRuntime(allowed_paths=["/data/safe"])
```

The default is `[os.getcwd()]` at construction time; `allowed_paths=None` lifts
the jail. `writable_paths` narrows which of the allowed paths may be written; each
entry must lie inside `allowed_paths`, or the constructor raises `ValueError`.

### What it blocks

Direct builtin calls — `read_file()`, `write_file()` — are blocked for paths
outside the allowed set:

```
error: {'type': 'sandbox', 'kind': 'sandbox',
        'message': "read_file(path) blocked for path: '/tmp/secret.txt'", ...}
```

### Enforcement coverage

`allowed_paths` is enforced for all filesystem operations — both direct builtin
calls (`read_file`, `write_file`) and stdlib module calls (`fs.read`, `fs.write`,
`fs.append`, `fs.exists`, `fs.listdir`). Path traversal (`../`) is also blocked.

> **v2.1.0 note:** In v2.1.0, `std:fs` module calls bypassed `allowed_paths`
> (BUG-046, [#47](https://github.com/Masterplanner25/Nodus/issues/47)).
> This was fixed in v2.1.1. If you are on v2.1.0, upgrade immediately.

### Choosing which domain surfaces the runtime carries

A different question from the flags above, and worth keeping separate. The flags
answer *what may this program do* — a security decision, denied by default.
`extensions` answers *what is this runtime for* — a composition decision, and
**everything is granted by default**:

```python
NodusRuntime()                          # unchanged: every surface
NodusRuntime(extensions=["workflow"])   # orchestration, and nothing else
NodusRuntime(extensions=[])             # a general-purpose scripting engine
```

Without it, every runtime carries the whole agentic surface — 35 builtins across
workflows, goals and graphs, tools, agents, syscalls and memory actions. If you
are embedding Nodus to evaluate user-supplied expressions or run small scripts,
none of that is reachable from your host and all of it is reachable from the
guest.

The five group names are `workflow`, `tool`, `agent`, `syscall` and `memory`;
`DOMAIN_BUILTIN_GROUPS` in `nodus.runtime.capability` is the published list, with
each group's exact membership. An unknown name is refused at construction rather
than ignored:

```python
NodusRuntime(extensions=["workfow"])
# ValueError: Unknown extension(s): workfow. Known: agent, memory, syscall, tool, workflow.
```

A withheld builtin is a **refusing stub, not an absent name** — the error names
the grant that would restore it, rather than reading as a typo:

```
Blocked: workflow, goal and graph orchestration is not granted; pass extensions=["workflow"] to NodusRuntime to allow it
```

Withholding is enforced, so it does reduce the surface a guest can reach. It is
not a substitute for the capability flags: those bound what a **granted** surface
may do, and the two compose — `extensions=["workflow"], allow_network=True` is a
coherent and common pair.

#### Two things `extensions=[]` leaves behind

Both are deliberate, and both surprise a reader who expects the groups to be the
whole agentic surface. The group names say what they withhold precisely, and
these fall outside:

- **`memory_put`, `memory_get` and the rest of the `memory_*` family.** The
  `memory` group is *memory actions* — the two `action memory` lowerings. The
  `memory_*` builtins are the general-purpose store, isolated per `NodusRuntime`
  since #185 and reaching nothing outside the process, so a runtime narrowed to
  "a general-purpose scripting engine" keeps it.
- **`tool_invoke` on a tool the guest registered, with `tool_register` and the
  rest of the guest-side registry.** A guest tool runs guest code and confers
  nothing the guest did not already have. The `tool` group is the *host's* tool
  surface: `tool_call` (the runtime's own tools, `nodus_execute` among them) and
  any tool you registered with `runtime.tool_registry.register(...)`, which the
  guest reaches with `tool_invoke`. With the `tool` group withheld, `tool_invoke`
  refuses a host-registered tool with the group's own error, and still runs a
  guest-registered one.

What `extensions=` withholds, it withholds everywhere the guest's code runs: in
imported module functions, `std:tools` and `std:agent` included, and in code run
through `nodus_execute`, which runs with the calling program's authority and
remaining budget. Before 6.3.0, neither held; see the security advisories
GHSA-23q4-82vg-4x2v and GHSA-q4rf-c4xg-8hf5.

Both are still governed by a `capability_policy` — `memory.read` / `memory.write`
and `tool.invoke` respectively — so if you want them gone rather than bounded,
that is the mechanism, not `extensions=`.

`DOMAIN_SURFACE_DIVERGENCES` in `nodus.runtime.capability` is the published list
of every such case, each with its reason, and `tests/test_domain_extensions.py`
fails on one that is not recorded there — so a builtin added to a surface's
authority without being added to the surface itself cannot pass quietly.

### Denying a call does not hide the catalogue

Worth knowing before you reach for a `capability_policy`, because the two
mechanisms differ in a way that is easy to assume away. A policy governs
**invocation**; it does not govern **discovery**:

```python
rt = NodusRuntime(capability_policy=DenyList("agent.call"))
rt.register_agent("billing", charge, description="charges customer cards")

rt.run_source('print(agent_call("billing", "{}"))')   # refused
rt.run_source('print(agent_describe("billing"))')     # {"name": "billing",
                                                      #  "description": "charges customer cards", ...}
```

This is deliberate: naming what exists is not reaching it, and hiding the
catalogue while leaving the call ungoverned would be the wrong half. It also
lets a guest degrade gracefully — ask what is available, and adapt.

Be clear on what it does *not* claim, though. `agent_describe` and
`tool_describe` return the description **you wrote** plus the parameter schema,
and `syscall_list` returns which capability each syscall requires. A guest that
can call nothing can still read all of that.

**If that matters, use `extensions=` instead** — it withholds the builtin, so
there is no catalogue behind the name:

```python
NodusRuntime(extensions=[])                 # agent_describe refuses; nothing to read
NodusRuntime(capability_policy=DenyList("agent.call"))   # agent_describe answers
```

#### Run enumeration is yours, and stays yours

The limit of *"naming what exists is not reaching it"*. A guest program can
introspect **itself** completely — `current_workflow_id()`, `workflow_state()`,
`workflow_checkpoints(id)`, `runtime_tasks()` — but there is deliberately no
builtin that lists workflow **runs**, and there will not be one.

Three things decided it, and they are properties of the store rather than
opinions about disclosure:

- every run record carries `workflow_source_code`, so a listing would hand over
  other programs' whole source, not merely their names;
- the store root is CWD-relative and process-global, so *"a run this guest did
  not create"* is the ordinary case, not an exotic one;
- `list_runs()` is an uncached linear scan — 531 ms for 1055 records on a
  developer box — so a guest-callable listing would be a cost the guest
  controls, over a store that grows without bound.

You have three ways to enumerate runs, none of them reachable from a program:

```python
runner.list_runs_filtered(...)   # WorkflowFrameworkRunner, in-process
```
```
nodus workflow runs              # CLI
GET /workflow/runs               # HTTP
```

**If a program of yours needs the list, hand it in** — `initial_globals` puts
exactly the rows you chose in front of it, which is both narrower and clearer
than a builtin that returns whatever the store happens to hold.

---

## 6. Injecting host functions with register_function

`register_function(name, fn, *, arity=None, requires=None, schema=None,
returns_schema=None, rebuild_safe=False)` makes a Python callable available to
scripts as a first-class Nodus function. `requires` names the capability a
`capability_policy` is asked about before each call; `schema` and
`returns_schema` check arguments and return value against Nodus type names.
`rebuild_safe` is below.

An `int` (JSON Schema `"integer"`) parameter accepts a whole number however the
script wrote it: `21i` and `21` both pass, and the callable receives the `int`
`21`, while `21.5` is refused. Every Nodus number literal without the `i` suffix
is a float, so a schema that demanded an int literal would refuse what scripts
naturally write. Tool schemas (`runtime.tool_registry.register`, `tool_register`)
and syscall input schemas follow the same rule (#1160).

```python
# test_05_register.py
from nodus import NodusRuntime

rt = NodusRuntime()

# Zero-arg
rt.register_function("get_version", lambda: "2.1.0", arity=0)
r = rt.run_source('print("version: " + get_version())')
print(r["stdout"])   # version: 2.1.0

# Two-arg
rt.register_function("add_prefix", lambda prefix, s: prefix + s, arity=2)
r2 = rt.run_source('print(add_prefix(">> ", "hello"))')
print(r2["stdout"])  # >> hello
```

```
version: 2.1.0
>> hello
```

### Returning structured data

A Python `dict` returned from a registered function becomes a Nodus `map`
(bracket access). A Python `list` becomes a Nodus `list`:

```python
rt.register_function("get_config", lambda: {"host": "localhost", "port": 5432}, arity=0)

r = rt.run_source("""
let cfg = get_config()
print(cfg["host"])
print(cfg["port"])
print(type(cfg))
""")
print(r["stdout"])
```

```
localhost
5432
map
```

### Python exceptions fail the run

If a registered function raises a Python exception, the script **cannot catch
it**: a `try`/`catch` around the call does not run its `catch` block. The run
stops and returns `ok=False`, with the exception's string as the message. It is
meant for you, the host, not for the script:

```python
def fail_always():
    raise ValueError("Python-side error")

rt.register_function("fail", fail_always, arity=0)

r = rt.run_source("""
try {
    fail()
} catch err {
    print(err.kind)
    print(err.message)
}
""")
print(repr(r["stdout"]))
print(r["error"])
```

```
''
{'type': 'runtime', 'message': 'Python-side error', 'path': '<memory>', 'line': None, 'column': None}
```

If the script should be able to handle a failure, return a value that says so
(a map with an `"error"` key, say) instead of raising.

### Injecting data

Two ways. `initial_globals` (or `host_globals`) on `run_source` / `run_file`
binds names directly:

```python
r = rt.run_source("print(rows)", initial_globals={"rows": [1, 2]})
print(r["stdout"])   # [1, 2]
```

Or register a function that returns the data, which also lets the data change
between calls:

```python
data = {"user": "alice", "role": "admin"}
rt.register_function("get_user", lambda: data, arity=0)

r = rt.run_source("""
let u = get_user()
print(u["user"] + " is " + u["role"])
""")
print(r["stdout"])   # alice is admin
```

### Host functions a rebuild may call again: `rebuild_safe=True`

When a stored workflow run or durable coroutine is resumed, its program is
rebuilt by re-running its top level, and a host function called there runs
again. Each such call is refused, and the resume fails naming it (#917; in 5.x it
ran again with a warning), unless the function is declared safe to repeat:

```python
runtime.register_function("load_config", read_config, rebuild_safe=True)
```

Mark only functions that change nothing: a lookup, a config read. A function that
records, sends or writes belongs in `fn main()`, which a rebuild skips.

### Validation

`register_function` raises `ValueError` on misuse:

```python
try:
    rt.register_function("print", lambda x: None, arity=1)
except ValueError as e:
    print(e)   # Cannot override built-in function: print
```

Other checks: empty name, negative arity, invalid arity type.

---

## 7. Type marshaling

### Nodus → Python (return values from registered functions' perspective)

When a Nodus value is passed to a Python registered function as an argument, or
captured via a callback, it is converted as follows:

| Nodus type | Python type | Note |
|-----------|-------------|------|
| `string` | `str` | |
| `int` | `int` | `42i` → `42` |
| `float` (whole) | `int` | `42` (a float, `42.0`) → `42` (int), not `42.0` |
| `float` (fractional) | `float` | `3.14` → `3.14` |
| `bool` | `bool` | `true` → `True` |
| `nil` | `None` | |
| `list` | `list` | Elements recursively converted |
| `map` / `record` | `dict` | Keys are strings |

```python
# test_06_marshaling.py
from nodus import NodusRuntime

results = {}
rt = NodusRuntime()
rt.register_function("capture", lambda k, v: results.update({k: v}), arity=2)

rt.run_source("""
capture("str",    "hello")
capture("int",    42)
capture("float",  3.14)
capture("bool_t", true)
capture("nil",    nil)
""")
for k, v in results.items():
    print(f"{k}: {v!r}  ({type(v).__name__})")
```

```
str: 'hello'  (str)
int: 42  (int)
float: 3.14  (float)
bool_t: True  (bool)
nil: None  (NoneType)
```

### Python → Nodus (return values from registered functions)

| Python type | Nodus type | Nodus `print()` output |
|------------|-----------|------------------------|
| `str` | `string` | the string |
| `int` | `int` | `42` |
| `float` | `float` | `3.14`; a whole float stays a float (`2.0`) |
| `True` / `False` | `bool` | `true` / `false` |
| `None` | `nil` | `nil` |
| `list` | `list` | accessible via `[i]` |
| `dict` | `map` | accessible via `[key]` |
| `bytes` | `bytes` | prints as hex (`b"ab"` → `6162`) |
| anything else (e.g. `tuple`) | `unknown` | passed through unconverted — avoid |

---

## 8. State isolation

Each `run_source()` call creates a fresh VM. Variables from one call are not
visible in the next:

```python
# test_07_isolation.py
from nodus import NodusRuntime

rt = NodusRuntime()
rt.run_source("let counter = 100")
r2 = rt.run_source("""
try {
    print(counter)
} catch err {
    print(err.kind + ": " + err.message)
}
""")
print(r2["stdout"])   # name: Undefined variable: counter
```

```
name: Undefined variable: counter
```

**Caveat — `std:memory` and agent state persist across calls.** The fresh VM
guarantee applies only to local script variables. `std:memory` belongs to the
`NodusRuntime`, so memory written by one execution is readable by the next call
on the same runtime:

```python
rt = NodusRuntime()
rt.run_source('import "std:memory" as mem\nmem.put("key", "value1")')
r = rt.run_source('import "std:memory" as mem\nprint(mem.get("key"))')
print(r["stdout"])   # value1   (persisted from previous call)
```

A second `NodusRuntime` does not see it (it prints `nil`); each runtime has its
own memory store unless you pass `share_process_state=True` or the same
`memory_store=`. Agent registrations are different: they go to a process-wide
registry shared by every runtime unless you pass `agent_registry=` (see
[agent-host-boundary.md](agent-host-boundary.md)).

If you need isolation between executions, avoid `std:memory` across calls, or
use a fresh `NodusRuntime` per execution.

Two `NodusRuntime` instances are fully independent — registered functions,
`allowed_paths`, and limits do not cross:

```python
rt_a = NodusRuntime()
rt_b = NodusRuntime()
rt_a.register_function("only_in_a", lambda: "from a", arity=0)

print(rt_a.run_source('print(only_in_a())')["stdout"])   # from a

r = rt_b.run_source("""
try {
    only_in_a()
} catch err {
    print(err.kind + ": " + err.message)
}
""")
print(r["stdout"])   # name: Undefined function: only_in_a
```

```
from a
name: Undefined function: only_in_a
```

---

## 9. run_file()

`run_file(path)` reads a `.nd` file from disk and executes it. The result dict
is identical to `run_source()` except `filename` contains the actual file path:

```python
# test_08_runfile.py
import os, tempfile
from nodus import NodusRuntime

script_dir = tempfile.mkdtemp()
script_path = os.path.join(script_dir, "greet.nd")
with open(script_path, "w") as f:
    f.write('let name = "world"\nprint("Hello, " + name + "!")\n')

rt = NodusRuntime()
r = rt.run_file(script_path)
print("ok:", r["ok"])
print("filename:", r["filename"])
print("stdout:", repr(r["stdout"]))
```

```
ok: True
filename: C:\Users\...\greet.nd
stdout: 'Hello, world!\n'
```

**A missing or unreadable file returns a result dict too**, with `stage="load"`
and an `io` error; `run_file` does not raise:

```python
r = rt.run_file("/nonexistent/path/script.nd")
print(r["ok"], r["stage"], r["error"]["kind"])   # False load io
```

If the file exists but has a syntax error, `run_file` returns a normal result
dict with `ok=False, stage="parse"`.

---

## 10. Production patterns

### Reuse one runtime per logical tenant

`NodusRuntime` construction is cheap, but if you're running many scripts with
the same limits and registered functions, reuse one instance. Registered
functions persist across calls on the same instance; state does not.

```python
# One runtime per request handler (or per session, per user, etc.)
class ScriptEngine:
    def __init__(self, db_conn):
        self._rt = NodusRuntime(
            max_steps=2_000_000,
            timeout_ms=2000,
            max_stdout_chars=50_000,
            allowed_paths=["/data/scripts"],
        )
        self._rt.register_function(
            "query",
            lambda sql: db_conn.fetchall(sql),
            arity=1
        )

    def run(self, source: str, filename: str = "<script>") -> dict:
        return self._rt.run_source(source, filename=filename)
```

### Never trust `ok=True` alone for output

A script that prints nothing still returns `ok=True`. A script that prints
partway through before hitting a step limit returns `ok=False` with partial
`stdout`. Always check `ok` before acting on output.

### Normalize errors for display

The `error` dict is for internal logging. Expose a clean message to end users:

```python
def user_message(result: dict) -> str | None:
    if result["ok"]:
        return None
    e = result["error"]
    if not e:
        return "Script failed (unknown error)"
    if e["type"] == "syntax":
        return f"Syntax error on line {e['line']}: {e['message']}"
    kind = e.get("kind", e["type"])
    return f"Runtime error ({kind}): {e['message']}"
```

### Detect sandbox kills

All three limit types produce `kind: "sandbox"`, but so do a refused
capability and a blocked path. Tell them apart by message:

```python
LIMIT_MESSAGES = {"Execution step limit exceeded", "Execution timed out", "stdout limit exceeded"}

def is_limit_exceeded(result: dict) -> bool:
    e = result.get("error")
    return e is not None and e.get("kind") == "sandbox" and e.get("message") in LIMIT_MESSAGES
```

---

## 11. Advanced host API

### Detecting coroutine errors with `on_error`

By default, a coroutine that dies with an uncaught exception prints to stderr and
execution continues. To detect and react to those errors from Python:

```python
errors = []

def handle_error(coroutine, err) -> bool:
    errors.append({"coroutine_id": coroutine.id, "error": str(err)})
    return False  # False = continue running other coroutines; True = stop

rt = NodusRuntime(timeout_ms=None, on_error=handle_error)
result = rt.run_source("""
spawn(coroutine(fn() { throw "oops" }))
spawn(coroutine(fn() { print("I still run") }))
run_loop()
""")

print("Errors caught:", errors)
# Errors caught: [{'coroutine_id': ..., 'error': '...'}]
```

Per-call override: `rt.run_source(source, on_error=my_fn)` overrides the
instance-level `on_error` for that call only.

With or without `on_error`, the run above returns `ok=True`, and each coroutine
error is also listed in `result["spawned_errors"]` (the key is present only when
there is at least one).

---

### Releasing resources with `shutdown()`

When a `NodusRuntime` is no longer needed, call `shutdown()` to release its
reference to the last VM and clear registered tools and host functions:

```python
rt = NodusRuntime(...)
rt.register_function("fetch", my_fetch_fn, arity=1)
# ... use rt ...
rt.shutdown()
# rt should not be used after this point
```

**Note on subprocesses:** `shutdown()` (and `reset()`) kill every process this
runtime started with `subprocess_spawn`, in any run, including on a VM from
`new_vm()`, and join their pump threads. Through 6.1.0 they reached only the
most recent run's processes
([#1107](https://github.com/Masterplanner25/Nodus/issues/1107)). A process that
has already exited is dropped from the runtime's list when the next run
starts, so a long-lived runtime does not accumulate them.

---

### Concurrent async I/O in spawned coroutines

The `subprocess_run_async`, `subprocess_shell_async`, and `http_*_async`
builtins run concurrently from within spawned coroutines. They need the matching
grant (`allow_subprocess=True`, `allow_network=True`); without it, each
coroutine fails with the `Blocked:` error and the run still returns `ok=True`,
with the errors in `spawned_errors`:

```python
import sys
PY = sys.executable.replace("\\", "/")  # forward slashes work on all platforms

rt = NodusRuntime(timeout_ms=None, max_steps=1_000_000, allow_subprocess=True)
result = rt.run_source(f"""
fn fetch(label) {{
    let r = subprocess_run_async(["{PY}", "-c", "import time; time.sleep(1)"])
    print(label)
}}
spawn(coroutine(fn() {{ fetch("a") }}))
spawn(coroutine(fn() {{ fetch("b") }}))
spawn(coroutine(fn() {{ fetch("c") }}))
run_loop()
""")
# Three 1-second subprocesses complete in ~1s total, not ~3s
```

Calling through the module wrapper (`import "std:subprocess" as sp`, then
`sp.run_async(...)`) is concurrent too: the same three coroutines finish in
about 1 s.

---

### Trace IDs and effect stores

For distributed tracing, inject a trace ID before each run:

```python
import uuid
rt.set_trace_id(str(uuid.uuid4()))
result = rt.run_source(source)
# Nodus scripts read it with identity.trace_id() after import "std:identity" as identity
```

For EXACTLY_ONCE idempotency (prevents duplicate side effects on retry). The
import needs the `nodus-retry` package (`pip install nodus-lang[retry]`):

```python
from nodus_retry.effect import InMemoryEffectStore
store = InMemoryEffectStore()
rt.set_effect_store(store)
# Scripts using std:effects will dedup against this store across runs
```

---

### Resuming stored runs with `sweep()` and `new_vm()`

Workflows and durable coroutines can outlive the process that started them, and
resuming one means rebuilding its program on a VM. Let the runtime build that VM:

```python
report = runtime.sweep(min_idle_ms=30_000)   # e.g. from a background loop
vm = runtime.new_vm()                        # for calls that take a VM factory
```

`new_vm()` returns a VM configured as `run_source` configures its own: your
registered functions, `allowed_paths` and the other confinement flags, the
capability policy and approval channel, agents, memory and limits.
`sweep()` runs the workflow runner's sweep with it and returns the report, with
resumed programs' output collected into `report["stdout"]`. Resuming stored
runs is never automatic: you call it.

A bare `VM([], {})` is not a substitute. It has none of your functions, so
resumed code that calls one fails with `Undefined function`, and it is
**permissive by default**, so code your runtime would refuse (reading the
environment, starting a subprocess) runs once it is resumed (#908). Guide for
durable coroutines: [durable-coroutines.md](durable-coroutines.md) §7.1.

---

### Other constructor parameters

Every `NodusRuntime` parameter is keyword-only. Those this page does not cover
above, with their defaults (full reference: [EMBEDDING.md](../runtime/EMBEDDING.md)):

| Parameter | Default | What it does |
|---|---|---|
| `project_root` | `None` | Root for resolving non-relative imports |
| `allow_input` | `False` | Let `input()` read stdin |
| `allowed_commands` | `None` | Allowlist of subprocess programs: a name means the one on the host's `PATH`, a path means that file. Setting it also blocks shell mode |
| `allowed_hosts` | `None` | Allowlist of hostnames for HTTP builtins, redirects included |
| `approval_channel` | `None` | Answers a `capability_policy`'s `ask`; with none, `ask` denies |
| `agent_timeout_ms` | `None` | Bounds the wait on a host agent handler ([agent-host-boundary.md §8](agent-host-boundary.md#8-bounding-a-handler)) |
| `agent_registry` | `None` (process-wide) | A per-runtime agent registry |
| `memory_store` | `None` (own store) | Inject a specific memory store |
| `share_process_state` | `False` | Use the process-wide memory store instead of a per-runtime one |
| `workflow_runner` | `None` (process-wide) | Give this runtime its own workflow runner |
| `worker_dispatcher` | `None` | What honours `step ... with { worker: "name" }` |
| `coroutine_timeout_ms` | `None` | Wall-clock deadline for each spawned coroutine |
| `event_sinks` | `None` | Callables or `emit(event)` objects attached before each run |
| `persist_workflow_source` | `True` | Store the program's source with each workflow run; `False` keeps it out of `.nodus/`, and a `run_source` run then cannot be resumed in another process |
| `compile_functions` | `True` | Compile hot functions to Python; `NODUS_COMPILE_FUNCTIONS=0` turns it off process-wide |

## 12. See also

- [EMBEDDING.md](../runtime/EMBEDDING.md) — full constructor and method reference
- [OPERATOR_OR_EMBEDDER_RUNBOOK.md](../runtime/OPERATOR_OR_EMBEDDER_RUNBOOK.md) — production runbook for embedders
- [error-handling.md](error-handling.md) — `err.kind` reference and throw patterns
- [standard-library.md](standard-library.md) — stdlib functions and their error behavior

---

<!--
TESTED EXAMPLES (9 test files in C:\dev\Nd project\)

test_01_happy.py      — run_source happy path: result dict keys, ok/stdout/stage confirmed
test_02_errors.py     — syntax error (stage=parse), runtime type error, division by zero
test_03b_sandbox.py   — allowed_paths with fs.read: allowed file reads
test_03c_sandbox.py   — allowed_paths with fs.read: forbidden file readable (BUG-046)
test_04_limits.py     — step limit, timeout, stdout cap, per-call override
test_05_register.py   — register_function: zero-arg, two-arg, dict/list return, exception, shadow builtin, data injection
test_06_marshaling.py — Nodus->Python type mapping, Python->Nodus type mapping, whole-float->int
test_07_isolation.py  — state non-persistence, two-instance isolation
test_08_runfile.py    — run_file happy path, missing file raises OSError, syntax error returns result dict
test_09_sandbox_direct.py — allowed_paths: direct builtin blocked, fs.read bypass confirmed

VERBATIM ERROR MESSAGES:
- "Execution step limit exceeded"  (kind: sandbox)
- "Execution timed out"            (kind: sandbox)
- "stdout limit exceeded"          (kind: sandbox)
- "read_file(path) blocked for path: '...'"  (kind: sandbox)
- "Cannot override built-in function: print"  (ValueError from register_function)

BEHAVIORAL FINDINGS (documented, not yet fixed):
F29 (NO LONGER TRUE, 2026-12-02): initial_globals / host_globals DO inject names;
     run_source('print(rows)', initial_globals={"rows": [1, 2]}) prints [1, 2].
F30 (NO LONGER TRUE, 2026-12-02): run_file() on a missing file returns
     ok=False, stage="load", error kind "io"; it does not raise.
F31: Nodus whole-number floats (e.g., 42) marshal to Python int, not float.
     This can cause type confusion when writing Python-side code that consumes
     Nodus output and expects float for all numeric values.

BUG-046 (#47) filed this session:
     allowed_paths is bypassed when scripts call std:fs module functions.
     Root cause: NodusModule.invoke_function creates new VM without forwarding allowed_paths.
     Tracking: https://github.com/Masterplanner25/Nodus/issues/47
-->

<!--
RE-VERIFIED 2026-12-02 against 6.1.0 (main, plus [Unreleased]). Every python
block run against src/ from a scratch directory; outputs above pasted from the
runs. Changed: error-dict key order and messages (syntax, indexing, division is
kind "math"), limit errors carry no `stack` key, import errors are type
"runtime", stage values (check/load, no "compile"), `result` always None,
`errors` populated on parse and run failures (empty at stage load), 35 domain builtins (not 33), marshaling
tables for int/float, per-runtime memory, run_file never raises, shutdown kills
spawned processes, async subprocess example needs allow_subprocess=True, the
std:subprocess wrapper is concurrent too.

F32: An exception raised by a registered host function cannot be caught by
     try/catch in the script. The run returns ok=False, error has no `kind`
     and line/column None. Deliberate since #56/#150 (HostFunctionError
     propagates to the host); the guide used to say the script catches it.
F33: shutdown()/reset() drained only the most recent run's subprocess_spawn
     handles; a process spawned by an earlier run_source on the same runtime
     survived shutdown(). Fixed in #1107: the runtime keeps one list for every
     VM it builds.
F34: Python bytes marshal to a Nodus `bytes` value (prints as hex); a tuple
     arrives unconverted with type() "unknown".
-->

