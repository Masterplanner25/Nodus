# Real-World Integration: Agent Orchestration with WAIT/RESUME

This guide shows how to build a production-shaped AI agent execution loop
using Nodus as the orchestration layer. It covers the architectural boundary
between `.nd` and Python, the WAIT/RESUME approval gate pattern, event-driven
flow resumption, and dynamic workflow generation from intent.

**Prerequisites:** Read [embedding-nodus.md](embedding-nodus.md) and
[workflows-and-tasks.md](workflows-and-tasks.md) first. This guide does not
re-explain `NodusRuntime`, `workflow { }`, or step syntax — it shows how they
compose in a real system.

**Example application:** the snippets are drawn from an example host
application that does not ship with Nodus. They are excerpts: they assume the
host defines `os`, `logger` and a `PROJECT_ROOT` constant.

---

## The scenario

An AI agent execution loop — call it AINDY — needs to:

1. Analyze a goal
2. Pause for human approval before execution
3. Execute only if approved
4. Evaluate the result

This is a common pattern: orchestration with a governance gate. The loop
must survive process restarts (durable state), handle retries on failure
(crash-safe attempt tracking), and be event-driven on the resume side
(no polling). It needs to scale to indefinitely long waits — hours or days
between human approval events.

---

## Architecture: what Nodus owns vs what the host owns

The most important decision in any Nodus integration is where to draw the line.

| Concern | Owner | Why |
|---------|-------|-----|
| DAG execution order | Nodus `.nd` | `step after` is the primitive |
| Retry + attempt tracking | Nodus `.nd` | `step with { retries }` writes to durable graph JSON |
| WAIT / RESUME protocol | Nodus `.nd` | `workflow_wait()` / `workflow_resume_payload()` are native builtins |
| Checkpoints | Nodus `.nd` | `checkpoint "label"` persists to graph JSON |
| Event routing (which run to resume) | Python host | Nodus has no event-bus primitive |
| Outcome scoring / strategy learning | Python host | No ML primitive in Nodus |
| Policy / governance enforcement | Python host | No capability-check primitive |
| Intent → workflow compilation | Python host | No "compile plan to workflow" primitive |
| Auth on resume | Python host / API layer | Cannot be expressed in DSL |

Nodus owns the orchestration shell. Python owns everything that requires
application-specific logic, external state, or security enforcement.

---

## Part 1: The workflow

### Linear variant

```nodus
workflow aindy_execute {
    state confidence = 0

    step analyze with { retries: 3, retry_delay_ms: 500 } {
        checkpoint "after_analyze"
        return 1
    }

    step execute after analyze {
        checkpoint "after_execute"
        return analyze + 1
    }

    step evaluate after execute {
        confidence = 90
        return confidence
    }
}

let result = run_workflow(aindy_execute)
```

`step analyze with { retries: 3, retry_delay_ms: 500 }` — attempt count is
written to `.nodus/graphs/<id>.json` on every failure. A process crash between
retries does not reset the counter. This fixes the most common prototype bug:
an in-memory dict that resets to zero on restart.

