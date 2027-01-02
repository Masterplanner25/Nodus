"""Canonical HTTP service surface for Nodus.

This module defines the user-facing HTTP API exposed by ``nodus serve``.
It is the canonical server surface referenced by tests and runtime docs,
whether the process is served through the built-in HTTP server or the
FastAPI/Uvicorn path selected at runtime.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import warnings
import threading
from functools import wraps
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse
from nodus.support.version import VERSION
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from nodus.support.config import SERVER_HOST, SERVER_PORT, SESSION_TIMEOUT_MS, MAX_SESSIONS, WORKER_SWEEP_INTERVAL_MS, EXECUTION_TIMEOUT_MS
from nodus.tooling.runner import (
    agent_call_result,
    build_ast,
    check_source,
    disassemble_source,
    memory_delete_result,
    memory_get_result,
    memory_keys_result,
    memory_put_result,
    run_in_vm,
    run_graph_code,
    run_goal_code,
    plan_graph_code,
    plan_goal_code,
    resume_graph_in_vm,
    resume_goal_in_vm,
    replay_workflow_in_vm,
    resume_workflow_in_vm,
    run_workflow_code,
    plan_workflow_code,
    workflow_checkpoints,
    tool_call_result,
)
from nodus.result import Result, normalize_filename
from nodus.runtime.import_root import limit_imports, working_root
from nodus.runtime.capability import SANDBOX_DEFAULT, resolve_allowed_paths
from nodus.runtime.errors import NodusRuntimeError
from nodus.runtime.diagnostics import LangRuntimeError
from nodus.services.graph_metadata import graph_metadata
from nodus.runtime.sessions import SessionManager
from nodus.runtime.snapshots import SnapshotManager
from nodus.vm.vm import VM
import time
from nodus.orchestration.task_graph import get_registered_vm, register_graph_vm, set_default_dispatcher
from nodus_lang_workflow.runner import (
    configure_default_workflow_runner,
    get_default_workflow_runner,
    register_retry_sweeper,
    unregister_retry_sweeper,
)


class WorkerManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._workers: dict[str, set[str]] = {}
        self._worker_last_seen: dict[str, float] = {}
        self._worker_seen: dict[str, bool] = {}
        self._startup_grace_ms = 250.0
        self._jobs_by_capability: dict[str, list[dict]] = {}
        self._any_jobs: list[dict] = []
        self._inflight: dict[str, dict] = {}
        self._job_counter = 0
        self._timeout_ms = 2000
        self._capability_wait_ms = 2000
        self._worker_heartbeat_timeout_ms = 5000
        self.force_dispatch = False
        self.event_bus = None

    def _emit_event(self, event_type: str, data: dict | None = None) -> None:
        if self.event_bus is None:
            return
        self.event_bus.emit_event(event_type, data=data)

    def _is_expired(self, last_seen: float, now: float, *, grace_ms: float | None = None) -> bool:
        timeout_ms = self._worker_heartbeat_timeout_ms
        if grace_ms is None:
            grace_ms = min(10.0, timeout_ms * 0.5)
        return (now - last_seen) * 1000.0 > (timeout_ms + grace_ms)

    def register(self, capabilities: list[str] | None = None) -> str:
        with self._lock:
            worker_id = f"w_{len(self._workers) + 1}"
            caps = {cap for cap in (capabilities or []) if isinstance(cap, str)}
            self._workers[worker_id] = caps
            self._worker_last_seen[worker_id] = time.monotonic()
            self._worker_seen[worker_id] = False
            self.force_dispatch = True
            self._cond.notify_all()
            return worker_id

    def has_workers(self) -> bool:
        with self._lock:
            return bool(self._workers)

    def heartbeat(self, worker_id: str) -> dict:
        with self._cond:
            now = time.monotonic()
            self._expire_workers(now)
            if worker_id not in self._workers:
                return {"ok": False, "dead": True}
            self._worker_last_seen[worker_id] = now
            self._worker_seen[worker_id] = True
            return {"ok": True}

    def submit(
        self,
        task_id: str,
        args: list,
        execute_fn,
        delay_ms: float = 0.0,
        requirement: str | None = None,
        requirement_timeout_ms: float | None = None,
    ):
        with self._cond:
            if not self.force_dispatch and requirement is None:
                return execute_fn()
            self._expire_workers(time.monotonic())
            if requirement:
                timeout_ms = self._capability_wait_ms if requirement_timeout_ms is None else float(requirement_timeout_ms)
                deadline = time.monotonic() + (timeout_ms / 1000.0)
                while not any(requirement in caps for caps in self._workers.values()):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        err = RuntimeError(f"No workers registered with capability: {requirement}")
                        setattr(err, "worker_requirement", requirement)
                        setattr(err, "worker_timeout_ms", float(timeout_ms))
                        return err
                    self._cond.wait(timeout=min(0.1, remaining))
            self._job_counter += 1
            job_id = f"job_{self._job_counter}"
            job = {
                "job_id": job_id,
                "task_id": task_id,
                "args": args,
                "execute_fn": execute_fn,
                "delay_until": time.monotonic() + (delay_ms / 1000.0),
                "enqueued_at": time.monotonic(),
                "requirement": requirement,
                "result": None,
                "done": False,
                "assigned_at": None,
            }
            if requirement:
                self._jobs_by_capability.setdefault(requirement, []).append(job)
            else:
                self._any_jobs.append(job)
            self._cond.notify_all()
            while not job["done"]:
                self._cond.wait(timeout=0.1)
            return job["result"]

    def _expire_workers(self, now: float, polling_worker_id: str | None = None) -> bool:
        dead_workers = []
        worker_count = len(self._workers)
        for worker_id, last_seen in list(self._worker_last_seen.items()):
            if not self._is_expired(last_seen, now):
                continue
            if polling_worker_id is not None and worker_id != polling_worker_id and not self._worker_seen.get(worker_id, False):
                continue
            if polling_worker_id is not None and worker_id == polling_worker_id:
                if not self._worker_seen.get(worker_id, False) and worker_count > 1:
                    continue
                dead_workers.append(worker_id)
                continue
            if not self._worker_seen.get(worker_id, False):
                timeout_ms = self._worker_heartbeat_timeout_ms
                grace_ms = min(10.0, timeout_ms * 0.5)
                expire_after = max(timeout_ms + grace_ms, self._startup_grace_ms)
                if (now - last_seen) * 1000.0 <= expire_after:
                    continue
            dead_workers.append(worker_id)
        if not dead_workers:
            return False
        requeued = False
        for worker_id in dead_workers:
            self._workers.pop(worker_id, None)
            self._worker_last_seen.pop(worker_id, None)
            self._worker_seen.pop(worker_id, None)
            self._emit_event("worker_dead", {"worker_id": worker_id})
        for job_id, job in list(self._inflight.items()):
            if job.get("assigned_worker") in dead_workers:
                self._inflight.pop(job_id, None)
                job["assigned_at"] = None
                job["assigned_worker"] = None
                self._requeue(job)
                self._emit_event("task_requeued", {"task_id": job.get("task_id"), "job_id": job_id})
                requeued = True
        self._cond.notify_all()
        return requeued

    def sweep(self) -> None:
        with self._cond:
            self._expire_workers(time.monotonic())

    def _requeue(self, job: dict) -> None:
        requirement = job.get("requirement")
        if requirement:
            self._jobs_by_capability.setdefault(requirement, []).append(job)
        else:
            self._any_jobs.append(job)

    def _find_ready(self, queue: list[dict], now: float):
        for idx, job in enumerate(queue):
            if job["delay_until"] <= now:
                return idx, job
        return None, None

    def _next_job(self, capabilities: set[str], now: float):
        candidates: list[tuple[float, dict, list[dict], int]] = []
        for cap in sorted(capabilities):
            queue = self._jobs_by_capability.get(cap, [])
            idx, job = self._find_ready(queue, now)
            if job is not None:
                candidates.append((job["enqueued_at"], job, queue, idx))
        idx, job = self._find_ready(self._any_jobs, now)
        if job is not None:
            candidates.append((job["enqueued_at"], job, self._any_jobs, idx))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0])
        _ts, job, queue, idx = candidates[0]
        queue.pop(idx)
        return job

    def poll(self, worker_id: str) -> dict:
        with self._cond:
            now = time.monotonic()
            if worker_id in self._workers:
                last_seen = self._worker_last_seen.get(worker_id, now)
                if not self._is_expired(last_seen, now, grace_ms=0.0):
                    self._worker_last_seen[worker_id] = now
            self._expire_workers(now, polling_worker_id=worker_id)
            if worker_id not in self._workers:
                return {"job_id": None}
            self._worker_last_seen[worker_id] = now
            self._worker_seen[worker_id] = True
            for job in self._inflight.values():
                if job.get("assigned_worker") == worker_id:
                    return {"job_id": job["job_id"], "task_id": job["task_id"], "args": job["args"]}
            for job in list(self._inflight.values()):
                if job["assigned_at"] and (now - job["assigned_at"]) * 1000.0 > self._timeout_ms:
                    job["assigned_at"] = None
                    self._requeue(job)
            job = self._next_job(self._workers.get(worker_id, set()), now)
            if job is not None:
                job["assigned_at"] = now
                job["assigned_worker"] = worker_id
                self._inflight[job["job_id"]] = job
                return {"job_id": job["job_id"], "task_id": job["task_id"], "args": job["args"]}
            return {"job_id": None}

    def wait_for_job(self, worker_id: str, timeout: float = 10.0) -> dict:
        """Block until a job is available for worker_id, then return it.

        Uses the condition variable that submit() already notifies, so there
        is no polling delay and no race between enqueue and wakeup.
        Mirrors poll() logic: checks _inflight for already-assigned jobs
        first, then tries to dequeue a new job from the capability queues.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                now = time.monotonic()
                if worker_id not in self._workers:
                    return {"job_id": None}
                self._worker_last_seen[worker_id] = now
                self._worker_seen[worker_id] = True
                for job in self._inflight.values():
                    if job.get("assigned_worker") == worker_id:
                        return {"job_id": job["job_id"], "task_id": job["task_id"], "args": job["args"]}
                job = self._next_job(self._workers.get(worker_id, set()), now)
                if job is not None:
                    job["assigned_at"] = now
                    job["assigned_worker"] = worker_id
                    self._inflight[job["job_id"]] = job
                    return {"job_id": job["job_id"], "task_id": job["task_id"], "args": job["args"]}
                remaining = deadline - now
                if remaining <= 0:
                    return {"job_id": None}
                self._cond.wait(timeout=min(0.1, remaining))

    def result(self, worker_id: str, job_id: str, status: str, result=None) -> dict:
        with self._cond:
            if worker_id in self._workers:
                self._worker_last_seen[worker_id] = time.monotonic()
            job = self._inflight.pop(job_id, None)
            if job is None:
                return {"ok": False}
            if status == "execute":
                try:
                    result = job["execute_fn"]()
                except Exception as err:
                    result = err
            job["result"] = result
            job["done"] = True
            self._cond.notify_all()
            return {"ok": True}

