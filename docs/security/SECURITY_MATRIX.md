# Nodus Security Matrix

**Last reviewed:** 2026-11-30, against 6.1.0
**Status:** Governing document
**Relates to:** [`SECURITY_POSTURE.md`](../governance/SECURITY_POSTURE.md) (policy
intent), [`TECH_DEBT.md`](../governance/TECH_DEBT.md) (known gaps),
[`EXECUTION_INVARIANTS.md`](../runtime/EXECUTION_INVARIANTS.md) (the `I-SAND-*`
invariants)

This matrix maps each security-relevant behaviour to the contexts where it is
enforced and the tests that cover it. A row with no test file is an open testing
gap — that is what the document is for.

> **Every row below was re-derived by running it, not carried forward.** Both
> reviews so far found the previous revision wrong in the direction that costs a
> reader their model of the system.
>
> **At 5.12.0**, the revision before was stamped `Version: 4.1.1` and said
> subprocess and network were allowed in every context. That stopped being true
> for embedded runtimes at 5.0.0 (#405) and for `nodus serve` at 5.10.0 (#754).
>
> **At 6.1.0**, the server rows said `nodus serve` denied subprocess, network
> and environment access. Only the `std:` module forms were denied. The same
> capabilities, called directly as `subprocess_run`, `http_get` or `env_get`,
> ran for submitted code from 5.10.0 to 6.0.2. The rows were confirmed against a
> live server, but every probe used `import "std:subprocess"`. Running the rows
> again with the direct form found it, and it was fixed in 6.1.0 before it was
> disclosed ([#1070](https://github.com/Masterplanner25/Nodus/issues/1070)).
>
> **A refusal proves one path is closed, not the capability.** Where a
> capability is reachable two ways, a row is checked both ways. Do not edit a
> row here without running it.

---

## Ask the runtime, don't trust this table

A Nodus program can report its own capabilities, which is the authoritative
answer for a given configuration:

```
import "std:runtime" as rt
print(str(rt.capabilities()))
```

Under a bare `NodusRuntime()`:

```
{"agent.call": "allow", "env": "deny", "fs.read": "allow", "fs.write": "allow",
 "memory.read": "allow", "memory.write": "allow", "network": "deny",
 "subprocess": "deny", "syscall": "allow", "tool.invoke": "allow"}
```

Ten capabilities, and the map moves with the configuration — passing
`allow_network=True` flips `network` to `"allow"`. It reads what is actually
installed, not the flags, so it reports `"deny"` for all three on a default
`nodus serve` too. Covered by `tests/test_runtime_capabilities.py` and, for the
server, `tests/test_gated_builtins_follow_the_flag.py`.

---

## Context key

| Symbol | Context |
|--------|---------|
| CLI | `nodus run script.nd` |
| EMB | `NodusRuntime` embedded in a Python host |
| SRV | `nodus serve` — code submitted to `POST /execute` |
| MOD | Module loader (`import "./path"`, or any `std:` module) |

**CLI is deliberately unconfined and that is a decision, not an oversight.** What
deny-by-default protects is work you did not fully author; a developer running a
script they just wrote is not that. The distinction is stated in the
`RuntimeService` constructor and pinned by test so a later reader does not "tidy
away" the inconsistency.

---

## The three enforcement layers

Reading any row below requires knowing which layer answers it.

| Layer | What it is | Bypassable |
|---|---|---|
| **Confinement flags** | `allow_subprocess`, `allow_network`, `allow_env`, `allowed_paths`, `writable_paths`, `allowed_commands`, `allowed_hosts` | by the host, at construction |
| **`CapabilityPolicy`** | optional, consulted at the two host chokepoints; three-valued `allow` / `ask` / `deny`. `ask` with no approval channel denies | by the host |
| **The Floor** (`DEFAULT_FLOOR`) | unbypassable. A policy that allows everything cannot override it | **no** |

The two chokepoints are `_invoke_host_function` (host functions) and
`VM.call_builtin` (builtins). A guard added to only one covers nothing that
matters — see the recurring-bug-shape section in `CLAUDE.md`.

**The three `allow_*` flags work by withholding builtins**, not by a check at
call time: a VM with `allow_env=False` has refusing stubs installed under every
`env_*` name. Before 6.1.0 the stubs were chosen once, at construction, so a
flag assigned to an existing VM changed nothing. That is how `nodus serve`,
which confines its VMs after building them, ran the direct calls (#1070). The
flags are properties now, and setting one re-installs its group.

The Floor's one rule today: a Nodus program cannot **write** into `.nodus/` —
the workflow store, graph state and bytecode cache. Verified in all three
contexts: under `nodus run`, under `NodusRuntime(allowed_paths=None)` (no jail
at all), and over HTTP against a running server. Each refused with *"Blocked:
writing to the runtime's own state directory is never permitted"*. Reads are
untouched.

### Constructor defaults, pinned

Every boolean switch on `NodusRuntime.__init__`, with the default the
constructor actually has:

| Parameter | Type | Default | What it gates |
|---|---|---|---|
| `allow_subprocess` | `bool` | **`False`** (#405) | `std:subprocess` |
| `allow_network` | `bool` | **`False`** (#405) | `std:http` and sockets |
| `allow_env` | `bool` | **`False`** (#405) | `std:env` reads and writes |
| `allow_input` | `bool` | **`False`** | reading stdin |
| `share_process_state` | `bool` | **`False`** (#185) | whether two runtimes in one process share the memory store |
| `persist_workflow_source` | `bool` | **`True`** (#499) | whether a workflow snapshot stores the program's source on disk |
| `compile_functions` | `bool` | **`True`** (#173, since 5.19.0) | whether hot functions run as compiled Python; `NODUS_COMPILE_FUNCTIONS=0` turns it off process-wide. Not a boundary: compiled code calls builtins through the same `VM.invoke_builtin` the interpreter uses, so the capability check, approval and rebuild-effect handling are one copy; `tests/test_pycompile.py` compares allowed and denied calls both ways |

`tests/test_documented_defaults_agree.py` reads this table and
`NodusRuntime.__init__` and compares them, so a reversal here fails the suite.
**This document was not registered in that test until 2026-09-07**, which is why
the reversal it was written to catch survived here longest: the guard existed,
covered `OPERATOR_OR_EMBEDDER_RUNBOOK.md` and `EMBEDDING.md`, and the security
matrix — the document where a reversed capability default matters most — was not
one of the two.

`share_process_state` and `persist_workflow_source` are in this table because
they are security decisions even though neither is named `allow_*`. A guest
script writes memory via `memory_put`, so a shared store is a channel between
tenants; and a persisted snapshot puts submitted source on disk where the
submitter cannot see who reads it.

---

## Filesystem access

| Behaviour | CLI | EMB | SRV | Test file |
|----------|:---:|:---:|:---:|-----------|
| Default jail | project root (the script's directory when there is no `nodus.toml`) | **cwd** (`allowed_paths=[os.getcwd()]`) | **cwd** (since 5.13.0, #843) | `test_sandbox_filesystem.py`, `test_serve_filesystem_confinement.py` |
| `allowed_paths` restricts reads/writes | ✅ `--allow-paths` | ✅ | ✅ `--allow-paths` | `test_cli_allowed_paths.py`, `test_sandbox_filesystem.py`, `test_serve_filesystem_confinement.py` |
| `writable_paths` splits read from write | ✅ `--writable-paths` | ✅ | ✅ `--writable-paths` | `test_path_scope.py` |
| Blocks `../` traversal out of the root | ✅ | ✅ | ✅ | `test_path_traversal.py`, `test_fs_path_traversal.py` |
| Write into `.nodus/` refused (Floor) | ✅ | ✅ | ✅ | `test_capability_policy.py` |
| The same by another spelling, a link, a relocated store or a subprocess redirect (6.8.0) | ✅ | ✅ | — | `test_state_floor_spellings.py` |

**Fixed in 5.13.0: `nodus serve` confines the filesystem by default (#843).**
Before it, a server started with no `--allow-paths` applied no filesystem
confinement at all: submitted code read `C:/Windows/System32/drivers/etc/hosts`
and wrote under `C:/Windows/Temp/`. Re-checked at 6.1.0 against a live server:
reading or writing a file in another temp directory is refused with *"blocked
for path"*, and reading `inside.txt` in the server's working directory works.
The same fix repaired `--allow-paths`, which had refused every path on Windows,
including the ones it named.

`writable_paths` is the two-tier model (#467): a tree readable as context, a
subtree editable. Verified embedded: with `allowed_paths=[cwd], writable_paths=[]`
a read returned its contents and the write was refused with *"no path is
writable"*, `kind="sandbox"`. Verified on the CLI: with `--allow-paths .
--writable-paths sub`, a write to `w.txt` was refused with *"path 'w.txt' is
readable but not writable"*.

---

## Subprocess execution

| Behaviour | CLI | EMB | SRV | Test file |
|----------|:---:|:---:|:---:|-----------|
| `std:subprocess` permitted by default | ✅ allowed | ⛔ **denied** | ⛔ **denied** | `test_subprocess_sandbox.py`, `test_serve_denies_by_default.py` |
| `subprocess_run` and the other builtins, **called directly** | ✅ allowed | ⛔ **denied** | ⛔ **denied since 6.1.0** (#1070) | `test_gated_builtins_follow_the_flag.py` |
| Grant | n/a | `allow_subprocess=True` | `--allow-subprocess` | `test_capability_policy.py`, `test_embedding.py` |
| Narrow to named executables, for every builtin that starts one | n/a | `allowed_commands=[…]` | `--allowed-commands` | `test_sandbox_allowlists.py`, `test_authority_matrix.py` |
| stdout/stderr captured, not raw | ✅ | ✅ | ✅ | `test_subprocess_sandbox.py` |
| Subprocess inherits the filesystem jail | ❌ | ❌ | ❌ | none |

Denial is `kind="sandbox"` with the granting flag named in the message:
*"Blocked: subprocess execution is not granted; pass allow_subprocess=True to
NodusRuntime (nodus serve: --allow-subprocess) to allow it"*. The server gives
the same sentence. Through 6.1.0 it named only the embedding argument
([#1071](https://github.com/Masterplanner25/Nodus/issues/1071), fixed after
6.1.0; `tests/closed_issues/issue_1071.py`).

**Open — a granted subprocess is not itself sandboxed.** Once
`allow_subprocess=True`, the child process is an OS process and `allowed_paths`
does not reach it. `allowed_commands` narrows *which* executables may run, which
is the available mitigation; confining the child requires an OS-level boundary.

---

## Network access

| Behaviour | CLI | EMB | SRV | Test file |
|----------|:---:|:---:|:---:|-----------|
| `std:http` permitted by default | ✅ allowed | ⛔ **denied** | ⛔ **denied** | `test_documented_defaults_agree.py`, `test_runtime_capabilities.py`, `test_serve_denies_by_default.py` |
| `http_get` and the other builtins, **called directly** | ✅ allowed | ⛔ **denied** | ⛔ **denied since 6.1.0** (#1070) | `test_gated_builtins_follow_the_flag.py` |
| Grant | n/a | `allow_network=True` | `--allow-network` | `test_sandbox_allowlists.py` |
| Host allowlist, redirects included | n/a | `allowed_hosts=[…]` | `--allowed-hosts` | `test_sandbox_allowlists.py`, `test_authority_matrix.py` |
| TLS certificate verification | ✅ (httpx default) | ✅ | ✅ | none |

A previous revision recorded *"No URL-level network restriction exists"* as an
open gap. `allowed_hosts` (#162) is that restriction.

---

## Environment access

| Behaviour | CLI | EMB | SRV | Test file |
|----------|:---:|:---:|:---:|-----------|
| `std:env` permitted by default | ✅ allowed | ⛔ **denied** | ⛔ **denied** | `test_env_sandbox.py`, `test_serve_denies_by_default.py` |
| `env_get` and the other builtins, **called directly** | ✅ allowed | ⛔ **denied** | ⛔ **denied since 6.1.0** (#1070) | `test_env_sandbox.py`, `test_gated_builtins_follow_the_flag.py` |
| Grant | n/a | `allow_env=True` | `--allow-env` | `test_env_sandbox.py` |

The block covers `env_get`, `env_set`, `env_unset`, `env_has`, `env_list` and
`env_list_keys`, both as direct builtins and through `import "std:env"`.
Embedded, both forms were always refused. On the server, before 6.1.0, only the
module form was.

---

## Execution limits

| Behaviour | CLI | EMB | SRV | Test file |
|----------|:---:|:---:|:---:|-----------|
| Default step limit | **10,000,000** | **10,000,000** | 10,000,000 | `test_sandbox_limits.py` |
| Default wall-clock limit | **200 ms** (`EXECUTION_TIMEOUT_MS`) | none (`timeout_ms=None`) | **200 ms** per request (#857) | `test_sandbox_limits.py` |
| Default call-depth cap | 10,000 | 10,000 | 10,000 | `test_max_frames_default.py` |
| Default memory cap | none | none | none | `test_memory_limit.py` |
| Override | `--step-limit`, `--time-limit` (seconds) | `max_steps=`, `timeout_ms=`, `max_frames=`, `max_memory_mb=` | `--time-limit` (seconds); a request may ask for less with `timeout_ms`, never more | `test_sandbox_limits.py` |
| Code in an imported module counts against the caller's limits | ✅ | ✅ | ✅ | `test_sandbox_limits.py` |
| Limits non-bypassable from inside the script | ✅ | ✅ | ✅ | `test_sandbox_limits.py` |

**Three corrections to the 4.1.1 revision, all measured.** It recorded "Default
step limit: none" and "Default time limit: none" in every context. Neither is
true of the CLI, which applies `MAX_STEPS` and `EXECUTION_TIMEOUT_MS` through
`max_steps=MAX_STEPS if max_steps is None else max_steps` in `run_file` — a
program with no `--time-limit` dies at 200 ms of wall clock, and cooperative
sleep no longer counts toward it (SCHED-001). `NodusRuntime` defaults
`max_steps=10_000_000` and only `timeout_ms` is unbounded.

**The server's wall-clock limit is the CLI's, and it is the ceiling.** Every
program submitted to a `RuntimeService` runs under the server's `--time-limit`
(default 0.2 s). A request's `timeout_ms` can lower it and is capped at it, and
a malformed value is refused (#857, 5.14.0). Verified: `while (true)` returned
*"Execution timed out"*, and a 20,000,000-instruction loop under a 600 s budget
stopped with *"Execution step limit exceeded"*.

**Since 5.17.0, code in an imported module runs within the caller's limits.**
Each module function call runs on a child VM, which used to inherit no
`max_steps`, deadline or memory ceiling, and whose instructions were never
counted. `std:strings.repeat("a", 200000i)` ran for 2.6 s under a 100 ms
`NodusRuntime`; it now stops at the step limit.

**The call-depth cap must be checked by behaviour, not by reading the field.**
`NodusRuntime().max_frames` is `None`, which reads as "no cap" and is not:
`configure_vm_limits()` installs `MAX_STACK_DEPTH` (10,000) and the attribute is
only an override. Verified by recursing without bound — `Call stack overflow`,
`kind="sandbox"`, including under `NodusRuntime(timeout_ms=None, max_steps=None)`,
which is the configuration recommended for long-lived hosts and the one where the
other two guards are gone by design (#350). The CLI and the server give the same
error.

**A memory bound exists — `max_memory_mb` (#160).** An earlier revision listed
"no memory limit" as an unfiled gap. Verified: `max_memory_mb=1` on a
list-growing loop failed with *"Memory limit exceeded: this run grew the process
by 1.1 MB, past its 1 MB limit (51 MB resident)"*, `kind="sandbox"`, and
`max_memory_mb=0` is refused at construction. Two caveats it states about
itself, both load-bearing: it polls RSS, so it bounds **growth over time and not
a single allocation** — one enormous allocation succeeds and the check fires
afterwards (at the latest when the VM stops running Nodus code; before #999 a run
that ended within 256 instructions of the allocation was never checked); and an
unenforceable limit is **refused** at construction rather than accepted and
ignored, on the grounds that a declared-but-unenforced control is worse than
none (the shape #473 and #478 were filed for).

---

## Module loading

| Behaviour | CLI | EMB | SRV | MOD | Test file |
|----------|:---:|:---:|:---:|:---:|-----------|
| A `filename` sent by a guest or a client does not move the import root | n/a | ✅ | ✅ | ✅ | `test_authority_matrix.py` |
| Relative `../` traversal blocked | ✅ | ✅ | ✅ | ✅ | `test_path_traversal.py` |
| Absolute import path blocked | ✅ | ✅ | ✅ | ✅ | `test_path_traversal.py` |
| Import of a non-`.nd` file blocked | ✅ | ✅ | ✅ | ✅ | none |
| Circular import detected | ✅ | ✅ | ✅ | ✅ | none |
| `std:` namespace not shadowable | ✅ | ✅ | ✅ | ✅ | none |

Enforcement is consistent across contexts because the path resolver runs before
the file is read, independent of runtime context. The four rows marked ✅ with no
test were each confirmed by running them at 6.1.0:

- `import "./secret.txt"` and `import "./secret"` both fail *Import not found*,
  listing the `.nd` paths tried;
- a mutual import fails *Circular import detected*, naming both files;
- a user `fs.nd`, and a `std/fs.nd`, do not shadow `std:fs`;
- `import "../../outside"` fails *"path escapes the project root"*.

An absolute path is refused, but under a message about another import form:
`import "/etc/passwd"` gives *"Invalid std import: std modules cannot start with
'/'"*, and `import "C:/..."` is read as a `package:module` import and gives
*"Invalid package import: path escapes dependency directory"*.

---

## Host-boundary surfaces

| Behaviour | Default | Test file |
|----------|---------|-----------|
| Every builtin classified as carrying authority or not | ✅ (#473) | `test_capability_coverage.py` |
| `SyscallSpec.capability` enforced, not decorative | ✅ (#478) | `test_syscall_capability.py` |
| `tool_call` / `agent_call` / memory store reachable by policy | ✅ (#473) | `test_capability_coverage.py` |
| Host agent handler bounded | `agent_timeout_ms=` | — |
| Memory store isolated per `NodusRuntime` | ✅ (#185) | — |
| `register_function` cannot override a builtin | ✅ | `test_downstream_contracts.py` |
| Capability policy honoured for the **async** form of a call | ✅ since 5.6.0 (#616) | `tests/closed_issues/issue_616.py` |
| A derived VM (module call, tool handler, workflow resume) carries the parent's confinement | ✅ fully since 6.1.0 (#868, #1070) | `test_derived_vm_host_state.py`, `test_gated_builtins_follow_the_flag.py` |
| Run-state ids (`graph_id`, `snapshot_id`, `run_id`) cannot traverse out of the state root | ✅ since 5.15.1 (#891) | `tests/closed_issues/issue_891.py` |

Two of these were re-checked at 6.1.0 by running them:

- `register_function("print", ...)` raises *"Cannot override built-in function:
  print"*.
- A value written with `memory_put` in one `NodusRuntime` reads `nil` in
  another.

`agent_timeout_ms` stops the **wait**, not the handler: arbitrary Python cannot be
preempted, so the handler runs on a daemon thread and is abandoned at the
deadline. Abandoned calls are recorded — `abandoned_agent_calls()`.

**#616 is why an embedder should not sit below 5.6.0**: a capability policy could
be bypassed by writing the async form of a call. **#1070 is why a confined
embedder should not sit below 6.1.0**: a workflow resume that diverts to a
derived VM got the real subprocess, network and environment builtins, whatever
the runtime denied.

**#891 reached guest code.** `resume_workflow(id)` takes a `graph_id` from the
program, and a traversing id (`../x`) named a `.json` file outside the state
directory, to read or delete. The server's `/restore` and
`DELETE /snapshot/{id}` took a snapshot id the same way. Ids are validated in one
place now, and an invalid id is indistinguishable from an unknown one.

---

## Server mode (`nodus serve`)

| Behaviour | Status | Test file |
|----------|--------|-----------|
| subprocess / network / env denied by default, `std:` forms | ✅ (#754, 5.10.0) | `test_serve_denies_by_default.py`, `test_server_policy_chokepoint.py` |
| subprocess / network / env denied by default, builtins **called directly** | ✅ since 6.1.0 (#1070) | `test_gated_builtins_follow_the_flag.py` |
| Filesystem confined by default | ✅ to the working directory, since 5.13.0 (#843) | `test_serve_filesystem_confinement.py` |
| Wall-clock budget per request | ✅ 200 ms default, `--time-limit` (#857) | `test_serve_execution_budget.py` |
| Bearer token auth | `--auth-token`; required to bind a non-local host | `test_server.py` |
| Request isolation (one VM per request) | ✅ `_new_vm()` per request | none |

Re-checked at 6.1.0 against a live server, on `POST /execute`:

- **Default refusals.** The three capabilities are refused both as `std:`
  imports and as direct builtin calls.
- **Grants.** A server started with `--allow-subprocess`, `--allow-network` or
  `--allow-env` runs the matching direct call.
- **Auth.**
  - With `--auth-token`, a request with no token, or the wrong one, gets `401`.
  - `--host 0.0.0.0` with no token refuses to start: *"Refusing to bind to
    non-local host without an auth token."*
- **Isolation.** A `let` in one request is *"Undefined variable"* in the next.

> **The payload key is `code`, not `source`, and an unrecognised key runs
> nothing and returns `ok: true`.** A probe posting `{"source": …}` gets a
> successful-looking empty result. Still true at 6.1.0. Worth knowing before
> concluding from a green response that anything executed — it cost a wrong
> reading of these rows during the 5.12.0 review.

---

## Gap summary

| Gap | Severity | Status |
|-----|----------|--------|
| A granted subprocess is not itself sandboxed | MEDIUM | Open — needs an OS boundary; `allowed_commands` narrows it |
| A server's refusal names `NodusRuntime`, not the server flag | LOW | ✅ Fixed after 6.1.0 ([#1071](https://github.com/Masterplanner25/Nodus/issues/1071)) |
| `nodus serve` ran gated builtins called directly; a confined runtime's resume child held them | HIGH | ✅ Fixed 6.1.0 ([#1070](https://github.com/Masterplanner25/Nodus/issues/1070)) |
| Run-state ids could traverse out of the state root | HIGH | ✅ Fixed 5.15.1 (#891) |
| `nodus serve` unconfined filesystem | HIGH | ✅ Fixed 5.13.0 (#843) |
| Embedded runtime filesystem open by default | HIGH | ✅ Fixed #119 |
| 200 ms trap in `NodusRuntime()` | HIGH | ✅ Fixed #97 |
| Wall-clock deadline counted sleep | HIGH | ✅ Fixed SCHED-001 / #94 |
| No call-depth cap in embedded mode | HIGH | ✅ Fixed #350 |
| Network access unrestricted | MEDIUM | ✅ Fixed — denied by default (#405), `allowed_hosts` (#162) |
| No memory limit | LOW | ✅ Fixed — `max_memory_mb` (#160) |
| Capability policy blind to non-sandbox surfaces | HIGH | ✅ Fixed #473 / #478 |
| Policy bypassable via the async call form | HIGH | ✅ Fixed 5.6.0 (#616) |

---

## Test file index

Counts are `def test_` functions, counted at 6.1.0. Several of these files
parametrise with `subTest`, so they check more cases than they count.

| File | Tests | What it covers |
|------|:---:|----------------|
| `tests/test_capability_policy.py` | 29 | policy at both host chokepoints (#405) |
| `tests/test_capability_coverage.py` | 20 | every builtin classified as carrying authority or not (#473) |
| `tests/test_downstream_contracts.py` | 20 | `GATED_BUILTINS`, the denial contract, `register_function` |
| `tests/test_authority_matrix.py` | 23 | every authority-bearing builtin against every limit, both routes to host code, and every line that reaches outside |
| `tests/test_sandbox_allowlists.py` | 17 | `allowed_commands` (#161), `allowed_hosts` (#162) |
| `tests/test_path_scope.py` | 16 | the read/write split, and that every fs builtin declares which it is |
| `tests/test_env_sandbox.py` | 15 | `allow_env` across builtins and `std:env` |
| `tests/test_fs_path_traversal.py` | 14 | filesystem traversal via `std:fs` |
| `tests/test_runtime_capabilities.py` | 11 | `std:runtime.capabilities()` (#87) |
| `tests/test_memory_limit.py` | 11 | `max_memory_mb` (#160) |
| `tests/test_subprocess_sandbox.py` | 11 | subprocess availability and output capture |
| `tests/test_serve_denies_by_default.py` | 11 | the server's denials, `std:` forms, every code-running route (#754) |
| `tests/test_serve_filesystem_confinement.py` | 11 | the server's default jail, and `--allow-paths` actually granting (#843) |
| `tests/test_syscall_capability.py` | 10 | `SyscallSpec.capability` enforced (#478) |
| `tests/test_max_frames_default.py` | 9 | the embedded call-depth default and per-call override |
| `tests/test_gated_builtins_follow_the_flag.py` | 8 | a flag set after construction withholds its group; the direct form over the server; the resume child (#1070) |
| `tests/test_path_traversal.py` | 6 | `../` traversal in imports and fs calls, CLI and EMB |
| `tests/test_server_policy_chokepoint.py` | 3 | every code-running server route passes through `_apply_runtime_policies` |
| `tests/test_cli_allowed_paths.py` | 2 | `--allow-paths` enforcement |
| `tests/test_sandbox_filesystem.py` | 2 | `allowed_paths` in `NodusRuntime`, absolute paths |
| `tests/test_sandbox_limits.py` | 2 | `--step-limit`, `--time-limit`, stack overflow |
| `tests/test_documented_defaults_agree.py` | 2 | this document's constructor-defaults table against `NodusRuntime.__init__` |

**`tests/test_server_policy_chokepoint.py` could not have caught #1070**, and
the reason is worth keeping. It asserts that every route calls
`_apply_runtime_policies`, and every route did. The defect was underneath:
assigning the flags there changed nothing about the builtins already installed.
A test that a guard is *called* does not show the guard *works*, so the server
tests now also call each capability directly.
