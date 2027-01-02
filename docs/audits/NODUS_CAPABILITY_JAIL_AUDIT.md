# Nodus capability jail: architecture and enforcement audit

Evidence labels: **[Observed]** read in the source at the audited commit. **[Verified]** shown by a check or test
run for this audit. **[Observed-history]** from git. **[Inferred]** my interpretation. **[Host-dependent]** decided by
the embedding application. **[Unknown]** not established.

Paths are relative to the repository root. Line numbers are for the audited commit. `B01` to `B43` refer to the
boundary checks in section 23.

## 1. Repository and version information

| | |
|---|---|
| Repository | https://github.com/Masterplanner25/Nodus, fresh clone |
| Branch | `main` (upstream default) |
| Audited commit | `b5c95cf4315de1ebf2b3f5bf489426b357b897b8` |
| Commit date | 2027-01-01 19:01 -07:00 |
| Audit date | 2027-01-01 |
| Source version | 6.8.0 (`src/nodus/support/version.py`) |
| Latest stable release | v6.8.0, commit `0709427a86a83367a40cbe33aeb729a8d44b8368` |
| Source changes since that release | None. The 3 later commits touch documents and `tools/consumers.json` only |
| Working tree | Clean |
| Host | Windows 11 (10.0.26300), CPython 3.11.9 |

**Limitations.** Source reading, existing tests and harmless boundary checks only. No escape attempts. Linux, macOS
and PyPy were not run. Companion packages, the DAP server, the LSP and the REPL were not audited. The checks ran on an
existing virtual environment with the clone first on `PYTHONPATH`; the loaded path was confirmed.