try:
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    FASTAPI_AVAILABLE = True
except Exception:
    FASTAPI_AVAILABLE = False

try:
    import uvicorn

    UVICORN_AVAILABLE = True
except Exception:
    UVICORN_AVAILABLE = False


def _parse_optional_bool(value) -> bool | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return None


#: How long `RuntimeService.close()` waits for its sweeper to finish (#632).
#:
#: Generous on purpose: the loop's own wait is bounded by the sweep interval, so
#: a thread that is still alive after this is stuck rather than slow, and that is
#: worth reporting rather than waiting out.
SWEEPER_JOIN_TIMEOUT_S = 10.0


def _one_at_a_time(route):
    """A route that uses the session's VM, if the request names a session.

    Two requests for one session would otherwise run on its VM at once.
    """
    @wraps(route)
    def locked(self, payload: dict):
        session = self.sessions.get(payload["session"]) if payload.get("session") else None
        if session is None:
            return route(self, payload)
        with session.lock:
            return route(self, payload)

    return locked


class RuntimeService:
    def __init__(
        self,
        *,
        trace: bool = False,
        session_timeout_ms: int = SESSION_TIMEOUT_MS,
        max_sessions: int = MAX_SESSIONS,
        worker_sweep_interval_ms: int = WORKER_SWEEP_INTERVAL_MS,
        # #843: the sentinel, not `None`. `None` here read as "no restriction
        # configured" and behaved as "no restriction at all" -- code arriving over
        # `POST /execute` could read and write anywhere the server process could.
        # The CLI's permissiveness rests on the developer having authored the
        # script, which is exactly what a socket removes, and #754 made that
        # argument for subprocess, network and env while leaving the filesystem.
        allowed_paths: list[str] | None = SANDBOX_DEFAULT,  # type: ignore[assignment]
        writable_paths: list[str] | None = None,
        allow_input: bool = False,
        # #754. Deny by default, matching `NodusRuntime` and *not* the CLI.
        #
        # The CLI's permissiveness is a decision with a stated reason: what
        # deny-by-default protects is work you did not fully author, and a
        # developer running a script they just wrote is not that. That reasoning
        # does not survive the trip to `POST /execute`, where the source arrived
        # over a socket. `serve` was permissive because it happens to call the
        # same runner, not because anyone decided a network endpoint should be.
        #
        # Keyword-only, and no `**kwargs` on this constructor, for the reason
        # #444 gives: with a catch-all, a renamed flag is silently swallowed and
        # the service runs unconfined with every mock-based test still green.
        allow_subprocess: bool = False,
        allow_network: bool = False,
        allow_env: bool = False,
        allowed_commands: list[str] | None = None,
        allowed_hosts: list[str] | None = None,
        auth_token: str | None = None,
        workflow_store_backend: str | None = None,
        workflow_store_path: str | None = None,
        # #857: the wall-clock budget every submitted program runs under. It
        # was the CLI's 200 ms default at all eight runner call sites and
        # nothing could raise it -- no flag, no payload key, no env -- so a
        # workflow that made one real HTTP call fit or timed out depending on
        # how many instructions followed the call (the check runs every 100).
        # Milliseconds here; `serve --time-limit` takes seconds like `run`.
        timeout_ms: int = EXECUTION_TIMEOUT_MS,
    ):
        self.trace = trace
        # What ran last and named no session. A session's own is not here: its memory
        # and events are for requests that name it (GHSA-v7q6-mggc-hf2m).
        self.last_vm = None
        self.timeout_ms = timeout_ms
        self.sessions = SessionManager(timeout_ms=session_timeout_ms, max_sessions=max_sessions)
        self.snapshots = SnapshotManager()
        self.workers = WorkerManager()
        set_default_dispatcher(self.workers)
        self._worker_sweep_interval_ms = worker_sweep_interval_ms
        self._stop_event = threading.Event()
        if workflow_store_backend is not None or workflow_store_path is not None:
            self.workflow_runner = configure_default_workflow_runner(
                backend=workflow_store_backend,
                path=workflow_store_path,
            )
        else:
            self.workflow_runner = get_default_workflow_runner()
        self._last_workflow_sweep: dict[str, object] = {
            "expired_waits": [],
            "resumed_retries": [],
            "rehydrated_runs": [],
        }
        self.allowed_paths = resolve_allowed_paths(allowed_paths)
        self.writable_paths = writable_paths
        self.allow_input = allow_input
        self.allow_subprocess = allow_subprocess
        self.allow_network = allow_network
        self.allow_env = allow_env
        self.allowed_commands = allowed_commands
        self.allowed_hosts = allowed_hosts
        self.auth_token = auth_token
        # #392/#393: this service drives `sweep()` on `self.workflow_runner`, so
        # it is what makes deferring a step retry to `retry_scheduled` correct —
        # but only for runs in *that* runner's store. Registering here is what
        # lets `run_task_graph` keep the durable path under a service while
        # retrying in-process everywhere else. Withdrawn in close().
        register_retry_sweeper(self.workflow_runner)
        self._retry_sweeper_registered = True
        self._run_workflow_sweep_once()
        self._sweeper_thread = threading.Thread(target=self._worker_sweeper_loop, daemon=True)
        self._sweeper_thread.start()

    def _new_vm(self):
        """A VM that knows which service it belongs to (#390).

        Every VM the service builds used to resolve the workflow runner from module
        state, so a service, an embedded runtime and a test in one process shared a
        store, a graph registry and a sweeper with no way to tell whose run was
        whose. Four bugs in #376 came out of that, each fixed with a timing defence
        (`min_idle_ms`, claim-before-rehydrate) rather than by ownership.

        Threading the runner here is the ownership half. It is the same move as
        `memory_store` and `agent_registry` (#185): the VM asks its own context
        instead of reaching for a process global.
        """
        vm = VM([], {}, code_locs=[], source_path=None, allowed_paths=self.allowed_paths,
                writable_paths=self.writable_paths)
        vm.workflow_runner = self.workflow_runner
        # #754: confined here rather than left to each caller. Every route did
        # call `_apply_runtime_policies` afterwards -- but that is a convention,
        # and a convention is what the recurring shape eats. Applying it in the
        # factory means the service cannot hand out an unconfined VM at all;
        # routes still call it for *session* VMs, which this does not build.
        self._apply_runtime_policies(vm)
        vm.worker_dispatcher = self.workers
        return vm

    def _resume_vm(self):
        """A VM to resume a run on: its own (GHSA-v7q6-mggc-hf2m).

        It used to be whichever VM ran last, so two clients resuming at once shared
        one, and each ran the other's steps. The run is rebuilt from what is stored,
        so it needs nothing from that VM.
        """
        return self._new_vm()

    def _worker_sweeper_loop(self):
        while not self._stop_event.is_set():
            self.workers.sweep()
            self._run_workflow_sweep_once()
            interval = self._worker_sweep_interval_ms / 1000.0
            timeout_ms = getattr(self.workers, "_worker_heartbeat_timeout_ms", None)
            if timeout_ms is not None:
                interval = min(interval, timeout_ms / 1000.0)
            interval = max(0.01, interval)
            with self.workers._cond:
                self.workers._cond.wait(timeout=interval)

    def close(self) -> None:
        """Stop this service's background work, and wait for it to actually stop.

        The join is the load-bearing half (#632). Setting `_stop_event` and
        notifying only asks the sweeper to finish; it does not wait, so `close()`
        used to return while `_worker_sweeper_loop` was still inside `sweep()`
        touching the workflow store. A caller that then removed the store's
        directory -- every server test does, and so does any embedder pointing a
        service at a scratch path -- raced a live thread. On Windows that surfaced
        as `PermissionError: [WinError 32] ... workflow_framework.sqlite3`, on
        Linux as `sqlite3.OperationalError: no such table: workflow_runs` followed
        by `OSError: [Errno 39] Directory not empty`, and it read as a tempdir race
        rather than an unstopped thread.

        This is the second sweeper, not the one #591 fixed. That fix stopped the
        default runner's `nodus-workflow-sweep` daemon via
        `reset_default_workflow_runner()` and left this one running, so the
        symptom survived its own fix. Two threads, one question.

        Deliberately does not raise: `close()` runs from `server_close()`, which
        runs in `finally` blocks, and raising there would replace whatever error
        was already being handled. A sweeper still alive after the timeout is
        reported instead, because silence is what let this persist.
        """
        self._stop_event.set()
        if getattr(self, "_retry_sweeper_registered", False):
            self._retry_sweeper_registered = False
            unregister_retry_sweeper(self.workflow_runner)
        with self.workers._cond:
            self.workers._cond.notify_all()
        thread = getattr(self, "_sweeper_thread", None)
        if thread is not None and thread.is_alive():
            thread.join(timeout=SWEEPER_JOIN_TIMEOUT_S)
            if thread.is_alive():
                warnings.warn(
                    f"RuntimeService sweeper did not stop within "
                    f"{SWEEPER_JOIN_TIMEOUT_S}s; its workflow store may still be "
                    f"in use, so removing the store directory now can fail "
                    f"(#632)",
                    RuntimeWarning,
                    stacklevel=2,
                )

    def _workflow_vm_factory(self, _record=None) -> VM:
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        vm.worker_dispatcher = self.workers
        return vm

    def _run_workflow_sweep_once(self) -> dict[str, object]:
        try:
            # #376: this runs on a 500ms timer against whatever store the
            # process-global runner points at, which may hold runs this service
            # never created — another service's, or the CLI's. Only adopt runs
            # that have been idle for a claim TTL: past that, their owner is
            # presumed gone, which is what rehydration is for. Without the gate
            # the sweeper re-registered live runs mid-flight and their next
            # resume returned ok:true with no steps.
            idle_ms = float(getattr(self.workflow_runner.store, "claim_ttl_ms", 30_000.0))
            self._last_workflow_sweep = self.workflow_runner.sweep(
                self._workflow_vm_factory, min_idle_ms=idle_ms
            )
        except (OSError, sqlite3.Error) as err:
            # #1035: a store failure is recorded, where `GET /runtime` reports
            # it as `workflow_sweep.error`, and the next sweep tries again. `sqlite3.Error` is not
            # an `OSError`, so on the SQLite default store a failure used to end
            # `_worker_sweeper_loop` and with it every deadline and retry, with
            # one traceback and nothing after. Narrow on purpose: a bug in the
            # sweep itself should still surface, not be retried forever.
            self._last_workflow_sweep = {
                "expired_waits": [],
                "resumed_retries": [],
                "rehydrated_runs": [],
                "error": str(err),
            }
        return self._last_workflow_sweep

    def health(self):
        return {
            "status": "ok",
            "runtime": "nodus",
            "version": VERSION,
            "workflow_store": self.workflow_runner.store_info(),
        }

    def _session_error(self, message: str, *, stage: str = "execute") -> dict:
        err = NodusRuntimeError(message, filename=normalize_filename(None))
        legacy = {"type": "session", "message": message, "path": None}
        return Result.failure(
            stage=stage,
            filename=normalize_filename(None),
            stdout="",
            stderr="",
            errors=[err.to_dict()],
            error=legacy,
        ).to_dict()

    def _graph_metadata(self, vm, graph_id: str | None = None) -> dict:
        # #584: one implementation, in `services/graph_metadata.py`.
        return graph_metadata(vm, graph_id)

    def _budget(self, payload: dict):
        """The wall-clock budget this request runs under, in ms (#857).

        The server's setting is the ceiling. A request may ask for less with a
        `timeout_ms` key -- a bridge giving a webhook workflow 5 s while
        `/execute` keeps the default -- and never for more: the operator set
        the bound, and a payload is the thing the bound is for.

        A `timeout_ms` that is not a positive number is refused, not ignored
        (#490): a declaration the runtime accepts must bind. Returns the error
        result in that case, so every caller is `if isinstance(..., dict)`.
        """
        requested = payload.get("timeout_ms")
        if requested is None:
            return self.timeout_ms
        # `int()` below truncates, so a positive fraction of a millisecond would
        # become 0 -- which the runner reads as no deadline at all. Refuse it.
        if isinstance(requested, bool) or not isinstance(requested, (int, float)) or int(requested) < 1:
            message = f"timeout_ms must be a positive number of milliseconds, got {requested!r}"
            filename = normalize_filename(payload.get("filename"))
            err = NodusRuntimeError(message, filename=filename)
            return Result.failure(
                stage="budget",
                filename=filename,
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error={"type": "budget", "message": message, "path": filename},
            ).to_dict()
        return min(int(requested), self.timeout_ms)

    def _import_limits(self) -> tuple[str, ...] | None:
        """Where submitted code may import from, whatever `filename` it sends.

        The server's own project, and any folder the operator named. `None`
        only when the service was built with no path restriction at all.
        """
        if self.allowed_paths is None:
            return None
        return (working_root(), *self.allowed_paths)

    def _apply_runtime_policies(self, vm: VM | None) -> None:
        """The one place a VM this service will run code in gets its bounds.

        Its value depends entirely on being the *only* way through: a route that
        builds a VM and runs submitted source without it gets one carrying the
        runner path's permissive defaults, and looks exactly like a route that
        works. That is this codebase's signature defect, and #405 hit it twice in
        one issue. `tests/test_server_policy_chokepoint.py` asserts on the source
        that every code-running route passes through here — per *path*, not per
        method, because a method with a guarded branch and an unguarded one is
        the same shape occurring inside a single function.
        """
        if vm is None:
            return
        # #843: through the VM's own normaliser, not a raw assignment. Setting
        # these directly skipped `normcase(realpath(...))` and produced roots
        # that could never match a compared path on Windows.
        vm.set_path_policy(self.allowed_paths, self.writable_paths)
        limit_imports(vm, self._import_limits())
        # #754: the three capability switches, which used to fall through to the
        # VM's permissive defaults with no flag able to reach them.
        vm.allow_subprocess = self.allow_subprocess
        vm.allow_network = self.allow_network
        vm.allow_env = self.allow_env
        vm.allowed_commands = self.allowed_commands
        vm.allowed_hosts = self.allowed_hosts
        if not self.allow_input:
            vm.input_fn = self._blocked_input
        # #1132: the wall-clock bound, fresh for this request. `deadline` is an
        # absolute instant, and the resume and replay routes run on a reused VM
        # (`last_vm`, or a session's), which still carried the instant the run
        # that built it was given -- long past by the time anyone resumed. A
        # resumed step shorter than one deadline-check interval slipped under it
        # and anything longer timed out at once; with the deadline also checked
        # on the way out of `execute`, every resume and replay timed out. The run
        # routes set their own per-request budget after this, through the runner.
        if self.timeout_ms is not None:
            vm.deadline = time.monotonic() + (self.timeout_ms / 1000.0)
        # Compile hot functions to Python, as `nodus run` and `NodusRuntime` do.
        # Here because every VM the service runs code in passes through here,
        # session and snapshot VMs included; `NODUS_COMPILE_FUNCTIONS=0` turns
        # it off for the service.
        if vm._pycompile is None:
            from nodus.vm import pycompile
            if pycompile.enabled_for(True):
                pycompile.enable(vm)

    def _blocked_input(self, _prompt: str):
        raise LangRuntimeError("sandbox", "input() is not available in server mode")

    def is_authorized(self, auth_header: str | None) -> bool:
        if not self.auth_token:
            return True
        if not auth_header:
            return False
        expected = f"Bearer {self.auth_token}"
        return auth_header.strip() == expected

    @_one_at_a_time
    def execute(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        session_id = payload.get("session")
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="execute")
            self._apply_runtime_policies(session.vm)
            result, vm = run_in_vm(
                session.vm,
                code,
                filename,
                trace=self.trace,
                timeout_ms=budget,
                import_state=session.import_state,
            )
            session.vm = vm
            self.sessions.record_execution(session)
            return result
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        vm.worker_dispatcher = self.workers
        result, vm = run_graph_code(vm, code, filename, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            self.last_vm = vm
        return result

    def check(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        return check_source(code, filename, import_limits=self._import_limits())

    def ast(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        return build_ast(code, filename)

    def dis(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        return disassemble_source(code, filename, import_limits=self._import_limits())

    def disassemble(self, payload: dict):
        return self.dis(payload)

    def graph(self, payload: dict):
        return self._graph(payload)[0]

    def _graph(self, payload: dict):
        """The result, and the VM it ran on, or None if it did not run."""
        session_id = payload.get("session")
        session = self.sessions.get(session_id) if session_id else None
        if session is None:
            return self._graph_locked(payload)
        with session.lock:
            return self._graph_locked(payload)

    def _graph_locked(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        session_id = payload.get("session")
        set_default_dispatcher(self.workers)
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget, None
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="execute"), None
            session.vm.worker_dispatcher = self.workers
            self._apply_runtime_policies(session.vm)
            result, vm = run_graph_code(
                session.vm,
                code,
                filename,
                trace=self.trace,
                timeout_ms=budget,
                import_state=session.import_state,
            )
            session.vm = vm
            self.sessions.record_execution(session)
            return result, vm
        # #754: was `run_source(...)` with `allowed_paths`, `writable_paths` and
        # `input_fn` passed by hand -- a second implementation of "how is a VM
        # for this service confined", which by construction could never learn a
        # capability flag: `run_source` builds its own VM internally and takes no
        # such argument. The shape, exactly: two answers to one question, and the
        # copy nobody thought of when adding a bound.
        #
        # Now the same three lines as `execute`'s non-session branch, and the
        # same runner the session branch above already uses -- so the two halves
        # of this one method no longer disagree either.
        vm = self._new_vm()
        vm.worker_dispatcher = self.workers
        result, vm = run_graph_code(vm, code, filename, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            vm.worker_dispatcher = self.workers
            self.last_vm = vm
        return result, vm

    def graph_run(self, payload: dict):
        # This request's VM. `last_vm` may be another's: one that ran since, or the
        # previous one's when this request was refused before it ran.
        result, vm = self._graph(payload)
        result.update(self._graph_metadata(vm))
        return result

    @_one_at_a_time
    def graph_plan(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        session_id = payload.get("session")
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="plan_graph")
            self._apply_runtime_policies(session.vm)
            result, vm = plan_graph_code(
                session.vm,
                code,
                filename,
                trace=self.trace,
                import_state=session.import_state,
            )
            session.vm = vm
            self.sessions.record_execution(session)
            if result.get("ok"):
                result.update(self._graph_metadata(vm, result.get("plan", {}).get("graph_id")))
                # `/graph/resume` of it has to run on the VM holding its functions.
                register_graph_vm(result.get("graph_id"), vm)
            return result
        plan_vm = self._new_vm()
        self._apply_runtime_policies(plan_vm)
        result, vm = plan_graph_code(plan_vm, code, filename, trace=self.trace)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, result.get("plan", {}).get("graph_id")))
            # `/graph/resume` of it has to run on the VM holding its functions.
            register_graph_vm(result.get("graph_id"), vm)
        return result

    @_one_at_a_time
    def resume_graph(self, payload: dict):
        graph_id = payload.get("graph_id")
        if not graph_id:
            err = NodusRuntimeError("Missing graph_id", filename=normalize_filename(None))
            legacy = {"type": "graph", "message": "Missing graph_id", "path": None}
            return Result.failure(
                stage="resume_graph",
                filename=normalize_filename(None),
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error=legacy,
            ).to_dict()
        session_id = payload.get("session")
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="resume_graph")
            self._apply_runtime_policies(session.vm)
            result, vm = resume_graph_in_vm(session.vm, graph_id)
            session.vm = vm
            self.sessions.record_execution(session)
            if result.get("ok"):
                result.update(self._graph_metadata(vm, graph_id))
            return result
        # A plain task graph is not stored as source, so only the VM that built it
        # can carry on with it.
        vm = (get_registered_vm(graph_id) if isinstance(graph_id, str) else None) or self._resume_vm()
        owner = self.sessions.owner_of(vm)
        if owner is not None:
            return self.resume_graph({**payload, "session": owner.id})
        self._apply_runtime_policies(vm)
        result, vm = resume_graph_in_vm(vm, graph_id)
        if vm is not None and vm.session_id is None:  # an expired session's is still its own
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, graph_id))
        return result

    def graph_resume(self, payload: dict):
        return self.resume_graph(payload)

    def workflow_run(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        workflow_name = payload.get("workflow")
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        vm.worker_dispatcher = self.workers
        result, vm = run_workflow_code(vm, code, filename, workflow_name=workflow_name, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, result.get("result", {}).get("graph_id")))
        return result

    def workflow_plan(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        workflow_name = payload.get("workflow")
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        result, vm = plan_workflow_code(vm, code, filename, workflow_name=workflow_name, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, result.get("plan", {}).get("graph_id")))
        return result

    def goal_run(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        goal_name = payload.get("goal")
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        vm.worker_dispatcher = self.workers
        result, vm = run_goal_code(vm, code, filename, goal_name=goal_name, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, result.get("result", {}).get("graph_id")))
        return result

    def goal_plan(self, payload: dict):
        code = payload.get("code", "")
        filename = payload.get("filename")
        goal_name = payload.get("goal")
        budget = self._budget(payload)
        if isinstance(budget, dict):
            return budget
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        result, vm = plan_goal_code(vm, code, filename, goal_name=goal_name, trace=self.trace, timeout_ms=budget)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, result.get("plan", {}).get("graph_id")))
        return result

    @_one_at_a_time
    def workflow_resume(self, payload: dict):
        graph_id = payload.get("graph_id")
        checkpoint = payload.get("checkpoint")
        resume_payload = payload.get("resume_payload")
        event_type = payload.get("event_type")
        correlation_key = payload.get("correlation_key")
        if not graph_id:
            err = NodusRuntimeError("Missing graph_id", filename=normalize_filename(None))
            legacy = {"type": "graph", "message": "Missing graph_id", "path": None}
            return Result.failure(
                stage="resume_workflow",
                filename=normalize_filename(None),
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error=legacy,
            ).to_dict()
        session_id = payload.get("session")
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="resume_workflow")
            self._apply_runtime_policies(session.vm)
            result, vm = resume_workflow_in_vm(
                session.vm,
                graph_id,
                checkpoint,
                resume_payload=resume_payload,
                event_type=event_type,
                correlation_key=correlation_key,
            )
            session.vm = vm
            self.sessions.record_execution(session)
            if result.get("ok"):
                result.update(self._graph_metadata(vm, graph_id))
            return result
        vm = self._resume_vm()
        self._apply_runtime_policies(vm)
        result, vm = resume_workflow_in_vm(
            vm,
            graph_id,
            checkpoint,
            resume_payload=resume_payload,
            event_type=event_type,
            correlation_key=correlation_key,
        )
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, graph_id))
        return result

    def workflow_deliver(self, payload: dict):
        """Deliver an external event to the run(s) waiting for it (#181).

        The endpoint a webhook receiver actually needs. `/workflow/resume` and
        `/workflow/replay` both require a `graph_id` and will *verify* an
        `event_type`; neither can find a run *from* one, so the dispatcher was
        left holding an event and no id. This resolves that and then hands each
        match to the same resume path, so nothing about verification, schema
        checking (#472) or claiming is re-implemented here.
        """
        event_type = payload.get("event_type")
        if not event_type or not isinstance(event_type, str):
            err = NodusRuntimeError("Missing event_type", filename=normalize_filename(None))
            legacy = {"type": "graph", "message": "Missing event_type", "path": None}
            return Result.failure(
                stage="deliver_event",
                filename=normalize_filename(None),
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error=legacy,
            ).to_dict()

        return self.workflow_runner.deliver_event(
            self._workflow_vm_factory,
            event_type,
            payload=payload.get("resume_payload"),
            correlation_key=payload.get("correlation_key"),
            all_matching=bool(payload.get("all_matching")),
        )

    def workflow_dead_letters(self):
        runs = [record.to_dict() for record in self.workflow_runner.list_dead_lettered_runs()]
        return {"ok": True, "runs": runs}

    def workflow_runs(
        self,
        statuses: list[str] | None = None,
        *,
        workflow_name: str | None = None,
        execution_kind: str | None = None,
        updated_after_ms: float | None = None,
        updated_before_ms: float | None = None,
        has_retry: bool | None = None,
        has_wait: bool | None = None,
        replay_count_min: int | None = None,
        limit: int | None = None,
        offset: int = 0,
        cursor: str | None = None,
    ):
        normalized = None
        if isinstance(statuses, list):
            normalized = {str(status).strip() for status in statuses if str(status).strip()}
        payload = self.workflow_runner.run_inventory(
            statuses=normalized,
            workflow_name=workflow_name,
            execution_kind=execution_kind,
            updated_after_ms=updated_after_ms,
            updated_before_ms=updated_before_ms,
            has_retry=has_retry,
            has_wait=has_wait,
            replay_count_min=replay_count_min,
            limit=limit,
            offset=offset,
            cursor=cursor,
        )
        payload["ok"] = True
        return payload

    def workflow_run_record(self, graph_id: str):
        record = self.workflow_runner.get_run(graph_id)
        if record is None:
            return {"ok": False, "error": f"Workflow run '{graph_id}' not found"}
        return {"ok": True, "run": record.to_dict()}

    @_one_at_a_time
    def workflow_replay(self, payload: dict):
        graph_id = payload.get("graph_id")
        checkpoint = payload.get("checkpoint")
        resume_payload = payload.get("resume_payload")
        event_type = payload.get("event_type")
        correlation_key = payload.get("correlation_key")
        rearm_only = bool(payload.get("rearm_only", False))
        if not graph_id:
            err = NodusRuntimeError("Missing graph_id", filename=normalize_filename(None))
            legacy = {"type": "graph", "message": "Missing graph_id", "path": None}
            return Result.failure(
                stage="replay_workflow",
                filename=normalize_filename(None),
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error=legacy,
            ).to_dict()
        session_id = payload.get("session")
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="replay_workflow")
            self._apply_runtime_policies(session.vm)
            result, vm = replay_workflow_in_vm(
                session.vm,
                graph_id,
                checkpoint,
                resume_payload=resume_payload,
                event_type=event_type,
                correlation_key=correlation_key,
                rearm_only=rearm_only,
            )
            session.vm = vm
            self.sessions.record_execution(session)
            if result.get("ok"):
                result.update(self._graph_metadata(vm, graph_id))
            return result
        vm = self._resume_vm()
        self._apply_runtime_policies(vm)
        result, vm = replay_workflow_in_vm(
            vm,
            graph_id,
            checkpoint,
            resume_payload=resume_payload,
            event_type=event_type,
            correlation_key=correlation_key,
            rearm_only=rearm_only,
        )
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, graph_id))
        return result

    @_one_at_a_time
    def goal_resume(self, payload: dict):
        graph_id = payload.get("graph_id")
        checkpoint = payload.get("checkpoint")
        if not graph_id:
            err = NodusRuntimeError("Missing graph_id", filename=normalize_filename(None))
            legacy = {"type": "graph", "message": "Missing graph_id", "path": None}
            return Result.failure(
                stage="resume_goal",
                filename=normalize_filename(None),
                stdout="",
                stderr="",
                errors=[err.to_dict()],
                error=legacy,
            ).to_dict()
        session_id = payload.get("session")
        if session_id:
            session = self.sessions.get(session_id)
            if session is None:
                return self._session_error("Unknown session", stage="resume_goal")
            self._apply_runtime_policies(session.vm)
            result, vm = resume_goal_in_vm(session.vm, graph_id, checkpoint)
            session.vm = vm
            self.sessions.record_execution(session)
            if result.get("ok"):
                result.update(self._graph_metadata(vm, graph_id))
            return result
        vm = self._resume_vm()
        self._apply_runtime_policies(vm)
        result, vm = resume_goal_in_vm(vm, graph_id, checkpoint)
        if vm is not None:
            self.last_vm = vm
        if result.get("ok"):
            result.update(self._graph_metadata(vm, graph_id))
        return result

    def workflow_checkpoints(self, graph_id: str):
        if not graph_id:
            return {"ok": False, "error": "Missing graph_id", "checkpoints": []}
        return workflow_checkpoints(graph_id)

    def worker_register(self, payload: dict):
        capabilities = payload.get("capabilities") if isinstance(payload, dict) else None
        if not isinstance(capabilities, list):
            capabilities = []
        return {"worker_id": self.workers.register(capabilities)}

    def worker_poll(self, payload: dict[str, Any]):
        worker_id: str = str(payload.get("worker_id", ""))
        return self.workers.poll(worker_id)

    def worker_heartbeat(self, payload: dict[str, Any]):
        worker_id: str = str(payload.get("worker_id", ""))
        return self.workers.heartbeat(worker_id)

    def worker_result(self, payload: dict[str, Any]):
        worker_id: str = str(payload.get("worker_id", ""))
        job_id: str = str(payload.get("job_id", ""))
        status = payload.get("status", "ok")
        result = payload.get("result")
        return self.workers.result(worker_id, job_id, status, result)

    def _on_vm(self, session_id: str | None, stage: str, use):
        """`use(vm)`, on the session's VM, or on the one that ran last outside any."""
        if not session_id:
            return use(self.last_vm)
        session = self.sessions.get(session_id) if isinstance(session_id, str) else None
        if session is None:
            return self._session_error("Unknown session", stage=stage)
        with session.lock:
            self._apply_runtime_policies(session.vm)
            self.sessions.touch(session)
            return use(session.vm)

    def tool_call(self, payload: dict[str, Any]):
        return self._on_vm(payload.get("session"), "tool_call", lambda vm: tool_call_result(
            str(payload.get("name", "")), payload.get("args", {}), vm=vm))

    def agent_call(self, payload: dict[str, Any]):
        return self._on_vm(payload.get("session"), "agent_call", lambda vm: agent_call_result(
            str(payload.get("name", "")), payload.get("payload"), vm=vm))

    def memory_get(self, key: str | None = None, session: str | None = None):
        if key is None:
            return self._on_vm(session, "memory_keys", lambda vm: memory_keys_result(vm=vm))
        return self._on_vm(session, "memory_get", lambda vm: memory_get_result(key, vm=vm))

    def memory_put(self, payload: dict[str, Any]):
        return self._on_vm(payload.get("session"), "memory_put", lambda vm: memory_put_result(
            str(payload.get("key", "")), payload.get("value"), vm=vm))

    def memory_delete(self, key: str, session: str | None = None):
        return self._on_vm(session, "memory_delete", lambda vm: memory_delete_result(key, vm=vm))

    def create_session(self):
        vm = self._new_vm()
        self._apply_runtime_policies(vm)
        session = self.sessions.create(vm)
        return {"session": session.id}

    def list_sessions(self):
        return {"sessions": self.sessions.list_sessions()}

    @_one_at_a_time
    def create_snapshot(self, payload: dict):
        session_id = payload.get("session")
        if not session_id:
            return {"error": "missing session"}
        session = self.sessions.get(session_id)
        if session is None:
            return {"error": "unknown session"}
        state_blob = {
            "vm": session.vm.export_state(),
            "import_state": session.import_state,
            "session_meta": {
                "created_time": session.created_time,
                "last_access": session.last_access,
                "execution_count": session.execution_count,
            },
        }
        snapshot = self.snapshots.create(session_id, state_blob)
        return {"snapshot": snapshot.snapshot_id}

    def restore_snapshot(self, payload: dict):
        snapshot_id = payload.get("snapshot")
        if not snapshot_id:
            return {"error": "missing snapshot"}
        snapshot = self.snapshots.get(snapshot_id)
        if snapshot is None:
            return {"error": "unknown snapshot"}
        state_blob = snapshot.state_blob
        vm_state = state_blob.get("vm", {})
        import_state = state_blob.get("import_state")
        session = self.sessions.create_from_state(vm_state, import_state=import_state)
        self._apply_runtime_policies(session.vm)
        return {"session": session.id}

    def list_snapshots(self):
        return {"snapshots": self.snapshots.list_snapshots()}

    def delete_snapshot(self, snapshot_id: str):
        ok = self.snapshots.delete(snapshot_id)
        return {"ok": ok}

    def runtime_info(self, session: str | None = None):
        return self._on_vm(session, "runtime", self._runtime_info)

    def _runtime_info(self, vm):
        if vm is None:
            return {
                "scheduler": {
                    "ready": 0.0,
                    "sleeping": 0.0,
                    "completed": 0.0,
                    "spawned": 0.0,
                    "resumes": 0.0,
                    "ready_queue": [],
                    "sleeping_tasks": [],
                "completed_tasks": [],
            },
            "tasks": [],
            "event_count": 0.0,
            "workflow_sweep": self._last_workflow_sweep,
            "workflow_store": self.workflow_runner.store_info(),
        }
        return {
            "scheduler": vm.builtin_runtime_scheduler_stats(),
            "tasks": vm.builtin_runtime_tasks(),
            "event_count": vm.builtin_runtime_event_count(),
            "workflow_sweep": self._last_workflow_sweep,
            "workflow_store": self.workflow_runner.store_info(),
        }

    def runtime_events(self, session: str | None = None):
        return self._on_vm(session, "runtime_events", lambda vm: {
            "ok": True,
            "events": [event.to_dict() for event in vm.event_bus.events()] if vm is not None else [],
        })


