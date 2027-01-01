# Operator / Embedder Runbook

**Last reviewed:** 2026-12-02, against 6.1.0
**Status:** Governing document
**Maintainer:** Shawn Knight (Masterplanner25)

This runbook is for engineers who embed Nodus in a host application or operate a
service built on Nodus. It covers: setup, configuration, monitoring, troubleshooting,
and upgrade procedures.

---

## 1. Embedding setup

### 1.1 Install

```bash
pip install nodus-lang
```

For the FastAPI/Uvicorn server stack (experimental):
```bash
pip install "nodus-lang[server]"
```

Pin the version you tested against in production (`nodus-lang==X.Y.Z`; see §6).

### 1.2 Minimal embedding

```python
from nodus import NodusRuntime

runtime = NodusRuntime(
    max_steps=100_000,
    timeout_ms=5_000,
    allowed_paths=["/app/scripts"],
    allow_input=False,
    max_frames=500,   # tighter than the 10,000 default
)
result = runtime.run_source(source_code)
if not result["ok"]:
    logger.error("script_failed", error=result["error"], stderr=result["stderr"])
```

### 1.3 Construction once, run many times

`NodusRuntime` is designed to be constructed once and reused across multiple `run_source()`
calls. Each call is independent — globals are not shared between calls. The runtime caches
compiled module bytecode across runs.

`runtime.reset()` releases the runtime's reference to the last run's VM, so it can be
garbage-collected, after killing any subprocesses that run started with
`subprocess_spawn`. It does not clear registered host functions or any module cache.

---

## 2. Configuration reference

