# Server Mode and Sessions

**Last reviewed:** 2026-12-02, against 6.1.0

Nodus can run as an HTTP service to execute code, manage sessions, and coordinate worker-backed task graphs.

## Canonical Surface

The canonical user-facing HTTP API is the surface exposed by `nodus serve`
and implemented in `src/nodus/services/server.py`. It is the only one: the
internal `nodus.services.api` app was removed (#1211).

## Start Server

```bash
nodus serve --port 7331
```

Install options:

- `pip install nodus-lang` keeps server dependencies optional. `nodus serve`
  still works and uses the built-in fallback HTTP server.
- `pip install "nodus-lang[server]"` installs the optional FastAPI/Uvicorn
  stack used when those packages are available.

Optional:
- `--host <host>` bind address (default `127.0.0.1`); `--port <port>` (default `7331`)
- `--trace` enables trace output
- `--worker-sweep-interval-ms <ms>` controls worker liveness checks
- `--allow-paths <paths>` sets the directories filesystem builtins may reach (see below)
- `--writable-paths <paths>` narrows writes to a subset of those (default: all of them)
- `--auth-token <token>` requires a Bearer token on all requests
- `--allow-input` permits `input()` in server mode (disabled by default)
- `--workflow-store-backend local|sqlite` and `--workflow-store-path <path>` choose the
  workflow run store. The path is the SQLite file, so `local` with a path is refused
  (#1209); set `NODUS_WORKFLOW_STORE_ROOT` to move the local store's directory.
  With neither flag, it is SQLite at `.nodus/workflow_framework.sqlite3`
  (or under `NODUS_RUN_STATE_ROOT`); `GET /health` reports which backend is in use.
Snapshot/restore/worker CLI helpers also accept `--auth-token <token>` to supply the Authorization header.

**The filesystem is confined by default (#843).** With no `--allow-paths`, filesystem
builtins reach only the server's working directory: `read_file("C:/Windows/win.ini")`
submitted to a default server is refused with `kind: "sandbox"` and
`read_file(path) blocked for path: 'C:/Windows/win.ini'`. `--allow-paths` replaces that
default. `NODUS_ALLOWED_PATHS` (path-separated, e.g. `C:\safe;D:\more` on Windows or
`/safe:/more` on Unix) replaces it when no flag is given: the listed paths become
the whole jail, and the working directory is no longer in it unless listed.
If `NODUS_SERVER_TOKEN` is set, clients must send `Authorization: Bearer <token>`.
Set `NODUS_SERVER_ALLOW_INPUT=1` to allow `input()` without the flag.

Binding to a non-local host requires an auth token; otherwise the server refuses to start.

### Submitted code is confined (#754)

Code sent to `POST /execute` — or to `/graph`, `/workflow/run`, `/goal/run` —
**cannot run subprocesses, open sockets or read the process environment** unless
the operator grants it. This matches `NodusRuntime` and deliberately does *not*
match `nodus run`: what deny-by-default protects is work you did not fully
author, and a script the developer wrote and chose to run is not that, while
source arriving over a socket is.

| Flag | Environment variable | Grants |
|---|---|---|
| `--allow-subprocess` | `NODUS_SERVER_ALLOW_SUBPROCESS` | `std:subprocess` |
| `--allow-network` | `NODUS_SERVER_ALLOW_NETWORK` | `std:http` and the network builtins |
| `--allow-env` | `NODUS_SERVER_ALLOW_ENV` | `std:env` |
| `--allowed-commands a,b` | `NODUS_SERVER_ALLOWED_COMMANDS` | narrows a subprocess grant to named executables |
| `--allowed-hosts a,b` | `NODUS_SERVER_ALLOWED_HOSTS` | narrows a network grant to named hosts |

```bash
# A server whose workflows post to Slack and do nothing else outbound.
nodus serve --auth-token "$TOKEN" --allow-network --allowed-hosts hooks.slack.com
```

Grant the narrowest set that works, and prefer the allowlist forms: the
difference between `--allow-network` and `--allow-network --allowed-hosts …` is
the difference between "this server may reach the internet" and "this server may
reach one host".

A refusal has `kind: "sandbox"` and names the capability that would grant it:

```
Blocked: subprocess execution is not granted; pass allow_subprocess=True to NodusRuntime (nodus serve: --allow-subprocess) to allow it
```

The message is shared with `NodusRuntime`, and the keyword in it is a published
contract downstream matches on (#443), so it names both: the embedding keyword,
and in parentheses the server flag. Through 6.1.0 it named only the keyword
([#1071](https://github.com/Masterplanner25/Nodus/issues/1071)); on those
versions, read `allow_subprocess=True` as `--allow-subprocess`.

Earlier releases had none of this: submitted code ran with all three permitted
and no flag could change it. If you are pinned to one, put the server behind a
proxy that authenticates and treat every caller as able to run arbitrary commands
as the server's user.

## Execution budget

Every submitted program runs under a wall-clock budget. The default is the
CLI's 200 ms, which suits a REPL and not a workflow that makes a real HTTP
call; through 5.13.0 nothing could raise it (#857), and a step that exceeded
it under a service hung the request rather than timing out (#862).

- **`nodus serve --time-limit SECS`** sets the server-wide ceiling, in seconds
  like `nodus run --time-limit`.
- A request may pass **`timeout_ms`** in its payload to ask for *less* than
  the ceiling — a bridge giving a webhook workflow 5 s while `/execute` keeps
  the default. It can never get more: the operator set the bound. A
  `timeout_ms` that is not a positive number of milliseconds is refused with
  `ok: false`, not silently ignored.
- A breach returns `ok: false` with `"Execution timed out"`, on every route.

The budget is computed in one place (`RuntimeService._budget`) and every
runner call in the service passes it; a test asserts on the source that none
is missing.

## Sessions
The server can create and reuse sessions. Sessions maintain VM state and memory across executions.

CLI helpers:
- `nodus snapshot <session>`
- `nodus snapshots`
- `nodus restore <snapshot>`

A session's memory and events are its own. `/memory`, `/tool/call`, `/agent/call`,
`/runtime` and `/runtime/events` take the session's id, as `session` in the JSON body or
`?session=` in the URL. Without one they answer for whatever ran last outside any session.
(Through 6.6.1 they answered for whatever ran last, another client's session included:
GHSA-v7q6-mggc-hf2m.)

This keeps clients from reading each other's state by accident. It does not keep one out:
`GET /sessions` lists every session's id, so any client the server accepts can name any
session. Run a server per client where they must not trust each other.

Snapshots are stored under the configured snapshot directory (see `config.py`).

The memory store, tools and agents have CLI clients too. Each talks to the
server, so a value one command writes is there for the next:

- `nodus memory-put <key> --json <value>`, `nodus memory-get <key>`,
  `nodus memory-delete <key>`, `nodus memory-keys`
- `nodus tool-call <tool> --json <payload>`, `nodus agent-call <agent> --json <payload>`

All of these take `--host`, `--port` and `--auth-token` (or `NODUS_SERVER_TOKEN`), and
`--session <id>` to act in that session (#1210): its memory, and not the memory shared by
requests that name none. An id the server does not have prints `Unknown session` and
exits 1.
With no server listening they print `Error: cannot reach a Nodus server at ...` and
exit 1. Until #1141 the memory, tool and agent commands acted on the CLI process's
own store, which ended with the process.

`nodus snapshot`, `snapshots`, `restore` and `nodus worker` report a missing server
the same way, and a worker whose server goes away mid-run exits 1 with that message;
before #1142 each printed a raw `ConnectionRefusedError` traceback. The worker flushes
its `worker_id=...` line, so a supervisor reading its output sees the id at once.

## Concurrent requests

Each request runs its program on a VM of its own, and gets only its own output. Requests
for one session share that session's VM, so they take turns. (Through 6.6.1 two clients
could receive each other's output: GHSA-v7q6-mggc-hf2m.)

## Worker Mode
Workers can connect to a server and execute tasks that specify a `worker` capability:

```bash
nodus worker --host 127.0.0.1 --port 7331
```

## HTTP Endpoints (High Level)
The server exposes JSON endpoints for:

- Execution and inspection:
  - Canonical: `/execute`, `/check`, `/ast`, `/dis`
  - Compatibility alias: `/disassemble` (same behavior as `/dis`)
- Task graphs:
  - Canonical: `/graph`, `/graph/run`, `/graph/plan`, `/graph/resume`
  - Compatibility aliases: `/plan_graph`, `/graph_plan`, `/resume_graph`
- Workflows/goals: `/workflow/run`, `/workflow/plan`, `/workflow/resume`, `/goal/run`, `/goal/plan`, `/goal/resume`
- Tooling services: `/tool/call`, `/agent/call`, `/memory`
- Sessions and snapshots: `/session`, `/snapshot`, `/restore`
- Workers: `/worker/register`, `/worker/poll`, `/worker/heartbeat`, `/worker/result`

Also served, and checked against a running server:

| Endpoint | Returns |
|---|---|
| `GET /health` | `status`, `version` and the `workflow_store` backend and path |
| `GET /runtime` | scheduler counters, `event_count`, the last `workflow_sweep` |
| `GET /runtime/events` | `{"ok": true, "events": [...]}`, the event window (`RUNTIME_EVENTS.md`) |
| `GET /sessions` | `{"sessions": [...]}` |
| `GET /snapshots` | `{"snapshots": [...]}`, as `nodus snapshots` prints |
| `GET /memory` | the memory store's keys |
| `GET /workflow/runs` | `{"runs": [...]}`, the run records |
| `GET /workflow/runs/<graph_id>` | `{"ok": true, "run": {...}}`, one run record |
| `GET /workflow/checkpoints/<graph_id>` | `{"ok": true, "checkpoints": [...]}` |
| `POST /workflow/deliver` | delivers an event (`event_type`, optional `correlation_key`) to waiting runs |
| `POST /workflow/replay` | replays a stored run by `graph_id`, as `nodus workflow replay` does |

Payloads are JSON and typically accept `code`, `filename`, and optional `session` id. `filename` is a label and says where relative imports start; it cannot move imports outside the server's project or its `--allow-paths` folders. See `server.py` for exact request/response shapes.

**`/workflow/run` and `/goal/run` run the flow the program defines — once.**
The program is executed first; if it already started a flow itself
(`run_workflow(w)`, `run_goal(g)`, or `goal … over …`), that run is what the
response reports — `graph_id`, `result.steps` and the rest — and nothing
further is started. A program that only *defines* a flow is run for it. Before
#858 a self-running program had every step executed twice, and the response
named the second run. `nodus workflow run` / `nodus goal run` take the same
path and behave the same way.