def _read_json(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0"))
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def _write_json(handler: BaseHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _unauthorized(handler: BaseHTTPRequestHandler) -> None:
    _write_json(handler, {"error": "unauthorized"}, status=401)


def _json_post(host: str, port: int, path: str, payload: dict, *, token: str | None = None):
    import http.client

    conn = http.client.HTTPConnection(host, port, timeout=5)
    body = json.dumps(payload)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    conn.request("POST", path, body=body, headers=headers)
    resp = conn.getresponse()
    data = resp.read().decode("utf-8")
    conn.close()
    if not data:
        return {}
    return json.loads(data)


def _json_get(host: str, port: int, path: str, *, token: str | None = None):
    import http.client

    conn = http.client.HTTPConnection(host, port, timeout=5)
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    conn.request("GET", path, headers=headers)
    resp = conn.getresponse()
    data = resp.read().decode("utf-8")
    conn.close()
    if not data:
        return {}
    return json.loads(data)


def _is_local_host(host: str) -> bool:
    return host in {"127.0.0.1", "localhost", "::1"}


def snapshot_session(host: str, port: int, session_id: str, *, token: str | None = None) -> dict:
    return _json_post(host, port, "/snapshot", {"session": session_id}, token=token)


def restore_snapshot(host: str, port: int, snapshot_id: str, *, token: str | None = None) -> dict:
    return _json_post(host, port, "/restore", {"snapshot": snapshot_id}, token=token)


def list_snapshots(host: str, port: int, *, token: str | None = None) -> dict:
    return _json_get(host, port, "/snapshots", token=token)


def start_http_server(service: RuntimeService, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format, *_args):
            return

        def do_GET(self):
            if not service.is_authorized(self.headers.get("Authorization")):
                _unauthorized(self)
                return
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            session = query.get("session", [None])[0]
            if parsed.path == "/health":
                _write_json(self, service.health())
                return
            if parsed.path == "/sessions":
                _write_json(self, service.list_sessions())
                return
            if parsed.path == "/snapshots":
                _write_json(self, service.list_snapshots())
                return
            if parsed.path == "/runtime":
                _write_json(self, service.runtime_info(session))
                return
            if parsed.path == "/runtime/events":
                _write_json(self, service.runtime_events(session))
                return
            if parsed.path == "/memory":
                key = query.get("key", [None])[0]
                _write_json(self, service.memory_get(key, session))
                return
            if parsed.path.startswith("/workflow/checkpoints/"):
                graph_id = parsed.path.split("/", 3)[3]
                _write_json(self, service.workflow_checkpoints(graph_id))
                return
            if parsed.path == "/workflow/dead-letters":
                _write_json(self, service.workflow_dead_letters())
                return
            if parsed.path == "/workflow/runs":
                raw_statuses = query.get("status", [])
                statuses: list[str] = []
                for raw in raw_statuses:
                    statuses.extend([part.strip() for part in str(raw).split(",") if part.strip()])
                workflow_name = query.get("workflow", [None])[0]
                if not isinstance(workflow_name, str) or not workflow_name:
                    workflow_name = None
                execution_kind = query.get("execution_kind", [None])[0]
                if not isinstance(execution_kind, str) or not execution_kind:
                    execution_kind = None
                updated_after = query.get("updated_after_ms", [None])[0]
                updated_before = query.get("updated_before_ms", [None])[0]
                has_retry = _parse_optional_bool(query.get("has_retry", [None])[0])
                has_wait = _parse_optional_bool(query.get("has_wait", [None])[0])
                replay_count_min = query.get("replay_count_min", [None])[0]
                limit = query.get("limit", [None])[0]
                offset = query.get("offset", [None])[0]
                cursor = query.get("cursor", [None])[0]
                try:
                    updated_after_value = float(updated_after) if updated_after is not None else None
                except (TypeError, ValueError):
                    updated_after_value = None
                try:
                    updated_before_value = float(updated_before) if updated_before is not None else None
                except (TypeError, ValueError):
                    updated_before_value = None
                try:
                    replay_count_min_value = int(replay_count_min) if replay_count_min is not None else None
                except (TypeError, ValueError):
                    replay_count_min_value = None
                try:
                    limit_value = int(limit) if limit is not None else None
                except (TypeError, ValueError):
                    limit_value = None
                try:
                    offset_value = int(offset) if offset is not None else 0
                except (TypeError, ValueError):
                    offset_value = 0
                _write_json(
                    self,
                    service.workflow_runs(
                        statuses=statuses or None,
                        workflow_name=workflow_name,
                        execution_kind=execution_kind,
                        updated_after_ms=updated_after_value,
                        updated_before_ms=updated_before_value,
                        has_retry=has_retry,
                        has_wait=has_wait,
                        replay_count_min=replay_count_min_value,
                        limit=limit_value,
                        offset=offset_value,
                        cursor=cursor if isinstance(cursor, str) and cursor else None,
                    ),
                )
                return
            if parsed.path.startswith("/workflow/runs/"):
                graph_id = parsed.path.split("/", 3)[3]
                _write_json(self, service.workflow_run_record(graph_id))
                return
            _write_json(self, {"error": "not found"}, status=404)

        def do_POST(self):
            if not service.is_authorized(self.headers.get("Authorization")):
                _unauthorized(self)
                return
            payload = _read_json(self)
            if self.path == "/session":
                _write_json(self, service.create_session())
                return
            if self.path == "/snapshot":
                _write_json(self, service.create_snapshot(payload))
                return
            if self.path == "/restore":
                _write_json(self, service.restore_snapshot(payload))
                return
            if self.path == "/execute":
                _write_json(self, service.execute(payload))
                return
            if self.path == "/graph":
                _write_json(self, service.graph(payload))
                return
            # Compatibility aliases: prefer /graph/plan and /graph/resume.
            if self.path == "/graph_plan":
                _write_json(self, service.graph_plan(payload))
                return
            if self.path == "/resume_graph":
                _write_json(self, service.resume_graph(payload))
                return
            if self.path == "/plan_graph":
                _write_json(self, service.graph_plan(payload))
                return
            if self.path == "/workflow/run":
                _write_json(self, service.workflow_run(payload))
                return
            if self.path == "/workflow/plan":
                _write_json(self, service.workflow_plan(payload))
                return
            if self.path == "/workflow/resume":
                _write_json(self, service.workflow_resume(payload))
                return
            if self.path == "/workflow/replay":
                _write_json(self, service.workflow_replay(payload))
                return
            # #181. Mirrored here as well as on the FastAPI app on purpose: these
            # are two route tables for one surface, and a route added to only one
            # of them is available or not depending on whether FastAPI happens to
            # be installed -- the recurring shape, with the bypass chosen by an
            # optional dependency.
            if self.path == "/workflow/deliver":
                _write_json(self, service.workflow_deliver(payload))
                return
            if self.path == "/goal/run":
                _write_json(self, service.goal_run(payload))
                return
            if self.path == "/goal/plan":
                _write_json(self, service.goal_plan(payload))
                return
            if self.path == "/goal/resume":
                _write_json(self, service.goal_resume(payload))
                return
            # Compatibility alias: prefer /dis as the canonical short route.
            if self.path == "/disassemble":
                _write_json(self, service.disassemble(payload))
                return
            if self.path == "/graph/run":
                _write_json(self, service.graph_run(payload))
                return
            if self.path == "/graph/plan":
                _write_json(self, service.graph_plan(payload))
                return
            if self.path == "/graph/resume":
                _write_json(self, service.graph_resume(payload))
                return
            if self.path == "/worker/register":
                _write_json(self, service.worker_register(payload))
                return
            if self.path == "/worker/poll":
                _write_json(self, service.worker_poll(payload))
                return
            if self.path == "/worker/heartbeat":
                _write_json(self, service.worker_heartbeat(payload))
                return
            if self.path == "/worker/result":
                _write_json(self, service.worker_result(payload))
                return
            if self.path == "/check":
                _write_json(self, service.check(payload))
                return
            if self.path == "/ast":
                _write_json(self, service.ast(payload))
                return
            if self.path == "/dis":
                _write_json(self, service.dis(payload))
                return
            if self.path == "/tool/call":
                _write_json(self, service.tool_call(payload))
                return
            if self.path == "/agent/call":
                _write_json(self, service.agent_call(payload))
                return
            if self.path == "/memory":
                _write_json(self, service.memory_put(payload))
                return
            _write_json(self, {"error": "not found"}, status=404)

        def do_DELETE(self):
            if not service.is_authorized(self.headers.get("Authorization")):
                _unauthorized(self)
                return
            if self.path.startswith("/snapshot/"):
                snapshot_id = self.path.split("/", 2)[2]
                _write_json(self, service.delete_snapshot(snapshot_id))
                return
            if self.path.startswith("/memory/"):
                # Decoded, as FastAPI's `{key}` is: a key with a space arrives
                # as `%20` (#1141's `nodus memory-delete` quotes it).
                parsed = urlparse(self.path)
                key = unquote(parsed.path.split("/", 2)[2])
                session = parse_qs(parsed.query).get("session", [None])[0]
                _write_json(self, service.memory_delete(key, session))
                return
            _write_json(self, {"error": "not found"}, status=404)

    server = ThreadingHTTPServer((host, port), Handler)
    setattr(server, "service", service)
    _server_close = server.server_close

    def _server_close_with_service_shutdown():
        service.close()
        _server_close()

    setattr(server, "server_close", _server_close_with_service_shutdown)
    return server


def create_fastapi_app(service: RuntimeService):
    if not FASTAPI_AVAILABLE:
        return None
    app = FastAPI()

    if service.auth_token:
        @app.middleware("http")
        async def auth_middleware(request: Request, call_next):
            if not service.is_authorized(request.headers.get("Authorization")):
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            return await call_next(request)

    @app.get("/health")
    def health():
        return service.health()

    @app.get("/runtime")
    def runtime(session: str | None = None):
        return service.runtime_info(session)

    @app.get("/runtime/events")
    def runtime_events(session: str | None = None):
        return service.runtime_events(session)

    @app.get("/memory")
    def memory(key: str | None = None, session: str | None = None):
        return JSONResponse(service.memory_get(key, session))

    @app.get("/workflow/checkpoints/{graph_id}")
    def workflow_checkpoints(graph_id: str):
        return JSONResponse(service.workflow_checkpoints(graph_id))

    @app.get("/workflow/dead-letters")
    def workflow_dead_letters():
        return JSONResponse(service.workflow_dead_letters())

    @app.get("/workflow/runs")
    def workflow_runs(
        status: str | None = None,
        workflow: str | None = None,
        execution_kind: str | None = None,
        updated_after_ms: float | None = None,
        updated_before_ms: float | None = None,
        has_retry: bool | None = None,
        has_wait: bool | None = None,
        replay_count_min: int | None = None,
        limit: int | None = None,
        offset: int = 0,
        cursor: str | None = None,
    ):
        statuses = None
        if status:
            statuses = [part.strip() for part in status.split(",") if part.strip()]
        return JSONResponse(
            service.workflow_runs(
                statuses=statuses,
                workflow_name=workflow,
                execution_kind=execution_kind,
                updated_after_ms=updated_after_ms,
                updated_before_ms=updated_before_ms,
                has_retry=has_retry,
                has_wait=has_wait,
                replay_count_min=replay_count_min,
                limit=limit,
                offset=offset,
                cursor=cursor,
            )
        )

    @app.get("/workflow/runs/{graph_id}")
    def workflow_run_record(graph_id: str):
        return JSONResponse(service.workflow_run_record(graph_id))

    @app.get("/sessions")
    def sessions():
        return service.list_sessions()

    @app.get("/snapshots")
    def snapshots():
        return service.list_snapshots()

    @app.post("/session")
    async def session():
        return JSONResponse(service.create_session())

    @app.post("/snapshot")
    async def snapshot(request: Request):
        payload = await request.json()
        return JSONResponse(service.create_snapshot(payload))

    @app.post("/restore")
    async def restore(request: Request):
        payload = await request.json()
        return JSONResponse(service.restore_snapshot(payload))

    @app.delete("/snapshot/{snapshot_id}")
    async def delete_snapshot(snapshot_id: str):
        return JSONResponse(service.delete_snapshot(snapshot_id))

    @app.post("/execute")
    async def execute(request: Request):
        payload = await request.json()
        return JSONResponse(service.execute(payload))

    @app.post("/graph")
    async def graph(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph(payload))

    # Compatibility aliases: prefer /graph/plan and /graph/resume.
    @app.post("/graph_plan")
    async def graph_plan(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph_plan(payload))

    @app.post("/resume_graph")
    async def resume_graph(request: Request):
        payload = await request.json()
        return JSONResponse(service.resume_graph(payload))

    @app.post("/plan_graph")
    async def plan_graph(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph_plan(payload))

    @app.post("/workflow/run")
    async def workflow_run(request: Request):
        payload = await request.json()
        return JSONResponse(service.workflow_run(payload))

    @app.post("/workflow/plan")
    async def workflow_plan(request: Request):
        payload = await request.json()
        return JSONResponse(service.workflow_plan(payload))

    @app.post("/workflow/resume")
    async def workflow_resume(request: Request):
        payload = await request.json()
        return JSONResponse(service.workflow_resume(payload))

    @app.post("/workflow/replay")
    async def workflow_replay(request: Request):
        payload = await request.json()
        return JSONResponse(service.workflow_replay(payload))

    @app.post("/workflow/deliver")
    async def workflow_deliver(request: Request):
        payload = await request.json()
        return JSONResponse(service.workflow_deliver(payload))

    @app.post("/goal/run")
    async def goal_run(request: Request):
        payload = await request.json()
        return JSONResponse(service.goal_run(payload))

    @app.post("/goal/plan")
    async def goal_plan(request: Request):
        payload = await request.json()
        return JSONResponse(service.goal_plan(payload))

    @app.post("/goal/resume")
    async def goal_resume(request: Request):
        payload = await request.json()
        return JSONResponse(service.goal_resume(payload))

    # Compatibility alias: prefer /dis as the canonical short route.
    @app.post("/disassemble")
    async def disassemble(request: Request):
        payload = await request.json()
        return JSONResponse(service.disassemble(payload))

    @app.post("/graph/run")
    async def graph_run(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph_run(payload))

    @app.post("/graph/plan")
    async def graph_plan_v2(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph_plan(payload))

    @app.post("/graph/resume")
    async def graph_resume(request: Request):
        payload = await request.json()
        return JSONResponse(service.graph_resume(payload))

    @app.post("/worker/register")
    async def worker_register(request: Request):
        payload = await request.json()
        return JSONResponse(service.worker_register(payload))

    @app.post("/worker/poll")
    async def worker_poll(request: Request):
        payload = await request.json()
        return JSONResponse(service.worker_poll(payload))

    @app.post("/worker/heartbeat")
    async def worker_heartbeat(request: Request):
        payload = await request.json()
        return JSONResponse(service.worker_heartbeat(payload))

    @app.post("/worker/result")
    async def worker_result(request: Request):
        payload = await request.json()
        return JSONResponse(service.worker_result(payload))

    @app.post("/tool/call")
    async def tool_call(request: Request):
        payload = await request.json()
        return JSONResponse(service.tool_call(payload))

    @app.post("/agent/call")
    async def agent_call(request: Request):
        payload = await request.json()
        return JSONResponse(service.agent_call(payload))

    @app.post("/memory")
    async def memory_put(request: Request):
        payload = await request.json()
        return JSONResponse(service.memory_put(payload))

    @app.delete("/memory/{key}")
    async def memory_delete(key: str, session: str | None = None):
        return JSONResponse(service.memory_delete(key, session))

    @app.post("/check")
    async def check(request: Request):
        payload = await request.json()
        return JSONResponse(service.check(payload))

    @app.post("/ast")
    async def ast(request: Request):
        payload = await request.json()
        return JSONResponse(service.ast(payload))

    @app.post("/dis")
    async def dis(request: Request):
        payload = await request.json()
        return JSONResponse(service.dis(payload))

    return app


def serve(
    host: str = SERVER_HOST,
    port: int = SERVER_PORT,
    *,
    trace: bool = False,
    worker_sweep_interval_ms: int = WORKER_SWEEP_INTERVAL_MS,
    allowed_paths: list[str] | None = SANDBOX_DEFAULT,  # type: ignore[assignment]
    writable_paths: list[str] | None = None,
    allow_input: bool = False,
    allow_subprocess: bool = False,
    allow_network: bool = False,
    allow_env: bool = False,
    allowed_commands: list[str] | None = None,
    allowed_hosts: list[str] | None = None,
    auth_token: str | None = None,
    workflow_store_backend: str | None = None,
    workflow_store_path: str | None = None,
    timeout_ms: int = EXECUTION_TIMEOUT_MS,
) -> None:
    if not _is_local_host(host) and not auth_token:
        raise ValueError("Refusing to bind to non-local host without an auth token.")
    if not auth_token:
        print(
            f"Warning: nodus serve is running without authentication — every request to "
            f"{host}:{port} is accepted without a token. "
            f"Pass --auth-token TOKEN (or set NODUS_SERVER_TOKEN) to require authentication.",
            file=sys.stderr,
        )
    service = RuntimeService(
        trace=trace,
        worker_sweep_interval_ms=worker_sweep_interval_ms,
        allowed_paths=allowed_paths,
        writable_paths=writable_paths,
        allow_input=allow_input,
        allow_subprocess=allow_subprocess,
        allow_network=allow_network,
        allow_env=allow_env,
        allowed_commands=allowed_commands,
        allowed_hosts=allowed_hosts,
        auth_token=auth_token,
        workflow_store_backend=workflow_store_backend,
        workflow_store_path=workflow_store_path,
        timeout_ms=timeout_ms,
    )
    if FASTAPI_AVAILABLE and UVICORN_AVAILABLE:
        app = create_fastapi_app(service)
        uvicorn.run(app, host=host, port=port, log_level="info")
        return

    server = start_http_server(service, host, port)
    server.serve_forever()


def run_in_thread(
    host: str,
    port: int,
    trace: bool = False,
    session_timeout_ms: int = SESSION_TIMEOUT_MS,
    max_sessions: int = MAX_SESSIONS,
    worker_sweep_interval_ms: int = WORKER_SWEEP_INTERVAL_MS,
    allowed_paths: list[str] | None = SANDBOX_DEFAULT,  # type: ignore[assignment]
    writable_paths: list[str] | None = None,
    allow_input: bool = False,
    allow_subprocess: bool = False,
    allow_network: bool = False,
    allow_env: bool = False,
    allowed_commands: list[str] | None = None,
    allowed_hosts: list[str] | None = None,
    auth_token: str | None = None,
    workflow_store_backend: str | None = None,
    workflow_store_path: str | None = None,
):
    if not _is_local_host(host) and not auth_token:
        raise ValueError("Refusing to bind to non-local host without an auth token.")
    service = RuntimeService(
        trace=trace,
        session_timeout_ms=session_timeout_ms,
        max_sessions=max_sessions,
        worker_sweep_interval_ms=worker_sweep_interval_ms,
        allowed_paths=allowed_paths,
        writable_paths=writable_paths,
        allow_input=allow_input,
        allow_subprocess=allow_subprocess,
        allow_network=allow_network,
        allow_env=allow_env,
        allowed_commands=allowed_commands,
        allowed_hosts=allowed_hosts,
        auth_token=auth_token,
        workflow_store_backend=workflow_store_backend,
        workflow_store_path=workflow_store_path,
    )
    server = start_http_server(service, host, port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread
