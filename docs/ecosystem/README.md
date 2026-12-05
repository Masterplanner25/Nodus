# Nodus Ecosystem Specs

**Last reviewed:** 2026-12-04, against nodus-lang 6.1.0 and PyPI as of that day.

This directory holds the original design specifications for ten ecosystem
libraries, and the hub tables for every first-party package. The other packages
were built from AINDY/OpenClaw codebases and have no spec here.

**A spec is a design record, not the published package's API reference.** Six of
the ten were written before the package was built, and the package that went to
PyPI took a different API; the spec matches the Python-first scaffold in
[`packages/`](../../packages/) instead. Each such spec says so in its header and
lists what the published package exports. For the published API, read the
package's own repository.

## Spec-first packages (design docs in this directory)

| Spec | Package | Status | Spec matches |
|------|---------|--------|--------------|
| [NODUS_HTTP.md](./NODUS_HTTP.md) | [`nodus-http`](https://github.com/Masterplanner25/nodus-http) | **published on PyPI** | the scaffold, not the published API |
| [NODUS_RETRY.md](./NODUS_RETRY.md) | [`nodus-retry`](https://github.com/Masterplanner25/nodus-retry) | **published on PyPI** (v0.2.0 added the durable `SqliteEffectStore`) | the scaffold, not the published API |
| [NODUS_EVENTS.md](./NODUS_EVENTS.md) | [`nodus-events`](https://github.com/Masterplanner25/nodus-events) | **published on PyPI** | the scaffold, not the published API |
| [NODUS_STORE_SQL.md](./NODUS_STORE_SQL.md) | [`nodus-store-sql`](https://github.com/Masterplanner25/nodus-store-sql) | **published on PyPI** | the published package (which adds async stores) |
| [NODUS_AGENT.md](./NODUS_AGENT.md) | [`nodus-agent`](https://github.com/Masterplanner25/nodus-agent) | **published on PyPI** | the scaffold, not the published API |
| [NODUS_MEMORY.md](./NODUS_MEMORY.md) | [`nodus-memory`](https://github.com/Masterplanner25/nodus-memory) | **published on PyPI** (Tier 2 core) | the scaffold, not the published API |
| [NODUS_A2A.md](./NODUS_A2A.md) | [`nodus-a2a`](https://github.com/Masterplanner25/nodus-a2a) | **published on PyPI** (the AgentCoordinator) | the scaffold, not the published API |
| [NODUS_EVENT.md](./NODUS_EVENT.md) | `nodus-event` | **Not built as a package**; a scaffold exists in `packages/nodus-event/`. `nodus-events` (the transport layer) is a different, published package | the scaffold |
| [NODUS_CONTAINER.md](./NODUS_CONTAINER.md) | `nodus-container` | **published on PyPI** 2026-09-05 (#85); argv verified against Docker 29.2.1. Ships from `packages/nodus-container/`, the first companion published without a repository of its own | the published package |
| [NODUS_SCHEDULER.md](./NODUS_SCHEDULER.md) | `nodus-scheduler` | **Reference implementation, deliberately not published** (#88, closed). **Written in Nodus**, in `packages/nodus-scheduler/`, so it has a `nodus.toml` and no PyPI channel exists for it. Copy the file, or read it as the worked example of scheduling on `on_timeout: "resume"` | the reference implementation |

## Full ecosystem status

Every package in the tables below is published on PyPI, except the two tooling
artifacts marked otherwise. Organized by build tier.

**No test counts or versions here, on purpose.** Both used to be listed, and both
went stale: at the 2026-12-04 review three of the counts were wrong (`nodus-auth`
had doubled). To get a number, ask the source: `python -m pytest --collect-only -q`
in the checkout, `python -m tools.check_dependent_suites` for the companions that
depend on nodus-lang, and `python -m tools.check_publish_drift` for published
versions.

### AINDY-derived (Group 1)

| Package |
|---------|
| [`nodus-circuit-breaker`](https://github.com/Masterplanner25/nodus-circuit-breaker) |
| [`nodus-auth`](https://github.com/Masterplanner25/nodus-auth) |
| [`nodus-observability`](https://github.com/Masterplanner25/nodus-observability) |
| [`nodus-queue`](https://github.com/Masterplanner25/nodus-queue) |
| [`nodus-state`](https://github.com/Masterplanner25/nodus-state) |
| [`nodus-observability-framework`](https://github.com/Masterplanner25/nodus-observability-framework) |
| [`nodus-mcp`](https://github.com/Masterplanner25/nodus-mcp) |

### OpenClaw-derived (Group 2)

| Package |
|---------|
| [`nodus-context`](https://github.com/Masterplanner25/nodus-context) |
| [`nodus-approvals`](https://github.com/Masterplanner25/nodus-approvals) |
| [`nodus-channels`](https://github.com/Masterplanner25/nodus-channels) |
| [`nodus-llm`](https://github.com/Masterplanner25/nodus-llm) |
| [`nodus-delivery`](https://github.com/Masterplanner25/nodus-delivery) |

### Tier 1 — Zero-dependency standalone (Group 3)

| Package |
|---------|
| [`nodus-retry`](https://github.com/Masterplanner25/nodus-retry) |
| [`nodus-http`](https://github.com/Masterplanner25/nodus-http) |
| [`nodus-events`](https://github.com/Masterplanner25/nodus-events) |
| [`nodus-schema`](https://github.com/Masterplanner25/nodus-schema) |
| [`nodus-protocol`](https://github.com/Masterplanner25/nodus-protocol) |
| [`nodus-session`](https://github.com/Masterplanner25/nodus-session) |
| [`nodus-router`](https://github.com/Masterplanner25/nodus-router) |

### Tier 2 — Requires Tier 1 (Group 4)

| Package | Notes |
|---------|-------|
| [`nodus-memory`](https://github.com/Masterplanner25/nodus-memory) | |
| [`nodus-flow`](https://github.com/Masterplanner25/nodus-flow) | was `nodus-workflow` (#483); the old name is a deprecated alias |
| [`nodus-a2a`](https://github.com/Masterplanner25/nodus-a2a) | the AgentCoordinator; the wire adapter is `nodus-a2a-wire`, below |
| [`nodus-adapter-base`](https://github.com/Masterplanner25/nodus-adapters) | PyPI `nodus-adapter-base`; lives in the repo `nodus-adapters`, under `base/` |

### Tier 3 — Requires T1+T2 (Group 5)

| Package |
|---------|
| [`nodus-agent`](https://github.com/Masterplanner25/nodus-agent) |
| [`nodus-gateway`](https://github.com/Masterplanner25/nodus-gateway) |

### Tier 4 — Requires all tiers (Group 6)

| Package | Notes |
|---------|-------|
| [`nodus-extensions`](https://github.com/Masterplanner25/nodus-extensions) | see the naming note below |
| [`nodus-governance`](https://github.com/Masterplanner25/nodus-governance) | |

### Additional packages

| Package | Notes |
|---------|-------|
| [`nodus-store-sql`](https://github.com/Masterplanner25/nodus-store-sql) | Promoted from incubator scaffold |
| [`nodus-extension`](https://github.com/Masterplanner25/nodus-extension) | nodus-lang plugin framework (typed, versioned, sandboxed) — see the naming note below |
| [`nodus-native-memory-engine`](https://github.com/Masterplanner25/nodus-native-memory-engine) | PyO3/Maturin Rust extension with pure-Python fallback |
| [`nodus-sdk`](https://github.com/Masterplanner25/nodus-sdk) | Unified platform SDK (9 bridges, FastAPI router) |
| [`nodus-a2a-wire`](https://github.com/Masterplanner25/nodus-a2a-wire) | A2A **wire protocol** adapter (`A2AHttpServer`) — distinct from `nodus-a2a`, which is the coordinator. Module is `nodus_a2a_wire`; see [`COMPANION_REPOS.md`](./COMPANION_REPOS.md) |
| [`nodus-workflow-ai`](https://github.com/Masterplanner25/nodus-workflow-ai) | Runs a generated plan as a Nodus graph: validated before it runs, under a grant narrowed to what it declared (#93). Floor `nodus-lang>=5.8.0` |
| `nodus-container` | Docker argv builder; ships from [`packages/nodus-container/`](../../packages/nodus-container/) (spec: [NODUS_CONTAINER.md](./NODUS_CONTAINER.md)) |

### Tooling and editor artifacts

Two of these are on PyPI and two are not — the distribution channel is listed
per row.

| Artifact | Distribution |
|----------|--------------|
| [`nodus-mcp-server`](https://github.com/Masterplanner25/nodus-mcp-server) | PyPI — standalone MCP tool server (7 tools; stdio, and streamable HTTP at `/mcp`, with OAuth sign-in when run with `--public-url`) |
| [`nodus-jupyter`](https://github.com/Masterplanner25/nodus-jupyter) | PyPI — Jupyter kernel for `.nd` files |
| [`nodus-vscode`](https://github.com/Masterplanner25/nodus-vscode) | VS Code Marketplace (publisher: `MasterplanInfiniteWeave`) — grammar, snippets, diagnostics, run/format/DAP/LSP. Published version: `tools/consumers.json` |
| [`nodus-run-action`](https://github.com/Masterplanner25/nodus-run-action) | GitHub Actions Marketplace — `uses: Masterplanner25/nodus-run-action@v1` (file/test/fmt-check modes). Published version: `tools/consumers.json` |

> **Per-repo working notes** — checkout paths, test commands, publish paths and
> the gotchas that have cost time — are in
> [`COMPANION_REPOS.md`](./COMPANION_REPOS.md).

> **This table is the source for the PyPI project count.** The release process says to
> re-derive that count by probing every first-party name listed here, rather than
> adjusting it by arithmetic. That only works if the list is complete: at the
> 5.8.0 cut it was missing `nodus-a2a-wire` (published 2026-08-26) and
> `nodus-workflow-ai`, so the re-derivation returned 35 where the answer was 37.
> A package published without a row here is invisible to the count *and* to
> anyone reading this file for what exists.
>
> **The probe returns one more name than the prose counts.** As of 2026-12-04 it
> finds 37 names besides `nodus-lang`, and one is `nodus-workflow`, a deprecated
> alias for `nodus-flow`. So the docs say **36 companion packages**, or 37 projects
> counting `nodus-lang`; PyPI itself holds 38 names.

### Naming note: `nodus-extension` vs `nodus-extensions`

**Both exist on PyPI and they are different packages.** Their summaries are
nearly identical, so `pip install` of the wrong one is an easy mistake:

| Package | Module | What it is |
|---------|--------|-----------|
| `nodus-extension` (singular) | `nodus_extension` | The **nodus-lang plugin framework**. `ExtensionHost`, `attach_to_runtime()`, and the `ext_*` Nodus bindings. This is the one nodus-lang integrates with. |
| `nodus-extensions` (plural) | `nodus_extensions` | Tier 4 extension **loading**. `manifest`, `hooks`, `provenance`, `sandbox`. No nodus-lang binding. |

Note that **both export a class named `ExtensionRegistry`**, so that symbol does
not tell them apart. The reliable discriminator is `attach_to_runtime` — only
the singular package has it, because only it binds into a `NodusRuntime`.

If you want the plugin framework the nodus-lang guides describe, install the
**singular** one.

## Shared design rules

The specs set these conventions:

- Python-first public APIs are the canonical contract.
- Nodus builtins are thin wrappers over those Python APIs.
- Pure logic is separable from storage and transport backends.
- Backend integration happens through explicit protocols or adapter interfaces,
  not framework-specific globals.

Where a published package's API differs from its spec, the published API is the
one a Nodus builtin wraps: `nodus-lang[retry]` wraps `nodus-retry`'s
`execute_with_retry` and `RetryPolicy`, which the spec does not name.

Why Python and not Nodus itself? See
[WHY_PYTHON_NOT_NODUS.md](./WHY_PYTHON_NOT_NODUS.md) — Nodus is a Python-hosted
language and most packages are host-boundary interop, so they live on the host
side. The pure-logic packages are the eventual self-hosting frontier.