| Parameter | Type | Default | When to change |
|-----------|------|---------|----------------|
| `max_steps` | `int \| None` | `MAX_STEPS` (~10M) | Lower for untrusted/short-running scripts |
| `timeout_ms` | `int \| None` | `None` (no deadline) | Pass an explicit value (e.g. `5000`) for short-lived sandboxed scripts. The default `None` is correct for servers, loops, and MCP/A2A hosts. Cooperative sleep time is excluded from the budget — only active instruction execution counts (SCHED-001 fixed). |
| `max_stdout_chars` | `int \| None` | `MAX_STDOUT_CHARS` (20,000) | Lower for log-constrained environments. Exceeding it fails the run (`stdout limit exceeded`); it does not truncate |
| `project_root` | `str \| None` | `None` | Set to project directory when scripts use imports |
| `allowed_paths` | `list[str] \| None` | `[os.getcwd()]` (CWD jail) | Default jails to working directory. Pass `None` to allow unrestricted access. Set explicit paths for untrusted scripts that need access outside CWD. |
| `writable_paths` | `list[str] \| None` | `None` (everything readable) | Narrow writes to a subset of `allowed_paths`. See §3.3.1a-2 |
| `allow_input` | `bool` | `False` | Keep `False`; set `True` only for interactive use cases |
| `max_frames` | `int \| None` | `None` → `MAX_STACK_DEPTH` (10,000) | Tighten to 200–1000 for untrusted code. This is the only limit left when `max_steps` and `timeout_ms` are both `None` |
| `allow_subprocess` | `bool` | **`False`** (#405) | Set `True` only if scripts must shell out |
| `allow_network` | `bool` | **`False`** (#405) | Set `True` only if scripts must make HTTP calls |
| `allow_env` | `bool` | **`False`** (#405) | Set `True` only if scripts must read host environment variables |
| `allowed_commands` | `list[str] \| None` | `None` (any command) | Allowlist executables when `allow_subprocess=True` |
| `allowed_hosts` | `list[str] \| None` | `None` (any host) | Allowlist hosts when `allow_network=True` |
| `capability_policy` | `CapabilityPolicy \| None` | `None` (no policy; the Floor still applies) | Install one to refuse capabilities that have no `allow_*` flag. See §3.3.1a |
| `approval_channel` | `ApprovalChannel \| None` | `None` | Supply one for a policy that answers `ask`; without it, `ask` denies |
| `max_memory_mb` | `float \| None` | `None` (no ceiling) | Bounds how far one run may grow the process's resident memory. Refused at construction where the platform cannot measure it |
| `agent_timeout_ms` | `int \| float \| None` | `None` (unbounded) | Default deadline for host agent handlers; a tighter step `timeout_ms` wins |
| `memory_store` | `MemoryStore \| None` | `None` (a store of its own) | Pass the same store to two runtimes to share memory deliberately |
| `agent_registry` | `dict \| None` | `None` (process-wide registry) | Pass one to scope agents per runtime |
| `workflow_runner` | runner \| `None` | `None` (process-global runner) | Give each runtime its own when several in one process must not share a store |
| `worker_dispatcher` | `None` or an object with `.submit` | `None` | Set to honour `step ... with { worker: "name" }`; `WorkerPool` is the one in the tree |
| `on_error` | `callable \| None` | `None` | Set to observe spawned-coroutine failures as they occur |
| `coroutine_timeout_ms` | `int \| None` | `None` | Per-coroutine deadline |
| `event_sinks` | `list \| None` | `None` | Attach runtime event sinks for monitoring |
| `extensions` | `list[str] \| None` | `None` (every surface) | Name the domain surfaces this runtime carries — `workflow`, `tool`, `agent`, `syscall`, `memory`. See §2a |
| `share_process_state` | `bool` | `False` (isolated, #185) | Leave `False` in any multi-tenant host: `True` restores the pre-5.0.3 process-global memory store, which a guest can *write* via `memory_put`, so two runtimes become a channel between their tenants. Pass `memory_store=` instead to share deliberately |
| `compile_functions` | `bool` | `True` (#173, since 5.19.0) | Compiles hot eligible functions to Python; behaviour, errors, instruction counts and limits are unchanged, only speed. `False` runs everything interpreted. **`NODUS_COMPILE_FUNCTIONS=0` is the operator's switch:** it turns compilation off for every runtime in the process without a code change, and overrides this argument. |
| `persist_workflow_source` | `bool` | `True` (#499) | Set `False` for a runtime running code its host did not author. A workflow run persists a **verbatim copy of the whole module source** under `.nodus/graphs/` as its cross-process rebuild handle; opting out means a run cannot be rebuilt in another process |

> **Event retention is bounded, and VM bookkeeping is off unless observed.** The bus
> keeps the most recent 50,000 events (`NODUS_EVENT_HISTORY` to change it, `0` to keep
> none while still feeding sinks), and `vm_call` / `vm_return` / `vm_instruction_batch`
> are emitted only when a sink is attached or `NODUS_TRACE_VM_EVENTS=1` is set.
>
> This matters for the long-lived-runtime pattern below: before #522 each run's VM held
> its entire event history until collected — 74 MB per 3M instructions, about 23 bytes
> per instruction executed — with no consumer on the default path. `function_calls`,
> `returns` and `instructions_executed` are counters kept independently of the bus, so
> `get_execution_stats()` is unaffected. See
> [RUNTIME_EVENTS.md](RUNTIME_EVENTS.md#retention).

> **The three `allow_*` capability switches deny by default** as of v5.0.0 (#405).
> A bare `NodusRuntime()` cannot start subprocesses, open network connections, or read
> the process environment; grant explicitly with
> `NodusRuntime(allow_subprocess=True, allow_network=True)`. `allowed_paths` is
> unchanged — it already defaulted to a CWD jail.
>
> This paragraph said the opposite ("default to permissive") from v5.0.0 until v5.3.0.
> That was true through v4.2.0. **Advice written against the old default is backwards**,
> including "a bare runtime can shell out", which several documents relied on. The CLI is
> deliberately unaffected: it builds a `VM` directly and never constructs a
> `NodusRuntime`, because what deny-by-default protects is work you did not fully author.
>
> **And the table above still said `True` for the seven releases after that** — the 5.3.0
> correction fixed this paragraph and left the row a reader actually scans. One question answered in two
> places, one of them updated, which is this codebase's signature defect shape in
> documentation form. The defaults were re-read off `NodusRuntime.__init__` rather than
> either copy.

---

## 2a. Choosing which domain surfaces the runtime carries

A different question from the `allow_*` flags, and it defaults the other way. The flags
answer *what may this program do* — a security decision, denied by default. `extensions`
answers *what is this runtime for* — a composition decision, and **everything is granted
by default**, so no existing runtime loses a surface:

```python
NodusRuntime()                          # unchanged: every surface
NodusRuntime(extensions=["workflow"])   # orchestration, and nothing else
NodusRuntime(extensions=[])             # a general-purpose scripting engine
```

Without it every runtime carries the whole agentic surface — 35 builtins across
workflows, goals and graphs, tools, agents, syscalls and memory actions. If you embed
Nodus to evaluate user-supplied expressions, none of that is reachable from your host and
all of it is reachable from the guest.

`DOMAIN_BUILTIN_GROUPS` in `nodus.runtime.capability` is the published list, with each
group's exact membership — read it rather than transcribing names here. An unknown group
name is refused at construction, listing the known ones, so a typo cannot silently
withhold the surface it meant to grant.

A withheld builtin is a **refusing stub, not an absent name**, and the refusal names the
grant that restores it:

```
Blocked: workflow, goal and graph orchestration is not granted;
         pass extensions=["workflow"] to NodusRuntime to allow it
```

Withholding is enforced, so it does narrow what a guest can reach — but it is not a
substitute for the capability flags, which bound what a *granted* surface may do. The two
compose: `extensions=["workflow"], allow_network=True` is a coherent and common pair.

> **`max_frames=None` means `MAX_STACK_DEPTH` (10,000)**, the same cap the CLI applies,
> so runaway recursion raises `Call stack overflow` even with `max_steps=None` and
> `timeout_ms=None`. Through v4.1.1 it meant *no cap at all* and that configuration grew
> frames until the process ran out of memory — if you are pinned to 4.1.1 or earlier, pass
> `max_frames` explicitly. See [#350](https://github.com/Masterplanner25/Nodus/issues/350).

---

## 3. Monitoring

### 3.1 Success/failure rate

Check `result["ok"]` on every `run_source()` call and emit a metric or log entry.

```python
result = runtime.run_source(code)
metrics.increment("nodus.run", tags={"ok": str(result["ok"])})
if not result["ok"]:
    logger.warning("nodus.run.failed", error=result["error"])
```

### 3.2 Resource limit hits

A limit hit comes back as `ok=False` with an `error` dict whose `kind` is `"sandbox"`.
The class name `RuntimeLimitExceeded` does not appear in the result. Track limit hits
separately from script errors — they indicate scripts that are too slow or too big, not
script bugs.

Capability refusals share `kind="sandbox"`, so the message is what tells a limit hit
apart:

```python
from nodus import NodusRuntime

LIMIT_MESSAGES = (
    "Execution step limit exceeded",
    "Execution timed out",
    "stdout limit exceeded",
    "Call stack overflow",
    "Memory limit exceeded",
)

def is_limit_hit(result):
    error = result.get("error") or {}
    return (
        not result["ok"]
        and error.get("kind") == "sandbox"
        and error.get("message", "").startswith(LIMIT_MESSAGES)
    )

runtime = NodusRuntime(max_steps=1_000)
result = runtime.run_source("let i = 0i\nwhile (true) { i = i + 1i }")
print(is_limit_hit(result), result["error"]["message"])
result = runtime.run_source('env_get("HOME")')
print(is_limit_hit(result), result["error"]["message"])
```

```
True Execution step limit exceeded
False Blocked: environment variable access is not granted; pass allow_env=True to NodusRuntime (nodus serve: --allow-env) to allow it
```

These five messages are the ones `max_steps`, `timeout_ms`, `max_stdout_chars`,
`max_frames` and `max_memory_mb` produce; the memory one continues with the
measured growth.

### 3.3 Sandbox violations

`kind="sandbox"` in the error indicates a script tried to access a restricted resource,
or hit a limit (§3.2).

**What a refusal promises — and what it does not.** Two fields are contractual:

| Field | Promise |
|---|---|
| `error["kind"]` | `"sandbox"` for every capability refusal. Classify on this. |
| `error["message"]` | **Contains the name of the flag that grants the capability** — `allow_subprocess`, `allow_network`, `allow_env`. |

The *wording* around the flag name is not contractual and has changed more than
once. A refusal now reads `Blocked: subprocess execution is not granted; pass
allow_subprocess=True to NodusRuntime (nodus serve: --allow-subprocess) to allow it`.
When v5.0.0 first rephrased refusals, an embedder matching the old sentence saw four
confinement tests go red while its guest was fully confined — the refusals were firing
correctly, with `kind: "sandbox"` and `capability_denied` on the event bus. Match on
`kind` and on the flag keyword (`allow_subprocess`, `allow_network`, `allow_env`),
never on the sentence.

`tests/test_downstream_contracts.py` pins both fields.

### 3.3.1 Enumerating the gated surface

To assert confinement from your own test suite, read the gate list as data rather
than scraping our source:

```python
from nodus.runtime.capability import GATED_BUILTINS, GATED_BUILTIN_NAMES

GATED_BUILTIN_NAMES                     # frozenset of all 31 gated builtins
GATED_BUILTINS["allow_subprocess"].names       # the 7 subprocess builtins
GATED_BUILTINS["allow_network"].capability     # "network" — the event-bus label
```

Each entry carries `flag`, `capability`, `description`, `arity` and `names`. The
registry builds its refusing stubs from this same data, so the published list and
the enforced gate cannot disagree.

Added in v5.0.1. Before it, the only route was a regex over
`BuiltinRegistry.register_all` — which broke on the v5.0.0 refactor that moved the
names into the `else:` branch, and began capturing flag names out of the denial
helper and reporting them as leaked builtins.

Note that `GATED_BUILTINS` is a *different* list from `BUILTIN_CAPABILITIES`:
the former is what is never registered when a flag is `False`, the latter is what
consults the capability policy at call time. They overlap by design; every
registration-gated builtin also consults the policy except `subprocess_shell_quote`
(string manipulation, runs nothing), and `BUILTIN_CAPABILITIES` is the larger of
the two, because seven of the ten capabilities (§3.3.1a) have no registration flag at all.

### 3.3.1a What a policy can see

Ten capabilities, of which only three have an `allow_*` switch:

| Capability | Flag | Reaches |
|---|---|---|
| `subprocess` | `allow_subprocess` | `subprocess_run`, `subprocess_shell`, … |
| `network` | `allow_network` | `http_get`, `http_post`, `http_stream`, … |
| `env` | `allow_env` | `env_get`, `env_set`, … |
| `fs.write` | — (path jail) | `write_file`, `append_file`, `mkdir`, `fs_delete` |
| `fs.read` | — (path jail) | `read_file`, `list_dir`, `path_exists`, `hash_*_file` |
| `tool.invoke` | — | `tool_call`, `tool_invoke`, `__action_tool` |
| `syscall` | — | `syscall` |
| `agent.call` | — | `agent_call`, `__action_agent` |
| `memory.read` | — | `memory_get`, `memory_has`, `memory_keys`, `memory_recall_*` |
| `memory.write` | — | `memory_put`, `memory_delete`, `memory_share` |

The bottom five are **policy-only**: there is no registration flag and no path jail,
so a policy is the only way to refuse them. The two `fs.*` capabilities have no flag
either, but the path jail refuses them as well. Through v5.2.0 the last five did not exist, and a
`CapabilityPolicy` that denied everything denied none of those surfaces (#473).
`FS_READ` was declared from v5.0.0 and attached to nothing until v5.3.0 (#467).

The `__action_*` entries are the lowerings of the `action` DSL forms.
`action tool "x"` reaches `__action_tool` without passing through `tool_call`,
and a host can shadow neither, so both spellings are governed.

**`ALL_CAPABILITIES` is closed but not fixed** — it went from five names to ten in
v5.3.0. Validate against the frozenset, never against a copy of it.

**Cost.** A governed builtin builds a `CapabilityRequest` and consults the floor
even with no policy installed: ~0.8 µs per call, against ~25 µs for a builtin call
on CPython. Ungoverned builtins pay nothing — the dict lookup already happened.

**Every builtin is classified.** `NO_AUTHORITY_BUILTINS` names the 250 that carry
no authority, grouped by why, and a test requires the two sets to cover
`BUILTIN_NAMES` exactly. A new builtin fails the suite until somebody decides
which side it is on — the point being that "is this governed?" stops depending on
whether anyone remembered.

### 3.3.1a-2 Read-only context vs editable files

`allowed_paths` bounds what the runtime may touch. `writable_paths` narrows the
subset it may *write*:

```python
NodusRuntime(
    allowed_paths=["/repo"],          # readable
    writable_paths=["/repo/src"],     # subset that may be written
)
```

```
read  /repo/ctx/readme.txt   ok
write /repo/src/out.txt      ok
write /repo/ctx/out.txt      write_file(path, content) blocked: path 'ctx/out.txt' is readable but not writable
```

CLI: `nodus run app.nd --allow-paths /repo --writable-paths /repo/src`.

**Omitting it changes nothing** — `writable_paths=None` means "everything
readable", which is every release through 5.2.0. `[]` is a statement, not an
omission: it refuses every write while leaving reads alone. Both checks always
run, so a writable path grants nothing that `allowed_paths` does not already
allow; declaring one outside the read jail is refused at construction rather
than silently ignored.

**No environment variable, deliberately.** `NODUS_ALLOWED_PATHS` exists to set the
jail when the caller passed nothing, replacing the working-directory default. Here
the default already allows every readable path, so a variable could only narrow — and write confinement that moves with ambient
state produces a program that works locally and is refused in production with no
difference in the code.

**What this does not cover: subprocess children.** The runtime path-checks a
subprocess's `cwd` and its stdout/stderr redirect targets, so those obey both
lists. It cannot constrain what the spawned program itself writes — that is the
OS's business, not the VM's. If `allow_subprocess=True`, `writable_paths` is not
a filesystem boundary; it scopes the *runtime's* writes only. Use OS-level
confinement if you need the stronger claim.

### 3.3.1b Syscalls are gated twice

A `syscall(...)` reaches the policy **twice**, and the two are different intents:

| | Capability | Refuses |
|---|---|---|
| the `syscall` builtin | `syscall` | every syscall, whatever it is |
| the spec's own field | `SyscallSpec.capability` — e.g. `memory.write` | that authority, however it is spelled |

```
deny memory.write  -> saw ['syscall', 'memory.write']   Blocked
deny syscall       -> saw ['syscall']                   Blocked (never reaches the spec gate)
deny nothing       -> saw ['syscall', 'memory.write', 'syscall', 'memory.read']
```

So "no syscalls at all" and "no memory writes, whether through `memory_put` or
`sys.v1.memory.put`" are both expressible. A refusal at either gate raises with
`kind == "sandbox"`; it is **not** returned as a `{"status": "error"}` envelope,
which would make a capability refusal indistinguishable from a handler that
failed.

`SyscallSpec.capability` was published by `syscall_list()` and read by nothing
from v4.0 through v5.2.0 (#478). `register_syscall` now refuses a spec whose
capability is missing or outside `ALL_CAPABILITIES`, so what the registry
advertises is always something a policy can act on.

### 3.3.2 Reaching the live VM

`runtime.active_vm()` returns the VM from the most recent run, or `None` before
the first one — for reading the event bus or asserting the sandbox flags actually
in force. The accessor is supported; the `VM` object it returns is internal and
its attributes are not. `_get_active_vm()` is retained as an alias for embedders
that already pin it.

### 3.3.3 Builtin names cannot be overridden

`register_function()` raises `ValueError: Cannot override built-in function: <name>`
for any name in the builtin set. This is relied on as a security boundary: because
a builtin cannot be aliased, a host can install a fail-loud guard under a name a
guest might otherwise reach and know the guard is the only thing there. It is
pinned by test, not merely documented.

### 3.4 Stdout/stderr size

Monitor `len(result["stdout"])` relative to `max_stdout_chars`. Crossing the limit is
not a truncation: the run fails with `ok=False` and `stdout limit exceeded`, keeping only
what was printed before. If scripts frequently hit it, they may be producing too much
output or the limit is too low.

---

## 4. Troubleshooting

### 4.1 Script fails with `ok=false`

1. Check `result["error"]` for the error type and location
2. Check `result["stderr"]` for additional diagnostic output
3. For syntax errors: fix the script; they are always script-side issues
4. For runtime errors: check the error `kind` and `message`
5. For sandbox errors: check `allowed_paths` configuration

### 4.2 Script runs but produces no output

- Verify `result["ok"]` is `True`
- Verify the script calls `print()` (Nodus scripts must explicitly print; no auto-print)
- Check `result["stdout"]` directly
- Check `max_stdout_chars` — a script that prints more than the limit does not run on
  with truncated output; it fails with `ok=False` and `stdout limit exceeded` (§3.4)

### 4.3 Script hangs

- Set `timeout_ms` if not already set — without it, scripts with infinite loops run until
  `max_steps` fires (which may be slow)
- Use `max_steps` as a secondary guard
- Check for deadlocked coroutines (all coroutines waiting on channels with no sender)

### 4.4 Import errors

- Set `project_root` to the directory containing the script's imports
- Verify the import path is relative to the project root
- For stdlib imports (`std:json`, etc.): these are bundled — if they fail, the nodus-lang
  install may be corrupt (reinstall)

### 4.5 Module cache corruption

If a `ModuleError` mentions the cache or bytecode version mismatch:
```bash
rm -rf .nodus/cache/
```
The cache rebuilds automatically on the next run. This is always safe.

### 4.6 Workflow resume fails

If `resume_workflow()` fails:
1. Check `.nodus/graphs/<id>.json` exists and is valid JSON
2. Verify `project_root` is set consistently across the original run and the resume
3. If the graph is corrupt, delete `<id>.json` and restart the workflow from scratch

---

## 5. Upgrade procedure

### 5.1 Patch release (x.y.Z)

Patch releases are bug fixes; a change that can break a working setup makes the
release a minor instead (§5.2). Upgrade by replacing the `nodus-lang` package.
No script changes required. The bytecode cache may be invalidated if the
patch bumps `BYTECODE_VERSION` (rare; noted in CHANGELOG.md).

```bash
pip install nodus-lang==X.Y.Z
```

After upgrade, verify with `nodus --version` and a smoke-test run.

### 5.2 Minor release (x.Y.z)

Minor releases add functionality, and a release whose CHANGELOG.md entry has a
**"not additive"** row is a minor even with no new feature — that row says something
that worked before can stop working. 6.1.0 is one: a security fix with no feature,
after which a default `nodus serve` refuses calls it used to run. Read the release's
CHANGELOG.md entry for those rows before upgrading, and test anything they touch.

### 5.3 Major release (X.y.z)

Major releases may include breaking changes to the language, stdlib, or embedding API.
Before upgrading to a major version:

1. Read CHANGELOG.md carefully — all breaking changes are listed
2. Read `docs/migration/` for migration guides (for 6.0.0,
   `docs/migration/v6.0-staged-flips.md`)
3. Review `docs/governance/COMPATIBILITY_MODEL.md` for what changed
4. Test all scripts against the new version in a non-production environment
5. Upgrade `BYTECODE_VERSION` handling if persisting compiled bytecode (most embedders
   do not persist bytecode — they compile from source on each run)

---

## 6. Production checklist

Before deploying a Nodus-embedded application to production:

- [ ] `NodusRuntime` is configured with explicit `max_steps` and `timeout_ms`
- [ ] `allowed_paths` is set if the application handles untrusted scripts
- [ ] `allow_input=False` (the default; verify it has not been overridden)
- [ ] `max_frames` is tightened for untrusted scripts (the default is 10,000 — a real
      cap, but a generous one)
- [ ] `allow_subprocess`, `allow_network` and `allow_env` are granted **only** where
      scripts genuinely need them. All three default to **`False`** as of v5.0.0, so a
      bare `NodusRuntime()` already cannot shell out, open sockets, or read the process
      environment — the checklist item is to confirm nothing has granted them, not to
      turn them off. (Advice written against the pre-5.0.0 permissive defaults reads
      backwards. `nodus run` and the rest of the CLI are deliberately unaffected: the
      CLI builds a `VM` directly, and deny-by-default protects work you did not fully
      author.)
- [ ] `allowed_commands` / `allowed_hosts` are set if subprocess or network access
      is enabled
- [ ] `result["ok"]` is checked on every `run_source()` call
- [ ] Error logging includes both `result["error"]` and `result["stderr"]`
- [ ] Nodus version is pinned in `requirements.txt` or `pyproject.toml`
- [ ] Upgrade procedure has been tested (at minimum, a version bump smoke test)
- [ ] Workflow persistence directory (`.nodus/`) is on a persistent volume if workflows are used
- [ ] If workflows are used in production, the store is `SQLiteWorkflowStore` — the default since 6.0.0 — and nothing sets `NODUS_WORKFLOW_STORE_BACKEND=local` (see §6.1)
- [ ] Work that must survive a crash runs inside a workflow or a durable coroutine (`durable_spawn`), not a bare `spawn()` (see §6.2)
- [ ] Every callable passed to `register_function()` is host-authored and trusted (see §6.3)

---

## 6.1 Workflow store durability (#174)

The default workflow runner uses `SQLiteWorkflowStore`, at
`.nodus/workflow_framework.sqlite3`, since 6.0.0 (#797). Through 5.x it used
`LocalWorkflowStore`, file-backed JSON at `.nodus/workflow_framework/runs/`, which
`NODUS_WORKFLOW_STORE_BACKEND=local` still selects. The JSON store is appropriate for a
single process: development, and scripts that run one at a time.

**What it lacks is a claim that holds across processes, not crash safety** (#937). Every
record is written atomically: a temp file, `fsync`, then a rename over the old one. So a
process killed mid-write leaves the previous record or the new one, never a torn one,
and at most an orphaned `.tmp` file, which the store ignores. Measured: 30 kills timed
to land during a rewrite, 30 records that load. But `claim_run` is guarded by a
`threading.Lock`, which another process cannot see. So two processes, such as a sweep
and a restarted program or two workers, can both claim one run and both resume it, and
a read-modify-write in one can overwrite the other's. `durable_spawn` refuses this store
for that reason (`WorkflowStore.EXCLUSIVE_CLAIMS_ACROSS_PROCESSES`).

**On Windows, two processes on one JSON store also contend at the file level** (#939).
Reading a record while another process replaces it, or replacing one another process has
open, is refused by the OS for as long as the other side holds the file. The store waits
that out for up to 2 seconds, on reads and writes alike, then raises the
`PermissionError`. Measured against a reader in a tight loop, the slowest save that
got through took about 1.1 s. So `nodus workflow runs` beside a running program works.
But while a call waits, other threads in that process wait on the store's lock too, and
nothing coordinates the two processes. That is the job of SQLite, below. POSIX allows
both operations, so none of this applies there.

For any deployment where more than one process touches the store, which includes any
host that sweeps while programs run, use SQLite. It is the default since 6.0.0; to name
it, or to place the database:

```python
from nodus_lang_workflow.runner import configure_default_workflow_runner

configure_default_workflow_runner(backend="sqlite", path=".nodus/workflow.db")
```

Call this once at application startup, before any `run_workflow()` or
`NodusRuntime` usage that triggers a workflow.

**Or set it in the environment**, which needs no startup hook and applies to the
default runner, `nodus serve` and the CLI alike:

```bash
NODUS_WORKFLOW_STORE_BACKEND=sqlite
NODUS_WORKFLOW_STORE_PATH=/var/lib/myapp/workflow.db   # optional
```

Until 5.7.0 these were honoured by `nodus serve` only, and the default runner
every embedder reaches through `run_workflow()` ignored them (#174). An unknown
backend name is refused rather than falling back to the JSON store, so a
misspelling cannot quietly cost you the durability you asked for.

The path is a SQLite file. With `NODUS_WORKFLOW_STORE_BACKEND=local` it is refused
(#1209), so unset `NODUS_WORKFLOW_STORE_PATH` when you go back to the JSON store, and
use `NODUS_WORKFLOW_STORE_ROOT` to move that one.

> **Switching backends does not move existing runs by itself — migrate them.**
> Runs recorded in the JSON store are invisible to a SQLite one and vice versa,
> so an in-flight `waiting` run becomes unresumable rather than relocated:
>
> ```bash
> nodus workflow migrate-store --to sqlite --dry-run   # report the plan
> nodus workflow migrate-store --to sqlite
> ```
>
> It copies run records between backends and is **non-destructive** — the source
> store keeps its copy, so a switch is reversible by pointing the environment
> back. A run parked `waiting` arrives still `waiting`, with its wait intact.
>
> Do not confuse it with `nodus workflow migrate-state`, which rewrites graph
> *snapshots* and is a different job. This note previously said no backend
> migration existed and advised draining first; that was true when written.

> **The default is SQLite since 6.0.0, and it refuses rather than hiding runs.**
> With no backend configured, if the JSON store holds runs SQLite lacks, opening
> the default store raises `StrandedRunsError` (`nodus_lang_workflow.store`),
> naming them and the migration command above; the CLI prints it and exits 1.
> `migrate-store` itself is exempt. Setting `NODUS_WORKFLOW_STORE_BACKEND=local`
> keeps the JSON store. An explicit `sqlite` with stranded runs warns instead,
> since the host chose the switch. With no backend set, the SQLite file goes
> beside the JSON store's root, so `NODUS_WORKFLOW_STORE_ROOT` and
> `configure_default_workflow_runner(root=...)` still move it.

`SQLiteWorkflowStore` uses WAL mode for atomic writes and survives unexpected
process exits. The default path can be any writable path on a persistent volume.

The HTTP server (`nodus serve`) accepts `--workflow-store-backend sqlite` and
`--workflow-store-path PATH` flags for the same effect.

---

## 6.2 A bare coroutine is transient — make crash-surviving work durable (#180)

Nodus has **three** units of concurrent work, and only two of them survive the
process. The difference is invisible until a crash shows it, and by then the
in-flight work is gone.

| | Bare coroutine | Durable coroutine | Workflow step |
|---|---|---|---|
| Started by | `spawn(fn)` / `spawn(coroutine(fn))` | `durable_spawn(key, fn, args)` | `run_workflow(...)` |
| State lives in | process memory only | the workflow store, at each `checkpoint` | `.nodus/graphs/` + the workflow store |
| After a `SIGKILL` / OOM / power loss | **gone, with no record that it ran** | resumes at its last checkpoint | resumes, re-entering the interrupted step from its top |
| Resumed by | nothing | re-running the program (same key), or `sweep()` | `sweep()` / `rehydrate_runs(vm_factory)` |

So an embedder building a job-processing service on `spawn()` loses every in-flight
job on an unclean exit, and nothing reports the loss. There is no partial record to
find afterwards, because none was ever written.

**What to do:** make work that must survive a restart durable, in one of two ways.

- **A durable coroutine**, when the work is one function with a few points worth
  saving. `durable_spawn("job-42", worker, [args])` runs it against a run record;
  each `checkpoint "label"` is written to the store before the function continues;
  after a crash, running the program again with the same key, or a `sweep()`,
  continues from the last checkpoint. **At-least-once between checkpoints:** the
  work after the last checkpoint may run again. It needs a store whose claims are
  exclusive across processes, which means SQLite, the default store since 6.0.0
  (see §6.1); it refuses the JSON store (`NODUS_WORKFLOW_STORE_BACKEND=local`). Cancel one with `nodus workflow cancel
  --key <key>`: cooperative, at its next checkpoint or claim renewal, `finally`
  blocks run. Experimental. Guide:
  [docs/guide/durable-coroutines.md](../guide/durable-coroutines.md).
- **A workflow**, when the work has named steps with dependencies between them. Its
  step state is persisted as it goes, and an interrupted run is picked up by the
  sweep:

```python
from nodus_lang_workflow.runner import get_default_workflow_runner

runner = get_default_workflow_runner()
resumed = runner.rehydrate_runs(vm_factory=my_vm_factory)   # call at startup
```

`rehydrate_runs` adopts interrupted workflow runs. It skips durable coroutines,
which a sweep resumes instead. **An embedder sweeps with `runtime.sweep()`**,
which builds each VM the way the runtime builds every VM: with its registered host
functions, and held to its confinement and capability policy (#908). A bare
`VM([], {})` has neither, and is permissive by default, so resuming on one lets a
program do what the runtime would refuse. `runtime.new_vm()` gives that VM for
the other calls that take a VM factory. A rebuild re-runs a module's top level to
rebind its definitions. It skips `main` and the scheduling builtins (`spawn`,
`spawn_after`, `run_loop`, `wait`), but a top-level host call or effectful builtin
outside `main` is refused, and the resume fails naming it (#917; reads and
`rebuild_safe=True` host functions are allowed), so put a program's work
in `fn main()`. For a run whose stored source predates that fix, set
`NODUS_REBUILD_EFFECTS=allow` in the resuming process, or pass
`rebuild_effects="allow"` to `sweep()` or `new_vm()`.

Pair this with §6.1: rehydration can only replay what the store durably holds, so
`LocalWorkflowStore` weakens the guarantee this section is about.

`spawn()` remains the right tool for concurrency *within* a run: fan-out, overlapping
I/O, anything whose lifetime is bounded by the call that started it. The rule is about
what must outlive the process, not about which primitive is better.

---

## 6.3 `register_function()` runs host code with no sandbox (#169)

A callable registered with `register_function()` executes **in the host Python
process, with everything the host process can reach**. The runtime's confinement
flags — `allowed_paths`, `allow_subprocess`, `allow_network` — bound what the *guest
script* may do. They do not bound the host function, which can read any file the
process can, import any module, mutate runtime internals, and call `os._exit()`.

**This is by design, not a gap to work around.** `register_function()` is the seam
where a host deliberately lends the guest one of its own capabilities, and a host
function that could not act with host authority would be useless. Two consequences
follow, and both are load-bearing:

- **Only register callables you authored or audited.** Never register something
  supplied by the same party as the untrusted script. The guest's confinement says
  nothing about what your function does on its behalf.
- **A registered function is a capability grant.** Registering a `read_file` helper
  hands the guest file access whatever `allowed_paths` says, because the check is on
  the runtime's own filesystem builtins, not on your function.

Two properties of the surface work in your favour and are pinned by test, so you can
rely on them:

- **A builtin cannot be overridden.** `register_function()` refuses a name that is
  already a builtin (see §3.3.3), so a host can install a fail-loud guard under a
  guest-reachable name and know the guard is the only thing there.
- **The confinement flags are keyword-only, and `__init__` takes no `**kwargs`**, so
  a renamed or misspelled flag raises instead of being silently swallowed — which is
  the failure that leaves a guest running unconfined while mock-based tests stay green.

**For untrusted plugin code, use `nodus-extension` instead.** It loads third-party
extensions in a **subprocess** with a declared capability manifest, which is the
isolation `register_function()` deliberately does not provide.

### Declare the argument contract

`schema=` checks the arguments before every call, with the same validator
`std:tool` uses, so both surfaces accept the same declarations and report
failures identically:

```python
runtime.register_function(
    "host_write", write_file, arity=2,
    schema={"path": "string", "contents": "string"},
    returns_schema={"bytes": "int"},
    requires="fs.write",
)
```

The schema is an **ordered** map of parameter name to Nodus type, applied
positionally — a host function takes positional arguments, unlike a `std:tool`
handler which receives one args map. It must name exactly `arity` parameters, and
a variadic registration is refused rather than partly covered. A misspelled type
fails at registration, not on the first call.

Until 5.7.0 there was no such option (#493), so a host function had arity and
nothing else: `write_file(42, {"not": "a string"})` ran and returned
`"wrote 42 (1 bytes)"`, because `len()` of the map is 1 and nothing looked wrong.

> **A schema is a type contract, not a sandbox.** It constrains the *shape* of
> what reaches your function; it says nothing about what your function then does
> with its host authority. Everything above about trusting the callable still
> applies in full.

### Let the program declare what it needs

A `.nd` program can declare the host surface it expects (#489):

```
extern delegate(who: string, task: string) -> string
```

`NodusRuntime` then refuses **before executing anything** if the program declares
a function this runtime has not registered:

```
this program declares extern 'delegate', which this runtime has not
registered. Register it with `register_function(...)` before running, or
remove the declaration.
```

That matters operationally: without it, a missing registration surfaces at the
call, partway through a run that may already have written files, charged
something, or resumed a workflow. The declaration exists precisely so the
mismatch is knowable without executing.

It is a **compatibility contract in both directions** — the program says which
vocabulary it speaks, the runtime says which it provides, and a mismatch is
detectable by loading neither. A program that declares nothing is unaffected, so
this costs an existing deployment nothing until it opts in.

#### `nodus run` does not pre-flight, deliberately

The CLI has no way to register a host function, so pre-flighting there would
refuse **every** program declaring an `extern` — including the case the feature
exists for, which is writing a program locally before handing it to a host. So
`nodus run` runs it, and the call fails when it is reached (#664):

```
Undefined function: delegate -- declared `extern` in this program, but nothing
has registered it. `nodus run` does not register host functions; run it from a
host that calls register_function("delegate", ...), or remove the declaration.
```

`nodus check` still passes such a file: the name **is** declared, and reporting
it would put a warning on every correct extern-declaring program.

The practical consequence for developing one: everything except the extern calls
can be exercised from the CLI, and the calls themselves need a host. A small
Python driver that registers stubs and calls `run_file` is the shortest path — it
is also what pre-flights the declarations.

---

## 6.4 Replacing the scheduler's clock (#182)

The scheduler reads time and waits for timers through one object,
`scheduler.time_source`. Both operations, deliberately together — a clock
nothing can wait on is not a seam.

```python
from nodus.runtime.time_source import HostTimeSource, VirtualTimeSource
```

| source | `now_ms()` | `wait(seconds)` |
|---|---|---|
| `HostTimeSource` (default) | monotonic process time | sleeps |
| `VirtualTimeSource` | whatever it was last set to | **advances the clock** |

On a virtual clock, waiting *is* advancing: a scheduler with nothing runnable
and a timer due at T has nothing to do but arrive at T. So a coroutine that
sleeps 800 ms resolves with no real time passing, and the run is deterministic
rather than dependent on how fast the box is.

**`NodusRuntime` has no public way to install one.** `run_source` and `run_file`
build a fresh VM on every call, with a `HostTimeSource`, and nothing in their
arguments reaches its scheduler before the program runs. `active_vm()` is `None`
before the first run, and after a run it is that finished run's VM: assigning
`active_vm().scheduler.time_source` changes nothing about the next run, which
measured 825 ms of real time for an 800 ms sleep. `new_vm()` returns a VM whose
`scheduler.time_source` can be assigned, but running a program on a VM you hold is
not a supported embedding surface (§3.3.2). Where a virtual clock is in use today
is the `nodus test` harness, which installs one per test for `test.advance_clock`.

**Why you cannot do this by setting `clock_fn` alone.** That older spelling still
works and still redirects reads, but a bare callable says how to *read* time and
nothing about how to *wait* — so waiting stays on the host, and a frozen clock
makes `run_loop()` spin forever waiting for a `now` that never moves. That
behaviour is preserved on purpose: an existing caller that only meant to change
where time is read should not silently get virtual waiting too. Assign
`time_source`, not `clock_fn`.

**Two clocks remain, and the split is intentional.** Event timestamps, a
coroutine's `created_time` and its `last_resume` still read the host clock —
they answer *when did this really happen*, and virtual timestamps would make a
trace unreadable against a log. None of the three is compared against anything;
they are reported.

**A step's `timeout_ms` is on the source you install** (#778). It was briefly in
the group above and did not belong there, because it is the one reading that is
*compared*: a step that virtually slept past its deadline measured real elapsed
time, found about a millisecond, and completed. So a virtual clock gives you
deterministic step timeouts as well as deterministic sleeps — a step that
advances the clock past its own deadline fails, with no real time spent. On the
default `HostTimeSource` nothing changes, since its `now_ms()` is
`runtime_time_ms()`.

This is the seam #182 asks for; the program-facing half shipped on top of it and
did not change it. `sleep_until(deadline_ms)` waits to an instant rather than for
a duration, `spawn_after(ms, fn)` defers a spawn, and `std:loop` builds
`every`/`until`/`run_after` out of them **in Nodus**, with no host code.

**One consequence matters to an embedder installing a virtual source.**
`runtime.time_ms()` reads `time_source` too, so a guest program's own view of
time follows the one you install — before that it read the host clock, and a
program that slept 800 ms of virtual time measured `0.0`. Its readings are what
a guest *subtracts*, so they must come from the clock its sleeps advance;
`created_time`, `last_resume` and event timestamps stay on the host clock,
because they are only ever read out (#778).

---

## 7. Companion library notes

### nodus-mcp

When embedding with nodus-mcp (`pip install nodus-mcp`):
- The MCP server and client are managed through `NodusRuntime.register_function()` or
  the nodus-mcp Python API directly
- Server-initiated requests (roots/list, sampling/createMessage) are stdio-compatible in v0.1

### nodus-a2a

`pip install nodus-a2a` installs the **AgentCoordinator** layer — `AgentRegistry`,
`AgentCoordinator`, `DelegationRequest`, `DeadLetterService`, `StuckRunWatchdog`. It has
no nodus-lang dependency and no HTTP server.

The A2A **wire-protocol adapter** (`A2AHttpServer.serve_in_thread()`, `token_validator`,
Agent Card discovery, message-only v0.1 scope) is a different codebase, published on
PyPI as `nodus-a2a-wire` (`pip install nodus-a2a-wire`; source at
[`nodus-a2a-wire`](https://github.com/Masterplanner25/nodus-a2a-wire)).

Earlier revisions of this runbook documented the wire adapter's API under
`pip install nodus-a2a`. Following it would produce an `ImportError`. Verified against
PyPI 2026-08-07: published `nodus-a2a` 0.1.0 is *"Agent-to-Agent coordination: registry,
delegation, dead letter, and watchdog"*.

---

## Related documents

- `docs/runtime/EMBEDDING.md` — full embedding API reference
- `docs/runtime/EXECUTION_INVARIANTS.md` — runtime guarantees
- `docs/runtime/FAILURE_AND_DEGRADATION_MODEL.md` — failure modes
- `docs/governance/SECURITY_POSTURE.md` — security configuration
