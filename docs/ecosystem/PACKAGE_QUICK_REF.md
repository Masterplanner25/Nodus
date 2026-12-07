# Standalone Package Quick Reference

**Last reviewed:** 2026-12-05. "Key deps" is each package's `[project].dependencies` on its
`main`, read from `pyproject.toml`; optional extras are named as such. A package can import
something it does not declare, so this column is what pip installs, not what the code needs.

What each package **actually exports**, which is not always what its spec in this
directory describes: see the spec headers. All packages at `C:\dev\<pkg>`, GitHub repos under Masterplanner25.
Test command: `cd C:\dev\<pkg> && python -m pytest -q`.

## Group 1 — AINDY-derived (7 packages)

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-circuit-breaker | none | Three-state CB, sync+async, optional Prometheus |
| nodus-auth | PyJWT>=2.15.1, passlib, **bcrypt<5.0**, pydantic, pydantic-settings | JWT/API-key/bcrypt; **bcrypt must be <5.0** (passlib 1.7.4 incompatible with 5.x) |
| nodus-observability | none (extras: `logging`, `otel`, `metrics`) | Trace ContextVars, init_otel(), create_registry(), configure_logging() |
| nodus-queue | tenacity (redis optional) | RedisQueueBackend LPUSH/BRPOP+Lua, DLQ, delayed jobs; the Redis tests use fakeredis, which needs `lupa` (`fakeredis[lua]`) for the Lua scripts, not a live server |
| nodus-state | none | FlowStatus/UnitStatus/AgentStatus, WaitCondition, ResumeSpec, ExecutionContext, SessionKey |
| nodus-observability-framework | nodus-observability (extras: `fastapi`, `otel`, `metrics`) | AIMetrics (8), RequestMetricWriter, middleware, health router, ExecutionBlock streaming, CostAttribution/CostTracker |
| nodus-mcp (aindy bridge) | `mcp`, imported only if installed (no extra declares it) | ToolDefinition, ToolRegistry, NodusServer, MCPClientAdapter; flat code at `nodus_mcp_aindy/` in C:\dev\nodus-mcp |

## Group 2 — OpenClaw-derived (5 packages)

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-context | none | ContextBudget, ContextWindow (add/compact/guard_tool_results), DropToolInternalsStrategy, SummarizeStrategy |
| nodus-approvals | none | ApprovalGate (check/approve/deny/poll), ApprovalPolicy (fnmatch rules), PairingStore (6-digit codes) |
| nodus-channels | none | ChannelAdapter protocol, ChannelRegistry, HealthMonitor (CONNECTED→DEGRADED→DISCONNECTED) |
| nodus-llm | none (extras: `openai`, `anthropic`); nodus-circuit-breaker is used for type hints only | CredentialStore, FailoverClient (5m→10m→20m→40m→1h backoff), OpenAI/Anthropic providers |
| nodus-delivery | nodus-channels | DeliveryPlan, SizeChunker, ParagraphChunker, MarkdownBlockChunker, DeliveryRouter |

