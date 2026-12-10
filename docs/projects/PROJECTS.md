# Nodus Showcase Projects

Nine projects built by the language's author using the Nodus ecosystem. They range
from four small framework-comparison demos through a fully-running 430-line
example to a production platform:

- exercises real Nodus language features end-to-end in a domain that makes sense outside of a tutorial
- tests the Claude/Codex skills that ship with the language against a live coding session
- serves as reference material and practice ground for a future Nodus coding agent

These are not toy scripts. Each project was started with nothing but the installed
Nodus ecosystem and the skill files, then pushed until something real was built or
a concrete design was produced. Bugs found during construction were filed as GitHub
issues and fixed in subsequent releases.

---

## Sentinel — Incident Triage & Digest Orchestrator

**Repo:** [Masterplanner25/nodus-sentinel](https://github.com/Masterplanner25/nodus-sentinel) · local: `C:\dev\nodus-sentinel`
**Status:** Complete, runnable, and tested in CI. Needs nodus-lang 6.6.1 or newer.

No application Python. Built as an independent evaluation
of Nodus v4.0.2 by Claude Fable 5 (code name: the "Sentinel eval"). Bugs found
during construction drove the fixes in v4.0.3–4.0.6.

### What it does

Two-phase incident pipeline:

```
workflow triage:
  ingest → classify → { dedupe, stats } → enrich → finalize

goal publish_digest:
  assemble → { gate, notify, remediate } → publish → report
```

Alerts from `data/alerts.json` flow through classification (tool-based, coroutine
fan-out), deduplication (`std:hash` sha256 fingerprinting), geo-enrichment (`@retry`
recovers a deliberately flaky service), circuit-breaker-wrapped paging, a dynamic
remediation task graph built at runtime, and an `std:effects` exactly-once digest
write. Every event is audit-logged with `std:identity.execution_unit_id()`.

### Language features exercised

`workflow` + `goal`, parallel `step after` deps, channels + coroutine fan-out,
`@retry` with backoff, `@exactly_once`, `std:effects` exactly-once protocol,
`std:circuit_breaker`, `std:memory` cross-workflow namespace handoff, `std:identity`
audit trail, `std:hash` fingerprinting, dynamic `task()` / `run_graph()`, checkpoints,
step retries. Unit tests using `std:test`, and a check that runs the whole pipeline.

### Run it

```bash
git clone https://github.com/Masterplanner25/nodus-sentinel.git
cd nodus-sentinel
pip install -r requirements.txt
nodus run --time-limit 30 src/main.nd    # seconds
nodus test
```

### Key files

| File | Role |
|---|---|
| `src/main.nd` | workflow + goal, entry point |
| `lib/tools.nd` | classify/geo/notify handlers and their registration, `@retry` wrapper |
| `lib/pager.nd` | paging through the circuit breaker |
| `lib/stream.nd` | channel producer/consumer fan-out |
| `lib/publish.nd` | `std:effects` publish + `@exactly_once` paging |
| `lib/remediate.nd` | runtime task graph |
| `lib/audit.nd` | identity-stamped audit trail |
| `tests/sentinel_test.nd` | std:test suite |
| `tests/pipeline.sh` | runs the pipeline and checks what it did |
| `history/EVALUATION.md` | full language evaluation report (scored 1–10 per axis) |
| `history/BUGS.md` | 18-bug inventory with repros; most fixed in v4.0.3+ |

---

## claudecodenodus — Autonomous Research Agent

**Repo:** [Masterplanner25/claudecodenodus](https://github.com/Masterplanner25/claudecodenodus) · local: `C:\dev\claudecodenodus`
**Status:** Implementation under way — **68 tests passing** (verified 2026-08-06). 15 Python modules and 5 `.nd` probes. Two runtime questions remain open before the design is complete; see *Open questions before implementation* below.

Designed by Claude Sonnet during an independent evaluation session where the full
Nodus ecosystem was installed and the skills were the primary reference. Design
docs live at `docs/plan.md`.

### What it will do

An agent that takes a research question, fans out across web/code/data sources in
parallel, synthesizes findings with an LLM, and gates every write action on human
approval before publishing.

```
workflow research_task:
  init → { gather_web, gather_code, gather_data } → analyze → produce_draft → publish

  produce_draft delegates to:

goal draft_approval_goal:
  draft → review (yield → human approval) → loop back if rejected → exit when approved
```

The LLM reasons within individual steps but does not control the workflow shape.
The DAG is fixed and auditable at definition time.

### Architecture

Three layers: **LLM driver** (via `nodus-llm`) → **Nodus orchestration** (fixed
workflow DAG, `@exactly_once` per fetch, approval gate) → **extension tools**
(Docker-sandboxed `research.web_search`, `research.fetch_doc`, `research.run_code`,
`research.write_file`, `research.notify`).

The approval gate is wired to `effects` declarations — any tool declaring
`fs.write` or `network.write` automatically requires human approval. No allowlist
to maintain.

### Memory schema

All memory nodes are path-addressed within a session, with tags for cross-session
recall:

```
research/{session_id}/sources/{content_hash}   ← content_hash = @exactly_once action_id
research/{session_id}/analysis/{content_hash}
research/{session_id}/revisions/{n}/draft
research/{session_id}/final
```

### Open questions before implementation

1. **`yield` return value** — does `yield` inside a goal step return the
   `resume_workflow()` payload as its expression value? The draft-review feedback
   loop depends on this. Needs a targeted runtime test.
2. **Goal loop termination** — exact mechanism for a goal to exit when its success
   condition is met. Not confirmed from source reading alone.

### Next steps

1. Answer the two open questions with targeted `.nd` tests against the live runtime.
2. Add `require_for_effects()` to `nodus-approvals` (straightforward extension of
   `require_for()`).
3. Implement: `src/runtime.py` → `extensions/` (manifests + handlers) →
   `workflows/research_task.nd` → `tests/research_task.test.nd`.

---

## codexnodus — Workflow-Native Agent Service

**Repo:** [Masterplanner25/codexnodus](https://github.com/Masterplanner25/codexnodus) · local: `C:\dev\codexnodus`
**Status:** Runs — **35 tests passing** (2026-08-06), up from 11 passing / 24 failing. Two fixes got it there: a missing `pyproject.toml`, without which the `src/` layout was not importable and pytest could not collect at all; and a validation-policy bug that denied every Python-based command when the interpreter path contained a space (`shlex.split(cmd, posix=False)` split `C:\Program Files\...\python.exe` on its spaces, resolving the executable name to `program`). The denial path is unchanged — `powershell -Command …` is still rejected.

Designed by OpenAI Codex during an independent planning session with the Nodus
ecosystem installed and the Codex skill as the primary reference. Design docs live
at `docs/workflow-native-agent-service-plan.md`.

### What it will do

A production-ready agent service where Nodus is the durable execution layer. Any
long-running task that needs retries, approval gates, memory, resumability, and
an inspectable run history submits here.

V1 scope is intentionally narrow: one service, one workflow family, one complete
run through the full lifecycle.

### Canonical run lifecycle

```
received → planned → executing → waiting_for_approval → resuming → completed
                                                       ↓
                                               failed_retryable → retry
                                               failed_terminal
                                               cancelled
```

### Responsibility split

**Nodus owns:** workflow definition, step sequencing, wait/checkpoint behavior,
resume continuation, retry behavior inside a run, tool call orchestration,
memory access from workflow code.

**Host service owns:** HTTP/API surface, auth and tenancy, persistent storage,
approval persistence and identity, worker lifecycle, monitoring/export, policy
enforcement around sensitive tools.

### V1 workflow shape

```
intake → classify/route → recall memory → execute tool steps →
request approval if needed → wait → resume on decision →
finalize result → persist outcome and memory
```

### Core contracts defined

- **Tool contract** — every tool declares `name`, `timeout_ms`, `retry_class`,
  `side_effect_class` (`read_only` / `reversible_write` / `irreversible_write` /
  `external_communication` / `privileged_system`), `approval_policy`,
  `idempotency_expectation`.
- **Memory scopes** — `run`, `agent`, `subject`, `tenant`. All reads/writes
  visible in run history.
- **Approval contract** — every request includes plain-language summary, exact
  action, reason, deadline, and consequences of reject.
- **Retry classes** — only idempotent or explicitly retry-safe steps auto-retry;
  approval waits never auto-retry; irreversible effects need stronger replay
  protection.

### Control plane API (designed, not implemented)

`POST /tasks` · `GET /runs/{run_id}` · `GET /runs` · `GET /runs/{run_id}/events` ·
`POST /runs/{run_id}/approve` · `POST /runs/{run_id}/reject` · `POST /runs/{run_id}/resume`

### Next steps

1. Pick the first concrete use case (candidate: change-request preparation with
   approval before execution — a natural fit for the run lifecycle).
2. Write the workflow spec: step graph, step inputs/outputs, tool calls, approval
   trigger points, memory reads/writes, failure and retry behavior.
3. Draft the full API contract around that specific workflow.

---

## Infinity Claw — Self-Hosted Multi-Channel AI Workspace

**Repo:** [Masterplanner25/infinityclaw](https://github.com/Masterplanner25/infinityclaw) · local: `C:\dev\claw`
**Status:** Active development · Python implementation substantial · Nodus workflows stubbed, expanding

The largest of the four projects and the broadest in scope. Infinity Claw is the
**first company application built on infrastructure that Masterplan Infinite Weave
itself created** — making it the first application to fully exercise the underlying
substrate of the Infinity Algorithm. It does this by running on Nodus (the language
ecosystem built in-house) and AINDY (the execution kernel built in-house) at the
same time. The name is deliberate: Infinity Claw is the Infinity Algorithm expressed
as a working application. The OpenClaw rewrite was designed around Nodus first, then
wired into AINDY.

### What it is

A production-grade, self-hosted personal AI assistant platform:

- **Multi-channel** — WebChat, Telegram, Discord, Slack, Matrix, Signal, each as
  a separate `nodus_adapter_base.Adapter` package (`claw_telegram`, `claw_discord`, etc.)
- **Persistent memory** — SQLite-backed hybrid BM25+vector search; daily Markdown
  memory logs; `std:memory` KV for runtime state
- **Multi-agent** — multiple named agents against a single workspace, each with
  their own session, credential store, and skill set
- **Self-hosted** — single `claw start` from a `claw.toml` + API key; no cloud dependency

### Where Nodus fits

Nodus is the workflow and infrastructure layer. The Python `claw/` package is a
thin orchestration shell; almost every subsystem delegates to a Nodus package:

| OpenClaw concept | Nodus replacement in Claw |
|---|---|
| TypeScript event handlers | `.nd` workflows (`boot.nd`, `session_reset.nd`, `heartbeat.nd`, `bootstrap.nd`) |
| Custom retry / failover | `nodus_retry`, `nodus_circuit_breaker`, `nodus_llm.FailoverClient` |
| Custom queue/lane system | `nodus_queue` (session, main, cron, subagent lanes) |
| mcporter MCP bridge | `nodus_mcp` — first-class, bidirectional; every `std:tool` registration auto-exposed |
| Custom observability | `nodus_observability_framework` (OTel, Prometheus, health endpoints) |
| Idempotency keys | `std:effects` EXACTLY_ONCE (`@exactly_once` on sends and agent methods) |
| Execution trace correlation | `std:identity` (`trace_id`, `session_id`, `execution_unit_id`) |
| Agent-to-agent delegation | `nodus_a2a` (opt-in) |
| Approvals + risk policy | `nodus_approvals`, `nodus_governance` |

The Nodus `.nd` workflows replace TypeScript `setTimeout` / cron handlers. Recurring
platform logic — memory flush before compaction, daily session reset, startup checklist,
heartbeat turn — is expressed as named workflow steps with `@exactly_once` idempotency,
not imperative event handlers.

### System diagram (abbreviated)

```
[Telegram] [Discord] [Slack] [Signal] [Matrix] [WebChat]
      │          nodus_adapter_base.Adapter
      ▼
[Claw Gateway — FastAPI + WebSocket]
      │
      ▼
[Agent Runtime — nodus_agent.AgentExecutor]
  nodus_llm.FailoverClient  |  nodus_queue (lanes)  |  nodus_events
      │
      ▼
[Tool Layer — std:tool (MCP-compatible registry)]
  std:fs, std:http, std:subprocess, memory_search, sessions_*, cron
  └── nodus_mcp.server (exposes all tools over MCP to Claude Code, etc.)
      │
      ▼
[Infrastructure — full Nodus package stack]
  Sessions: nodus_session + nodus_state + nodus_store_sql
  Memory:   nodus_memory (embeddings) + std:memory (KV)
  Auth:     nodus_auth + nodus_llm.CredentialStore
  A2A:      nodus_a2a  |  Approvals: nodus_approvals
  Obs:      nodus_observability_framework (OTel, Prometheus)
```

### AINDY integration

AINDY (runtime v1.4.0) is the execution kernel underneath Claw. Claw is the
first Masterplan Infinite Weave application: Nodus handles workflow orchestration,
AINDY handles turn lifecycle events, syscall dispatch, MAS memory, and the Redis
event bus. The two are connected at the platform boundary — Claw calls into AINDY
for lifecycle events and memory; AINDY knows nothing about Claw's channel adapters
or skill files.

### Implementation status

- `claw/` Python package — gateway, agents, sessions, memory, channels, routing,
  skills, cron, workspace, tools, auth, weave modules all implemented
- Channel adapters — `claw_discord`, `claw_telegram`, `claw_slack`, `claw_signal`,
  `claw_matrix`, `claw_webchat` all scaffolded
- Test suite — 14 phase test files (`test_aindy_phase2.py` through `test_aindy_phase14.py`)
- Nodus workflows — `boot.nd`, `session_reset.nd`, `heartbeat.nd`, `bootstrap.nd`
  exist; currently stubs being expanded as each phase completes
- `claw start` — gateway starts; WebChat reachable at `http://127.0.0.1:18789/`

### Key files

| File | Contents |
|---|---|
| `PROJECT_BRIEF.md` | Vision, problem statement, success criteria |
| `OPENCLAW_NODUS_ARCHITECTURE.md` | Full system diagram, package responsibilities, boundary contracts |
| `OPENCLAW_TO_NODUS_ANALYSIS.md` | Migration analysis: what moves to Nodus vs. stays Python |
| `CLAW_AINDY_INTEGRATION_PLAN.md` | AINDY integration points and phase plan |
| `workflows/*.nd` | Nodus workflow files for recurring platform logic |
| `claw/` | Core Python orchestration package |
| `claw_*/` | Per-channel adapter packages |
| `tests/` | Phase test suite (phases 2–14) |

---

## Framework comparison showcases

**Local:** `C:\codev\nodus-showcase-*`
**Status:** All four public, runnable and tested in CI.

Four self-contained demonstrations that re-express another framework's headline
capability in Nodus. Each is small, needs no API key, installs from PyPI, and writes
its artifacts to `output/`. Verified 2026-12-09 against nodus-lang 6.5.0:

| Showcase | Re-expresses | Nodus features it shows | Result on run |
|---|---|---|---|
| [nodus-showcase-crewai](https://github.com/Masterplanner25/nodus-showcase-crewai) | CrewAI role delegation | `nodus-a2a`, `nodus-a2a-wire`, `nodus-mcp` and `nodus-memory` across three processes | `delegated to [researcher, writer] via A2A coordinator; 1 tool over MCP` |
| [nodus-showcase-langgraph](https://github.com/Masterplanner25/nodus-showcase-langgraph) | LangGraph graphs: routing, loops, reducers | `after` edges, `when`, `goal … over`, `merge:` | `graph ran; fan-in at 'merge' waited for both branches` |
| [nodus-showcase-metagpt](https://github.com/Masterplanner25/nodus-showcase-metagpt) | MetaGPT round-loop company | agents, channels, `agent_call_async` | `3 build round(s), 2 concurrent review(s)` |
| [nodus-showcase-gpt-engineer](https://github.com/Masterplanner25/nodus-showcase-gpt-engineer) | GPT Engineer code generation | workflow steps, and resuming a crashed run | `wrote 3 file(s) to output/` |

**Run them via `host.py`, not the `.nd` directly.** The `.nd` file is the
workflow; `host.py` supplies its inputs and host functions. Running
`nodus run <flow>.nd` standalone fails with `Undefined function: <input var>`,
which looks like a bug and is not one:

```bash
git clone https://github.com/Masterplanner25/nodus-showcase-crewai.git
cd nodus-showcase-crewai
pip install -r requirements.txt
python host.py
```

Each repo's CI installs the latest nodus-lang from PyPI, so a release that breaks a
showcase turns its next CI run red. Nothing runs that CI on a schedule, or when
nodus-lang releases.

## A2A wire-protocol adapter

**Repo:** [Masterplanner25/nodus-a2a-wire](https://github.com/Masterplanner25/nodus-a2a-wire) · local: `C:\dev\a2a-wire-pub`
**Status:** Published on PyPI as `nodus-a2a-wire`.

The A2A 1.0.0 wire-protocol adapter: agent cards, HTTP+JSON transport, handler
dispatch. Distinct from `nodus-a2a`, which is the **AgentCoordinator** layer
(capability routing, delegation, dead-letter recovery). nodus-showcase-crewai uses
both: the coordinator picks an agent, and the wire adapter carries the call to it.

It began as the first version of `nodus-a2a`, and got its own repo, history intact,
when the coordinator replaced it there.

## nodus-ingest — Governed knowledge ingestion (proposed)

**Status:** proposal, nothing built. Condensed 2026-09-07 from a July
conversation sketch that ranked three candidate pipelines; this is the one it
ranked first, with the other two recorded below as the same shape at different
scales.

### The idea

One package that turns external material — web pages and documents — into
governed, reusable memory. Extraction is a tool call; everything around it is
the part Nodus is for.

```
workflow ingest_source:
  classify → fetch → extract → normalize → chunk → attach_provenance
           → write_memory_nodes → emit_trace
```

The distinction the sketch drew, and the reason this is a Nodus showcase rather
than a script: **a foundation model or a parser does not remove the need for
pipeline discipline, it raises it.** Once extraction is probabilistic, the
questions that decide whether the output is usable are provenance, retries,
partial failure, idempotency and an audit trail — which is the runtime's job,
not the extractor's.

### Language features it would exercise

The reason this ranks first is coverage. It is the closest fit to features that
currently have no showcase using them together:

| Feature | Why this project needs it |
|---|---|
| `@exactly_once` | Re-running an ingest must not duplicate memory nodes |
| `workflow_wait` / resume | A large crawl or parse outlives one process |
| `state` cells with `merge: "append"` | Chunks arrive from concurrent branches |
| `with { on: [...] }` join policy | A source that fails partially should still yield what parsed |
| Capability policy | Extraction is `network` + `filesystem`; the sandbox is the point |
| `std:memory` | The output is memory nodes, not files |
| Compensation (#577) | A half-written source needs an undo path |

### The three candidates the sketch compared

Same architecture, different input, ranked by fit rather than interest:

1. **Document parsing** — messy files into structured blocks with layout and
   tables preserved. Strongest fit: real partial failure, real provenance, and
   the output is directly memory-shaped.
2. **Web crawling** — pages into a source graph and chunks. Also strong, and
   closest to the existing `llms.txt` / discoverability work.
3. **Time-series forecasting** — signals into forecasts, backtests and anomaly
   flags. Genuinely interesting for runtime observability, and the most niche;
   it proves Nodus can orchestrate analytical work rather than ingestion.

The sketch's conclusion was to build 1 and 2 together, because a knowledge
ingestion layer that handles only one input shape is not a layer.

### Open questions before implementation

- **Which extraction libraries, and how sandboxed.** The sketch named specific
  third-party tools; those claims are unverified here on purpose. The Nodus-side
  design does not depend on which one wins, and the choice should be made
  against the extension sandbox (`nodus-extension`) rather than by feature list.
- **Whether this is a companion package or a showcase repo.** Every other entry
  on this page is a showcase. A `nodus-ingest` on PyPI is a fourteenth companion
  to keep in step, with a Stage 6 sweep entry and a floor to maintain — which
  `docs/ecosystem/COMPANION_LIBRARY_CONTRACT.md` should decide, not this page.
- **What a chunk is.** `std:memory` stores nodes; nothing in the tree defines a
  chunk boundary, and inventing one per project is how two of them drift.


## Relationship to the Nodus coding agent

These projects are the early sketch of what a **Nodus-specific AI coding
agent** would need to handle autonomously: read the skill files, understand the
language quirks, plan an implementation, write correct `.nd` code on the first
pass, debug using `nodus check` / `nodus ast`, and produce a runnable project
without external help.

**Sentinel** is the benchmark — built by an LLM from scratch, it runs end-to-end
and exercises the full AI-native surface. **claudecodenodus** and **codexnodus**
push further into multi-agent and durable-service territory. **Infinity Claw** is the production target: the first company application to run
on the infrastructure Masterplan Infinite Weave built itself, exercising the Infinity
Algorithm through Nodus + AINDY in a real deployed system. A future Nodus coding
agent will be evaluated against tasks drawn from all of them.
