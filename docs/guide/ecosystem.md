# Nodus Ecosystem

`nodus-lang` is the core language and runtime. The surrounding ecosystem is
**36 standalone packages** that extend it for specific domains: MCP
integration, agent coordination, memory, observability, circuit breaking, auth,
queuing, SQL persistence, and more.

All packages are published on PyPI — 37 projects counting `nodus-lang`
itself. Their source is at `github.com/Masterplanner25`; `nodus-container`
has no repository of its own and lives in the Nodus repo's `packages/`. `nodus-workflow` is also on PyPI, but as a
deprecated alias for `nodus-flow`, so it is not counted. Two further artifacts ship outside PyPI:
the [VS Code extension](https://marketplace.visualstudio.com/items?itemName=MasterplanInfiniteWeave.nodus-lang)
and the [`nodus-run` GitHub Action](https://github.com/Masterplanner25/nodus-run-action).

---

## Quick Start: Unified SDK

The fastest way to get the full ecosystem is the unified SDK:

```bash
pip install nodus-sdk                          # core + nodus-lang
pip install nodus-sdk[agent]                   # + agent coordination
pip install nodus-sdk[sql]                     # + SQL persistence
pip install nodus-sdk[fastapi]                 # + FastAPI bridge
pip install nodus-sdk[agent,sql,fastapi]       # everything
```

`create_runtime` returns a `NodusSDKRuntime` (a `NodusRuntime` subclass) and
attaches only what you name: `memory`, `events`, `extensions`, `auth`,
`observability`. The SQL, vector, scheduler and webhook bridges attach with
`rt.attach_*`. Confinement matches a bare `NodusRuntime`.

```python
from nodus_sdk import create_runtime
from nodus_sdk.bridges.sql import SqlBridge

rt = create_runtime(memory=True, timeout_ms=None)
rt.attach_sql(SqlBridge("sqlite:///db.sqlite3"))   # needs nodus-sdk[sql]
result = rt.run_source(source)
```

Bridge host functions return maps, not records: use `r["key"]`, not `r.key`.

---

## Language Extension Packages

These packages expose `.nd` files through the `nodus.nd` entry-point group,
making them importable directly from Nodus scripts:

### nodus-mcp — MCP Protocol Library

```bash
pip install nodus-mcp
```

```nd
import "nodus-mcp" as mcp
import "std:tool" as tool

// The host connects in Python (McpClient.connect()); each server tool is
// then registered as mcp.<alias>.<tool>.
let result = tool.invoke("mcp.srv.my_tool", {x: 42})
```

The connection is made from Python, not from `.nd`. Full bidirectional MCP client + server implementing the 2026-07-28 RC
specification. Supports stdio and HTTP transports, elicitation, roots,
and sampling. Bearer-token auth in v0.1; OAuth 2.0 + PKCE in v1.0.

See: [`/nodus-mcp-phase`](../../.claude/commands/nodus-mcp-phase.md) skill,
[`/nodus-mcp-oauth`](../../.claude/commands/nodus-mcp-oauth.md) skill.

### nodus-extension — Plugin Framework

```bash
pip install nodus-extension
```

```nd
import "nodus-extension" as ext

ext.ext_load("/path/to/my-plugin")
let result = ext.ext_invoke("my-plugin", "tool.name", "{\"key\": \"value\"}")
```

The host must call `attach_to_runtime(runtime, registry)` first; it registers
the `_ext_*` host functions these wrappers call. `ext_invoke` takes its
arguments as a JSON string. Typed, versioned, sandboxed plugin framework. Third-party developers write
`nodus-extension.json` + `extension.py`; the framework loads them via
subprocess. Supports capability gating and ABI versioning.

---

## Python-Side Companion Packages

These packages are Python APIs, not Nodus language extensions. They integrate
with `NodusRuntime` or work standalone.

### Protocol and Integration

| Package | What it does |
|---------|-------------|
| `nodus-a2a` | AgentCoordinator — local/delegate mode, dead-letter service, watchdog |
| `nodus-a2a-wire` | A2A wire protocol adapter (`A2AHttpServer`); distinct from the `nodus-a2a` coordinator. Module: `nodus_a2a_wire` |
| `nodus-native-memory-engine` | PyO3/Maturin Rust extension — 9 native memory operations with Python fallback |

### Memory and Storage

| Package | What it does |
|---------|-------------|
| `nodus-memory` | MemoryNode, InMemoryStore, semantic scoring, recall, feedback |
| `nodus-store-sql` | SQLAlchemy-backed RunStore, EventStore, JobStore (sync + async) |

### Agent Infrastructure

| Package | What it does |
|---------|-------------|
| `nodus-agent` | AgentRun, CapabilityToken (HMAC-SHA256), LocalPlanner/LLMPlanner |
| `nodus-flow` | FlowDefinition, SchedulerEngine, FlowExecutor (standalone, no server wiring). Was `nodus-workflow` until 0.2.0 |
| `nodus-workflow-ai` | Runs a generated plan as a Nodus graph: validated before it runs, under a grant narrowed to what it declared |
| `nodus-state` | FlowStatus, UnitStatus, AgentStatus, WaitCondition, ResumeSpec |
| `nodus-session` | SessionEntry, InMemorySessionStore, SessionPruningPolicy |

### Reliability

| Package | What it does |
|---------|-------------|
| `nodus-retry` | RetryPolicy (6 named policies), execute_with_retry sync + async |
| `nodus-circuit-breaker` | Three-state CB, sync + async, optional Prometheus |

### Observability

| Package | What it does |
|---------|-------------|
| `nodus-observability` | Trace ContextVars, init_otel(), create_registry(), configure_logging() |
| `nodus-observability-framework` | AIMetrics, RequestMetricWriter, middleware, health router |

### Networking and Communication

| Package | What it does |
|---------|-------------|
| `nodus-http` | HttpClient with circuit breaker + retry + trace headers |
| `nodus-channels` | ChannelAdapter protocol, ChannelRegistry, HealthMonitor |
| `nodus-delivery` | DeliveryPlan, SizeChunker, ParagraphChunker, MarkdownBlockChunker |
| `nodus-gateway` | GatewayServer (WebSocket + handler dispatch + idempotency cache) |
| `nodus-adapter-base` | BaseChannelAdapter (reconnect backoff, health recording) |

### Data and Schema

| Package | What it does |
|---------|-------------|
| `nodus-schema` | validate_payload(), parse_versioned_name(), SchemaRegistry |
| `nodus-protocol` | RequestEnvelope, ResponseEnvelope, EventEnvelope with JSON encode/decode |
| `nodus-events` | EventBus (Redis pub/sub, dedup, pre-rehydration buffer), AuditStore |
| `nodus-queue` | RedisQueueBackend LPUSH/BRPOP, DLQ, delayed jobs |

### Access and Identity

| Package | What it does |
|---------|-------------|
| `nodus-auth` | JWT/API-key/bcrypt; requires `bcrypt<5.0` |
| `nodus-approvals` | ApprovalGate (check/approve/deny/poll), ApprovalPolicy, PairingStore |
| `nodus-governance` | OperatorScope, PolicyBundle, TrustSurface (deny-by-default), AuditTrail |

### Language Integration

| Package | What it does |
|---------|-------------|
| `nodus-context` | ContextBudget, ContextWindow (add/compact/guard_tool_results) |
| `nodus-router` | RouteBinding, RoutingTable, RouteResolver |
| `nodus-llm` | CredentialStore, FailoverClient (5m→10m→20m→40m→1h backoff) |
| `nodus-extensions` | Extension loading: manifest, hooks, provenance, sandbox. Distinct from the `nodus-extension` plugin framework |

### Developer Tooling

| Package | What it does |
|---------|-------------|
| `nodus-jupyter` | Jupyter kernel for `.nd` files — JupyterLab, Notebook, VS Code notebooks. Install: `pip install nodus-jupyter && python -m nodus_jupyter install` |
| `nodus-mcp-server` | Standalone MCP server exposing Nodus to Claude Desktop (stdio) and to HTTP clients such as ChatGPT (streamable HTTP at `/mcp`). Seven tools: `nodus_remember`, `nodus_recall`, `nodus_forget`, `nodus_run_goal`, `nodus_run_workflow`, `nodus_resume_workflow`, `nodus_exec`. Install: `pipx install nodus-mcp-server` |
| `nodus-container` | Orchestrates container execution with Docker, Podman or any CLI-compatible engine, through the `std:subprocess.run` its Nodus caller passes in |

---

## Install Tiers

The packages have layered dependencies. Most do not depend on `nodus-lang`;
the ones that do are in Tier 3 and 4. Required dependencies are in
parentheses, optional extras are marked.

```
Tier 0: nodus-lang (core)

Tier 1: No required dependencies
  nodus-circuit-breaker, nodus-retry, nodus-channels, nodus-protocol,
  nodus-schema, nodus-approvals, nodus-context, nodus-state, nodus-session,
  nodus-governance, nodus-agent, nodus-flow, nodus-a2a, nodus-a2a-wire,
  nodus-extensions, nodus-container,
  nodus-observability (logging/otel/metrics optional)
  nodus-events (redis optional)
  nodus-router (nodus-session optional)
  nodus-llm (openai/anthropic optional)
  nodus-gateway (websockets optional)
  nodus-memory (pgvector/openai optional)
  nodus-native-memory-engine (PyO3/Maturin wheel; nodus optional)

Tier 2: Third-party or Tier 1 dependencies
  nodus-store-sql (sqlalchemy)
  nodus-auth (PyJWT, passlib, bcrypt<5.0, pydantic, pydantic-settings)
  nodus-queue (tenacity; redis optional)
  nodus-http (httpx)
  nodus-delivery (nodus-channels)
  nodus-adapter-base (nodus-channels)
  nodus-observability-framework (nodus-observability)

Tier 3: Requires nodus-lang
  nodus-extension (nodus-lang, pydantic)
  nodus-mcp (nodus-lang, httpx)
  nodus-workflow-ai (nodus-lang)
  nodus-jupyter (nodus-lang, ipykernel, jupyter-client)
  nodus-mcp-server (nodus-lang, mcp)

Tier 4: Unified SDK
  nodus-sdk (nodus-lang, nodus-schema, nodus-protocol, nodus-retry)
```

**Note:** `nodus-retry` and `nodus-circuit-breaker` back `std:retry` and
`std:circuit_breaker`, but they are optional: `nodus-lang` installs neither.
Install `nodus-lang[retry]` for `nodus-retry`, and `nodus-circuit-breaker`
on its own. Without them those two modules do not work (`std:circuit_breaker`
answers with `kind: "dependency_error"`).

---

## Third-Party Libraries

Any Python package can become a Nodus library by registering a `nodus.nd`
entry-point:

```toml
# In your package's pyproject.toml:
[project.entry-points."nodus.nd"]
my-library = "my_package.nd:get_nd_root"
```

When installed via `pip install my-library`, it becomes importable in any Nodus
script as `import "my-library"`. See [library-entry-points.md](library-entry-points.md)
for the complete authoring guide.

---

## See also

- [ai-primitives.md](ai-primitives.md) — std:tool, std:identity, std:effects, std:memory, std:retry, std:circuit_breaker
- [library-entry-points.md](library-entry-points.md) — how to publish a Nodus library
- [embedding-nodus.md](embedding-nodus.md) — NodusRuntime and nodus-sdk integration
- `docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md` — readiness status per package

<!--
TESTED 2026-12-02 against nodus-lang 6.1.0 (main, dev source) and the local
companion checkouts under C:\dev (each repo's pyproject.toml, README and
source). PyPI was not checked.

F1: The nodus-sdk example called create_runtime(http=True, llm=True,
    sql=...): TypeError "create_runtime() got an unexpected keyword argument
    'http'". create_runtime takes memory/events/extensions/auth/observability;
    SqlBridge attaches with rt.attach_sql. The replacement was run:
    sql_query("select 1 as one", []) -> [{"one": 1}].
F2: The nodus-mcp .nd example called mcp.client(): "Missing module export:
    client". The module's index.nd exports only _version; connection happens
    in Python and tools are reached with tool.invoke("mcp.<alias>.<tool>").
    The new block was not run (it needs a live MCP server).
F3: nodus-extension's wrappers are module members: bare ext_load is
    "Undefined variable"; ext.ext_load reaches "_ext_list"-style host
    functions that only attach_to_runtime registers.
F4: Install tiers were wrong in several places: Tier 0 said every package
    depends on nodus-lang (six do); nodus-store-sql is not zero-dep;
    nodus-memory has no nodus-events or nodus-lang dependency;
    nodus-native-memory-engine does not require nodus-lang; six packages were
    missing from the tiers.
F5: nodus-retry and nodus-circuit-breaker are optional imports in nodus-lang
    (try/except ImportError), not required dependencies.
F6: nodus-mcp-server has seven tools, named nodus_*, and streamable HTTP at
    /mcp (COMPANION_REPOS.md and the repo's server.py). docs/ecosystem/
    README.md still says "6 tools ... HTTP/SSE".
F7: Package count 36 checked against docs/ecosystem/README.md: every package
    named on this page appears there and vice versa.
-->