## Group 3 — Tier 1: Buildable standalone (7 packages)

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-retry | none | RetryPolicy (6 named), execute_with_retry sync+async, EffectStore/InMemoryEffectStore/**SqliteEffectStore** (durable, added v0.2.0), EffectRecord, compute_action_id() |
| nodus-http | httpx (extras: `circuit-breaker`, `otel`, `retry`) | HttpClient (circuit breaker + retry + trace headers), HttpResponse, RetryConfig; **requires `respx` for tests** |
| nodus-events | none (extra: `redis`) | EventBus (Redis pub/sub, source-instance dedup, pre-rehydration buffer), AuditStore, publish_event() |
| nodus-schema | none | validate_payload(), parse_versioned_name(), resolve_version(), SchemaRegistry, SchemaEntry |
| nodus-protocol | none | RequestEnvelope, ResponseEnvelope, EventEnvelope, JSON encode()/decode() with _type discriminator |
| nodus-session | nodus-state (since 0.1.1; it was optional and the fallback key shared sessions) | SessionEntry (transcript, provenance), InMemorySessionStore, SessionPruningPolicy, SessionManager |
| nodus-router | nodus-session>=0.1.1 (since 0.2.0) | RouteBinding (`fnmatchcase`: case-sensitive on every OS), RoutingTable (priority-sorted), RouteResolver (default agent fallback; a threaded message gets the thread's session) |

## Group 4 — Tier 2: Requires Tier 1 (4 packages + 1 additive)

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-memory | none (extras: `pgvector`, `openai`) | MemoryNode, InMemoryStore, MAS build_path()/glob_match(), score_nodes(), update_feedback(), recall()/recall_async(), EmbeddingProvider |
| nodus-flow (was `nodus-workflow`, #483) | none (extra: `persistence`, sqlalchemy) | FlowDefinition/FlowNode/FlowEdge, FlowStatus/FlowRun, SchedulerEngine (priority queue + WAIT/RESUME), FlowExecutor, FlowRehydrator |
| nodus-a2a | none | AgentRegistry, AgentCoordinator (local/delegate), DelegationRequest, DeadLetterService, StuckRunWatchdog |
| nodus-adapter-base (repo: `nodus-adapters/base/`) | nodus-channels | BaseChannelAdapter (reconnect backoff, health recording), ConnectionManager; path: `C:\dev\nodus-adapters\base` |

## Group 5 — Tier 3: Requires T1+T2 (2 packages)

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-agent | none | AgentRun, CapabilityToken (HMAC-SHA256), mint_token()/validate_token(), LocalPlanner/LLMPlanner, DuplicateSubmissionGuard, AgentExecutor (enforces each run's token and `granted_tools` since 0.2.0) |
| nodus-gateway | nodus-protocol (declared since 0.1.2; extra: `websockets`) | GatewayServer (WebSocket + handler dispatch + idempotency cache), GatewayClient, HandlerRegistry, EventBroadcaster |

## Group 6 — Tier 4 (2 packages)

The tier is the design ordering in `README.md`; neither package declares a dependency.

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-extensions | none | ExtensionManifest (ABI versioning), HookRunner (phase hooks), SubprocessSandboxRunner/OciSandboxRunner, ExtensionRegistry (disk discovery); **asyncio.run() not get_event_loop()** |
| nodus-governance | none | OperatorScope/ScopeBundle (PERM_* constants), PolicyBundle, TrustSurface (deny-by-default allowlist/blocklist), AuditTrail (append-only, multi-field query) |

## Group 7 — nodus-lang companion packages

| Package | Key deps | Key abstraction |
|---------|----------|----------------|
| nodus-extension | nodus-lang | Typed, versioned, sandboxed plugin framework; `ExtensionRegistry`, `ExtensionHost`, `attach_to_runtime()`; subprocess sandbox (tier: insecure-dev), OCI sandbox (tier: container); `_ext_*` host functions wired to nodus builtins; **ext_invoke takes JSON string args** |
| nodus-native-memory-engine | none at runtime (built with maturin/PyO3; extra: `nodus`) | Cosine similarity, blended ranking, cycle detection; `is_native()` → True when Rust .pyd loaded; pure-Python fallback for all ops |
| nodus-store-sql | sqlalchemy, aiosqlite (optional) | `RunStore` (optimistic locking), `EventStore` (append-only), `JobStore` (atomic claiming); `AsyncSqlStore`; tables: `nodus_runs/events/jobs`; **aiosqlite needed for async tests** |
| nodus-sdk | nodus-lang, nodus-retry; every bridge's package is an extra | `NodusSDKRuntime`, `create_runtime()`, `detect_available()`; 9 bridges: redis/http/llm/observability/sql/vector/scheduler/webhook/api; `create_nodus_router(rt)` FastAPI router; bridge host functions return **maps** (use `r["key"]` not `r.key`) |
| nodus-mcp | nodus-lang, httpx; `mcp` only for the aindy bridge, imported if installed | Full MCP protocol library (Phase A–N) at `src/nodus_mcp/`; aindy-derived bridge adapter at `nodus_mcp_aindy/`; `McpServer.dispatch()` never raises; tool names must be dotted |
| nodus-mcp-server | nodus-lang, mcp | Standalone MCP server process; 7 tools; stdio (Claude Desktop) + HTTP; `StreamableHTTPSessionManager` at `POST /mcp`; local by default; **OAuth sign-in only with `--public-url`** (0.2.0), none without; shared SQLite memory DB |
| nodus-jupyter | nodus-lang, ipykernel, jupyter-client | Jupyter kernel for `.nd` files; cross-cell state via source accumulation; `python -m nodus_jupyter install` |
| nodus-workflow-ai | nodus-lang>=5.8.0 (extra: `agent`) | Runs a generated plan as a Nodus graph: `validate_plan` (before any step runs), `run_plan` under `narrowed_policy` (the plan's declared tools only, since 0.2.0) |
| nodus-a2a-wire | none | A2A 1.0.0 HTTP+JSON server for a host's tools (`A2AHttpServer`); not nodus-a2a. Tool exception text stays server-side unless `ToolError` / `expose_tool_errors` (0.2.0). The `[flask]` extra, for a backend that never existed, was removed in 0.3.0 |

## Group 8 — Non-Python published artifacts

| Artifact | Distribution | Key details |
|----------|-------------|-------------|
| nodus-vscode | VS Code Marketplace (MasterplanInfiniteWeave) | Phase 1–4: grammar/snippets, diagnostics, run/fmt/DAP, LSP; `nodus.executablePath` setting; LSP uses installed nodus.exe (not dev source) |
| nodus-run-action | GitHub Actions (`Masterplanner25/nodus-run-action@v1`) | 3 modes: `file` / `test-path` / `fmt-check`; pin the nodus-lang version with `version:` (the action's README shows the current one) |
