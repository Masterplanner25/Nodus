# Nodus

[![CI](https://github.com/Masterplanner25/Nodus/actions/workflows/ci.yml/badge.svg)](https://github.com/Masterplanner25/Nodus/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/nodus-lang.svg)](https://pypi.org/project/nodus-lang/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Masterplanner25/Nodus/blob/main/LICENSE)

> **Stable on PyPI** — `pip install nodus-lang` · Full 36-package companion ecosystem live: `pip install nodus-sdk[agent,sql,fastapi]`

Nodus is an **orchestration DSL and embedded runtime** for building agentic hosts, created by **Shawn Knight** as part of the **Masterplan Infinite Weave** ecosystem. Its execution model embodies the **Infinity Algorithm**'s feedback-loop structure at the runtime layer — a structural correspondence documented in [Infinity Pattern Mapping](https://github.com/Masterplanner25/Nodus/blob/main/docs/architecture/INFINITY_PATTERN_MAPPING.md), not a named construct in the grammar.

**There is no model in the core, and that is the design.** Nodus contains no LLM client, no agent loop and no tool-selection logic; `action agent "name" with {...}` hands a JSON-safe payload to a handler your host registers, and takes a result back. Because the runtime cannot perform inference, every semantic decision *must* cross that boundary — so deterministic structure never guesses, and the model never controls sequencing.

What the language contributes: `workflow`, `goal`, `step` and `after` are real keywords with real AST nodes, and dependency names are resolved and checked at parse time — `after typo` is a syntax error, which LangGraph, Prefect and Airflow all discover at run time. Coroutines are a hybrid: one `YIELD` opcode and a VM-level `Coroutine` that saves `ip`/`stack`/`frames`, with `spawn`/`channel`/`send`/`recv` as builtins. **Task graphs are a runtime library** (`orchestration/task_graph.py`) operating on data the compiler emits — genuine deterministic sequencing, but not language-level, and the README said otherwise until v4.2.0.

If you're building multi-step AI agents, embedding a scripting layer in a Python application, or wiring together tools via MCP or A2A (through the `nodus-mcp` and `nodus-a2a` companion packages — the core language ships neither protocol), Nodus is the execution layer.

For a machine-readable project index see [llms.txt](https://github.com/Masterplanner25/Nodus/blob/main/llms.txt).

Beyond the core language, the Nodus ecosystem spans **36 standalone companion packages**
published on PyPI (36 projects counting `nodus-lang` itself), all with source at
`github.com/Masterplanner25`. A unified SDK (`nodus-sdk`) provides a single installation
story: `pip install nodus-sdk[agent,sql,fastapi]`. See the
[ecosystem guide](https://github.com/Masterplanner25/Nodus/blob/main/docs/guide/ecosystem.md) for the package-by-package breakdown.

Editor and CI integrations ship separately: the
[VS Code extension](https://marketplace.visualstudio.com/items?itemName=MasterplanInfiniteWeave.nodus-lang)
(syntax, LSP, debugger), the [Jupyter kernel](https://pypi.org/project/nodus-jupyter/),
and the [`nodus-run` GitHub Action](https://github.com/Masterplanner25/nodus-run-action).

**Recent:** 6.3.0 is a security release. Code run through the built-in
`nodus_execute` tool ran with none of the calling program's confinement, so a
guest in `NodusRuntime` or `nodus serve` could escape every capability flag,
policy and path jail; it now runs with the caller's authority. `extensions=`
also withholds its surfaces in imported module functions and from host-registered
tools. Upgrade any runtime or server that runs code you did not write, and read
[what can stop working](https://github.com/Masterplanner25/Nodus/blob/main/docs/migration/what-can-stop-working.md).
Every release is in the
[changelog](https://github.com/Masterplanner25/Nodus/blob/main/CHANGELOG.md), and what each release from 5.0.0 to 6.0.2 was
about is in
[the release themes](https://github.com/Masterplanner25/Nodus/blob/main/docs/history/release-notes/RELEASE_THEMES_5.0.0-6.0.2.md).

> [!IMPORTANT]
> ### Breaking in v6.0.0: seven behaviours that warned through 5.x now apply
>
> 6.0.0 adds no features. Each change below warned on the path you run, for at
> least one 5.x release:
>
> - **The default workflow store is SQLite.** If your project has runs in the
>   JSON store (`.nodus/workflow_framework/runs/`), the default store refuses
>   to open and names them, so a parked run is never silently lost. Run
>   `nodus workflow migrate-store --to sqlite`, or set
>   `NODUS_WORKFLOW_STORE_BACKEND=local` to keep the JSON store. **Do this one
>   first: it is about state you already have.**
> - **An unknown type name is a syntax error** (`fn f(a: itn)`).
> - **Record `==` compares by value**, like maps and lists.
> - **A concurrent state write that loses an update is refused.**
> - **A `worker:` declaration with no registered dispatcher is refused.**
> - **Resuming a stored run refuses a top-level effect** instead of repeating
>   it. `NODUS_REBUILD_EFFECTS=allow` lets through a run stored before you fixed
>   its program.
> - **`run_loop()` from library code is an error.** Use `wait(task)`.
>
> Also removed: `.tl` source files, the `language.py` / `language.bat`
> launchers, `nodus.tooling.tiny_vm_lang_functions` and `NodusRuntime._last_vm`
> (use `active_vm()`).
>
> Every change, with the error you will see and the fix, is in
> [the 6.0.0 migration guide](https://github.com/Masterplanner25/Nodus/blob/main/docs/migration/v6.0-staged-flips.md).

> [!NOTE]
> **Since v5.0.0, an embedded `NodusRuntime` denies subprocess, network and
> environment access** unless you grant it (`allow_subprocess=True`, and so on).
> `nodus run` is unaffected. `nodus serve` *is* affected, as of 5.10.0: grant
> with `nodus serve --allow-subprocess --allowed-commands docker`. See
> [the migration note](https://github.com/Masterplanner25/Nodus/blob/main/docs/migration/v5.0-deny-by-default.md).

## Install

Requires **Python 3.10+**.

```bash
pip install nodus-lang
```

Optional extras:

```bash
pip install "nodus-lang[server]"   # FastAPI + Uvicorn — nodus serve
pip install "nodus-lang[http]"     # httpx — std:http
pip install "nodus-lang[schema]"   # pydantic — syscall/extension schema validation
pip install "nodus-lang[retry]"    # nodus-retry — durable effect store for std:retry
```

Without `[retry]`, `std:retry` falls back to the built-in in-memory effect store.

## Quick Start

Create a project:

```bash
mkdir my-app
cd my-app
nodus init
nodus run
```

`nodus init` creates `nodus.toml` and `src/main.nd`.

`nodus run` executes the current project's `src/main.nd` when run inside a project root.

Start the REPL:

```bash
nodus repl
```

Useful REPL commands:

- `:help` shows REPL commands.
- `:quit` exits the REPL.

## Run A File

Create `hello.nd`:

```nd
print("hello")
```

Run it explicitly:

```bash
nodus run hello.nd
```

When you provide a file path, Nodus runs only that file. When you run `nodus run` with no file inside a project, Nodus runs only `src/main.nd`.

## Common Commands

- `nodus --version`
- `nodus run hello.nd` / `nodus run` — run a file, or the current project's entry point
- `nodus check hello.nd` / `nodus check` — validate syntax and imports without executing
- `nodus fmt hello.nd` — format in place
- `nodus test` — run `*_test.nd` / `test_*.nd` files
- `nodus repl` — interactive shell
- `nodus status` — show the project and entry point for the current directory
- `nodus stability` — show which language surfaces are stable vs experimental

`nodus --help` lists the rest: project and dependency management (`init`, `add`,
`install`, `deps`), inspection (`ast`, `dis`, `debug`, `profile`), orchestration
(`workflow`, `goal-run`, `graph run`), the HTTP server (`serve`, `worker`), and the
LSP/DAP servers (`lsp`, `dap`) used by the editor integrations.

## Standard Library

Import standard library modules with the `std:` prefix:

```nd
import "std:http" as http
let r = http.get("https://api.example.com/data")
print(r.body)
```

The standard library ships with Nodus — no extra installs for core modules (`std:http` is
the one exception; it needs the `[http]` extra above). Full reference:
[Standard Library guide](https://github.com/Masterplanner25/Nodus/blob/main/docs/guide/standard-library.md).

**Networking, processes, and the filesystem**

| Module | What it does |
|---|---|
| `std:http` | HTTP client — GET, POST, PUT, DELETE, PATCH; async variants; SSE streaming (requires `nodus-lang[http]`) |
| `std:subprocess` | Run processes — `sp.run(argv)`, `sp.spawn(argv)` for async + channel output |
| `std:fs` | Filesystem — read, write, append, exists, listdir, ensure_dir |
| `std:path` | Path manipulation — `join`, `dirname`, `basename`, `ext`, `stem`, `relative`, `absolute` |
| `std:env` | Environment variables — `get`, `get_or`, `set`, `unset`, `has`, `list_keys` |

**Data and encoding**

| Module | What it does |
|---|---|
| `std:json` | `json.parse(str)` / `json.stringify(val)` |
| `std:math` | Arithmetic, rounding, min/max, `random`, numeric parsing |
| `std:strings` | Split, join, trim, replace, contains, repeat, case conversion |
| `std:collections` | `map`, `filter`, `reduce`, `push`, `pop`, `first`, `last`, `has_key` |
| `std:encoding` | Base64, hex, and URL encode/decode |
| `std:hash` | SHA-256 / SHA-512 / BLAKE2b, HMAC — returns a record; call `.to_hex()` |
| `std:utils` | `clamp`, `coalesce`, `get` — small helpers |

**Time and system**

| Module | What it does |
|---|---|
| `std:time` | `now()`, `from_epoch_ms(ms)`, format/parse timestamps, duration helpers |
| `std:secrets` | Cryptographic random tokens and bytes |
| `std:runtime` | Introspection — `typeof`, `fields`, `fn_arity`, `stack_depth`, `tasks`, `scheduler` |

**Concurrency (experimental)**

| Module | What it does |
|---|---|
| `std:async` | `sleep(ms)`, `parallel(tasks)`, `series(tasks)`, `worker_pool(worker, count)`, `pipeline(stages)` |
| `std:loop` | `now()`, `deadline(ms)`, `at(instant)`, `run_after(ms, fn)`, `every(period, count, fn)`, `until(instant, period, fn)` — timers on fixed instants, so a periodic loop does not drift |

`channel()`, `send()`, `recv()`, `close()`, `spawn()`, `coroutine()`,
`sleep_until(deadline_ms)` and `spawn_after(ms, fn)` are VM built-ins — always
available, no import needed.

**AI-native orchestration (v4.0)**

| Module | What it does |
|---|---|
| `std:tool` | Register and dispatch tools in a namespaced local registry; MCP-shaped, bridged to the wire protocol by the `nodus-mcp` companion package |
| `std:tools` / `std:agent` | Call Nodus's built-in tools (`std:tools`) and agents registered by the embedding host (`std:agent`) — `execute`/`call`, `available`, `describe` |
| `std:identity` | `trace_id()`, `session_id()`, `execution_unit_id()` — propagated automatically |
| `std:effects` | EXACTLY_ONCE idempotency — `resolve`, `pending`, `complete`, `action_id` |
| `std:sys` | Versioned syscall dispatch — uniform `{status, data, error, trace_id}` response shape |
| `std:memory` | `share(ns, key, val)`, `recall_from(ns, key)`, `recall_all(ns)`, `forget(ns, key)` |
| `std:retry` | `retry.call(func, policy)` — exponential backoff, jitter, max attempts; `retry.until(func, predicate, policy)` — retry until a *result* passes, not until it stops erroring |
| `std:circuit_breaker` | `cb.create(name, cfg)` / `cb.call(name, func)` — three-state breaker |

**Testing**

| Module | What it does |
|---|---|
| `std:test` | `test.assert_eq`, `test.assert_err`, `test.flush_async` — built-in test framework |

## Where This Is Going

Nodus compiles itself in itself. [`examples/selfhost/`](https://github.com/Masterplanner25/Nodus/tree/main/examples/selfhost)
holds a lexer, parser, compiler and optimizer written in Nodus, 4,817 lines, and
they produce the same bytecode as the Python pipeline, positions included. The
goal constrains design: a feature that would stop Nodus compiling itself, or need
a separate "systems" subset to work around, is treated as evidence the
abstraction level is wrong.

Two things are decided (2026-11-29). **The Python compiler stays the default**:
the self-hosted one takes about 7.7 s to compile its own source on CPython,
roughly 10× the Python pipeline's 0.81 s, so it is a proof and a check rather
than what `nodus run` uses. **The VM stays in the host**: a VM written in Nodus
would run on the Python VM, one interpreter inside another. Throughput no longer
blocks the compiler half, which is why
[#173](https://github.com/Masterplanner25/Nodus/issues/173) is closed.
Re-derive the figures with `python -m tools.selfhost_check` rather than quoting
them. See
[Language Vision §Bootstrapping](https://github.com/Masterplanner25/Nodus/blob/main/docs/language/LANGUAGE_VISION.md#bootstrapping).

## Documentation

- [User Guide](https://github.com/Masterplanner25/Nodus/blob/main/docs/guide/getting-started.md) — task-oriented walkthroughs; index in §7
- [Language Specification](https://github.com/Masterplanner25/Nodus/blob/main/docs/language/LANGUAGE_SPEC.md) — full syntax, types, control flow, imports, coroutines
- [Embedding Nodus](https://github.com/Masterplanner25/Nodus/blob/main/docs/guide/embedding-nodus.md) — `NodusRuntime` from Python, sandboxing, limits
- [Ecosystem Specs](https://github.com/Masterplanner25/Nodus/blob/main/docs/ecosystem/README.md) - implementation specs for proposed Nodus libraries and frameworks
- [Architecture](https://github.com/Masterplanner25/Nodus/blob/main/docs/runtime/ARCHITECTURE.md) — runtime pipeline and module system
- [Changelog](https://github.com/Masterplanner25/Nodus/blob/main/CHANGELOG.md) — version history
- [Contributing](https://github.com/Masterplanner25/Nodus/blob/main/CONTRIBUTING.md) — development setup, code style, and contribution process
- [llms.txt](https://github.com/Masterplanner25/Nodus/blob/main/llms.txt) — machine-readable project index for AI tools
- [llms-full.txt](https://github.com/Masterplanner25/Nodus/blob/main/llms-full.txt) — full content summaries for AI indexers

## Using with Claude Code

If you write Nodus with [Claude Code](https://claude.ai/code), a language skill is available
that teaches Claude the idioms, gotchas, and workflow patterns specific to Nodus:

1. Download [`skills/nodus.skill`](https://github.com/Masterplanner25/Nodus/blob/main/skills/nodus.skill) and [`skills/project-CLAUDE.md`](https://github.com/Masterplanner25/Nodus/blob/main/skills/project-CLAUDE.md) from this repo.
2. Copy `project-CLAUDE.md` to your project root as `CLAUDE.md` (fill in your project name).
3. Save `nodus.skill` as `.claude/skills/nodus/SKILL.md` in your project. It is a Markdown
   file with skill frontmatter; Claude Code loads only `.md` files from `.claude/commands/`,
   so under its own name there it is ignored.
4. The `CLAUDE.md` rules apply in every session, and Claude loads the skill when you work on Nodus code.

The skill covers: record vs map distinction, the closure outer-let pattern, `spawn()` coroutine
wrapping, workflow result bracket notation, NodusRuntime embedding defaults (timeout_ms=None,
allowed_paths=CWD since v4.0.1), the stdlib module surface, and 15 verified complete example
programs.

## Using with Codex

If you write Nodus with Codex, a Codex-native skill and project template are available:

1. Copy [`skills/project-AGENTS.md`](https://github.com/Masterplanner25/Nodus/blob/main/skills/project-AGENTS.md) to your project root as `AGENTS.md` and fill in your project name if needed.
2. Copy the [`skills/nodus/`](https://github.com/Masterplanner25/Nodus/tree/main/skills/nodus/) folder to `$CODEX_HOME/skills/nodus` or `~/.codex/skills/nodus`.
3. Start a Codex session in your Nodus project. Codex can auto-trigger the skill, or you can invoke `$nodus` explicitly.

The Codex skill covers the same core language hazards: record vs map distinction, closure outer-`let`
mutation, `spawn()` coroutine wrapping, workflow result bracket notation, import rules, and
NodusRuntime embedding defaults (timeout_ms=None, allowed_paths=CWD since v4.0.1), while keeping
deeper material in reference files for on-demand loading.

---

## Creator & Ecosystem

Nodus is created and maintained by **Shawn Knight** as part of the
[Masterplan Infinite Weave](https://www.the-master-plan.com/) — an AI-native execution
framework built on the Infinity Algorithm. Nodus is the runtime layer whose execution
model embodies the Infinity Algorithm's orchestration structure (see
[Infinity Pattern Mapping](https://github.com/Masterplanner25/Nodus/blob/main/docs/architecture/INFINITY_PATTERN_MAPPING.md)).

**From the creator's writing:**
- [Why I'm Building A.I.N.D.Y. (Or Any Tool, Really)](https://medium.com/masterplan-infinite-weave/2025-chatgpt-ai-the-duality-of-progress-why-im-building-a-i-n-d-y-or-any-tool-really-a138f7860fba) — the strategic context behind Nodus
- [Duality of Progress: Master Index](https://medium.com/masterplan-infinite-weave/2025-chatgpt-ai-the-duality-of-progress-master-index-strategic-manifesto-4c96cf98348a) — the Infinity Algorithm framework Nodus executes
- [AI Search Optimization](https://medium.com/masterplan-infinite-weave/2025-chatgpt-case-study-ai-search-optimization-0f8cd5e78d4f) — the discoverability philosophy this project embodies
