# Companion repositories — working notes

**Last reviewed:** 2026-12-04, against each checkout and PyPI that day.

Per-repo detail for the first-party companions: where the checkout is, how to run
its tests, and the gotchas that have cost time. Extracted from `CLAUDE.md`, which
keeps only the index and the traps you can hit without opening this file.

**Published versions and test counts are deliberately not listed here.** Both went
stale every cycle when they were. For a count, run `python -m pytest --collect-only -q`
in the checkout. Two scripts read the rest live:

```powershell
# published version of each companion, and whether its checkout has drifted from it
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" -m tools.check_publish_drift

# does each companion's declared range still admit the current nodus-lang?
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" -m tools.check_downstream_constraints
```

For what exists at all and in what tier, see [`README.md`](./README.md) — which is
also the list the PyPI project count is re-derived from.

---

## nodus-mcp

`C:\dev\nodus-mcp` · `github.com/Masterplanner25/nodus-mcp` · on PyPI

**The repo's own `CLAUDE.md` is the authority for working in it.** It covers its place in
the ecosystem, testing under both mcp SDK majors on this box, the release sequence, and
the transport gotchas. This section is the summary.

MCP protocol library. It declares `nodus-lang>=4.0.0` with no upper bound
(companions do not cap nodus-lang; policy 2026-08-17).

**Dual layout.** `src/nodus_mcp/` is the full MCP protocol library (Phases A–N);
`nodus_mcp_aindy/` is the aindy-derived bridge adapter wrapping `ToolRegistry` as
an MCP server. `pyproject.toml`'s `where = ["src"]` installs the Phase A–N
library; the aindy adapter is importable as `nodus_mcp_aindy` but is not the
primary package.

```powershell
pip install -e . --no-deps
cd C:\dev\nodus-mcp
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/ -q
```

**egg-info pitfall.** If `nodus_mcp.egg-info/` appears in the repo root (left by
old `setup.py develop` runs), pytest adds the rootdir to `sys.path` and
`importlib.metadata` finds the stale egg-info instead of the site-packages
dist-info, breaking entry-point discovery. Fix:
`rm -rf nodus_mcp.egg-info && pip install -e . --no-deps`. It is gitignored.

**`test_phase_m.py` holds two port-binding tests** that pass individually and can
fail in a loaded full-suite run. This is a recorded flake in
`tools/dependent_flakes.json` — which *classifies* a red run and never passes one.

Entry-point contract: `[project.entry-points."nodus.nd"]` → callable returning the
absolute path to the `.nd` root dir. See `docs/guide/library-entry-points.md`.
Key contracts: TD-007–010 in `docs/governance/TECH_DEBT.md`.

---

## nodus-a2a — and the two `C:\codev` directories

`C:\dev\nodus-a2a` · `github.com/Masterplanner25/nodus-a2a` · on PyPI

The local checkout is the **Tier 2 AgentCoordinator** (no nodus-lang
dependency): `AgentRegistry`, `AgentCoordinator` (local/delegate mode),
`DelegationRequest`, `DeadLetterService`, `StuckRunWatchdog`. This is what is on
PyPI and the only one `check_publish_drift` tracks.

### The wire adapter is a different package

The original A2A **wire-protocol** adapter (`A2AHttpServer`, transport layer)
is a CrewAI-showcase spin-off, not a maintained companion. Published 2026-08-26 as **`nodus-a2a-wire` 0.1.0** (#477),
module `nodus_a2a_wire`, no runtime dependencies.

**There are two `C:\codev` directories and they are not interchangeable. The one
named `nodus-a2a-wire` is the one that is *not* the wire repo.**

| Directory | Remote | Branch | What it actually is |
|---|---|---|---|
| ~~`C:\codev\nodus-a2a-wire`~~ | **`nodus-a2a`** | detached at `10746ce` | a worktree of the *coordinator* repo's old history — pulls and pushes went to the wrong project. **Removed 2026-09-07**; see below |
| `C:\dev\a2a-wire-pub` (formerly `C:\codev\a2a-wire-pub`; moved, and the old path no longer exists as of 2026-11-11) | **`nodus-a2a-wire`** | `main` | the one that corresponds to `github.com/Masterplanner25/nodus-a2a-wire` |

Use **`a2a-wire-pub`** for anything touching that GitHub repo. It is now the only
candidate. The misleading worktree was removed on 2026-09-07 with
`git worktree remove`, once three things were checked: it held no uncommitted or
untracked work, `10746ce` is reachable from `nodus-a2a`'s `origin/main`, and
`a2a-wire-pub` contains that same commit at the base of its own 17-commit
history — the "preceding 16 commits kept rather than squashed into a single
import" this section already describes. The objects still live in
`C:\dev\nodus-a2a/.git`, so `git worktree add` at `10746ce` recreates it exactly
if it is ever wanted back.

The row above is struck through rather than deleted, because the naming inversion
is the part worth remembering: **the directory named after the package was the one
that was not it.**

### Three things the publish needed, and the middle one is the lesson

- `name = "nodus-a2a"` → `nodus-a2a-wire`; the distribution name was taken.
- **The Python module was `nodus_a2a` — the same module the published coordinator
  ships.** Renaming the distribution alone would have left both writing one
  directory into site-packages. Measured: installing the wire adapter over the
  coordinator left `AgentCoordinator`, `AgentRegistry` and `DeadLetterService`
  **gone**, with pip reporting success both times. This is NAME-COL-001 again —
  the distribution name is what a user types, the module name is what Python
  resolves, and fixing one does not fix the other.
- **`nodus-lang` was declared and never imported.** `grep -rnE "^\s*(from|import)\s+nodus" src/`
  was empty; the one test import sat in a `try/except ImportError` that skips. Per
  the dependency-audit rule that is not a dependency — it is a `dev` extra now.

**`twine` 6.2.0 rejects hatchling's `Metadata-Version: 2.5`** as invalid. Upgrade
to 7.0.0; it looks like a broken package and is a stale validator.

---

## nodus-memory

`C:\dev\nodus-memory` · `github.com/Masterplanner25/nodus-memory` · on PyPI

The local checkout is the **Tier 2 full library**: `MemoryNode`,
`InMemoryStore`, MAS `build_path()`/`glob_match()`, `score_nodes()`,
`update_feedback()`, `recall()`/`recall_async()`, `EmbeddingProvider` protocol. No
runtime dependencies; optional `pgvector` and `openai` extras. Flat layout
(`nodus_memory/`), setuptools build.

```powershell
cd C:\dev\nodus-memory && python -m pytest -q
```

**The nodus-lang adapter exists in git history only.** The 192-test version with
`attach_to_runtime`, `nm_*` host functions and `import "nodus-memory"` was deleted
from the tree by `6d3a241`. It is **not** on PyPI and **not** the current tree on
GitHub — recover it with:

```powershell
git show f02ab1e:src/nodus_memory/nodus_bindings.py
```

or give it its own repo the way `nodus-a2a-wire` got one.

---

## nodus-native-memory-engine

`C:\dev\nodus-native-memory-engine` · on PyPI

PyO3/Maturin Rust extension with a pure-Python fallback for every operation.
`is_native()` is True when the Rust extension loaded. **Nothing wires it in
automatically:** nodus-memory has no reference to it (checked 2026-12-05; its
nodus-lang adapter is gone), so a caller imports and uses it directly.

```powershell
# build (Rust 1.93.1, PyO3 0.22.6, maturin 1.12.6 all installed)
VIRTUAL_ENV="C:/dev/Coding Language/.venv" maturin develop --release

cd C:\dev\nodus-native-memory-engine
"C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
```

---

## nodus-extension

`C:\dev\nodus-extension` · on PyPI

Typed, versioned, sandboxed plugin framework. Third-party developers write
`nodus-extension.json` + `extension.py`; the framework loads them via subprocess.

- **Python API:** `ExtensionRegistry`, `ExtensionHost`, `attach_to_runtime(runtime, registry)`
- **Nodus bindings:** `import "nodus-extension"` → `ext_load(path)`, `ext_list()`,
  `ext_invoke(name, tool, args_json)`, `ext_describe(name)`
- **Host functions use an `_ext_` prefix** (`_ext_load`, …); the `.nd` wrappers are
  `ext_load` etc. Same split as nodus-memory.
- **`ext_invoke` takes args as a JSON string**, not a Nodus map —
  `ext_invoke("myext", "tool.name", "{\"key\": \"value\"}")`.
- **Sandbox tier 1 only** (subprocess, insecure-dev). OCI/VM deferred to v0.2.
- **Capability gate:** an extension must declare `"tool.invoke"` to call tools.

```powershell
pip install -e . --no-deps
cd C:\dev\nodus-extension
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/ -q
```

---

## nodus-sdk

`C:\dev\nodus-sdk` · on PyPI

Unified platform SDK auto-wiring the companion ecosystem.
`pip install nodus-sdk[agent,sql,fastapi]`.

- **Key exports:** `NodusSDKRuntime`, `create_runtime(**kwargs)`, `detect_available()`
- **Required dependencies:** `nodus-lang` and `nodus-retry` only; every bridge's
  package is an extra (`nodus-schema` and `nodus-protocol` were required and never
  imported until 0.4.0, #15)
- **9 bridges:** redis, http, llm, observability (wrappers), sql, vector,
  scheduler, webhook, api
- **Bridge return type: host functions return maps, not Records** — `.nd` must use
  `r["key"]`, never `r.key`
- **FastAPI bridge:** `create_nodus_router(rt)` → `POST /run`, `GET /health`,
  `GET /syscalls`, memory CRUD
- **`NodusTraceMiddleware`** reads the `X-Trace-ID` header → `runtime.set_trace_id()`

```powershell
cd C:\dev\nodus-sdk && PYTHONPATH="C:/dev/Coding Language/src" python -m pytest -q
```

Its `test_version_string` asserted `0.1.0` from 2026-07-12 until 0.1.2, so the
suite shipped one guaranteed failure for a month and the v5.0.0 Stage 6 sweep
recorded it as a known-stale test rather than fixing it. It pins the literal
version, so **every release bump goes red on it once** -- 0.1.3's did.

**Three bridges reported success and did nothing through 0.1.2** (fixed 0.1.3,
2026-09-20; nodus-sdk#5, #6, #7). `create_runtime()` passed `allowed_paths=None`
through, so the SDK's entry point had **no filesystem jail** where a bare
`NodusRuntime()` has one; `attach_memory` set a name nothing reads and the
router's `/memory` routes used the process-global store, so the SDK never took
5.0.3's per-runtime isolation; the scheduler builtins scheduled `lambda: None`.
None of its 99 tests ran a `.nd` program through a bridge -- `rt.memory_store is
not None` was the whole memory assertion. **A bridge's test has to drive the
guest side and assert on the host side, or the reverse**; `tests/test_bridges_
reach_the_guest.py` is the shape. Gate 10a ran this suite green at every 5.x
cut and could not have seen any of the three.

**Three more through 0.1.3** (fixed 0.2.0, 2026-10-09; nodus-sdk#9).
`attach_auth()` and `attach_events()` imported names their packages do not
export, inside an `except (ImportError, AttributeError): pass` that also handles
an absent optional dependency, so a wrong import looked like a package nobody
installed. `attach_auth()` now raises unless `SECRET_KEY` is configured, rather
than inventing a signing key.

`nodus-sdk[http]` had never worked, and **only a clean venv could show it**: the
bridge imported `NodusHttpClient`, which is the incubator scaffold's class at
`packages/nodus-http/`, where a dev checkout resolved `nodus_http` (the scaffold's
module is `nodus_http_spec` since #1154). The published
package exports `HttpClient`. **A local suite tests optional dependencies against
whatever the checkout resolves**, so run the built wheel against the published
ones before trusting a bridge: at 0.2.0, 2 tests skipped in a checkout and none
skip there.

---

## nodus-store-sql

`C:\dev\nodus-store-sql` (default branch `main`) · on PyPI

Promoted from the `packages/nodus-store-sql` incubator scaffold.

- **Three stores:** `RunStore` (optimistic locking), `EventStore` (append-only),
  `JobStore` (atomic claiming)
- **Async:** `AsyncSqlStore` via `sqlalchemy.ext.asyncio`; test with
  `sqlite+aiosqlite:///:memory:`
- **Tables:** `nodus_runs`, `nodus_events`, `nodus_jobs`
- **No Alembic:** `create_all()` is the dev schema bootstrap; production manages
  migrations independently

**Async tests need `aiosqlite`**, which is not installed by default —
`pip install aiosqlite` if they fail with `ModuleNotFoundError`.

---

## nodus-workflow-ai

`C:\dev\nodus-workflow-ai` · on PyPI since 2026-08-30 (#93)

#93's bridge: a generated plan validated before it runs, under a grant narrowed to
what it declared. Floor `nodus-lang>=5.8.0`, because per-step results keyed by a
declared name (#679) shipped there.

Deliberately **not** a planner (`nodus-agent` has two), **not** an executor
(`run_graph` is), and **not** a loop (`goal … over … until` is). Two things carry
the weight: `validate_plan` checks the whole plan **before any step runs**, and the
narrowed grant means a plan runs under the tools it *declared*, not the host's
ambient policy. **That grant was computed and never enforced until 0.2.0**
(nodus-workflow-ai#2, 2026-12-05): `run_plan` now refuses a plan whose steps fall
outside it, and runs under `narrowed_policy`, which wraps the runtime's
`capability_policy` for the run and refuses any other tool call.

It was the first companion registered in `check_downstream_constraints.py`'s
`UNPUBLISHED_COMPANIONS` with a floor naming a version that did not exist yet.

Design record: `docs/design/v5/07-generated-plans.md`.

---

## nodus-flow

`C:\dev\nodus-workflow` (directory not renamed) · `github.com/Masterplanner25/nodus-flow` · on PyPI

**Published as `nodus-workflow` until 0.2.0** (#483). Renamed because the name read
as *the engine behind the `workflow` keyword*, which it is not — it is a set of
lightweight workflow primitives (`FlowDefinition`, `SchedulerEngine`, no server
wiring). The in-tree `src/nodus_lang_workflow/` is the orchestration framework
wired into the nodus-lang server; the two are different scope and different code.

`COMPANION_LIBRARY_CONTRACT.md` §8b forbids naming a package after a construct it
does not implement, which is the rule this rename established. The old PyPI name
remains a working deprecation alias.

It had also sat outside the drift sweep under **both** names — a published
first-party package nothing was checking. `check_publish_drift.py` carries a
comment about it, and the same miss recurred at 5.8.0 with `nodus-a2a-wire` and
`nodus-workflow-ai` missing from `README.md`'s package list.

---

## nodus-jupyter

`C:\dev\nodus-jupyter` (branch `master`) · on PyPI

Jupyter kernel for `.nd` files; works in JupyterLab, Jupyter Notebook and VS Code
notebooks.

```powershell
pip install nodus-jupyter && python -m nodus_jupyter install
```

**The repo's own `CLAUDE.md` is the authority for working in it.** This section is the
summary.

- **CI and protection (2026-12-08).** One `test` job: ruff, the suite on 3.10-3.13 and
  again at the `nodus-lang==4.0.0` floor, build plus `twine check`, then `live_test.py`
  driving a real kernel from the built wheel. `master` is protected on that check, and
  merged branches delete themselves. Its unit tests require `ipykernel`.
- **It uses nodus-lang internals, not the embedding API**: a `VM` and a `ModuleLoader`
  that owns it, loading each cell with `load_module_from_source`. A nodus-lang refactor
  of those breaks the kernel with no public API changed. Gate 10a runs its suite.
- **Cells load the way `nodus run` loads a file** (nodus-jupyter#7, fixed in 0.1.1).
  Through 0.1.0 the kernel compiled with `ModuleLoader.compile_only`, which never binds
  imports, so no import worked in a notebook. `nodus dap` had the same defect through
  6.4.0 (#1179).
- **The kernel sets the call-depth cap itself** (`max_frames = MAX_STACK_DEPTH`,
  nodus-jupyter#1). A `VM` defaults to it since 5.0.3, but the kernel's floor admits
  4.x, where it was uncapped. There is no step limit or deadline, by the maintainer's
  choice: long cells are legitimate.
- **`kernel_info_reply` reports `nodus.support.version`**, the loaded code's version,
  not package metadata (nodus-jupyter#4). In this repo's `.venv` the editable install's
  metadata said 6.1.0 while the code was 6.4.0.

---

## nodus-mcp-server

`C:\dev\nodus-mcp-server` · on PyPI · `pipx install nodus-mcp-server`

**The repo's own `CLAUDE.md` is the authority for working in it.** It covers CI, the
`mcp` and `nodus-lang` floors, the release sequence, and the gotchas. This section is the
summary.

Standalone MCP tool server. **7 tools** as of 0.2.1 -- read them off
`tools/list` rather than here (this sentence once named six, two of which did not
exist): `nodus_remember`, `nodus_recall`, `nodus_forget`, `nodus_run_goal`,
`nodus_run_workflow`, `nodus_resume_workflow`, `nodus_exec`.

**Two transports:**

- **Claude Desktop (stdio):** add to `claude_desktop_config.json` under `mcpServers`
- **HTTP:** `nodus-mcp-server --http --port 8765`, on `127.0.0.1` by default.
  Remote clients (claude.ai, ChatGPT) need `--public-url` and a public HTTPS tunnel

**Sign-in exists only with `--public-url`** (0.2.0, 2026-11-15). With it, the server
is its own OAuth 2.1 authorization server, scopes are per tool, and `nodus_exec` is
not offered remotely unless the server runs with `--allow-remote-exec`. **Without
`--public-url`, `--http` has no authentication**: anyone who can reach it can use
every tool. So a tunnel goes only in front of a server that answers an unsigned
request with `401`. The first tunnel ran unauthenticated until 2026-11-06 and was
removed for that reason.

**HTTP transport uses `StreamableHTTPSessionManager`**, single endpoint
`POST /mcp`. The old `SseServerTransport` (two-endpoint SSE) is **broken
— do not use it.**

**`--http` mode had never worked through 0.1.12** (fixed 0.1.13, 2026-09-17).
0.1.11 mounted the session manager and never entered its `run()`, so the
process started, printed its URL, and answered every request with a 500 --
which is what the ngrok tunnel was forwarding for three months. Nothing drove
the HTTP app; both transport fixes shipped on the strength of the process
starting. `tests/test_http_transport.py` does a real `initialize` ->
`tools/list` through the app now. **A server that prints its URL has proved
it can bind a port, nothing else -- send it an `initialize`.**

**Both `mcp` majors are supported since 0.1.14** (nodus-mcp-server#3). mcp 2.0
removed the low-level decorator API (`@app.list_tools()`), so `server.py` picks a
branch once at import, and CI runs both.

**An old install keeps its old `nodus-lang`.** Upgrading the server changes a
dependency only when the floor forces it. The floor stayed at `>=4.0.5` through
0.1.14, so a live install ran 4.0.5 and `nodus_exec` could reach the environment,
which is why 0.1.15 denies `allow_env` by name and requires `>=5.15.0`. `pipx list`
also went stale here, reporting 0.1.11 over an installed 0.1.14; ask `pipx runpip
nodus-mcp-server list` instead.

**`pipx upgrade` can fail on a poisoned pip cache** with a byte-exact
`IncompleteRead(17281 bytes read, 273 more expected)` every attempt -- same
numbers each time means the cache, not the network.
`pipx runpip nodus-mcp-server install --no-cache-dir --upgrade nodus-mcp-server`
gets past it.

- **Windows auto-startup, two parts.** The scheduled task `nodus-mcp-server HTTP`
  starts the server (`127.0.0.1:8765`, `--public-url`, sign-in on). The
  `HKCU:\Software\Microsoft\Windows\CurrentVersion\Run` key runs
  `C:\Users\shawn\.nodus-mcp-server\startup.ps1` at login, which starts **only the
  tunnel**, and only after the server answers an unsigned request with `401`. Until
  2026-11-16 that script also started a second, unauthenticated server on the same
  port, which raced the task. **Look in both places before concluding nothing
  launches it** -- neither is in the Startup folder or a shell profile.
- **Shared memory:** every client reads and writes the same SQLite DB at
  `~/.nodus-mcp-server/data/memory.db`, so memory written in one is readable by
  the others.

**`goal` vs `workflow` naming:** `goal` is outcome-oriented and single-shot (steps
are implementation details); `workflow` is process-oriented and resumable (the
pipeline itself is the point, and it returns a `graph_id`). Since #409 a goal is a
workflow *plus a predicate and a budget* — see the `goal … over …` form — which is
a real distinction rather than a naming one. Retry behaviour was unified across
both kinds in #392/#393; the decision lives in `_retry_is_swept()` and must not be
reintroduced anywhere else.

```powershell
cd C:\dev\nodus-mcp-server && python -m pytest -q
```

---

## nodus-vscode (VS Code Marketplace — not PyPI)

`C:\dev\nodus-vscode` · publisher `MasterplanInfiniteWeave`

The published version is recorded in `tools/consumers.json`, **not** in prose —
that line sat a version behind for a full cycle when it was written down here.

**It must be republished when the keyword set changes.** `nodus_gate --consumers`
fingerprints the keywords in this tree and flags the extension when they move.
This extension is not on PyPI, so the Stage 6 content-hash sweep structurally
cannot see it.

- **Phase 1:** TextMate grammar, 23 snippets, bracket/fold config
- **Phase 2:** diagnostics via `nodus check` (fallback; skipped once LSP starts)
- **Phase 3:** Run File (`Ctrl+Alt+N`), Format File, DAP debugger (`Ctrl+Alt+D`, `nodus dap`)
- **Phase 4:** LSP via `nodus lsp` — hover docs, go-to-definition, completions

**Build:** `cd C:\dev\nodus-vscode && npm run package` (needs `@vscode/vsce`). **Needs
Node 22 or later** since 0.1.6 moved `vsce` to 4.x. **Build from merged `main`, after the
changelog entry lands**: the Marketplace shows the `changelog.md` inside the VSIX, and
0.1.6's first build predated its entry.

**CI and protection (since 2026-12-07):** one `test` job, required on a protected `main`:
`npm ci`, compile, `npm test` (unit tests in `src/test/`), JSON checks on the grammar,
snippets and language configuration, and `vsce package` with a check of the VSIX
contents. Keyword coverage is still checked only here, by `tests/test_keyword_coverage.py`.
**Nothing is started through a shell** since 0.1.7: every spawn site gets its program and
argument list from `src/invocation.ts`. Before 0.1.7 a file name containing `'` (Linux,
macOS) or `$(...)` (Run File in PowerShell) ran as a command. Tags: `v0.1.0`, then
`v0.1.7` onward. **Try the VSIX in VS Code before uploading** (Run File, Format, a
diagnostic on save, Debug): nothing in CI drives the editor. **Debug runs to the first
breakpoint** since 0.1.8 with nodus-lang 6.5.0 (#1176); `"stopOnEntry": true` pauses on
line 1. With an older nodus-lang every session pauses on line 1.

**Build in the main checkout, not a `git worktree`.** In a detached worktree `vsce
package` failed with `Extension entrypoint(s) missing` (0.1.8, 2026-12-09); the same
commit built in `C:\dev\nodus-vscode`. Cause not isolated.

**Testing locally needs the Python VS Code actually runs.** The extension spawns the
`nodus` on `PATH` (or `nodus.executablePath`). On `MPIW1` that is
`%LOCALAPPDATA%\Programs\Python\Python311\Scripts\nodus.exe`, not `.venv`;
upgrade it with that interpreter's `python -m pip install --upgrade nodus-lang`.

The one Dependabot alert left (`minimatch`, inside `vsce` 4.1.0) is **decided: it stays
open**. It is packaging-time only, and clearing it means pinning `vsce` back to 3.9.1.

An old extension, `masterplanner25.nodus-lang` 0.1.0, has a different publisher ID, so it
never receives updates and runs alongside this one. It was removed on `MPIW1`; another
machine may still have it.

### Publishing — the update path is not the first-publish path

`package.json` `publisher` must be `MasterplanInfiniteWeave`, and bump `version`
before packaging.

- **Updating an existing extension** (the normal case): go to
  <https://marketplace.visualstudio.com/manage/publishers/MasterplanInfiniteWeave>,
  find **Nodus Language**, use the row's **`…` menu → Update**, upload the new
  `.vsix`. Validation takes ~4 minutes, and a gallery-API check immediately after
  upload still reports the previous version — that is not a failure.
- **First publish only:** `+ New extension` → `Visual Studio Code`. Using this for
  an update is wrong; the extension already exists.
- **Or by CLI:** `npx vsce publish -p <PAT>` (`vsce` is already in
  `node_modules`). The PAT is an Azure DevOps token with **Marketplace → Manage**
  scope and organization set to **All accessible organizations** — scoping it to a
  single org is the failure that looks like a bad token.

**Verify a publish** without a browser: POST to
`https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery`,
`filterType 7` = extension name, value `MasterplanInfiniteWeave.nodus-lang`, `flags 914`;
latest is `versions[0]`, and it is live when its `flags` reads `validated`.

**After it is live:** tag the release commit (`v0.1.N`), `gh release create v0.1.N
<vsix> --verify-tag` with the uploaded VSIX attached, and bump nodus-vscode's
`published` in this repo's `tools/consumers.json` by PR.

**Key settings:** `nodus.executablePath` (default `nodus`), `nodus.lspCommand`
(array; useful for dev source:
`["C:/dev/Coding Language/.venv/Scripts/python.exe", "C:/dev/Coding Language/nodus.py", "lsp"]`).

**LSP note:** VS Code spawns the **installed** `nodus.exe`, not dev source, so LSP
server changes need a new nodus-lang release to take effect in the extension.

---

## nodus-run-action (GitHub Action — not PyPI)

`C:\dev\nodus-run-action` · `uses: Masterplanner25/nodus-run-action@v1`

Published version is in `tools/consumers.json`. **Three modes:** `file` (run a
`.nd` script), `test-path` (run a test suite), `fmt-check` (format gate).

**Its README pins a `nodus-lang` version, and that pin is what new users copy**, so
it goes stale at every release and hands them an old runtime. Invisible to the
Stage 6 content-hash sweep because it is not on PyPI — `nodus_gate --consumers` is
what catches it, and has.

Republishing means: update the pins, tag, **and move the floating `v1` tag**.
Verify against the remote, since `rev-parse` on an annotated tag returns the tag
object rather than the commit:

```powershell
git ls-remote origin 'refs/tags/v1*'
```

`tests/` holds three fixtures, `hello.nd`, `basic_test.nd` and `with space/it's.nd`
(a path `fmt-check` must keep whole, nodus-run-action#5), and CI runs them through the
action itself. CI is **one job, `test`**, which `main`'s branch protection requires
(since 2026-12-07), with one step per case: the #4 injection guards (inputs reach bash
only through `env:`), `nodus run`, `nodus test`, `fmt-check` (including an unformatted
file that must fail), `args`, and pinned 4.0.5 / 4.0.4. Locally, `nodus test tests/` and
`nodus fmt --check` on each fixture with a current nodus-lang.

Since `main` is protected, a release starts with a PR that cuts the action's
`CHANGELOG.md` `[Unreleased]` into a dated section; the tags follow its merge. Every
release from 1.0.31 has a CHANGELOG entry.

**Check CI on `main` before moving `v1`.** `main` was red from 2026-11-22 to
2026-12-05: 5.17.0 changed how `fmt` lays out a one-statement `fn` body, the fmt jobs
install the latest nodus-lang, and `basic_test.nd` no longer passed `--check`.
`v1` was moved at 6.2.0 without anyone noticing (fixed in nodus-run-action#2).

---

## PyPI tokens

Each package in a separate repo needs its own project-scoped token **or** the
account-scoped token in `~/.pypirc`, which also creates a *new* project on first
upload — no pre-creation step is required (established publishing
`nodus-workflow-ai`). Retrieve from the user at upload time; **never store a token
in any file in any repo.**

Rate limits apply to **new project creation** (~a few per hour), not to version
uploads on existing projects.