**Findings fixed since.** The audit found four limits that a second path did not go through: `allowed_commands`,
`allowed_hosts`, the import root, and the runtime-state floor for host functions. They were reported privately, fixed in
6.9.0 and published as [GHSA-wrxh-g24r-p8xc](https://github.com/Masterplanner25/Nodus/security/advisories/GHSA-wrxh-g24r-p8xc). The rest of this report describes 6.8.0 and does not repeat them.
**Do not read any part of it as a claim that every path through every control was verified.**

## 2. Executive summary

The capability jail is a **host-mediated execution boundary inside one Python process**. A Nodus program has no
instruction for reaching the outside world. It can only call named functions, and those functions are either builtins
the runtime installed or Python functions the host registered.

Four mechanisms restrict those calls:

1. **Withholding.** Functions that were not granted are replaced by stubs that refuse.
2. **Resource scoping.** Path, command and host lists narrow what a granted function may touch.
3. **A per-call policy**, optional, which sees the function and its arguments.
4. **A floor**, which refuses writes into the runtime's own state.

The main conclusions:

- **It is real, but only on two of the three entry points.** `NodusRuntime` and `nodus serve` deny subprocess,
  network and environment access by default. `nodus run` does not, by decision.
- **The default is not zero authority.** A bare `NodusRuntime()` can read and write the host's working directory.
- **It ends at the host function.** Once a registered Python function starts, Nodus does not control what it does.
- **It is not an operating-system sandbox.** The guest, the VM and the host share one process.
- **Its guarantees depend on discipline at every call path.** Five published advisories and several fixed issues have
  the same form: a correct check that a second path did not go through.

"Capability jail" is defensible as a short label if it is qualified as in-process and embedded. "Capability-restricted,
host-mediated runtime" is more exact.

## 3. What "capability jail" means here

**The term is not formally defined in the repository.** It appears in the GitHub description, in the docstring of
`src/nodus/runtime/capability.py:5-8`, and in design documents. The closest thing to a definition is
`docs/design/v5/02-capability-policy.md` section 7, which says what the work "does and does not license saying":
embedded runtimes deny by default, the CLI does not, and dropping that qualifier would be an error. **[Observed]**

So it is an architectural label for a combination of mechanisms, not one component:

| Candidate meaning | Applies? | Why |
|---|---|---|
| Restricted language semantics | Yes | No syntax for I/O, `eval`, or host attribute access |
| Restricted instruction set | Yes | 52 opcodes, none external (`vm.py:5505`) |
| VM execution boundary | Partly | Separates guest values from Python objects, within one process |
| Host-function allowlist | Yes | Unregistered names fail as undefined |
| Capability-based security model | Partly | Named permissions checked against a policy, not unforgeable references |
| Application-level permission system | Yes | `CapabilityPolicy` |
| Embedded execution environment | Yes | `NodusRuntime` |

Four different conditions decide what a program can do:

| Condition | Example | Effect |
|---|---|---|
| Does not exist in the language | Loading a native library | No way to express it |
| Exists, not exposed | `env_get` under `allow_env=False` | A stub raises a `sandbox` error and records the refusal |
| Exposed but restricted | `read_file` with `allowed_paths` | Checked on each call |
| Exposed without restriction | A host function with no `requires=` | Always allowed |

## 4. Threat model

The stated model is in `docs/governance/SECURITY_POSTURE.md` sections 3 to 5: CLI mode is for **trusted code only**;
embedded mode is "configurable, up to **semi-untrusted** code"; and the sandbox "is not a full security sandbox".

| Who wrote the program | Intended? | Basis |
|---|---|---|
| The application's own authors | Yes | CLI and embedded |
| The application's users | Yes, embedded | Posture section 4 |
| An AI model | Yes, embedded | Design v5/00 and v5/02: "work you did not fully author" |
| Third parties | Partly | Same mechanisms; imported code gets the caller's full authority |
| Hostile programs | **Not on its own** | Posture section 5: needs OS-level limits for memory and child processes |

| Component | Trusted? | Reason |
|---|---|---|
| Nodus source code | No, when embedded | It is what the jail confines |
| Bytecode and its cache | Yes | The version is checked; instructions are not validated |
| Compiler, VM, scheduler, builtins | Yes | They are the jail |
| Standard library `.nd` files | Yes for correctness | They run with the caller's authority, not more |
| Registered host functions | Yes, fully | Plain Python with the process's authority |
| Embedding application | Yes, fully | It chooses every grant |
| External tools and services | Outside | Reached through host functions or granted builtins |
| Operating system | Yes | Supplies the only process boundary |

## 5. Trust boundaries

```mermaid
flowchart TB
  subgraph OS["Operating system: the only process, memory and network isolation"]
    subgraph P["One Python process"]
      subgraph G["Guest: not trusted"]
        SRC["Nodus program and its imports"]
      end
      subgraph J["Nodus: the jail"]
        CMP["Lexer, parser, compiler"]
        VM["VM: 52 opcodes, no external ones"]
        CHK{"Dispatch:<br/>installed? floor? policy? path?"}
      end
      subgraph H["Host: fully trusted"]
        BI["Python code of granted builtins"]
        HF["Registered functions, agents, tools"]
      end
    end
    EXT["Files, network, child processes"]
  end
  SRC --> CMP --> VM --> CHK
  CHK -- refused --> ERR["sandbox error + capability_denied event"]
  CHK -- allowed --> BI --> EXT
  CHK -- allowed --> HF --> EXT
```

## 6. Language capability inventory

There are 314 builtin names. 64 carry one of ten capabilities and 250 are classified as carrying none
(`capability.py:92-161`, `186-355`). A test requires every builtin to be in exactly one group. **[Verified]**

| Capability | Provided by | Default in `NodusRuntime()` |
|---|---|---|
| File reads | 10 builtins (`fs.read`) | **Allowed**, in the working directory |
| File writes | 7 builtins (`fs.write`) | **Allowed**, in the working directory, except runtime state |
| Network and HTTP | 18 builtins (`network`) | Denied |
| Environment variables | 6 builtins (`env`) | Denied |
| OS processes | 6 builtins (`subprocess`) | Denied |
| Console input | `input` | Denied |
| Native libraries, FFI | None | Unavailable |
| System clock | `clock`, `time_*` | Allowed |
| Randomness | `math_random`, `secrets_*` | Allowed |
| Databases | None | Unavailable unless the host registers a function |
| In-process memory store | 10 builtins (`memory.*`) | Allowed, separate per runtime |
| AI models | None | Unavailable. `agent_call` reaches host handlers only |
| Tool execution | `tool_call`, `tool_invoke` | Allowed: built-in tools, guest tools, host tools |
| Running code from text | `tool_call("nodus_execute")` | Allowed, designed to run with the caller's authority |
| Module loading | `import` | Allowed for `.nd` files in the project root |
| Host objects | None | Opaque: no fields or methods (B20, B21) |
| Workflow persistence | `run_workflow` and related | Allowed: **the runtime** writes run state to disk |

**Ambient authority exists, but it is small and listed.** Without an explicit grant a default runtime can use the
working directory, the clock, randomness, workflow storage, CPU and memory (B06, B07, B10). **[Verified]**

Two details:

- Builtins are not values. `let f = read_file` fails, so a guest cannot pass one around (B12).
- `nodus_execute` means "no `eval`", as the `capability.py` docstring puts it, is true of the syntax but not of the
  default runtime as a whole.

## 7. Compiler and instruction set

| Stage | Location |
|---|---|
| Lexer | `frontend/lexer.py:521` `tokenize` |
| Parser and AST | `frontend/parser.py:204` `Parser`, `frontend/ast/ast_nodes.py` |
| Semantic checks | `tooling/analyzer.py:362`, `frontend/goal_validation.py`, workflow lowering |
| Compiler | `compiler/compiler.py:139` `Compiler` |
| Optimizer | `compiler/optimizer.py:56` |
| Cache | `runtime/bytecode_cache.py:110`, `:204` |
| VM | `vm/vm.py:5572` `execute` |
| Second backend | `vm/pycompile.py`, which turns hot functions into Python |

All paths are under `src/nodus/`.

**There is no instruction for an external operation.** A builtin call, a host call and a user function call all compile
to `CALL name argc`. The VM decides what the name means when it runs (`vm.py:4694`), in this order: reserved compiler
call, program function, builtin (host functions are installed here), then local or global value. **[Observed]**

The compiler's part in the boundary is small and specific:

- It reserves the name prefix its own generated calls use (`compiler.py:327`), so a program cannot replace the
  machinery behind `@exactly_once` or workflow steps.
- It marks workflow step bodies so they cannot be called out of order (`compiler.py:116-122`).
- It refuses a named import that would hide a builtin (`module_loader.py:784-800`).

**Enforcement is at run time.** The compiler does not know what has been granted.

**Bytecode is versioned, not verified.** `normalize_bytecode` checks the version and the container type
(`compiler.py:94`). Operands are not checked. An unknown opcode raises an error (checked). The cache has a SHA-256
checksum, which catches corruption but not forgery by someone who can write the cache. The project documents this.

**Both backends use the same capability check.** Compiled functions call `VM.invoke_builtin` (`pycompile.py:762`), the
same method the interpreter uses (`vm.py:3624`). A faster route exists for builtins with no capability (`:739`). Because
this backend builds Python source and runs it with `exec` (`:990`), **its code generator is part of the trusted base**.

## 8. VM enforcement

| Question | Finding |
|---|---|
| What state can a guest reach? | Its stack, its variables, its module's globals, host globals, installed builtins |
| How are values represented? | Python `None`, `bool`, `int`, `float`, `str`, `list`, `dict`, plus `Record`, `Closure` and similar classes |
| Can a guest use a host object? | It can hold one and pass it back. Field access and method calls require a `Record` or module (`vm.py:4592`, `:5328`) |
| Can it find a function it was not given? | Not by name: undefined names fail (B01) |
| How do errors surface? | As `LangRuntimeError`, most of which a guest can catch |

**Three dispatch routes, not two.** The `capability.py` docstring says every call into the host passes through one of
two sites: builtins (`invoke_builtin`) and host functions (`_invoke_host_function`). There is a third. Calling a method
on a handle a builtin returned, such as `process.kill()` or `response.close()`, runs `method._fn(*args)` directly
(`vm.py:5357`) with no policy check.

This looks acceptable: the handle was obtained through a checked call, so holding it is the permission. It is the one
part of Nodus that behaves like an object-capability system. But it means **a policy cannot see or refuse operations on
a handle after it is created**, and the docstring should say so. **[Observed]**

**Is the VM a security boundary?** It began as an execution mechanism and has been hardened into one (section 24). It
holds as long as no Python object that reaches the guest exposes more than intended.

## 9. Host-function architecture

| Aspect | Finding |
|---|---|
| Registration | `NodusRuntime.register_function` (`embedding.py:607`), from Python only |
| Scope | Per runtime. Each new VM receives copies bound to it (`embedding.py:1491-1525`) |
| Timing | Any time; takes effect on the next run |
| Names | Flat. Cannot replace a builtin or use the compiler's prefix (`:706-716`) |
| Argument checks | Arity always; types only if `schema=` is given (`:1568-1581`) |
| Conversion | Lists, maps and records are copied both ways. Other objects pass through unchanged (`:1600-1630`) |
| Host exceptions | Wrapped as `HostFunctionError`, which **guest `try/catch` cannot catch** (B25) |
| Removal | `shutdown()` clears all. There is no public method to remove one function |

Related registries have different scopes:

| Registry | Scope |
|---|---|
| Host functions | Per runtime |
| Tools | Host tools per runtime, guest tools per VM |
| Agents | **Process-wide by default**; `agent_registry=` scopes it (B38) |
| Syscalls | Process-wide (`services/syscall_runtime.py:26`) |
| Memory | Per runtime since 5.0.3 (B37) |

**`initial_globals` are not copied.** A guest changed the host's own dictionary through one (B23). Function arguments
are copied (B24). A host should pass a copy.

## 10. Trace of a host call

`save("a.txt")`, where the host registered `save`:

```mermaid
sequenceDiagram
  participant S as Nodus source
  participant C as Compiler
  participant V as VM
  participant W as _invoke_host_function
  participant F as Python function
  S->>C: save("a.txt")
  C->>V: PUSH_CONST "a.txt", then CALL save 1
  V->>V: _op_call finds "save" in builtins
  V->>V: check_builtin_arity
  V->>W: wrapper bound to this VM
  W->>W: rebuild rule, copy arguments, capability, schema
  W->>F: fn("a.txt")
  Note over W,F: Nodus control ends here
  F-->>W: result or exception
  W->>W: return schema, copy result
  W-->>V: value pushed on the stack
```

| Step | Symbol | Checks | On failure |
|---|---|---|---|
| Compile | `Compiler` | Syntax, known names | Syntax error |
| Dispatch | `vm.py:4694 _op_call` | Name resolution | `name` error |
| Arity | `vm.py:3614` | Argument count | `call` error |
| Wrapper | `embedding.py:1548` | Rebuild rule, declared capability, schema | `sandbox` or `type` error |
| **Crossing** | `embedding.py:1583`, `fn(*host_args)` | None after this point | `HostFunctionError`, run ends |
| Return | `embedding.py:1588-1595` | Return schema, if given | `type` error |

**`embedding.py:1583` is the exact point where guest execution becomes host execution.** For builtins it is
`vm.py:3650`, `builtin.fn(*args)`.

## 11. Granting and managing authority

| Feature | Present? | Mechanism |
|---|---|---|
| Allowlist | Yes | Registration; `extensions=`; `allowed_paths`, `allowed_commands`, `allowed_hosts` |
| Denylist | Yes | `DenyList(...)` |
| Per runtime | Yes | Every control is set on the runtime |
| **Per workflow or step** | **No** | A host can use a separate runtime, or a policy |
| Namespaces | Capability names only | A closed set of ten |
| Temporary grants | No | |
| Revocation | Between runs | A new run builds a new VM. No supported way during a run |
| Inheritance | Yes | `derive_child_vm` (`capability.py:1121`) |
| Intersection | Partly | `extensions` can only narrow on an existing VM (`vm.py:645`) |
| Delegation by guests | No | A guest cannot grant or reduce authority for code it calls |
| Discovery | Yes | `runtime_capabilities()`, `tool_list`, `agent_describe`, `syscall_list` |
| Metadata | Yes | `requires=`, schemas, descriptions |

**Is being registered enough to be callable?** By default, yes. If the function declares `requires=` and a policy is
set, the policy decides as well (B19).

A policy receives the capability, the function name, the kind and the arguments (`capability.py:724`). It can therefore
decide on identity and arguments (B16). It does **not** receive the workflow, step, user, agent or runtime state. A host
can supply those itself by giving each runtime its own policy object, but Nodus does not provide them.

`ask` with no approval channel is a refusal (B17).

## 12. Granularity

| Question | Who answers it |
|---|---|
| Which operations may be requested? | Nodus |
| Which resources may a builtin touch? | Nodus, for paths, commands and hosts |
| Which resources may a host function touch? | **The host function** |
| How is the operation carried out? | The builtin's or host's Python code |
| What further authority does it hold? | The whole host process |

Nodus knows the meaning of its own ten capabilities. For a host function it knows only the label the host gave it. A
function that declares nothing looks harmless to the policy whatever it does: with `fs.read` denied, a host function
that read a file itself worked normally (B18). **That is by design, and it is the most important thing for an embedder
to understand.**

So a narrow host function such as `get_order(id)` is a much stronger control than a general `http_request(url)`
with rules around it.

## 13. Standard library and default authority

The 28 `.nd` modules in `src/nodus/stdlib/` are wrappers. They call the same builtins, and importing one grants nothing:
`std:subprocess` is refused exactly as the builtin is (B13).

| Family | Default | External effects | Deterministic | Can be withheld |
|---|---|---|---|---|
| Strings, math, lists, JSON, encoding, hashing | On | No | Yes | No |
| Clock, randomness, secrets, UUIDs | On | No | No | **No** |
| Files | On, scoped | Yes | No | `allowed_paths=[]` or a policy |
| Subprocess, network, environment | **Off** | Yes | No | Off by default |
| Memory | On | In-process | Yes | Policy |
| Workflow, agents, tools, syscalls | On | Through handlers; workflow state on disk | Depends | `extensions=` or a policy |
| Coroutines, channels | On | No | Mostly | No |

Builtins cannot be replaced by a host or a guest.

**The smallest useful configuration** is
`NodusRuntime(allowed_paths=[], extensions=[], capability_policy=DenyList("memory.read", "memory.write"))`.
It leaves computation, clock, randomness, coroutines, library imports and guest-defined tools. Run as one
configuration: file, memory, workflow, agent, tool and syscall calls were all refused. **[Verified]**

In that configuration `runtime_capabilities()` still answered `"allow"` for `fs.read` and `fs.write`, although every
path was refused. It reports the flags and the policy, not the path scope.

## 14. Filesystem and modules

**File builtins.** Every one calls `_ensure_path_allowed` (`vm.py:969`), which resolves links with `realpath` before
comparing. Read or write must be stated at each call, and a test enforces that.

| Entry point | Default scope |
|---|---|
| `NodusRuntime` | The working directory when constructed |
| `nodus serve` | The working directory |
| `nodus run` | The project root |

The check and the later `open` are separate steps, so a path changed in between by another process is a theoretical gap.
**[Inferred]**

**Imports are a separate authority.**

| Question | Answer |
|---|---|
| Who reads the file? | The loader, with the host's permissions |
| Can a guest start it? | Yes, with `import`. Paths are literals, resolved before the module runs |
| What confines it? | The **project root**, in `resolve_import_path` (`module_loader.py:1113`) |
| Does `allowed_paths` apply to imports? | **No** |
| Does importing add authority? | No. The module runs with the caller's (B31) |
| Can it load Python? | No, only `.nd` files |

Two consequences for an embedder:

- If `project_root` is not set, it is found by walking up from the program's folder, or taken from
  `NODUS_PROJECT_ROOT` (`module_loader.py:1039`). **Set it explicitly.**
- Installed Python packages can supply `.nd` modules through an entry point (`:1409`), from outside the root.

Import containment compares path text rather than resolved links, so a link inside the root that points outside is
followed. Posture section 9 documents this.

## 15. Isolation

**The unit of isolation is the VM, configured by the runtime.** Each run gets a new one.

| | Separate between | Shared |
|---|---|---|
| Variables, stacks, program code | Runs | |
| Host functions, policy, grants | Runtimes | |
| Memory store | Runtimes | Runs of the same runtime |
| Agent and syscall registries | | The process, by default |
| Workflow store | | The process or working directory, by default |
| Python heap, CPU, environment, working directory | | Always |
| Operating-system process | | Always |

Two runtimes in one process can hold different authority (B36, B37). **Different workflows can too, if the host runs
them in different runtimes.** Inside one runtime, all workflows, steps, coroutines and modules have the same authority.

| Kind of isolation | Provided? |
|---|---|
| State | Yes, between runtimes, with the exceptions above |
| Capability | Yes, between runtimes |
| Execution | Partly: one runtime runs one program at a time; CPU is shared |
| Operating system | **No** |

Child VMs inherit authority, host state and remaining limits from named lists (`capability.py:940-1118`). The
four places that build a child VM use one function: `module.py:250`, `runner.py:347`, `vm.py:1928` and
`dap/server.py:543`. Tool handlers run on the root VM. **[Observed]**

## 16. Resource limits

| Limit | Default, embedded | Enforced by |
|---|---|---|
| Instructions | 10,000,000 | VM, per instruction |
| Time | **None** (200 ms in `serve` and the CLI) | VM, between instructions |
| Memory | **None** | VM sampling process memory |
| Call depth | 10,000 | VM |
| Output | 20,000 characters | Output capture |
| **Concurrent coroutines** | **No limit** | 5,000 ran (B30) |
| Items in a mapped step | 1,024 | Workflow engine |
| Per coroutine or step time | None | Scheduler, when set |
| Agent handler time | None | `agent_timeout_ms` stops waiting, not the handler |
| **Host function time** | **None** | Nothing |

| Event | Result |
|---|---|
| Runs forever | Stopped by the step limit. A guest cannot catch it (B27, B28) |
| Uses too much memory | Stopped only if `max_memory_mb` is set, and only after it has happened |
| Recurses deeply | `Call stack overflow` (B29) |
| Calls a slow host function | **Nodus cannot interrupt it.** A 1.5 s call ran in full under a 200 ms limit, and the run was stopped after it returned (B26) |
| Is cancelled | Cooperative. `finally` blocks run and `catch` blocks do not |

**The jail does govern computation**, and module code counts against the caller's limits. But time and memory limits
are off by default when embedded, and hard limits need the operating system.

## 17. Durable workflows and permission continuity

**Saved state holds no permissions.** A run record stores the program source, step results, state, arguments and wait
details. I found no grant, policy or runtime identity in it (`nodus_lang_workflow/models.py`,
`orchestration/task_graph.py`). **[Observed]**

Permissions are therefore decided **at each call, by whichever runtime is running the program at that moment**:

| Started by | Resumed by | Result |
|---|---|---|
| A runtime with environment access | One without | The later step is **refused** (B39, B40) |
| A runtime without it | One with it | The later step **succeeds** (B41, B42) |

**Permission continuity is delegated to the host and is not enforced or reported.** That is a reasonable design:
resuming never restores authority the current host has not granted. But two things follow:

- A workflow can gain authority by being resumed somewhere more permissive, and nothing warns about it.
- An operator running `nodus workflow resume` or `sweep` from the CLI runs a **stored program under the CLI's
  permissive defaults**, even if it began in a confined runtime. An embedder should use `runtime.sweep()`
  (`embedding.py:1213`), which applies its own limits. **[Observed]** from the code; the CLI case was not run.

Resuming in the same process keeps the jail: child VMs go through `derive_child_vm` (`vm.py:1917-1928`). During a
rebuild, top-level effects are refused by default (`runtime/rebuild_effects.py`).

Steps, retries, coroutines and modules all use the same check (B31, B33, B34).

**How a refusal is reported differs, and an embedder can miss one:**

| Where it happened | `run_source` result |
|---|---|
| Top level | `ok: False` |
| Workflow step | **`ok: True`**; the step is in the workflow result's `failed` list (B33) |
| Spawned coroutine | **`ok: True`**; listed in `spawned_errors` (B32) |

## 18. Agentic execution

| Operation | What it is |
|---|---|
| Calling a model | Not in Nodus. A host agent handler does it |
| Building prompts | Ordinary string code, or the host |
| Agent dispatch | Builtins `agent_call`, `agent_call_async`, `action agent` to host handlers |
| Tool dispatch | `tool_invoke` for registered tools, `tool_call` for four built-in tools |
| Parallel dispatch | Coroutines and workflow steps |
| Events | `emit` to the event bus |
| Memory | In-process store. Recall reads by namespace and key |
| Persistent or searchable memory | Companion packages; not in this repository's core |
| Memory suggestions, outcome recording | **I found no implementation in the core** |
| Coordinating several agents | Workflow structure; handlers belong to the host |

Agents, tools, syscalls and memory are all named capabilities, so a policy can refuse each. A syscall is checked twice,
once as `syscall` and once for what it does (`syscall_runtime.py:161`).

**Can an AI-written workflow use only what it was given?** By design, yes: generated code gets the same check as any
other. What it was given includes the defaults in section 6.

**Who limits what a tool can do?** The tool. All host tools share one capability, `tool.invoke`. Unlike
`register_function`, a host tool cannot declare its own `requires=`, so a policy must tell tools apart by looking at
arguments (`embedding.py:108-159`).

**Where model intent becomes an authorised action:** at the dispatch check, `vm.py:3639` for builtins or
`embedding.py:1583` for host functions. Before that it is only data.

## 19. External execution and transitive authority

| Does Nodus… | Host function | Granted subprocess |
|---|---|---|
| Control the initial call? | Yes | Yes |
| Control what happens next? | **No** | **No** |
| Pass on permission information? | No | No |
| Restrict the downstream environment? | No | No; `allowed_paths` does not reach a child process |
| See the result? | The return value | Output and exit code |
| Support cancellation? | No | Timeout and kill |

**Restrictions are transitive inside Nodus and stop at the host.** Permission to call something is not a limit on what
it can do. A host function that starts an interpreter, calls an MCP server or runs SQL does so with the full authority
of the host process.

An operating-system sandbox becomes relevant exactly there: around the host function's work, or around the whole
process. Neither belongs inside Nodus.

## 20. Failure behaviour

| Situation | Detected at | Guest sees | Classification |
|---|---|---|---|
| Unregistered function | Dispatch | `name` error (B01) | Fail-closed |
| Declared `extern` not registered | Before the run | Run refused | Fail-closed |
| Withheld builtin | Its stub | `sandbox` error, recorded | Fail-closed |
| Policy refusal | `vm.py:3587` | `sandbox` error, recorded | Fail-closed |
| `ask` with nobody to ask | Same | Refusal | Fail-closed |
| Unknown capability name | Registration or policy creation | `ValueError` to the host | Fail-closed |
| Path outside the scope | `vm.py:969` | `sandbox` error, **not recorded as `capability_denied`** (checked) | Fail-closed |
| Missing module | Loader | `import` error | Ordinary failure |
| Unknown opcode | `vm.py:5702` | `runtime` error | Fail-closed |
| Invalid operands | Not checked in advance | Depends | Unspecified |
| Unsupported bytecode version | `compiler.py:97` | Error, or cache miss | Fail-closed |
| Corrupt cache | Checksum | Recompiled | Ordinary |
| Host function raises | `embedding.py:1586` | Run ends, not catchable | Ordinary failure |
| Step, time or memory limit | VM | Not catchable (B28 for steps) | Fail-closed |
| Exception inside a policy | Propagates, so the call does not run | Error | Fail-closed **[Inferred]** |
| Error in an event sink | `emit_denied` ignores it | Nothing | The refusal still stands |

A refusal is catchable, and the program continues (B14). That supports graceful fallback. It also lets a program probe
for permissions cheaply, which makes the event record important. A refusal changes no permissions.

**The event history is not tamper-proof.** A guest can clear it with `runtime_clear_events()` and can `emit` an event
named `capability_denied`. Both were confirmed. A host sink had already received the real event, and the invented one
arrived with no target name. **For auditing, use `event_sinks=`, not the history after the run.** **[Verified]**

## 21. Architectural invariants

| # | Must remain true | Status |
|---|---|---|
| 1 | No opcode reaches outside the VM | Implementation |
| 2 | Every builtin is classified by authority | Tested (`test_capability_coverage.py`) |
| 3 | Every authority-bearing call reaches the check, **on every path** | Tested for many paths; **depends on discipline** |
| 4 | Every file builtin calls the path check and states read or write | Tested against the source (`test_path_scope.py`) |
| 5 | Every child VM inherits authority, host state and limits | Tested (`test_vm_authority_inheritance.py`) |
| 6 | Changing a flag changes the installed builtins | Tested (`test_gated_builtins_follow_the_flag.py`) |
| 7 | Guests cannot use fields or methods of Python objects | Implementation; checked here (B20, B21) |
| 8 | A builtin cannot be replaced | Tested (`test_downstream_contracts.py`) |
| 9 | Compiled and interpreted code use the same check | Implementation; `test_pycompile.py` |
| 10 | Every server route applies the limits | Tested against the source (`test_server_policy_chokepoint.py`) |
| 11 | Handle methods do nothing beyond the original grant | **Inferred; no test found** |
| 12 | Every component that stores state tells the floor where | Intended; custom stores must register |

**Number 3 is the weak point.** Nothing in the structure forces a builtin's Python code through a narrowing check; the
author must add it. Where the project has made a property structural, or tested it against the source (4, 5, 6, 10), it
has held better than where it relies on each author remembering. The project names this itself in
`.claude/commands/recurring-bug-shape.md`.

## 22. Trusted computing base

```mermaid
flowchart TB
  subgraph A["Always trusted"]
    PY["CPython or PyPy"]
    N1["Compiler, optimizer, pycompile"]
    N2["VM, scheduler, module loader"]
    N3["capability.py, state_paths.py"]
    N4["Python code of every installed builtin"]
  end
  subgraph B["Added by a grant"]
    HX["httpx, when network is allowed"]
    SP["Child programs, when subprocess is allowed"]
  end
  subgraph C["Added by the host"]
    HF["Each registered function, tool and agent handler"]
    PO["The policy and approval channel"]
    LIB["Everything those import"]
  end
  A --> B --> C
```

**The trusted base grows with every registration**, by the function and everything it can reach.

| Holds whatever the host does | Depends on the host |
|---|---|
| No external opcodes | What is granted |
| Undefined names fail | What host functions do with arguments |
| Host objects are opaque to guest code | Whether objects are returned that other host functions trust |
| Limits cannot be caught | Whether time and memory limits are set |
| Withheld builtins refuse | Whether the workflow store is shared |

## 23. Testing and verification

**Existing tests.** 33 capability-related files were run in the clone:

```
PYTHONPATH=<clone>/src python -m pytest <33 files> -q -rs -p no:cacheprovider
469 passed, 1113 subtests passed, 0 skipped, 88 s
```

| Class | Examples | Mostly |
|---|---|---|
| Capability restriction | `test_capability_policy`, `test_gated_builtins_follow_the_flag` | Negative |
| Classification | `test_capability_coverage`, `test_domain_extensions` | Structural |
| Files and imports | `test_path_scope`, `test_import_containment_all_forms`, `test_state_floor_spellings` | Negative |
| Derived VMs | `test_vm_authority_inheritance`, `test_derived_execution_authority` | Negative |
| Server | `test_serve_denies_by_default`, `test_server_policy_chokepoint` | Negative |
| Limits | `test_sandbox_limits`, `test_memory_limit` | Negative |
| Embedding | `test_embedding`, `test_downstream_contracts` | Both |

The balance is good: most of these check that something is **refused**. The full suite was not run.

**Boundary checks run for this audit:**

| Checks | Confirmed |
|---|---|
| B01–B05 | Unregistered, subprocess, network, environment and input calls are refused by default |
| B06–B08 | Working directory is readable and writable; its parent is not |
| B09–B11 | Capability report; clock and randomness available; tools and syscalls visible |
| B12–B15 | Builtins are not values; module form refused; refusal catchable; history can be cleared |
| B16–B19 | Argument-based policy; `ask` refuses; undeclared host function unaffected; declared one refused |
| B20–B24 | Host objects opaque; globals by reference; arguments copied |
| B25–B30 | Host exceptions not catchable; slow host call not interrupted; step and depth limits; no coroutine cap |
| B31–B35 | Policy applies in modules, coroutines, steps, tool handlers and `nodus_execute` |
| B36–B38 | Runtimes separate; agents shared |
| B39–B42 | Permissions follow the resuming runtime |
| B43 | A function removed between runs is gone. Done through a private field, as there is no public method |

**Properties with no direct test that I found:** permissions changing across a resume (B39–B42), operations on handles
under a policy, guest changes to the event history, and the absence of a coroutine limit.

## 24. Historical evolution

| Date | Commit | Change |
|---|---|---|
| 2026-03-13 | `da88df9` | First runtime. Workflows, memory, agent and tool calls are already in the language |
| 2026-03-14 | `a97f27a` | `NodusRuntime` and `register_function` |
| 2026-03-14 | `4beb2a9` | First `allowed_paths` |
| 2026-05-27 | `35de446` | `std:subprocess` |
| 2026-08-15 | `f40ec09`, `75221c7` | External audits point at the host boundary; the phrase "capability jail" enters the repository |
| 2026-08-16 | `ece9502` | `CapabilityPolicy` at two dispatch sites |
| 2026-08-16 | `2f1d12d` | Allow, ask, deny; and the floor |
| 2026-08-16 | `0e18085` | Embedded runtimes deny by default, released in 5.0.0 |
| 2026-08-24 | v5.3.0 | Tools, syscalls, agents and memory become capabilities |
| 2026-09-04 | `20f4bae` | `extensions=` |
| 2026-11-10 | `c1cdc19` | Durable coroutines |
| 2026-11-20 | `c865d51` | One function for deriving child VMs |
| 2026-11-21 | `73231ee` | Compiling to Python, using the same check |
| 2026-12 to 2027-01 | 6.1.0 to 6.8.0 | Fixes for server confinement, imports, `nodus_execute`, `extensions=`, output sharing and the floor |

**It was not designed as a security mechanism at first.** The embedded design, where the host supplies everything,
came first. Explicit enforcement came about five months later, after external audits observed that the boundary already
existed and was not being used. The phrase came with that work. **[Observed-history]**, and the causal reading is
**[Inferred]** from the commit messages and `CAPABILITY_POLICY_DESIGN.md`.

## 25. Classification

| Classification | Fits? | Evidence | Limit |
|---|---|---|---|
| Restricted scripting language | Yes | No I/O syntax | Broad default library |
| Embedded domain-specific language | Yes | Workflow syntax, `NodusRuntime` | Also a standalone CLI |
| **Host-mediated execution environment** | **Best fit** | All effects pass through Python callables | Builtins are effects Nodus itself supplies |
| **Capability-restricted virtual machine** | **Yes** | Ten capabilities, checked at dispatch | Embedded and server only |
| Object-capability system | No, except handles | Permissions are names, not references | |
| Language-level sandbox | Partly | Language has no escape syntax | Enforcement is in the runtime |
| **Runtime-level sandbox** | **Yes, qualified** | Withholding, scopes, policy, floor | In-process; not for hostile code alone |
| Resource-governed environment | Partly | Steps and depth on by default | Time and memory off by default |
| Operating-system sandbox | **No** | One process | |
| Governed workflow runtime | Yes | Policy applies in every step | Permissions are not stored with a run |

**Is "capability jail" the most accurate phrase?** It is acceptable and slightly strong. "Jail" suggests containment of
everything inside, which is not true of host functions or child processes. "Capability" can suggest an
object-capability system, which Nodus is not. The published sentence also leaves out that the CLI is not confined,
which the project's own design document says must be stated.

## 26. Responsibility matrix

**O** owns, **S** shares, **–** not involved.

| | Language | Compiler | VM | Workflow runtime | Host functions | Host app | External systems | OS |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Language semantics | O | S | S | – | – | – | – | – |
| Instruction execution | – | S | O | – | – | – | – | – |
| Capability exposure | – | – | S | – | S | **O** | – | – |
| Capability authorization | – | – | **O** | – | S | S | – | – |
| Resource authorization, builtins | – | – | **O** | – | – | S | – | S |
| Resource authorization, host functions | – | – | – | – | – | **O** | S | S |
| External side effects | – | – | S | – | – | **O** | S | S |
| Process isolation | – | – | – | – | – | S | S | **O** |
| Network isolation | – | – | S | – | – | S | S | **O** |
| Filesystem isolation | – | – | S | – | – | S | – | **O** |
| Execution budgets | – | – | **O** | S | – | S | – | S |
| Workflow durability | – | S | – | **O** | – | S | – | – |
| Cancellation | – | – | S | **O** | – | S | – | – |
| Auditability | – | – | S | S | – | **O** | – | – |

Nodus deliberately delegates process isolation, the behaviour of host functions, model calls, user identity, hard memory
limits and the choice of grants. Nothing in this audit suggests moving those inward.

## 27. Gaps and possible improvements

| # | Finding | Class | In Nodus or host? | Changes the language? |
|---|---|---|---|---|
| G1 | **Fixed in 6.9.0:** four limits had a path that skipped them (section 1) | Missing enforcement | Nodus | No |
| G2 | **Done in 6.9.0** (`tests/test_authority_matrix.py`): narrowing checks depended on each author adding them | Missing verification | Nodus: a test that drives every builtin of a capability through each limit | No |
| G3 | A policy cannot see operations on handles, and the docstring says there are two routes | Documentation gap | Nodus | No |
| G4 | Permissions can widen on resume with no signal | Documentation gap; optional warning | Both | No |
| G5 | Resuming a confined run from the CLI uses CLI defaults | Documentation gap | Both | No |
| G6 | A refusal inside a step or coroutine still gives `ok: True` | Documentation gap | Nodus | No |
| G7 | Path refusals do not emit `capability_denied` | Missing enforcement record | Nodus | No |
| G8 | Guests can clear or imitate audit events in the history | Optional: reserve the event name | Nodus | Slightly |
| G9 | No limit on coroutines | Optional | Nodus; related to #1231 | No |
| G10 | Host tools cannot declare a capability | Optional | Nodus | No |
| G11 | No public way to remove one host function | Optional | Nodus | No |
| G12 | `initial_globals` are shared by reference | Documentation gap | Both | No |
| G13 | Time and memory limits are off by default when embedded | Host responsibility, documented | Host | – |
| G14 | Agents are shared across runtimes by default | Host responsibility, documented | Host | – |
| G15 | A comment cites `tests/test_gated_builtins.py`, which does not exist (`capability.py:436`) | Documentation gap | Nodus | No |
| G16 | OS-level isolation | Outside scope | Host | – |
| G17 | `runtime_capabilities()` reports file access as allowed when `allowed_paths=[]` refuses it all | Documentation gap, or extend the report | Nodus | No |

**G2 was the one to do first,** and it is done. It is a test, not a feature, and it targets the cause of most past
advisories.

Per-step permissions are a plausible future feature. I do not recommend them now: a host can already separate
workflows by runtime, and I found no reported need.

## 28. Key findings

1. No instruction reaches outside the VM. Every effect is a named call. **[Observed]**
2. Embedded runtimes and the server deny subprocess, network, environment and input by default. **[Verified]**
3. The default still includes reading and writing the working directory. **[Verified]**
4. The boundary with the host is one line, `embedding.py:1583`, and nothing is enforced after it. **[Observed]**
5. A host function that declares no capability is invisible to the policy. **[Verified]**
6. Permissions belong to the running host, not to the workflow. They can change across a resume. **[Verified]**
7. Modules, steps, coroutines and tool handlers are held to the same policy. **[Verified]**
8. Nodus cannot interrupt a host function. **[Verified]**
9. A guest can alter the event history, but not what a sink has received. **[Verified]**
10. Enforcement is strong where it is structural, and weaker where each builtin must remember a check. **[Inferred]**

## 29. Open questions and limitations

- Are there other ways a host object returned to a guest could be misused through a second host function?
  **[Host-dependent]**
- Is the code generator in `pycompile.py` correct for every program? Its tests compare results with the interpreter. No
  proof was attempted. **[Unknown]**
- How does the jail behave on PyPy, Linux and macOS? CI covers the first two; not run here. **[Unknown]**
- Do companion packages keep these guarantees? Not audited. **[Unknown]**
- Can hand-made bytecode break VM assumptions? Only relevant to someone who can already write the cache. **[Unknown]**

## 30. Final assessment

The central question was: **what can a Nodus program do independently, what can it do only through granted
capabilities, and how is the difference enforced?**

- **Independently:** compute, read the clock, get random numbers, run coroutines, keep in-process memory, save workflow
  state, and use files in one folder.
- **Only through grants:** reach the network, other files, processes, environment variables, models and anything in the
  host application.
- **Enforcement:** the language has no other way to ask, and the runtime checks when asked.

This is a real boundary with an honest design. Its documents state most of its limits, and its tests mostly check
refusals. It suits AI-generated and user-written workflows when the host configures it carefully and adds OS-level
limits. It should not be the only thing between a hostile program and something valuable.

---

## Final questions

**1. What exactly is the Nodus capability jail?**
A set of run-time controls around a VM that has no external instructions: withheld functions, resource scopes, an
optional per-call policy and a floor, all inside the host's process.

**2. Where does it begin and end?**
It begins when Nodus source is compiled. It ends where Python code starts: `embedding.py:1583` for host functions and
`vm.py:3650` for builtins.

**3. What can a program do without extra grants?**
In a default embedded runtime: compute, use time and randomness, run coroutines, use in-process memory, run workflows
that save state, run more Nodus code, import `.nd` files from the project, and read and write the working directory.

**4. Does Nodus possess ambient authority?**
Yes, a limited amount, listed in answer 3. Under `nodus run` it is broad.

**5. Is host-function registration an enforceable boundary or just dispatch?**
Both. Not registering is enforceable: the name cannot be reached. Once registered, it is dispatch, plus a policy check
if the function declares a capability and a policy is set.

**6. Can different workflows have different authority in one process?**
Yes, in different runtimes. Not within one runtime, unless a host-written policy tells them apart.

**7. Does it restrict computation as well?**
Yes. Steps, depth and output are limited by default. Time and memory are available but off. Concurrency is not limited.

**8. Are restrictions preserved across suspension, resumption and concurrency?**
Across concurrency and in-process resumption, yes. Across a resume by another host, that host's restrictions apply, not
the original ones.

**9. Does Nodus constrain what authorized host functions do?**
No.

**10. What does Nodus guarantee, and what depends on the host?**
Nodus: no external instructions, unknown names fail, withheld functions refuse, limits cannot be caught, host objects
are opaque to guest code. Host: what is granted, what host functions do, time and memory limits, shared registries and
stores, and where a workflow is resumed.

**11. Language-level or runtime-level sandbox?**
Runtime-level. The language makes it possible by having no other way out.

**12. What must remain true?**
The invariants in section 21. Above all: every authority-bearing call goes through the check on every path, and no
Python object gives a guest more than intended.

**13. Does Nodus need another sandbox?**
Not inside it. OS isolation belongs to the embedding application. Nodus's own work is completing and testing the
controls it already has.

**14. What does a host need in order to run untrusted or AI-generated workflows safely?**

- `NodusRuntime`, not the CLI, on a current release.
- A narrow `allowed_paths`, separate from the workflow store, and an explicit `project_root`.
- `timeout_ms`, `max_steps`, `max_frames`, `max_memory_mb` and `agent_timeout_ms`.
- Narrow host functions that check their own arguments, with their own timeouts and `requires=`.
- A `capability_policy`, and `extensions=` limited to what is needed.
- A separate runtime, agent registry and workflow store per tenant.
- `event_sinks=` for the audit record, and a check of `failed` and `spawned_errors` as well as `ok`.
- Resumption only through an equally confined runtime.
- For hostile code: a container or restricted process with memory, CPU and network limits around all of it.

**15. The shortest technically defensible description?**

> An in-process, host-mediated runtime in which embedded Nodus programs can reach the outside world only through
> functions the host has left available. It is not an operating-system sandbox.