The retries are honoured on whichever entry point you call — `run_workflow_code`
below, `NodusRuntime`, the CLI, or `run_workflow()` from inside the script. Up to
v4.2.0 only `nodus workflow-run` ran them; every other path made one attempt and
returned `ok: True` (#392).

`checkpoint "after_analyze"` — records a recovery point in the graph JSON.
After a process restart, the host can resume from the last checkpoint rather
than re-running steps that already succeeded.

`state confidence = 0` — workflow-level mutable state persisted in the graph
JSON after each step. Downstream steps can read it.

### Gated variant with WAIT/RESUME

```nodus
workflow aindy_gated_execute {
    state confidence = 0
    state approved = false

    step analyze with { retries: 3, retry_delay_ms: 500 } {
        checkpoint "after_analyze"
        return 1
    }

    step gate after analyze {
        return workflow_wait("aindy.approval.granted", "approve-aindy", {kind: "aindy_approval"})
    }

    step execute after gate {
        let payload = workflow_resume_payload()
        if (payload == nil) {
            throw "Execution blocked: no approval payload received"
        }
        approved = payload["approved"]
        if (approved == false) {
            throw "Execution blocked: approval denied"
        }
        checkpoint "after_execute"
        return 1
    }

    step evaluate after execute {
        confidence = 90
        return confidence
    }
}
```

`workflow_wait("aindy.approval.granted", "approve-aindy", {kind: "aindy_approval"})` — suspends
the flow run and records the wait in the store. The run status becomes
`"waiting"`. No timeout is set, so the wait is indefinite — required for
long-lived human-approval flows. To time-box, pass a `deadline_ms` as the
fourth argument.

`workflow_resume_payload()` — retrieves the dict the host passed in the
resume call. This is how the human's decision (approved/denied) crosses from
the Python event router into the Nodus step body.

**Declare what that payload must contain.** Argument 2 also accepts an options
map, and `schema` types the payload a resume has to deliver:

```nd
workflow approval_flow {
    step approve {
        return workflow_wait("aindy.approval.granted", {
            correlation_key: "approve-aindy",
            schema: {approved: "bool", note: "string"}
        })
    }
}
```

A resume whose payload does not match is refused **at the resume call**, the way
a mismatched `event_type` already is:

```
{"ok": false,
 "error": "Wait payload does not match the declared schema: argument 'approved'
           must be a boolean. 'aindy.approval.granted' declares {approved, note}."}
```

That puts the failure on the caller that sent the wrong thing rather than inside
the step that trusted it — which matters most for exactly this pattern, where the
sender is a separate process and the step may have been waiting for days.

The map form carries every option (`correlation_key`, `payload`, `deadline_ms`,
`schema`); a **string** in argument 2 is still `correlation_key`, so nothing
already written changes. Declaring no schema accepts anything, as before.

> **A waiting run is advanced by a payload, not by a checkpoint.**
> `resume_workflow(id, {payload})` satisfies the wait and the run moves on.
> `resume_workflow(id, "checkpoint")` — a checkpoint *alone* — is **refused**
> (#482): a rollback re-enters the waiting step from the top, which re-arms the
> wait, so the call could only ever no-op. Before the refusal existed it
> returned a healthy-looking `"status": "waiting"` result and silently did
> nothing.

### Rejecting a draft: replay with feedback

The other thing a reviewer wants is not "advance" but **"go back and try
again"**. Pass the checkpoint *and* a payload:

```python
resume_nd(graph_id, "before_draft", {"feedback": "too formal, try again"})
```

The run replays from that checkpoint, the replayed step reads the feedback
through `workflow_resume_payload()`, and the flow parks at its wait again ready
for the next review. Post-wait steps do **not** run, so a side-effecting
`publish` cannot fire on a rejection.

The two calls answer different questions, and the checkpoint argument is what
distinguishes them:

| Call | Meaning |
|---|---|
| `resume_workflow(id, {...})` | approve: satisfy the wait, run the rest |
| `resume_workflow(id, "cp", {...})` | reject: replay from `cp` with feedback, park again |
| `resume_workflow(id, "cp")` | refused — nothing would change |

A checkpoint the run has not reached yet, or a typo, fails with
`Checkpoint not found` rather than doing something surprising.

> This was refused between 5.5.0 and 5.14.0 (#870). The refusal's stated reason
> was that the payload would be "silently discarded", which was not what
> happened — the payload reached the replayed step; what it did not do was
> satisfy the wait. If you are on one of those versions, the workaround is two
> calls: satisfy the wait with a payload your post-wait steps gate on, then roll
> back. Note that this runs every post-wait step, which is why it is a
> workaround and not the recipe.

The `gate` step is a pure orchestration step — it does nothing except park the
flow until the external signal arrives. The `execute` step reads the payload
and decides whether to proceed. The design keeps the policy logic in the step
body and the routing logic in the host.

---

## Part 2: The embedded bridge

### Why embedded, not serve mode

Nodus can run as a standalone HTTP server (`nodus serve`) or as an embedded
library. This example uses embedded for three reasons:

1. The event router needs to call `resume_workflow()` synchronously inside
   the same process — no HTTP round-trip.
2. The sweep loop rehydrates waiting runs in-process after restarts.
3. The host's DB sessions for outcome tracking live in the same process;
   embedded mode keeps the import graph coherent.

For horizontal scaling across multiple workers, put a distributed work queue
in front of the bridge and keep the embedded runtime per-worker. Switching to
serve mode adds a network hop per resume and requires running the Nodus server
as a separate process.

### Store and runner setup

```python
from nodus_lang_workflow.runner import (
    WorkflowFrameworkRunner,
    configure_default_workflow_runner,
)
from nodus_lang_workflow.store import LocalWorkflowStore, SQLiteWorkflowStore

def _make_store():
    if os.environ.get("AINDY_STORE_BACKEND") == "sqlite":
        return SQLiteWorkflowStore(path=".nodus/aindy.sqlite3")
    return LocalWorkflowStore(root=".nodus/workflow_framework")

_store = _make_store()
_runner = WorkflowFrameworkRunner(_store)
configure_default_workflow_runner(runner=_runner)
```

`configure_default_workflow_runner(runner=_runner)` makes `run_workflow_code`
and `resume_workflow` below record runs in `_store`. Without it they use the
default store — SQLite at `.nodus/workflow_framework.sqlite3` since 6.0.0
(#797) — and `_runner` never sees the runs they start, so the event router and
the sweep below find nothing.

`LocalWorkflowStore` writes one JSON file per run under the store root —
suitable for development and single-process deployments. `SQLiteWorkflowStore`
is cross-process safe and better for restarts under load. For Postgres-backed
multi-worker deployments, subclass `WorkflowStore` and pass it to the runner.

### Running a workflow file

```python
from nodus.tooling.runner import run_workflow_code
from nodus.cli import cli as nodus_cli
from nodus.vm.vm import VM

def _fresh_vm(source_path=None):
    return VM([], {}, code_locs=[], source_path=source_path)

def run_nd_file(nd_path, initial_globals=None):
    # SEC-001: authenticate before calling this.
    with open(nd_path, encoding="utf-8") as fh:
        source = fh.read()

    vm = _fresh_vm(source_path=nd_path)
    if initial_globals:
        for key, value in initial_globals.items():
            vm.globals[key] = value

    with nodus_cli._project_root_context(PROJECT_ROOT):
        result, _vm = run_workflow_code(
            vm, source, filename=nd_path, project_root=PROJECT_ROOT
        )
    return result
```

`initial_globals` — the mechanism for passing host-side values into the
workflow. The `.nd` step bodies read them as ordinary Nodus variables.
This is the bridge for pre-computed values (goals, configuration) that
the host knows before the workflow starts.

`_project_root_context` — sets the project root so graph JSON and bytecode
cache resolve correctly relative to the service working directory.

### Resuming a waiting run

```python
from nodus.tooling.runner import resume_workflow as nodus_resume_workflow

def resume_nd(graph_id, checkpoint=None, resume_payload=None,
              event_type=None, correlation_key=None):
    # SEC-001: authenticate and verify caller is permitted to resume graph_id.
    with nodus_cli._project_root_context(PROJECT_ROOT):
        result, _vm = nodus_resume_workflow(
            graph_id,
            checkpoint,
            resume_payload=resume_payload,
            event_type=event_type,
            correlation_key=correlation_key,
        )
    return result
```

`result["ok"]` is `false` when the resume was refused: a run that does not
exist, a checkpoint alone on a waiting run, a payload that fails the declared
schema, a run another process has claimed. `result["error"]["message"]` says
why, and `result["result"]` holds the runner's answer as it gave it. Through
6.1.0 a refusal came back with `ok: true` and only the nested answer said
otherwise (#1110).

### The sweep loop

After a process restart, waiting flow runs are not in memory. The sweep loop
discovers them from the store and rehydrates them into the scheduler so they
can receive resume events.

```python
import threading, time

class SweepLoop:
    def __init__(self, interval_s=30.0):
        self._interval = interval_s
        self._stop = threading.Event()

    def start(self):
        t = threading.Thread(target=self._loop, daemon=True, name="aindy-sweep")
        t.start()

    def _loop(self):
        while not self._stop.wait(timeout=self._interval):
            try:
                now_ms = int(time.time() * 1000)
                with nodus_cli._project_root_context(PROJECT_ROOT):
                    _runner.sweep(lambda _record: _fresh_vm(), now_ms=now_ms)
            except Exception as exc:
                logger.error("Sweep error: %s", exc)

sweep_loop = SweepLoop(interval_s=30)
```

Always call `sweep_loop.start()` before accepting any traffic. Skipping it
means runs that were in `"waiting"` status when the process last shut down
will never receive resume events after restart.

If the host embeds with `NodusRuntime`, sweep with `runtime.sweep(min_idle_ms=...)`
rather than a runner and a hand-built VM. It builds each VM the way the runtime
builds every VM, so resumed code gets your registered functions and stays under
your confinement. The bare `VM([], {})` above has neither, and is permissive by
default (#908, `embedding-nodus.md` §11).

---

## Part 3: Routing events to waiting flows

Nodus provides the WAIT/RESUME contract. Routing — matching an arriving event
to the correct waiting run — is the host's job.

```python
from nodus_lang_workflow.runner import WorkflowFrameworkRunner

class EventRouter:
    def __init__(self, runner: WorkflowFrameworkRunner):
        self._runner = runner

    def route_event(self, event_type, correlation_key, payload):
        # 1. Query waiting runs — short-lived session, closed before any resume.
        waiting = self._runner.list_runs_filtered(statuses={"waiting"})
        targets = [
            r for r in waiting
            if r.wait is not None
            and r.wait.event_type == event_type
            and r.wait.correlation_key == correlation_key
        ]
        run_ids = [r.run_id for r in targets]

        # 2. Resume each run in isolation.
        resumed = []
        for run_id in run_ids:
            vm = _fresh_vm()
            result = self._runner.resume_workflow(
                vm,
                run_id,
                resume_payload=payload,
                event_type=event_type,
                correlation_key=correlation_key,
                rebuild_graph=vm._rebuild_workflow_graph,
            )
            if result.get("ok") is not False:
                resumed.append(run_id)
        return resumed
```

The session that queries waiting runs is closed before any resume begins.
Opening one session for the query and then calling `resume_workflow()` (which
opens its own session internally) inside the same session causes nested
sessions on the same connection — a deadlock hazard on `commit()` that the
prototype had. Closing the query session first eliminates it entirely.

`list_runs_filtered` is a runner method; the store has no such method.

A successful `resume_workflow` returns the workflow result map, which has no
`ok` key. A refused one returns `{"ok": False, "error": ...}`. So test
`result.get("ok") is not False`, not `result.get("ok")`.

`rebuild_graph=vm._rebuild_workflow_graph` — pass the VM's own bound method
directly. Do not wrap it in a lambda; the method requires two arguments
(`graph_id`, `state`) and must be the same VM instance used for the resume.

---

## Part 4: Generating workflows from intent

When the exact workflow structure is not known at write time, the host can
generate `.nd` source dynamically and feed it to the bridge.

```python
def compile_plan_to_nd(plan, flow_name="dynamic_flow"):
    steps = plan.get("steps", [])
    lines = [f"workflow {flow_name} {{"]
    for i, step in enumerate(steps):
        dep = f" after {steps[i-1]}" if i > 0 else ""
        lines += [
            f"    step {step}{dep} {{",
            f'        checkpoint "after_{step}"',
            f"        return {steps[i-1] + ' + 1' if i > 0 else '1'}",
            "    }",
            "",
        ]
    lines.append("}")
    return "\n".join(lines)

def execute_intent(intent_data):
    intent_type = intent_data.get("intent", "unknown")
    enforce_policy(intent_type, intent_data)   # host-side, before compilation
    plan = generate_plan_from_intent(intent_data)
    nd_source = compile_plan_to_nd(plan, flow_name=f"aindy_{intent_type}")
    return run_nd_source(nd_source, initial_globals={"intent": intent_data})
```

The generated `.nd` source is an orchestration shell — it provides DAG
ordering, retry tracking, and checkpoints. Step bodies read host-provided
values from `initial_globals`. A name there must not be a keyword: `goal` is
one, so a step body that reads `goal` is a syntax error. To call back into the
host, register functions with `NodusRuntime.register_function`; a plain Python
callable in `initial_globals` fails with `Cannot call non-function`. Nodus
executes the structure; Python provides the logic.

Policy enforcement runs before compilation so blocked intent types never
become running workflow runs. This is the same boundary as
`AINDY/runtime/nodus_security.py` in the full aindy-runtime.

---

## Two flags to carry everywhere

### SEC-001 — auth at the API layer

`run_nd_file()`, `run_nd_source()`, and `resume_nd()` do not enforce
authentication. The `.nd` file cannot enforce it either. Every call into
the bridge must be gated by an auth check in the API layer — a FastAPI
dependency, middleware, or decorator — before the bridge function is invoked.

For resume specifically: verify the caller is permitted to resume the
specific `graph_id` they are requesting, not just that they hold a valid
token. Unchecked resume endpoints allow arbitrary workflow manipulation.

### SCHED-001 — always start the sweep loop

`workflow_wait()` without a `deadline_ms` argument waits indefinitely. When
the process restarts, those waiting runs exist in the store but are not in
memory. Without `sweep_loop.start()`, they are stranded — they can never
receive resume events.

Call `sweep_loop.start()` at service startup, before the first request is
accepted. In a multi-worker deployment, every worker runs its own sweep loop;
the store backend (SQLite or Postgres) serializes concurrent sweep attempts.

**Without a service, `nodus workflow sweep` does one pass** — the same one, from
the command line. Point a cron at it and waiting runs are no longer stranded
between processes. The run's own deadline decides what is due, so the cron's
period bounds latency rather than correctness.

### A deadline that resumes instead of failing

By default a `deadline_ms` that passes is an **error**: the event never arrived,
and the run is dead-lettered. `on_timeout: "resume"` reads the deadline the other
way — as a **schedule**:

```nd
workflow deferred {
    step park { return workflow_wait("later", {deadline_ms: 3600000i, on_timeout: "resume"}) }
    step work after park { return "ran an hour later, in whichever process swept" }
}
```

The run parks, the process exits, and the next sweep — minutes or hours later, in
an unrelated process — releases the wait and carries the workflow on from where it
stopped. That is self-scheduling across a process lifetime with no host code.

Three things worth knowing:

* **Nothing auto-starts.** The sweep is an explicit command or an explicit
  `sweep_loop`. A run record carries the program's whole source, so a runtime that
  rehydrated on startup would execute whatever the working directory's store
  happened to hold.
* **The step re-runs on resume.** It is the same resume path an event delivery
  uses, so a step that should not park twice must say so — check
  `workflow_resume_payload()`, or split the wait into its own step as above.
* **`"fail"` is still the default**, and every wait written before this behaves
  exactly as it did.

### Delivering the event when you have no `graph_id`

The sweep above handles a deadline. For a wait that is genuinely waiting on the
outside world — a webhook, a queue message, a human clicking approve — the event
has to be delivered, and the delivering process is usually not the one that
started the run.

Every resume path takes a `graph_id`. A webhook receiver has an **event type**:

```bash
nodus workflow deliver order.paid --correlation-key cust-42 --payload '{"amount": 4200}'
```

`POST /workflow/deliver` takes the same fields (`event_type`, `correlation_key`,
`resume_payload`, `all_matching`), and a Python host can call
`runner.deliver_event(vm_factory, "order.paid", correlation_key="cust-42")`
directly. The run's wait is matched by its own `event_type`, so the dispatcher
never needs to have seen the run.

That closes the middle of the three steps this used to require of a host —
receive the event, *find the run*, resume it. The first and third are still
yours, and the third deliberately so: this is an explicit call for the same
reason the sweep is.

Two behaviours to design around:

* **More than one run waiting on the same event type is refused, not guessed.**
  The error lists the candidates. Give each parked run a `correlation_key` — an
  order id, a tenant, a session — and deliver against that. `--all` fans out to
  every match when that is genuinely what you mean. The CLI exits `2` for an
  ambiguity and `1` for a delivery that failed, so a retrying cron can tell the
  difference between "try again" and "this will never succeed as asked".
* **Matching nothing is a success with an empty `matched` list.** The event can
  beat the run into the store, or arrive after it completed. Check the count if
  you need to distinguish those; do not read a non-zero exit for it.

---

## Running the full example

The example application (not shipped with Nodus) includes `host/db_models.py`
(SQLAlchemy models for outcome tracking and strategy learning) and
`host/strategy.py` (best-score selection across past runs) — two
purely host-side subsystems that have no Nodus equivalent.

```bash
# Install dependencies (nodus_lang_workflow ships inside nodus-lang)
pip install nodus-lang sqlalchemy psycopg2-binary

# Run the linear flow
python -c "
from host.bridge import run_nd_file, sweep_loop
sweep_loop.start()
result = run_nd_file('nodus/aindy_core.nd')
print(result)
"

# Run the gated flow and approve it
python -c "
from host.bridge import run_nd_file, sweep_loop
from host.event_router import EventRouter
from host.bridge import _runner
sweep_loop.start()
result = run_nd_file('nodus/aindy_core.nd', initial_globals={'_run_gated': True})
print('Waiting:', result)
router = EventRouter(_runner)
router.route_event('aindy.approval.granted', 'approve-aindy', {'approved': True})
"
```

For a reference implementation that shows these patterns running at
production scale (Redis pub/sub, Postgres-backed store, distributed workers,
FastAPI endpoints, platform UI), see `C:\dev\aindy-runtime`.

For a complementary example using **serve mode** instead of embedded — where a
thin FastAPI shell drives `nodus serve` via HTTP, handles request-level auth, and
maintains a durable SQL audit log — see
[`examples/webhook_bridge/`](../../examples/webhook_bridge/).

---

## Where this fits in the guide

| Guide | What it covers |
|-------|---------------|
| [embedding-nodus.md](embedding-nodus.md) | `NodusRuntime` API, `run_source`, sandbox, `register_function` |
| [workflows-and-tasks.md](workflows-and-tasks.md) | `workflow { }` DSL, steps, state, checkpoints, retries |
| **This guide** | Embedding + workflows together; WAIT/RESUME; event routing; dynamic `.nd` generation |
| [ai-primitives.md](ai-primitives.md) | `std:tool`, `std:effects`, `std:retry`, `std:circuit_breaker` |

<!--
TESTED 2026-12-02 against nodus-lang 6.1.0 (main, dev source).
Linear and gated workflows, the schema-typed wait, the deferred
`on_timeout: "resume"` wait, and the Python bridge (store setup,
run_nd_file, resume_nd, EventRouter, sweep) were run in a scratch project.
`nodus workflow deliver` and `nodus workflow sweep` were run from the CLI.

F1: Since 6.0.0 the default workflow store is SQLite (#797). The bridge built
    its own LocalWorkflowStore, so runs started by run_workflow_code landed in
    the default store and `_runner` never saw them: the router found 0 waiting
    runs. Fixed by configure_default_workflow_runner(runner=_runner).
F2: `runner.store.list_runs_filtered` raised AttributeError
    ('LocalWorkflowStore' object has no attribute 'list_runs_filtered'). It is
    a WorkflowFrameworkRunner method.
F3: WorkflowFrameworkRunner.resume_workflow returns the bare result map on
    success (no "ok" key) and {"ok": False, ...} on refusal, so
    `if result.get("ok")` never counted a resumed run.
F4: tooling.runner.resume_workflow wrapped the refusal: the outer dict said
    ok=True and the refusal ({"ok": false, "error": ...}) was in
    result["result"]. Seen for checkpoint-only resume, a missing checkpoint
    and a schema mismatch. Fixed in #1110: the outer ok is false, with a
    workflow_error naming the refusal.
F5: `goal` is a keyword; initial_globals={"goal": ...} cannot be read from a
    step body ("Unexpected 'GOAL' in expression"). A Python callable in
    initial_globals is not callable ("Cannot call non-function").
F6: `nodus-lang-workflow` is not a separate distribution; nodus_lang_workflow
    is a package inside nodus-lang. The example application path the guide
    named (C:\dev\sed) does not exist; its host/ files were not checked.
Confirmed as written: schema refusal text; checkpoint-only refusal;
checkpoint+payload replays and parks again without running post-wait steps;
`Checkpoint not found: <label>`; deliver exits 2 on ambiguity, 0 with an empty
`matched` list; sweep releases an on_timeout:"resume" wait; workflow_wait's
4th positional argument is deadline_ms; attempts are recorded per task in
.nodus/graphs/<id>.json.
-->
