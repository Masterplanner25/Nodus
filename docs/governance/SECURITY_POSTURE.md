# Security Posture

**Last reviewed:** 2026-12-06, against 6.4.0 (the `extensions=` note in §5, #1164); 2026-12-05 against 6.3.0 (§9b; §9 against 6.2.0; the rest against 6.1.0)
**Status:** Governing document
**Maintainer:** Shawn Knight (Masterplanner25)

---

## 1. What this document is

This document describes the Nodus security model: what the runtime protects against,
what it explicitly does not protect against, and what configuration is required for
different threat levels. It is not a threat matrix — it is a posture statement.

---

## 2. Primary security surface

Nodus is used in two contexts:

1. **CLI mode** — a developer runs trusted scripts from a project directory
2. **Embedded mode** — a host application runs potentially-untrusted scripts via `NodusRuntime`

The threat model differs significantly between these contexts.

---

## 3. CLI mode security posture

**Threat level: Trusted code only.**

CLI mode (`nodus run script.nd`) assumes the script is trusted. No sandbox restrictions
are applied by default. The script can:
- Read and write any file accessible to the OS user running `nodus`
- Execute subprocesses (via `std:subprocess` when available)
- Make network calls (via `std:http` when available)
- Block indefinitely (no timeout by default)

**This is intentional, and was reaffirmed when embedded mode moved to
deny-by-default (#405).** CLI mode is a developer tool, equivalent to running a
Python script. Treat it with the same security assumptions as `python script.py`.
The threat model that motivates the embedded default — *hosting code you did not
author* — does not describe a developer running a script they just wrote, and the
two are separate code paths: `nodus run` never constructs a `NodusRuntime`.

The one control that applies in **both** modes is the capability floor: a Nodus
program cannot write into the runtime's own state, because a guest that can write
there can forge workflow run records.

**That protection follows relocated state as of #585, and did not before.** The
floor answered "is this the runtime's state?" by matching a literal `.nodus` path
segment, so the supported way to move the store —
`NODUS_WORKFLOW_STORE_ROOT`, and now `NODUS_RUN_STATE_ROOT` — also moved it out of
the floor's reach. Demonstrated rather than reasoned about: with that variable set,
a guest's `fs.write("../relocated/pwned.txt", "x")` landed in the live run store
while the identical write to the default location was denied. The floor now also
asks whether the path is inside a root the runtime is *currently* using
(`nodus/runtime/state_paths.py`), so **a new state directory that does not go
through that module is unprotected**.

**It asks which file a write reaches, not how the path is spelled, as of 6.8.0.**
From 5.0.0 through 6.7.1 (GHSA-jcm2-32jj-vqcq) it compared path text, so another spelling of `.nodus/`
(a different case, a Windows short name, a `:stream` suffix, a link) was not
refused, and neither was a relocated SQLite store, a relocated snapshot directory,
or a subprocess output redirect. Paths are resolved first now, and then compared
by name and by file identity.

What the floor does not do:

- **It cannot protect state it was not told about.** The built-in stores register
  themselves. A custom store that keeps a file where guests can write must call
  `nodus.runtime.state_paths.register_state_path(path)`. So must a host whose
  *other* process uses a store this process's settings do not name.
- **It does not confine a subprocess.** With `allow_subprocess=True` a command can
  write anywhere the host user can. Only the redirect, which Nodus opens itself,
  is checked.
- **It does not check a host function that declares no capability.** That is the
  host's own code.

**What CLI mode does protect against:**
- Relative import path traversal (cannot escape the project root; §9 has the gaps)
- Bearer-token authentication for the HTTP server mode (if running server mode on
  non-local bindings)

**CLI vs. embedded code-path divergence (#192):**

The CLI (`nodus run`) and the HTTP server (`nodus serve`) execute scripts via
`tooling/runner.py`, which constructs VM instances directly — it does **not** go
through `NodusRuntime`. This creates an important split:

**Three positions, not two.** `nodus serve` shares the CLI's machinery and the
embedded runtime's threat model, and since #754 it is confined like the latter.
It had been permissive like the former — inheriting the wrong half, because it
happened to call the same runner.

| | `NodusRuntime` | `nodus serve` | `nodus run` (CLI) |
|--|--|--|--|
| Default timeout | `None` (no deadline) | `EXECUTION_TIMEOUT_MS` = 200 ms | `EXECUTION_TIMEOUT_MS` = 200 ms |
| `allow_env` / `allow_subprocess` / `allow_network` flags | Honoured (deny by default) | **Deny by default** (#754); `--allow-subprocess`, `--allow-network`, `--allow-env` grant | Not wired — VM defaults apply, i.e. **all three allowed** |
| `allowed_commands` / `allowed_hosts` | Honoured | Honoured — `--allowed-commands`, `--allowed-hosts` | Not wired |
| `capability_policy`, `approval_channel`, `agent_timeout_ms` | Wired onto the VM | **Never wired**, and no flag to set them | **Never wired**, and no CLI surface to set them |
| Filesystem confinement | `allowed_paths` = **the cwd** | `allowed_paths` = `--allow-paths` (unset ⇒ **the cwd**, since 5.13.0, #843) | `fs_root` = **the project root** |
| Error shape | Consistent `{ok, error, errors}` | Consistent `{ok, error, errors}` | Varies by call site |

The CLI row is a **decision**, not a gap: what deny-by-default protects is work
you did not fully author, and a developer running a script they just wrote is not
that. `tests/test_two_execution_paths.py` pins every row above in both
directions, so neither a regression to permissive `serve` nor a "unification"
that confines the CLI can land quietly.

Consequence: sandbox flags set on a `NodusRuntime` instance in tests or application
code do **not** apply when the same script is executed via the CLI. If your
security posture relies on `allow_env=False` or similar controls, enforce them
through `NodusRuntime` in your host application — never assume the CLI shares
that configuration. #192 is closed: the split was kept as a decision, not unified.

**The filesystem row is a difference in *mechanism*, not in configuration**, and
it is the one that surprises. The two answers to *"where may this program read"*
coincide only while the cwd **is** the project root. Run from a subdirectory,
the same file and the same program give different answers — measured, not
inferred:

```
demo/               <- project root (nodus.toml)
  sibling.txt
  sub/              <- cwd
    read_sibling.nd   reads "../sibling.txt"

nodus run read_sibling.nd   -> READ OK      (confined to the project root)
NodusRuntime().run_file(..) -> sandbox error (confined to the cwd)
```

`tests/test_two_execution_paths.py` pins this table. A new difference fails it,
and so does one that disappears — so unification is deliberate rather than
accidental.

**`nodus serve` deserved separate thought, and got it in #754.** The
justification for the CLI being permissive is that a developer running a script
they wrote is not untrusted input. That reasoning does not carry to
`POST /execute`, where the source arrived over a socket — and `serve` was
permissive because it happens to call the same runner, not because anyone decided
a network endpoint should be.

Submitted code is now denied subprocess, network and environment access by
default, matching `NodusRuntime`. `--allow-subprocess`, `--allow-network` and
`--allow-env` grant them, and `--allowed-commands` / `--allowed-hosts` narrow a
grant further; each also reads a `NODUS_SERVER_ALLOW_*` environment variable, for
a server started by a supervisor that owns the command line.

**Through 6.0.2 that denial covered only the module forms** (#1070, fixed in
6.1.0). A default server refused `import "std:subprocess"`, `std:http` and
`std:env`, and ran `subprocess_run`, the `http_*` builtins and `env_get` called
directly, because the flags were assigned after the VM had installed its
builtins. Setting a flag now re-applies its gate;
`tests/test_gated_builtins_follow_the_flag.py` covers both forms over the server.

Two things this did **not** change, and one worth stating plainly:

- **A `capability_policy` still cannot be set on `serve`.** The three flags are
  all-or-nothing per category; per-call decisions remain embedded-only.
- **Bearer auth is still optional on a loopback bind.** `is_authorized` returns
  `True` when no token is configured. It is less exposed than it sounds — the
  default bind is `127.0.0.1`, and binding to a non-local host **refuses to
  start** without a token — but a loopback server with no token is reachable by
  every local process and every container sharing the namespace, and it prints a
  warning rather than refusing.
- The confinement is applied in **one place**, `RuntimeService._apply_runtime_policies`,
  reached by every route including through `_new_vm`. `tests/test_server_policy_chokepoint.py`
  asserts that on the source, per execution *path* rather than per method — a
  method with a guarded branch and an unguarded one is the same defect inside one
  function, and an earlier version of that test missed exactly that.

---

## 4. Embedded mode security posture

**Threat level: Configurable, up to semi-untrusted code. Denies by default.**

`NodusRuntime` is designed for host applications that want to run Nodus scripts on
behalf of users or services.

> **Changed in #405.** `allow_subprocess`, `allow_network` and `allow_env` all
> default to **`False`**. A bare `NodusRuntime()` cannot shell out, open sockets,
> or read the environment. Previously all three defaulted to `True`, which is
> what audit 03 meant by *"the chokepoint is built; the door is propped open by
> registering subprocess and http by default."*
>
> Migration: [`docs/migration/v5.0-deny-by-default.md`](../migration/v5.0-deny-by-default.md).

The security controls available are:

| Control | Parameter | Default | Effect |
|---------|-----------|---------|--------|
| Filesystem restriction | `allowed_paths` | `[os.getcwd()]` | Restricts `read_file`, `write_file`, `append_file`, `mkdir`, `list_dir`, `exists` to listed directories |
| stdin block | `allow_input` | `False` | Blocks `input()` — cannot block on stdin in embedded mode |
| Subprocess | `allow_subprocess` | **`False`** | Denied unless granted (#405). Pass `True` to enable `subprocess_*` |
| Network | `allow_network` | **`False`** | Denied unless granted. Pass `True` to enable `http_*` |
| Env | `allow_env` | **`False`** | Denied unless granted. Pass `True` to enable `env_*` (read/write/delete of `os.environ`) |
| Per-call policy | `capability_policy` | `None` | Decides per call and can read the call's arguments — finer than the all-or-nothing flags above |
| Approval channel | `approval_channel` | `None` | Answers an `ask` decision. **With no channel, `ask` is `deny`** |
| Runtime-state floor | — | always on | Guest writes into the runtime's state — `.nodus/`, **wherever a setting or a store's own `root=`/`path=` puts it**, and by any spelling — are refused; no policy can override it |
| Call stack cap | `max_frames` | `None` → `MAX_STACK_DEPTH` (10,000) | Deep recursion raises `Call stack overflow`; tighten to 200–1000 for untrusted code |
| Instruction limit | `max_steps` | `MAX_STEPS` (large) | Prevents infinite loops from running indefinitely |
| Memory limit | `max_memory_mb` | `None` (unbounded) | Aborts when the run has grown the process past the bound (#160). Bounds growth over time, not a single allocation — see §5 |
| Wall-clock limit | `timeout_ms` | `None` (no deadline) | Prevents long-running scripts from blocking the host |

> **`max_frames` had no working default through v4.1.1**
> ([#350](https://github.com/Masterplanner25/Nodus/issues/350), fixed). A bare
> `NodusRuntime()` left `vm.max_frames` at `None`, so unbounded recursion grew the
> frame stack until the host stopped responding rather than raising
> `Call stack overflow`: `configure_vm_limits()` installed `MAX_STACK_DEPTH` and
> `embedding.py` overwrote it with `self.max_frames` on the next line. That
> assignment is now conditional, so `None` means the documented 10,000.
>
> The CLI was never affected. If you are pinned to v4.1.1 or earlier, pass
> `max_frames` explicitly — most of all in the configuration recommended for
> long-lived hosts (`timeout_ms=None, max_steps=None`, per #97), which removes the
> other two guards by design and so had no guard at all.

**Minimum recommended configuration for untrusted code:**
```python
runtime = NodusRuntime(
    max_steps=100_000,
    timeout_ms=5_000,
    allowed_paths=["/safe/directory"],
    allow_input=False,
    allow_subprocess=False,
    allow_network=False,
    allow_env=False,
    max_frames=500,
)
```

---

## 5. What the sandbox does NOT protect against

The Nodus sandbox is not a full security sandbox. It does not protect against:

- **Discovery of a surface whose *use* is denied.** A `CapabilityPolicy` governs
  invocation, not enumeration. `DenyList("agent.call")` stops `agent_call`; it
  does not stop `agent_available()` or `agent_describe(name)`. This is deliberate
  (#473) — *"naming what exists is not reaching it"* — and the classification
  lives in `NO_AUTHORITY_BUILTINS["discovery, not invocation"]`.

  It is a decision about **authority**, so be clear about what it does not claim.
  A guest refused every call can still read:

  | verb | returns |
  |---|---|
  | `agent_available`, `tool_available`, `tool_has`, `tool_list` | names |
  | `agent_describe`, `tool_describe` | the host-authored description **and parameter schema** |
  | `syscall_list` | full specs, including which capability each syscall requires |

  So the catalogue, the prose the host wrote about each entry, and part of the
  authority model itself remain readable. For most embeddings that is fine and
  is what makes graceful degradation possible — a guest can ask what exists and
  adapt instead of failing.

  **If it is not fine for yours, the capability policy is the wrong tool.** Use
  `extensions=` (#167), which withholds the builtins rather than refusing the
  calls: `NodusRuntime(extensions=[])` leaves a refusing stub with nothing behind
  it, so there is no catalogue of the runtime's own tools, agents or syscalls to
  read. That includes tools the host registered with
  `runtime.tool_registry.register(...)`, which share the guest-side registry:
  with `"tool"` withheld, `tool_list` omits them, `tool_lookup` and
  `tool_unregister` report them not registered, `tool_has` is `false`, and
  `tool_invoke` raises the group's refusal before checking arguments (#1164;
  through 6.3.0 the first three described them, and invocation was refused from
  6.3.0, GHSA-23q4-82vg-4x2v, §9b). Two verbs still reveal that a *name* the guest
  guessed is taken: `tool_invoke`'s refusal, and `tool_register`, which refuses to
  shadow a host tool without describing it. No verb returns a tool's `handler`.
  Verified, not assumed —
  `tests/test_discovery_disclosure.py` pins both halves, and turns red if a
  discovery verb is ever gated so that the change is a decision rather than a
  tidy-up.

- **CPU exhaustion via tight computation** — `max_steps` limits instructions but not
  CPU time; a tight loop can consume significant CPU before the step limit fires.
  Use `timeout_ms` in addition to `max_steps`.
- **Memory exhaustion, in one direction only.** `max_memory_mb` (#160) bounds how
  much a run may grow the process. It reads the OS's own RSS every 256
  instructions, and once more whenever the VM stops running Nodus code: the
  program ending, a coroutine yielding or returning, a module call returning. It
  stops the case it was filed for — a script that grows a list in a loop — and it
  is **off by default**, like `max_steps` and `timeout_ms`.

  The exit check is since #999. Before it, a run that went past the ceiling and
  finished within 256 instructions was never checked and reported success. One
  `"a" * n` did that, and so did a 28-pass doubling loop reaching 268 MB against
  a 50 MB limit.

  What it cannot do: it bounds growth by checking *after* it happens, not a
  **single** allocation. A program that asks for one enormous list gets it, and
  the check fires afterwards, before the run can report success, if the process
  survives. Only an OS-level limit (`ulimit -v`, a
  cgroup, a container memory cap) prevents that, and for untrusted code it remains
  the answer rather than something this replaces.

  Two more caveats before relying on it. It measures **process** RSS, so a host
  allocating concurrently on another thread is counted against the guest's budget.
  It works in the other direction too: memory the process frees during the run,
  such as an earlier run's values being garbage-collected, offsets what the
  guest grows.
  And it is refused at construction where the platform cannot be metered, rather
  than accepted and silently unenforced.
- **Subprocess execution** — `std:subprocess` (v4.0+) allows arbitrary process execution.
  Denied unless `allow_subprocess=True`. When enabled with no `allowed_commands`, the
  binary and its arguments are unrestricted — only `stdout`/`stderr` redirect paths and
  `cwd` are validated against `allowed_paths`, so a script can run `subprocess_run(["cat",
  "/etc/passwd"])` regardless of `allowed_paths`. `allowed_commands=[...]` narrows the
  grant to the listed programs; the arguments stay unrestricted. A bare name means the
  program the host's `PATH` finds under it, and a path must be that same file or be
  listed itself. Do not list a program stored where the guest can write, and do not
  combine the list with `allow_env=True`, which lets a guest change the host's `PATH`.
  Through 6.8.0 (GHSA-wrxh-g24r-p8xc) `subprocess_spawn` ignored the list.
- **Network access** — `std:http` (v4.0+) allows arbitrary outbound HTTP. Denied unless
  `allow_network=True`. When enabled with no `allowed_hosts`, scripts can reach any
  reachable host; `allowed_hosts=[...]` narrows it by hostname (port not considered),
  redirects included since GHSA-wrxh-g24r-p8xc.
- **Environment variable access** — `std:env` (v4.0+) exposes full read/write/delete
  access to `os.environ`. Denied unless `allow_env=True`. When enabled,
  a script can read any process-level environment variable including credentials
  (`AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, API tokens, etc.). Prefer `allow_env=False`
  for untrusted code running in environments with secrets in the process environment.
- **Information leakage via timing** — The scheduler does not provide timing isolation
  between coroutines.
- **Bytecode injection** — The runtime only loads `.nd` source files through the normal
  pipeline; it does not accept arbitrary bytecode from untrusted sources. However, the
  cache can be pre-populated by an attacker with write access to `.nodus/cache/` —
  the checksum would need to be valid. (Mitigation: use `project_root` pointing to a
  directory that untrusted code cannot write to.)

---

## 6. Bytecode cache security

The bytecode cache uses:
- `NDSC` magic header (4 bytes)
- Format version (1 byte)
- SHA-256 checksum (32 bytes) of the marshal payload
- `marshal` payload (not `pickle` — no arbitrary code execution risk)

The checksum is verified on load. A corrupt or tampered cache is silently discarded and
recompiled from source. The cache cannot be used to inject code — any tampered cache
fails the checksum and is rebuilt. The migration from `pickle` to `marshal` (Fix 14)
eliminated the pickle arbitrary-code-execution risk.

**Caveat:** If an attacker can write both the cache file and compute a valid SHA-256
of their forged payload, they can inject bytecode. This requires write access to the
project's `.nodus/cache/` directory. In practice: if an attacker controls the cache
directory, they also control the source directory, so source injection is equally possible.
The cache checksum protects against accidental corruption, not against a privileged attacker.

---

## 6b. Workflow store source persistence (#499)

Every workflow run persists **the whole program source, verbatim**, into
`.nodus/graphs/<graph_id>.json` — it is the rebuild handle that makes
cross-process resume work (`_rebuild_workflow_graph` recompiles it). The copy
is plaintext, lands in the CWD-relative `.nodus/` tree, and carries everything
the module carries: string literals (including any hardcoded secret), comments,
unrelated functions. Since the default store became SQLite (6.0.0), the run
record in `.nodus/workflow_framework.sqlite3` holds the source too; checked
with a marker string on 6.1.0, which appeared in both files.

Controls:

- `nodus workflow cleanup` removes terminal runs older than 30 days by default
  (`NODUS_WORKFLOW_RETENTION_SECONDS` overrides; `=0` disables retention-based
  removal). Nothing prunes automatically — cleanup runs when invoked.
- An embedder running code it did not author can opt out per runtime:
  `NodusRuntime(persist_workflow_source=False)`. Resume then degrades as
  documented: a `run_file` run rebuilds from the file as it is on disk, and a
  `run_source` run is not resumable across processes.

**Asymmetry with the Floor, stated deliberately:** `DEFAULT_FLOOR` makes it
unbypassable that a Nodus *program* cannot write into `.nodus/` — while the
*runtime* writes that program's own source there on its behalf. The Floor's
rule protects the store's integrity from the guest; the persistence above is
the host-side runtime writing its own bookkeeping. They are different actors,
which is why this is not a contradiction — but a host that considers guest
source sensitive should treat the workflow store with the same care as the
source itself, or opt out.

---

## 7. HTTP server mode security

Server mode (`nodus serve`: FastAPI/Uvicorn when `nodus-lang[server]` is installed,
otherwise the built-in `http.server`) refuses to bind to a non-local address without
a bearer token. The token is set with `--auth-token` or `NODUS_SERVER_TOKEN`.
Local-only binding (127.0.0.1) does not require a token; it prints a warning.

Server mode is experimental. Do not expose it to the public internet without a reverse
proxy that enforces TLS, rate limiting, and authentication.

---

## 8. Security fix policy

Security fixes that close sandbox bypasses ship regardless of whether they change
observable behavior. Scripts that relied on the bypass were relying on a bug.

**The version number follows the SemVer rule, not the word "security".** A release
that makes something stop working carries a "not additive" row, and such a release
is a minor even with no feature (decided at 5.15.0). So 5.15.1 (#891) was a patch
and 6.1.0 (#1070, a default `nodus serve` now refuses calls it used to run) a minor.

Example: `allowed_paths` enforcement (BUG-046, v2.1.1) was applied as a security patch.
The fix broke scripts that bypassed the sandbox, but those scripts were relying on a
vulnerability.

**Test rule:** Any security boundary fix must have tests covering both CLI mode and
`NodusRuntime` embedded mode. The enforcement code path differs between contexts.
See `docs/governance/TECH_DEBT.md` § Testing Methodology.

---

## 9. Import path security

The module loader confines every import that is not `std:` or a package to the project
root. **The decision is made once, in `resolve_import_path`, on the normalised path**, and
every importer goes through it:
- CLI mode (project mode and single-file mode)
- Embedded mode when `project_root` is set
- REPL mode
- the LSP and the tooling loader

A path that leaves the root fails with `Invalid import: path ... escapes the project root.`
Paths inside the root resolve in every form, including ones with interior `..` that stay
inside (`sub/../inside.nd`).

**Before 6.2.0 the check covered only paths beginning with `.`**
([GHSA-6qxw-vwfr-mxqv](https://github.com/Masterplanner25/Nodus/security/advisories/GHSA-6qxw-vwfr-mxqv),
medium, affected 2.0.0 to 6.1.0, fixed in 6.2.0 by PR #1136). Three forms escaped:

- a project-relative path with `..` inside it, such as `sub/../../outside.nd`, which was
  joined to the root and normalised without being checked;
- an absolute path, which took a separate unchecked branch (on Windows, a drive-relative
  path such as `/Users/x/outside.nd`; a `C:/...` path is read as a package import and was
  already refused);
- the `.nodus/modules` fallback lookup, which joined the same unchecked path.

`../outside.nd` itself was refused all along, which is why the gap went unnoticed: the one
form every test tried was the one form the check covered. The impact was that code a host
ran with containment as its boundary could load and execute any readable `.nd` file outside
the root, with the importing runtime's capabilities. This section described containment as
covering "relative imports" throughout, which was accurate about the check and silent about
the forms it skipped. `tests/test_import_containment_all_forms.py` drives every form in both
CLI and embedded mode, per the security-boundary test rule, and checks the inside forms
still resolve.

The check compares normalised path strings (`normpath`), not resolved ones: a symlink inside
the project root that points outside is not seen through, and can be used to bypass
containment. This is a known limitation.

## 9b. Code run on the guest's behalf

**Every VM built to run code for a guest is derived from the guest's VM**, with
`derive_child_vm`: its authority (`AUTHORITY_ATTRIBUTES`), its host wiring and its remaining
bounds. Module calls, tool-handler children and the resume child did this already. Two
paths did not, until 6.3.0:

- **`nodus_execute`**
  ([GHSA-q4rf-c4xg-8hf5](https://github.com/Masterplanner25/Nodus/security/advisories/GHSA-q4rf-c4xg-8hf5),
  critical, affected 0.5.0 to 6.2.0, fixed in 6.3.0 by PR #1161). The runtime's built-in
  tool, reachable with `tool_call("nodus_execute", {"code": ...})` and
  `std:tools.execute`, ran its code through a fresh `run_source`, which builds a VM with
  the CLI's defaults. A guest denied `subprocess_run` by `NodusRuntime()` or `nodus serve`
  passed the call as source and it ran; `allow_env`, `allow_network`, `allowed_paths`, a
  `capability_policy` and the step budget were escaped the same way. `call_tool` now hands
  the tool the calling VM, and `run_source(parent_vm=...)` derives from it. Called from the
  host with no VM, it keeps the CLI's defaults.
- **`extensions=`**
  ([GHSA-23q4-82vg-4x2v](https://github.com/Masterplanner25/Nodus/security/advisories/GHSA-23q4-82vg-4x2v),
  medium, affected 5.10.0 to 6.2.0, fixed in 6.3.0). The withheld surfaces were not in
  `AUTHORITY_ATTRIBUTES`, so a module function ran on a VM carrying all of them;
  `std:tools` and `std:agent` are modules. `extensions` is a VM property now, read from the
  installed stubs, and in the list. Separately, `tool_invoke` reached host-registered
  tools with the `tool` group withheld; it refuses them now (§5 notes what stays readable).

Both were the recurring shape: a check on the path a host tests, a sibling path the guest
can choose. `tests/test_derived_execution_authority.py` covers `NodusRuntime`,
`nodus run --allow-paths` and `nodus serve`, per the security-boundary test rule, and
`tests/test_vm_authority_inheritance.py` now gives its jailed parent a narrowed
`extensions`, so every derivation site is checked for it.

**One run's output and one session's memory are not another's, since 6.7.0**
([GHSA-v7q6-mggc-hf2m](https://github.com/Masterplanner25/Nodus/security/advisories/GHSA-v7q6-mggc-hf2m),
medium, affected 0.3.0 to 6.6.1). A run collected its output by replacing `sys.stdout`, which
is one per process, so programs running at once on different threads could receive each
other's. And `nodus serve` requests that named no session used whichever VM ran last, so they
reached that session's memory and events. Sessions are still not access control: `GET
/sessions` lists every id, so run one server per client where clients must not trust each
other. `tests/test_run_output_isolation.py` and `tests/test_serve_session_state.py`.

**Workaround on affected versions:** `capability_policy=DenyList("tool.invoke")`. A
policy is inherited on every path, which is why it held where `extensions=` did not.

---

## 10. Companion library security notes

Both are **published on PyPI** — this section described them as "prepared"
(built but unpublished) until 2026-09-01. Do not write a version number here;
`tools/check_publish_drift.py` prints each companion's published version.

### nodus-mcp
- Bearer token only; no OAuth
- `requestState` is visible to the MCP client — never checkpoint secrets in sentinel state
- Server-initiated requests over HTTP are stdio-only (no push channel in HTTP)
- See `nodus-mcp/docs/governance/TECH_DEBT.md` for detailed TD items

### nodus-a2a
- Production deployments must configure a `token_validator`; dev mode accepts all requests
- No authentication without `token_validator` — do not expose to the internet without one
- HTTP+JSON only; no TLS in the stdlib HTTP server; use a reverse proxy for production

### Every other companion
The security-relevant contract a companion must meet is
`docs/governance/COMPANION_LIBRARY_CONTRACT.md`. Per-repo notes are in
`docs/ecosystem/COMPANION_REPOS.md`.

---

## 11. CLI vs. embedded default divergence

The CLI (`nodus run`) and the embedding API (`NodusRuntime`) have different security defaults:

| Control | CLI (`nodus run`) | Embedded (`NodusRuntime()`) |
|---------|-------------------|-----------------------------|
| Filesystem | Restricted to project root / CWD automatically | Restricted to `[os.getcwd()]` by default |
| Wall-clock timeout | **200 ms** (`EXECUTION_TIMEOUT_MS`), for the **whole program** | `None` — no deadline |
| Subprocess | Available (no flag) | **Denied** — pass `allow_subprocess=True` to enable |
| Network | Available (no flag) | **Denied** — pass `allow_network=True` to enable |
| Env vars | Available (no flag) | **Denied** — pass `allow_env=True` to enable |

The last three rows read *"Available — set `allow_subprocess=False` to disable"* until
2026-09-01, describing the pre-5.0.0 default. That is **the opposite of current
behaviour**, and it contradicted §4 of this same document, which has said `False`
since #405 shipped. Verified by construction, not by reading: a bare
`NodusRuntime()` reports `allow_subprocess`, `allow_network` and `allow_env` all
`False`. Any advice written against the old default — including "a bare runtime can
shell out" — is now backwards.

Two live differences remain:

- **`timeout_ms` is `None` in embedded mode**, so a script calling `http.get()` or
  `subprocess.run()` over a slow network blocks the host indefinitely unless the
  embedder sets it. That is deliberate (EMBED-001, #97: the old 200 ms default made
  `NodusRuntime` unusable for servers), and it is the embedder's job to bound.
- **The CLI's 200 ms budget bounds the whole program**, not just a coroutine —
  a plain counting loop dies the same way a sleeping one does, and an `import` is
  charged to it because the import compiles the module during the run. `--time-limit N`
  (in **seconds**) raises it. SCHED-001.

The divergence itself is a decision, not an oversight: the CLI builds a `VM` directly
and never constructs a `NodusRuntime`, and a test pins **both** halves so a later
reader does not "fix" the inconsistency. Deny-by-default protects against *hosting
code you did not author*; a developer running a script they just wrote is not that.

The filesystem default changed from `None` (unrestricted) to `[os.getcwd()]` in v4.0.1
(security fix #119). An explicit `allowed_paths=None` still grants unrestricted access.

---

## 12. Multi-tenant isolation

**Memory is isolated per `NodusRuntime` as of 5.0.3** (#185 / #390, closing
DESIGN-005 / #155). Two runtimes in one process no longer share a memory store —
verified by construction: `NodusRuntime()._memory_store is NodusRuntime()._memory_store`
is `False`.

| Surface | Isolated by default? | How to change it |
|---|---|---|
| `std:memory` store | **Yes**, per runtime | `share_process_state=True` restores the old process-global sharing; `memory_store=` injects a specific store |
| Agent registry | **No — deliberately** | `agent_registry=` scopes it per tenant |
| Workflow runner | No — process-global | `workflow_runner=` gives a runtime its own |

**A guest cannot register an agent**, which is why the registry is shared by
default. The only agent builtins are `agent_call` / `agent_call_async` /
`agent_available` / `agent_describe`; registration is host-only from Python. So a shared registry
holds what the *host* put there, and isolating it by default would break
`register_agent(...)` → `run_source(...)` — it broke 11 tests when tried — to
prevent a leak guests cannot cause. Memory is the opposite: a guest script writes
it via `memory_put`, so a shared store was a channel between tenants.

**A bare `VM` and the CLI keep the process-global memory store**, single-tenant by
construction.

**What this section said until 2026-09-01:** that `GLOBAL_MEMORY_STORE` is shared,
that multi-tenant execution *"is not secure if scripts use `std:memory`"*, that the
workaround is a separate OS process per tenant, and that #155 was the open tracking
issue. #155 has been closed since 5.0.3. The advice was not merely stale — it told
an embedder to pay for process isolation it no longer needs, in the document they
would consult to decide.

---

## Related documents

- `docs/runtime/EXECUTION_INVARIANTS.md` — sandbox invariants
- `docs/runtime/FAILURE_AND_DEGRADATION_MODEL.md` — how security violations surface
- `docs/runtime/EMBEDDING.md` — embedding API including sandbox parameters
- `docs/governance/TECH_DEBT.md` — open security-adjacent items
