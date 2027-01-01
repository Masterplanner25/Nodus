"""Workflow framework stores."""

from __future__ import annotations

from nodus.runtime.runtime_stats import is_store_time, store_time_ms

from abc import ABC, abstractmethod
import json
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from nodus.runtime.state_paths import (
    WORKFLOW_STORE_PATH_ENV,
    WORKFLOW_STORE_ROOT_ENV,
    InvalidStateId,
    register_state_path,
    safe_state_id,
    sqlite_path_beside,
    workflow_sqlite_path,
    workflow_store_root,
)

from .models import (
    REHYDRATABLE_RUN_STATUSES as _REHYDRATABLE_RUN_STATUSES,
    RUN_STATUS_CANCELLED,
    RUN_STATUS_COMPLETED,
    RUN_STATUS_DEAD_LETTERED,
    RUN_STATUS_FAILED,
    RUN_STATUS_PENDING,
    RUN_STATUS_RETRY_SCHEDULED,
    RUN_STATUS_RUNNING,
    RUN_STATUS_WAITING,
    TERMINAL_RUN_STATUSES as _TERMINAL_RUN_STATUSES,
    WorkflowClaim,
    WorkflowRunRecord,
    WorkflowWaitRecord,
)

# Re-exported on purpose: callers import the run-status names from here as well
# as from `models`, and several tests do. `ruff --fix` removed four of them the
# moment they stopped being referenced *inside* this module -- which is correct
# about the letter and wrong about the contract, and broke a test module at
# import time. Listed in `__all__` so the re-export is a stated interface rather
# than an accident of what happens to be imported.
__all__ = [
    "REHYDRATABLE_RUN_STATUSES",
    "RUN_STATUS_CANCELLED",
    "RUN_STATUS_COMPLETED",
    "RUN_STATUS_DEAD_LETTERED",
    "RUN_STATUS_FAILED",
    "RUN_STATUS_PENDING",
    "RUN_STATUS_RETRY_SCHEDULED",
    "RUN_STATUS_RUNNING",
    "RUN_STATUS_WAITING",
    "TERMINAL_RUN_STATUSES",
    "LocalWorkflowStore",
    "SQLiteWorkflowStore",
    "StoreUnsuitableError",
    "StrandedRunsError",
    "StrandedRunsWarning",
    "DEFAULT_WORKFLOW_STORE_BACKEND",
    "default_sqlite_path",
    "unmigrated_local_runs",
    "WorkflowStore",
    "create_workflow_store",
    "require_exclusive_claims",
    "workflow_store_backend_from_env",
    "workflow_store_path_from_env",
]


# Re-exported from `models`, which owns the vocabulary (#395 §7.3). These were
# defined here independently of `runner.py`'s copy, and the two were equal by
# coincidence rather than by construction.
REHYDRATABLE_RUN_STATUSES = _REHYDRATABLE_RUN_STATUSES
TERMINAL_RUN_STATUSES = _TERMINAL_RUN_STATUSES


def _state_json(value) -> str:
    """Serialize persisted run state. **Not** canonical form (#871).

    Deliberately no `sort_keys`. These columns carry guest data -- a wait's
    payload, and `metadata["workflow_state"]`, which is every `state` cell the
    program wrote -- and a rehydrated run has to behave like the live one it is
    continuing. Sorting on the way out meant a map the program built as
    `{web, code, data}` came back `{code, data, web}`, so anything derived from
    it differed across a restart. JSON objects preserve order and `json.load`
    round-trips it, so nothing but the sort was destroying it.

    One rule for the whole record rather than a guest-data field list: `claim`
    and `wait` are mostly bookkeeping, but `wait` carries the guest's payload,
    and a hand-maintained split between "may reorder" and "may not" is the kind
    that drifts. Nothing here is content-addressed, compared as a string, or
    indexed on, so there is nothing to trade away.

    Canonical form still belongs where an **identity** is computed:
    `compute_action_id` and the bytecode cache key both hash sorted payloads on
    purpose, because there two equal maps must produce one answer.
    """
    return json.dumps(value, separators=(",", ":"))


class StoreUnsuitableError(ValueError):
    """The configured store cannot honour what a feature needs from it."""


def require_exclusive_claims(store: "WorkflowStore", *, feature: str) -> None:
    """Refuse `store` for `feature` unless its claims are exclusive across processes.

    Durable coroutines (#180, design 08a D3-D5) need this: a program restarted
    after a crash and a host rehydrating runs must not both resume one
    coroutine, and `claim_run` is what decides between them. Asked of the
    store's declaration, so a third-party store can opt in.
    """
    if getattr(store, "EXCLUSIVE_CLAIMS_ACROSS_PROCESSES", False) is True:
        return
    raise StoreUnsuitableError(
        f"{feature} needs a workflow store whose claims are exclusive across "
        f"processes, so that two processes cannot both resume the same run. "
        f"{type(store).__name__} is not: its claims are exclusive only within one "
        f"process. Set NODUS_WORKFLOW_STORE_BACKEND=sqlite (and move existing runs "
        f"with `nodus workflow migrate-store --to sqlite`)."
    )


class WorkflowStore(ABC):
    #: Whether `claim_run` is exclusive across *processes*, not only threads:
    #: two claimants in different processes racing for one run can never both
    #: win. False unless a store says otherwise, because the cost of a wrong
    #: True is a run resumed twice. `tests/test_store_claim_exclusivity.py`
    #: checks each store's declaration against an interleaved race.
    #:
    #: Not "crash-safe": both built-in stores write each record atomically
    #: (`LocalWorkflowStore` by fsync and rename, SQLite by transaction). The
    #: difference that matters to a durable coroutine is this one.
    EXCLUSIVE_CLAIMS_ACROSS_PROCESSES: bool = False

    @abstractmethod
    def get_run(self, run_id: str) -> WorkflowRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def save_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        raise NotImplementedError

    def restore_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        """Write a record verbatim, keeping its own timestamps (#174).

        `save_run` stamps `updated_at` to now, which is right for a run that just
        moved and wrong for one being *copied*. Migrating a store through
        `save_run` would make every record equally fresh — and `updated_at` is not
        decoration: it backs `nodus workflow runs --updated-after/--updated-before`
        and orders `_prune_terminal_runs`, which deletes oldest-first. A migration
        that stamps everything now silently destroys both.

        **Concrete, not abstract, on purpose.** An out-of-tree store subclassing
        this ABC would break at construction if a new abstract method appeared —
        which is exactly how 5.0.3 broke `nodus_sdk` at construction (#185), and
        why the dependent suites now run before any publish. The default is
        therefore lossy-but-working; both in-tree stores override it faithfully.
        """
        return self.save_run(record)

    @abstractmethod
    def create_run(
        self,
        *,
        run_id: str,
        graph_id: str,
        workflow_name: str | None,
        execution_kind: str | None,
        metadata: dict[str, object] | None = None,
    ) -> WorkflowRunRecord:
        raise NotImplementedError

    def delete_run(self, run_id: str) -> bool:
        """Remove a run record. Returns whether one was removed.

        Concrete with a no-op default rather than abstract (#476): a store is a
        host-implementable surface, and adding an abstract method would break
        every existing implementation to gain a capability only cleanup uses.
        A store that does not override this reports `False` and cleanup leaves
        its records alone.
        """
        return False

    @abstractmethod
    def claim_run(
        self,
        run_id: str,
        *,
        owner: str,
        expected_statuses: tuple[str, ...] = (
            RUN_STATUS_PENDING,
            RUN_STATUS_RUNNING,
            RUN_STATUS_WAITING,
            RUN_STATUS_RETRY_SCHEDULED,
        ),
    ) -> WorkflowClaim | None:
        raise NotImplementedError

    @abstractmethod
    def release_claim(self, run_id: str, token: str | None) -> WorkflowRunRecord | None:
        raise NotImplementedError

    def renew_claim(self, run_id: str, token: str) -> WorkflowClaim | None:
        """Extend the claim `token` holds on `run_id`, atomically, or return None.

        None means the claim is no longer this holder's: it was released, or it
        expired and someone else took it. A holder that gets None must stop
        acting on the run, because another process now owns it (#180, durable
        coroutines). Not abstract, so an existing third-party store keeps
        working; it simply cannot be renewed, and durable coroutines refuse a
        store that does not declare `EXCLUSIVE_CLAIMS_ACROSS_PROCESSES` anyway.
        """
        raise NotImplementedError(f"{type(self).__name__} cannot renew a claim")

    def update_claimed_run(self, run_id: str, token: str, mutate) -> WorkflowRunRecord | None:
        """Apply `mutate(record)` and save, only while `token` still holds the run.

        Atomic: the claim check and the write cannot be separated by another
        writer. Returns the saved record, or None -- and writes nothing -- if
        the claim is gone (released, taken over, or cleared by `cancel_run`) or
        the run has reached a terminal status. A durable coroutine writes only
        through this (#912): a read-then-`save_run` let a cancel or a takeover
        landing between the two be overwritten, so the run came back `running`.
        """
        raise NotImplementedError(f"{type(self).__name__} cannot update under a claim")

    @abstractmethod
    def register_wait(
        self,
        run_id: str,
        *,
        event_type: str,
        correlation_key: str | None = None,
        payload: dict[str, object] | None = None,
        deadline_ms: float | None = None,
        schema: dict[str, object] | None = None,
        on_timeout: str = "fail",
    ) -> WorkflowRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def claim_waiting_run_for_resume(
        self,
        run_id: str,
        *,
        owner: str,
        event_type: str | None = None,
        correlation_key: str | None = None,
    ) -> WorkflowClaim | None:
        raise NotImplementedError

    @abstractmethod
    def clear_wait(self, run_id: str, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def schedule_retry(
        self,
        run_id: str,
        *,
        task_id: str | None,
        step_name: str | None,
        attempt: float | None,
        max_retries: float | None,
        delay_ms: float | None,
        next_attempt_at: float | None,
        classification: str | None,
        last_error: str | None,
    ) -> WorkflowRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def clear_retry(self, run_id: str, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord | None:
        raise NotImplementedError

    @abstractmethod
    def retry_due(self, run_id: str, *, now_ms: float | None = None) -> bool:
        raise NotImplementedError

    @abstractmethod
    def list_due_retry_runs(self, *, now_ms: float | None = None) -> list[WorkflowRunRecord]:
        raise NotImplementedError

    @abstractmethod
    def expire_wait_timeout(
        self,
        run_id: str,
        *,
        now_ms: float | None = None,
        next_status: str = RUN_STATUS_DEAD_LETTERED,
        release_schedules: bool = False,
    ) -> WorkflowRunRecord | None:
        """Settle a wait whose deadline has passed.

        `release_schedules` says whether the caller is able to **resume** the run
        afterwards, and defaults to no (#733). A wait declared
        `on_timeout: "resume"` is a schedule: releasing it clears the wait and
        marks the run `running`, which removes the only handle anything has on
        it — so a caller that releases without resuming strands the run for good.
        Leaving it waiting instead costs one sweep of latency and nothing else.
        """
        raise NotImplementedError

    @abstractmethod
    def expire_wait_timeouts(
        self,
        *,
        now_ms: float | None = None,
        release_schedules: bool = False,
    ) -> list[WorkflowRunRecord]:
        raise NotImplementedError

    @abstractmethod
    def list_runs(self) -> list[WorkflowRunRecord]:
        raise NotImplementedError

    @abstractmethod
    def list_rehydratable_runs(self) -> list[WorkflowRunRecord]:
        raise NotImplementedError

    @abstractmethod
    def list_terminal_runs(self) -> list[WorkflowRunRecord]:
        raise NotImplementedError

    def list_all_runs(self) -> list[WorkflowRunRecord]:
        """Every record this store holds, with no bound applied (#869).

        `list_runs()` may legitimately trim finished history — `LocalWorkflowStore`
        drops terminal runs older than `terminal_max_age_days`. That is fine for a
        sweep and wrong for a **migration**, which is the one operation that has to
        be exhaustive: a run the migration does not carry is a run that does not
        exist after the backend switch, and `_unmigrated_local_runs` counts raw
        files, so anything skipped here is warned about forever and can never be
        cleared.

        **Concrete, not abstract**, per `list_runs_waiting_for` above: a new
        abstract method breaks every out-of-tree store at construction, which is
        exactly how 5.0.3 broke `nodus_sdk` (#185). The default is right for any
        store whose `list_runs()` is already complete — which is every store here
        except the local one.
        """
        return self.list_runs()

    def list_runs_waiting_for(
        self,
        event_type: str,
        *,
        correlation_key: str | None = None,
    ) -> list[WorkflowRunRecord]:
        """Runs parked on `event_type`, oldest first (#181).

        The lookup a dispatcher needs and the store did not have.

        **Concrete, not abstract** — the same call `restore_run` and `delete_run`
        make, for the same reason. A store is a host-implementable surface, and a
        new abstract method breaks every out-of-tree implementation *at
        construction*: precisely how 5.0.3 broke `nodus_sdk` (#185). The default
        below works for any store that can list its runs, which is all of them,
        so nothing outside this repo has to change to gain the capability.

        It scans, as `list_rehydratable_runs` and `list_due_retry_runs` do —
        `wait_json` is unindexed. A backend able to push the filter into its
        query engine should override this; neither in-tree store does yet, and
        the cost bound for all of them is #380.
        """
        return _runs_waiting_for_event(self.list_runs(), event_type, correlation_key)

    @abstractmethod
    def store_info(self) -> dict[str, object]:
        raise NotImplementedError


def _serialize_record(record: WorkflowRunRecord) -> tuple:
    return (
        record.run_id,
        record.graph_id,
        record.workflow_name,
        record.execution_kind,
        record.status,
        record.created_at,
        record.updated_at,
        record.current_checkpoint,
        record.resume_count,
        record.last_error,
        _state_json(record.metadata),
        _state_json(record.claim.to_dict() if record.claim is not None else None),
        _state_json(record.wait.to_dict() if record.wait is not None else None),
    )


def _record_from_row(row) -> WorkflowRunRecord | None:
    if row is None:
        return None
    payload = {
        "run_id": row["run_id"],
        "graph_id": row["graph_id"],
        "workflow_name": row["workflow_name"],
        "execution_kind": row["execution_kind"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "current_checkpoint": row["current_checkpoint"],
        "resume_count": row["resume_count"],
        "last_error": row["last_error"],
        "metadata": json.loads(row["metadata_json"] or "{}"),
        "claim": json.loads(row["claim_json"] or "null"),
        "wait": json.loads(row["wait_json"] or "null"),
    }
    return WorkflowRunRecord.from_dict(payload)


def _sorted_run_records(records: list[WorkflowRunRecord]) -> list[WorkflowRunRecord]:
    records.sort(key=lambda item: ((item.updated_at or 0.0), item.run_id))
    return records


def _retry_metadata(
    *,
    task_id: str | None,
    step_name: str | None,
    attempt: float | None,
    max_retries: float | None,
    delay_ms: float | None,
    next_attempt_at: float | None,
    classification: str | None,
    last_error: str | None,
) -> dict[str, object | None]:
    return {
        "task_id": task_id,
        "step": step_name,
        "attempt": attempt,
        "max_retries": max_retries,
        "delay_ms": delay_ms,
        "next_attempt_at": next_attempt_at,
        "classification": classification or "retryable",
        "last_error": last_error,
    }


def _schedule_retry_on_record(
    record: WorkflowRunRecord,
    *,
    task_id: str | None,
    step_name: str | None,
    attempt: float | None,
    max_retries: float | None,
    delay_ms: float | None,
    next_attempt_at: float | None,
    classification: str | None,
    last_error: str | None,
) -> WorkflowRunRecord:
    record.status = RUN_STATUS_RETRY_SCHEDULED
    record.wait = None
    record.last_error = last_error
    record.metadata["retry"] = _retry_metadata(
        task_id=task_id,
        step_name=step_name,
        attempt=attempt,
        max_retries=max_retries,
        delay_ms=delay_ms,
        next_attempt_at=next_attempt_at,
        classification=classification,
        last_error=last_error,
    )
    return record


def _retry_due_for_record(record: WorkflowRunRecord, *, now_ms: float | None = None) -> bool:
    if record.status != RUN_STATUS_RETRY_SCHEDULED:
        return False
    retry = record.metadata.get("retry")
    if not isinstance(retry, dict):
        return True
    next_attempt_at = retry.get("next_attempt_at")
    if not isinstance(next_attempt_at, (int, float)):
        return True
    if not is_store_time(next_attempt_at):
        # Pre-#725 process clock (see the wait case above). Not due: firing a
        # retry early is a side effect nobody asked for at that moment, and the
        # backoff it was scheduled with is exactly what would be discarded.
        return False
    if now_ms is None:
        now_ms = store_time_ms()
    return float(now_ms) >= float(next_attempt_at)


def _clear_retry_on_record(record: WorkflowRunRecord, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord:
    record.metadata.pop("retry", None)
    record.status = next_status
    return record


def _register_wait_on_record(
    record: WorkflowRunRecord,
    *,
    event_type: str,
    correlation_key: str | None = None,
    payload: dict[str, object] | None = None,
    deadline_ms: float | None = None,
    schema: dict[str, object] | None = None,
    on_timeout: str = "fail",
) -> WorkflowRunRecord:
    record.status = RUN_STATUS_WAITING
    record.wait = WorkflowWaitRecord(
        event_type=event_type,
        correlation_key=correlation_key,
        payload=payload,
        registered_at=store_time_ms(),
        deadline_ms=deadline_ms,
        schema=schema,
        on_timeout=on_timeout,
    )
    return record


def _clear_wait_on_record(record: WorkflowRunRecord, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord:
    record.wait = None
    record.status = next_status
    return record


def _expire_wait_timeout_on_record(
    record: WorkflowRunRecord,
    *,
    now_ms: float | None = None,
    next_status: str = RUN_STATUS_DEAD_LETTERED,
    release_schedules: bool = False,
) -> WorkflowRunRecord | None:
    if record.status != RUN_STATUS_WAITING or record.wait is None:
        return None
    deadline_ms = record.wait.deadline_ms
    registered_at = record.wait.registered_at
    if deadline_ms is None or registered_at is None:
        return None
    if not is_store_time(registered_at):
        # Pre-#725: `registered_at` is milliseconds since the *writing* process
        # started, and nothing recorded when that was, so it cannot be converted.
        # Left alone rather than compared: a deadline is permission to stop work,
        # and resolving an uncomparable one as "due" would kill a run that was
        # never asked to stop. The wait still resumes normally when its event
        # arrives; `nodus workflow cleanup` retires it if it never does.
        return None
    if now_ms is None:
        now_ms = store_time_ms()
    expires_at = float(registered_at) + float(deadline_ms)
    if float(now_ms) < expires_at:
        return None
    if record.wait.on_timeout == "resume":
        # #176: the deadline was a *schedule*, not a patience limit, so it
        # releases the run instead of dead-lettering it.
        #
        # #733: but releasing and resuming are not separable. A released run is
        # `running` with its steps `pending` and no wait record, which makes it
        # invisible to `expire_wait_timeouts` forever -- so a caller that clears
        # the wait and cannot then resume strands the run permanently, silently,
        # and unrecoverably. Two of the four callers were exactly that, one of
        # them a background thread that is on by default.
        #
        # So the caller has to say it can resume, and the default is that it
        # cannot: leaving the wait in place costs a sweep's worth of latency,
        # and the next sweep -- which does resume -- settles it. Losing time is
        # recoverable and losing the work is not, so the safe answer is the
        # default one and a caller added later gets a late schedule rather than
        # a lost one.
        #
        # An earlier comment here claimed clearing the wait "is the whole
        # mechanism" because "the next sweep adopts it and carries on". Adoption
        # does not carry anything on; that is what #729 established at the one
        # site it was looking at, and three other callers were leaning on the
        # sentence rather than on the behaviour.
        if not release_schedules:
            return None
        return _clear_wait_on_record(record, next_status=RUN_STATUS_RUNNING)
    record.status = next_status
    record.claim = None
    record.last_error = f"Wait timeout expired for '{record.run_id}'"
    record.metadata["wait_timeout"] = {
        "expired_at": float(now_ms),
        "registered_at": float(registered_at),
        "deadline_ms": float(deadline_ms),
        "event_type": record.wait.event_type,
        "correlation_key": record.wait.correlation_key,
    }
    return record


def _rehydratable_run_records(records: list[WorkflowRunRecord]) -> list[WorkflowRunRecord]:
    return _sorted_run_records(
        [record for record in records if record.status in REHYDRATABLE_RUN_STATUSES]
    )


def _terminal_run_records(records: list[WorkflowRunRecord]) -> list[WorkflowRunRecord]:
    return [record for record in records if record.status in TERMINAL_RUN_STATUSES]


def _runs_waiting_for_event(
    records: list[WorkflowRunRecord],
    event_type: str,
    correlation_key: str | None = None,
) -> list[WorkflowRunRecord]:
    """The runs parked on `event_type` — #181's missing half.

    A wait has always recorded its `event_type` durably, and
    `claim_waiting_run_for_resume` has always been willing to *verify* one. What
    was missing is the direction a dispatcher actually needs: an event arrives
    and nothing can say which run it belongs to. Every delivery path therefore
    required the caller to know the run id already, which is exactly the step a
    host in another process cannot do.

    `correlation_key=None` means "do not filter on it", not "match runs with no
    key" — a distinction worth stating because the wrong reading silently widens
    a delivery. Passing a key matches only runs that declared that same key.
    """
    matched = [
        record
        for record in records
        if record.status == RUN_STATUS_WAITING
        and record.wait is not None
        and record.wait.event_type == event_type
        and (correlation_key is None or record.wait.correlation_key == correlation_key)
    ]
    return _sorted_run_records(matched)


# How long a sharing violation is waited out before it is raised (#939). It
# used to be 5 attempts, about 0.2 s, and a process reading one record in a
# tight loop outlasted that: the writer's `save_run` failed within seconds in
# every run. Measured with the read retry in place, the slowest save that
# survived such a reader took 1.1 s. 2 s is about twice that.
_SHARING_VIOLATION_BUDGET_S = 2.0
# The longest single sleep. A reader releases its handle within milliseconds,
# so a long sleep would mostly waste the window it is waiting for.
_SHARING_VIOLATION_MAX_SLEEP_S = 0.1


def _retry_sharing_violation(
    op,
    *,
    budget_s: float = _SHARING_VIOLATION_BUDGET_S,
    clock=None,
    sleep=None,
):
    """Run `op()`, retrying briefly on a Windows sharing violation (#376, #939).

    The one place `LocalWorkflowStore` decides how long a transient
    `PermissionError` is waited out, for reads and writes alike. On Windows,
    opening a record while another process renames over it fails with
    `[Errno 13]`, and renaming over a record another process has open fails
    with `[WinError 5]`. Both clear within milliseconds. #376 retried the write
    and left the read bare, so a reader in a second process saw ~5% of its
    `get_run` calls fail against a busy writer (#939). One helper means the two
    halves cannot drift apart again.

    Bounded by time, not by a count of tries: once `budget_s` has passed since
    the first try, the error is raised, because blocking forever is worse than
    failing loudly. A count was the wrong unit. What a writer has to outlast is
    how long a reader holds the file, and five quick tries covered 0.2 s of it.

    The cost of the wait: `save_run` and `get_run` call this holding the
    store's in-process lock, so other threads in the same process wait too,
    for up to `budget_s`. That happens only under contention, when the
    alternative was a failed call, and for a write a lost update.

    POSIX permits both operations, so there this only ever sees a real
    permission error, which it re-raises after the same bounded wait.

    `clock` and `sleep` exist for the tests, so the budget can be checked
    without waiting it out. They default to `time.monotonic` and `time.sleep`,
    resolved late for the reason `_replace_with_retry` gives (#612).
    """
    now = clock if clock is not None else time.monotonic
    pause = sleep if sleep is not None else time.sleep
    deadline = now() + budget_s
    attempt = 0
    while True:
        try:
            return op()
        except PermissionError:
            remaining = deadline - now()
            if remaining <= 0:
                raise
            attempt += 1
            pause(min(0.02 * attempt, _SHARING_VIOLATION_MAX_SLEEP_S, remaining))


class LocalWorkflowStore(WorkflowStore):
    """File-backed local store for workflow runs and claims.

    Warning: intended for development and single-process use only.
    ``list_runs()`` reads every run file on every call, so cost is linear in the
    number of accumulated runs — roughly 60 ms per 300 runs, 3.8 s per 10,000
    (measured 2026-08-15, after #380 removed the per-record ``mkdir`` and
    ``stat``). A sweeper calling it on a timer is the usual way this bites.

    Two knobs bound it:

    - ``terminal_max_age_days`` (default 30) drops **finished** runs not modified
      in that many days from ``list_runs()``. It bounds the returned history, not
      the directory and — since #869 — not the scan: a run's status is only
      knowable by reading it, so every file is read.

      Until #869 it skipped on mtime alone, before opening the file. That was the
      scan bound, and the price was live state: a run parked at ``workflow_wait``
      for longer than the bound vanished from every query, including the ones
      that exist to rescue it. ``list_all_runs()`` ignores this bound entirely
      and is what a migration uses.
    - ``max_terminal_runs`` (default ``None``, off) caps how many finished runs
      are kept, deleting the oldest first as new ones complete. Off by default
      because run records are history a host may rely on. Live runs are never
      pruned.

    Measured on one Windows box with every record aged out — the worst case for
    the change, since nothing could be skipped unread:

    ===========  ==================  ==============
    records      mtime-only (5.14)   status-aware
    ===========  ==================  ==============
    300          1.0 ms              53 ms
    1,000        3.9 ms              165 ms
    3,000        9.3 ms              627 ms
    10,000       33.6 ms             2,194 ms
    ===========  ==================  ==============

    The auto-sweep runs every 30 s, so ten thousand accumulated runs cost roughly
    a 7% duty cycle. ``SQLiteWorkflowStore`` has never filtered and has always
    paid the equivalent; a store that has grown that large wants it, or wants
    ``nodus workflow cleanup``.

    Use ``SQLiteWorkflowStore`` for long-lived or production deployments.
    """

    def __init__(
        self,
        root: str | None = None,
        *,
        claim_ttl_ms: float = 30_000.0,
        terminal_max_age_days: float = 30.0,
        max_terminal_runs: int | None = None,
    ) -> None:
        resolved = root or workflow_store_root()  # #585
        self.root = os.path.abspath(resolved)
        # The records, not the root: a host may point `root` at a directory its
        # guests also write to.
        register_state_path(os.path.join(self.root, "runs"))
        self.claim_ttl_ms = claim_ttl_ms
        self.terminal_max_age_days = terminal_max_age_days
        self.max_terminal_runs = max_terminal_runs
        self._lock = threading.Lock()
        self._runs_root_cache: str | None = None

    def _ensure_root(self) -> str:
        try:
            os.makedirs(self.root, exist_ok=True)
        except FileExistsError:
            if not os.path.isdir(self.root):
                raise
        return self.root

    def _runs_root(self) -> str:
        """The runs directory, created once per store instance.

        #380: this used to `makedirs` both the root and the runs directory on
        every call, and it is called once per record via `_run_path` — so
        listing 3,000 runs made 6,000 mkdir syscalls and spent 1.7 of its 4.2
        seconds there. The directory cannot stop existing under a live store
        that already created it; `_runs_root_uncached` restores the guarantee if
        something removes it.
        """
        if self._runs_root_cache is None:
            self._runs_root_cache = self._runs_root_uncached()
        return self._runs_root_cache

    def _runs_root_uncached(self) -> str:
        root = os.path.join(self._ensure_root(), "runs")
        try:
            os.makedirs(root, exist_ok=True)
        except FileExistsError:
            if not os.path.isdir(root):
                raise
        register_state_path(root)
        return root

    def _run_path(self, run_id: str) -> str:
        # Validated so a traversing run_id cannot read, overwrite or delete a
        # `.json` outside the runs directory via get_run/save_run/delete_run.
        return os.path.join(self._runs_root(), f"{safe_state_id(run_id)}.json")

    def _atomic_write_json(self, path: str, data: dict) -> None:
        tmp_path = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            # #871: no `sort_keys` -- see `_state_json`.
            handle.write(_state_json(data))
            handle.flush()
            os.fsync(handle.fileno())
        self._replace_with_retry(tmp_path, path)

    @staticmethod
    def _replace_with_retry(
        tmp_path: str,
        path: str,
        *,
        budget_s: float = _SHARING_VIOLATION_BUDGET_S,
        replace=None,
    ) -> None:
        """`os.replace`, retried briefly on Windows sharing violations (#376).

        On Windows the replace fails with `[WinError 5] Access is denied` while
        any handle to the destination is open. In-process readers now hold the
        store lock, which removes the case this repo hit — but a virus scanner,
        an indexer or another process reading the store can hold a handle for a
        few milliseconds, and losing a run record to that is not acceptable when
        waiting is enough. POSIX never takes this path.

        `replace` exists for the tests and defaults to `os.replace` (#612). A
        test that wants to observe the retry has to make the rename fail, and
        the only other way to do that is to monkeypatch the *module-global*
        `os.replace` — which every other caller in the process shares. That was
        not a hypothetical: a test counting calls saw 7 where its own logic
        accounts for 3, because the graph-state writer and the bytecode cache
        renamed files in the same window, and the failure moved between runs.
        Worse, the sibling test made the global raise for ~200 ms, so any
        concurrent rename anywhere in the process failed outright.

        Resolved late rather than bound as a default, so the behaviour of every
        real caller is exactly what it was.

        The retry policy itself is `_retry_sharing_violation`, shared with
        `_read_record_json` (#939), and so is its 2 s budget.
        """
        do_replace = replace if replace is not None else os.replace
        _retry_sharing_violation(lambda: do_replace(tmp_path, path), budget_s=budget_s)

    @staticmethod
    def _read_record_json(path: str, *, opener=None) -> dict:
        """Read one record file, through the same retry as the write (#939).

        A second process replacing the record makes the open fail with
        `[Errno 13]` for a few milliseconds on Windows. The in-process lock
        cannot help with that, so `get_run` from one process failed while a
        sweep or a step in another was saving. A missing file is not retried:
        `FileNotFoundError` is not a `PermissionError`.

        `opener` exists for the tests and defaults to `open`, for the reason
        `_replace_with_retry` gives about `os.replace` (#612).
        """
        do_open = opener if opener is not None else open

        def read() -> dict:
            with do_open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)

        return _retry_sharing_violation(read)

    def _load_run_unlocked(self, run_id: str) -> WorkflowRunRecord | None:
        # #380: no `os.path.exists` pre-check — the open below already reports a
        # missing file, and the extra stat doubled the syscalls per record in
        # list_runs(). It was also a race: the file could vanish between the two.
        try:
            return WorkflowRunRecord.from_dict(self._read_record_json(self._run_path(run_id)))
        except (FileNotFoundError, InvalidStateId):
            # An id that cannot name a file names no run.
            return None

    def get_run(self, run_id: str) -> WorkflowRunRecord | None:
        with self._lock:
            return self._load_run_unlocked(run_id)

    def delete_run(self, run_id: str) -> bool:
        with self._lock:
            try:
                os.remove(self._run_path(run_id))
                return True
            except (OSError, InvalidStateId):
                return False

    def save_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        record.updated_at = store_time_ms()
        if record.created_at is None:
            record.created_at = record.updated_at
        return self._write_run(record)

    def restore_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        """Write verbatim, keeping the record's own timestamps (#174)."""
        return self._write_run(record)

    def _write_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        with self._lock:
            self._atomic_write_json(self._run_path(record.run_id), record.to_dict())
        if record.status in TERMINAL_RUN_STATUSES:
            self._prune_terminal_runs()
        return record

    def _prune_terminal_runs(self) -> None:
        """Keep at most ``max_terminal_runs`` finished runs, oldest deleted first.

        Opt-in, and off by default: run records are a history a host may be
        relying on, and silently deleting them is not a decision this store
        should make on anyone's behalf. Age-based retention
        (``terminal_max_age_days``) bounds the returned history but not the
        directory, so a host that keeps a store for years and wants a hard
        ceiling sets this (#380).

        Only terminal runs are ever removed — a waiting or retrying run is live
        state, whatever the count. That guarantee is the `status in
        TERMINAL_RUN_STATUSES` filter below and holds regardless of which
        listing feeds it.

        **`include_aged_terminal=True`, or the ceiling is not a ceiling (#875).**
        This drew from the age-bounded listing, which drops terminal runs older
        than `terminal_max_age_days` — and terminal is exactly what this
        deletes. So the runs it could see were the ones it was least meant to
        remove, and the oldest history accumulated forever: measured, a ceiling
        of 2 left **6** files on disk after six finished runs, and the four
        survivors were the four oldest.

        It costs little, and not what it looks like. Since #869
        `_list_runs_unlocked` reads every file anyway — a run's status is only
        knowable by loading it — so the flag adds **no I/O**; what it adds is
        materialising and sorting the records the age bound used to discard
        after paying for them. Measured at 400 aged terminal records: 53 ms
        without, 65 ms with. And pruning shrinks the directory, so it is
        self-limiting after the first pass, which the un-pruned case never was.
        """
        limit = self.max_terminal_runs
        if limit is None or limit < 0:
            return
        with self._lock:
            terminal = sorted(
                (
                    r
                    for r in self._list_runs_unlocked(include_aged_terminal=True)
                    if r.status in TERMINAL_RUN_STATUSES
                ),
                key=lambda r: (r.updated_at or 0, r.run_id),
            )
            for stale in terminal[: max(0, len(terminal) - limit)]:
                try:
                    os.remove(self._run_path(stale.run_id))
                except OSError:
                    continue
                # #476: the record's other half. A run is split across this
                # store and `.nodus/graphs/`; a host that opts into a record
                # cap wants the run gone, not half of it, so the graph snapshot
                # and checkpoint go with the record. The graph root is
                # CWD-relative while this store's root was made absolute at
                # construction, so the pair lines up when both were created
                # from the same working directory -- which is every in-process
                # path that writes both.
                from nodus.orchestration.task_graph import delete_checkpoint, delete_graph_state

                delete_graph_state(stale.run_id)
                delete_checkpoint(stale.run_id)

    def create_run(
        self,
        *,
        run_id: str,
        graph_id: str,
        workflow_name: str | None,
        execution_kind: str | None,
        metadata: dict[str, object] | None = None,
    ) -> WorkflowRunRecord:
        now = store_time_ms()
        existing = self.get_run(run_id)
        if existing is not None:
            return existing
        record = WorkflowRunRecord(
            run_id=run_id,
            graph_id=graph_id,
            workflow_name=workflow_name,
            execution_kind=execution_kind,
            status=RUN_STATUS_PENDING,
            created_at=now,
            updated_at=now,
            metadata=dict(metadata or {}),
        )
        return self.save_run(record)

    def claim_run(
        self,
        run_id: str,
        *,
        owner: str,
        expected_statuses: tuple[str, ...] = (
            RUN_STATUS_PENDING,
            RUN_STATUS_RUNNING,
            RUN_STATUS_WAITING,
            RUN_STATUS_RETRY_SCHEDULED,
        ),
    ) -> WorkflowClaim | None:
        now = store_time_ms()
        with self._lock:
            record = self._load_run_unlocked(run_id)
            if record is None or record.status not in expected_statuses:
                return None
            claim = record.claim
            # A legacy `expires_at` (pre-#725) resolves the other way from a
            # deadline: a claim is a liveness marker, and one written by a
            # process whose clock we cannot read is a process that is gone.
            # Honouring it forever would strand the run; letting it be stolen is
            # what claims exist to allow.
            if (claim is not None and claim.expires_at is not None
                    and is_store_time(claim.expires_at) and claim.expires_at > now):
                return None
            fresh = WorkflowClaim(
                token=f"claim_{uuid.uuid4().hex[:12]}",
                owner=owner,
                claimed_at=now,
                expires_at=now + self.claim_ttl_ms,
            )
            record.claim = fresh
            record.updated_at = now
            self._atomic_write_json(self._run_path(run_id), record.to_dict())
            return fresh

    def release_claim(self, run_id: str, token: str | None) -> WorkflowRunRecord | None:
        with self._lock:
            record = self._load_run_unlocked(run_id)
            if record is None:
                return None
            if token is None or record.claim is None or record.claim.token == token:
                record.claim = None
                record.updated_at = store_time_ms()
                self._atomic_write_json(self._run_path(run_id), record.to_dict())
            return record

    def renew_claim(self, run_id: str, token: str) -> WorkflowClaim | None:
        # Exclusive within this process only, like `claim_run` here.
        now = store_time_ms()
        with self._lock:
            record = self._load_run_unlocked(run_id)
            if record is None or record.claim is None or record.claim.token != token:
                return None
            if record.status in TERMINAL_RUN_STATUSES:
                return None  # #912: a cancelled run's claim is void
            record.claim = WorkflowClaim(token=token, owner=record.claim.owner,
                                         claimed_at=record.claim.claimed_at,
                                         expires_at=now + self.claim_ttl_ms)
            record.updated_at = now
            self._atomic_write_json(self._run_path(run_id), record.to_dict())
            return record.claim

    def update_claimed_run(self, run_id: str, token: str, mutate) -> WorkflowRunRecord | None:
        # Exclusive within this process only, like the rest of this store.
        with self._lock:
            record = self._load_run_unlocked(run_id)
            if (record is None or record.claim is None or record.claim.token != token
                    or record.status in TERMINAL_RUN_STATUSES):
                return None
            mutate(record)
            record.updated_at = store_time_ms()
            self._atomic_write_json(self._run_path(run_id), record.to_dict())
            return record

    def register_wait(
        self,
        run_id: str,
        *,
        event_type: str,
        correlation_key: str | None = None,
        payload: dict[str, object] | None = None,
        deadline_ms: float | None = None,
        schema: dict[str, object] | None = None,
        on_timeout: str = "fail",
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _register_wait_on_record(
            record,
            event_type=event_type,
            correlation_key=correlation_key,
            payload=payload,
            deadline_ms=deadline_ms,
            schema=schema,
            on_timeout=on_timeout,
        )
        return self.save_run(record)

    def claim_waiting_run_for_resume(
        self,
        run_id: str,
        *,
        owner: str,
        event_type: str | None = None,
        correlation_key: str | None = None,
    ) -> WorkflowClaim | None:
        record = self.get_run(run_id)
        if record is None or record.wait is None or record.status != RUN_STATUS_WAITING:
            return None
        if event_type is not None and record.wait.event_type != event_type:
            return None
        if correlation_key is not None and record.wait.correlation_key != correlation_key:
            return None
        return self.claim_run(run_id, owner=owner, expected_statuses=(RUN_STATUS_WAITING,))

    def clear_wait(
        self,
        run_id: str,
        *,
        next_status: str = RUN_STATUS_RUNNING,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _clear_wait_on_record(record, next_status=next_status)
        return self.save_run(record)

    def schedule_retry(
        self,
        run_id: str,
        *,
        task_id: str | None,
        step_name: str | None,
        attempt: float | None,
        max_retries: float | None,
        delay_ms: float | None,
        next_attempt_at: float | None,
        classification: str | None,
        last_error: str | None,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _schedule_retry_on_record(
            record,
            task_id=task_id,
            step_name=step_name,
            attempt=attempt,
            max_retries=max_retries,
            delay_ms=delay_ms,
            next_attempt_at=next_attempt_at,
            classification=classification,
            last_error=last_error,
        )
        return self.save_run(record)

    def clear_retry(
        self,
        run_id: str,
        *,
        next_status: str = RUN_STATUS_RUNNING,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _clear_retry_on_record(record, next_status=next_status)
        return self.save_run(record)

    def retry_due(self, run_id: str, *, now_ms: float | None = None) -> bool:
        record = self.get_run(run_id)
        if record is None:
            return False
        return _retry_due_for_record(record, now_ms=now_ms)

    def list_due_retry_runs(self, *, now_ms: float | None = None) -> list[WorkflowRunRecord]:
        due: list[WorkflowRunRecord] = []
        for record in self.list_runs():
            if _retry_due_for_record(record, now_ms=now_ms):
                due.append(record)
        return _sorted_run_records(due)

    def expire_wait_timeout(
        self,
        run_id: str,
        *,
        now_ms: float | None = None,
        next_status: str = RUN_STATUS_DEAD_LETTERED,
        release_schedules: bool = False,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        expired = _expire_wait_timeout_on_record(
            record,
            now_ms=now_ms,
            next_status=next_status,
            release_schedules=release_schedules,
        )
        if expired is None:
            return None
        return self.save_run(expired)

    def expire_wait_timeouts(
        self,
        *,
        now_ms: float | None = None,
        release_schedules: bool = False,
    ) -> list[WorkflowRunRecord]:
        # #380: only runs that are actually waiting can expire. This used to call
        # expire_wait_timeout() for every run, and that re-reads the file it was
        # just handed — two full reads of the whole directory per sweep, on a
        # background timer. Filtering first makes the common case (nothing
        # waiting) cost one pass instead of two.
        expired: list[WorkflowRunRecord] = []
        for record in self.list_runs():
            if record.status != RUN_STATUS_WAITING:
                continue
            updated = self.expire_wait_timeout(
                record.run_id, now_ms=now_ms, release_schedules=release_schedules
            )
            if updated is not None:
                expired.append(updated)
        return _sorted_run_records(expired)

    def list_runs(self) -> list[WorkflowRunRecord]:
        # #376: hold the lock while scanning. Reads were lock-free, so a scan
        # could have a run file open exactly while another thread replaced it —
        # and on Windows `os.replace` onto a path someone else has open fails
        # with "[WinError 5] Access is denied", surfacing as a LangRuntimeError
        # out of a workflow that did nothing wrong. POSIX allows the replace, so
        # this is invisible on Linux and reproducible here.
        #
        # `_prune_terminal_runs` already holds the lock and must keep calling the
        # unlocked variant: threading.Lock is not reentrant.
        with self._lock:
            return self._list_runs_unlocked()

    def _list_runs_unlocked(self, *, include_aged_terminal: bool = False) -> list[WorkflowRunRecord]:
        # #869: the age bound may only drop a run this has established is
        # TERMINAL. It used to skip on mtime alone, before opening the file —
        # cheaper, and it hid live state: a run parked at `workflow_wait` for
        # longer than the bound stopped existing as far as every caller was
        # concerned. `nodus workflow runs` reported `waiting: 0`,
        # `list_rehydratable_runs()` never offered it to the adoption sweep,
        # `migrate-store` neither carried nor skipped it, and the #174 warning
        # v6-flip: default-store-sqlite
        # that exists to say "these runs will be stranded at 6.0.0" went silent
        # for the one store whose runs were about to be stranded. `get_run(id)`
        # still returned it, `waiting`, the whole time.
        #
        # The status is only knowable by reading the file, so this is the cost:
        # measured on this box with every record aged out, list_runs() goes from
        # 1.0ms to 53ms at 300 records and 34ms to 2.2s at 10,000. Against the
        # 30s sweep interval that is a 7% duty cycle at ten thousand runs, and
        # `SQLiteWorkflowStore` — which never filtered, and is what the class
        # docstring already tells a long-lived deployment to use — has always
        # paid it. Correctness on a dev store is worth 50ms per 300 runs.
        root = self._runs_root()
        records: list[WorkflowRunRecord] = []
        cutoff_s: float | None = None
        if not include_aged_terminal and self.terminal_max_age_days > 0:
            cutoff_s = time.time() - self.terminal_max_age_days * 86_400.0
        for entry in os.scandir(root):
            if not entry.name.endswith(".json") or entry.name.endswith(".tmp"):
                continue
            record = self._load_run_unlocked(entry.name[:-5])
            if record is None:
                continue
            if (
                cutoff_s is not None
                and record.status in TERMINAL_RUN_STATUSES
                and entry.stat().st_mtime < cutoff_s
            ):
                continue  # finished, and older than terminal_max_age_days
            records.append(record)
        return _sorted_run_records(records)

    def list_all_runs(self) -> list[WorkflowRunRecord]:
        with self._lock:
            return self._list_runs_unlocked(include_aged_terminal=True)

    def list_rehydratable_runs(self) -> list[WorkflowRunRecord]:
        return _rehydratable_run_records(self.list_runs())

    def list_terminal_runs(self) -> list[WorkflowRunRecord]:
        return _terminal_run_records(self.list_runs())

    def store_info(self) -> dict[str, object]:
        return {
            "backend": "local",
            "root": self.root,
            "coordination_mode": "local_only",
        }



def _exec(conn: sqlite3.Connection, sql: str, params=()) -> None:
    """Run a statement and close its cursor.

    `conn.execute(...)` returns a cursor. Left unreferenced, CPython's refcounting
    frees it at once, which finalises the statement; a runtime without refcounting
    keeps it alive until the next GC, and the statement is still open when the
    enclosing block commits:

        sqlite3.OperationalError: cannot commit transaction - SQL statements in progress

    So the store was depending on *when CPython happens to free an object* for
    correctness (#516). These three helpers exist rather than a `close()` at each
    of the twelve call sites, because twelve places remembering is twelve places
    to forget and the thirteenth will.
    """
    _run(conn, sql, params, None)


def _fetchone(conn: sqlite3.Connection, sql: str, params=()):
    return _run(conn, sql, params, "one")


def _fetchall(conn: sqlite3.Connection, sql: str, params=()) -> list:
    return _run(conn, sql, params, "all") or []


def _exec_rowcount(conn: sqlite3.Connection, sql: str, params=()) -> int:
    return _run(conn, sql, params, "rowcount") or 0


def _run(conn: sqlite3.Connection, sql: str, params, fetch):
    """Own the cursor from creation so it closes even when the statement fails.

    `cur = conn.execute(...)` would create the cursor *inside* the call, so a
    statement that raises never returns one and there is nothing to close -- the
    failure path would be back to relying on refcounting, which is the whole bug.
    Taking the cursor first and executing on it puts every exit through the same
    `finally`.
    """
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        if fetch == "one":
            return cur.fetchone()
        if fetch == "all":
            return cur.fetchall()
        if fetch == "rowcount":
            return cur.rowcount
        return None
    finally:
        cur.close()


class SQLiteWorkflowStore(WorkflowStore):
    """SQLite-backed workflow store for cross-process coordination."""

    # `claim_run` reads and writes inside one `BEGIN IMMEDIATE` transaction,
    # which holds SQLite's write lock across processes for the whole check.
    EXCLUSIVE_CLAIMS_ACROSS_PROCESSES = True

    def __init__(self, path: str | None = None, *, claim_ttl_ms: float = 30_000.0) -> None:
        resolved = path or workflow_sqlite_path()  # #585
        self.path = os.path.abspath(resolved)
        self.claim_ttl_ms = claim_ttl_ms
        self._lock = threading.Lock()
        self._warned_recreated = False
        self._initialized = False
        self._ensure_db()
        register_state_path(self.path)

    def _ensure_parent(self) -> None:
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        self._ensure_parent()
        # #1035: every operation opens a new connection, and `sqlite3.connect`
        # creates a new, empty file when the old one is gone. Without the
        # schema, the next query raised `no such table: workflow_runs`, which
        # killed `RuntimeService`'s sweeper thread and so silently stopped wait
        # deadlines and retries. A store whose schema is gone now gets it back,
        # and says once that it was recreated, since the runs it held are gone.
        #
        # Asked of the schema, not of the file. Checking `os.path.exists` first
        # left a race in WAL mode: a delete of the database, then its `-wal`,
        # could land a reconnect in between, which recreated the schema into a
        # new `-wal` that the second delete then removed. The file existed and
        # held no table, so the check never fired again (seen on Linux CI).
        conn = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        _exec(conn, "PRAGMA journal_mode=WAL")
        _exec(conn, "PRAGMA synchronous=NORMAL")
        if not self._has_schema(conn):
            self._create_schema(conn)
            register_state_path(self.path)
            if self._initialized:
                self._warn_recreated()
        return conn

    @staticmethod
    def _has_schema(conn: sqlite3.Connection) -> bool:
        """Whether the runs table exists. A read of `sqlite_master`, which
        SQLite keeps in its schema cache, so it costs no write lock."""
        row = _fetchone(
            conn,
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'workflow_runs'",
        )
        return row is not None

    def _warn_recreated(self) -> None:
        if self._warned_recreated:
            return
        self._warned_recreated = True
        import warnings

        try:
            warnings.warn(
                f"the workflow store file {self.path} was missing, so it was "
                f"recreated empty: any runs it held are gone. Something removed it "
                f"while this store was in use (#1035).",
                RuntimeWarning,
                stacklevel=4,
            )
        except Warning:
            # Under `-W error` the warning is raised as an exception, here inside
            # `_connect` with the connection already open: raising would leak it
            # (on Windows, a held file), and on a server's sweeper thread it is
            # not the `sqlite3.Error` the sweep survives. The store has already
            # recovered, so the notice is dropped rather than turned into a
            # failure of the operation that recovered.
            pass

    @contextmanager
    def _managed_conn(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    def _ensure_db(self) -> None:
        with self._managed_conn() as conn:
            self._create_schema(conn)
        # Set after the first schema is in place: a file missing from here on
        # was removed while the store was in use, which is worth saying.
        self._initialized = True

    def _create_schema(self, conn: sqlite3.Connection) -> None:
        """The tables and index. Idempotent (`IF NOT EXISTS`)."""
        _exec(
            conn,
            """
            CREATE TABLE IF NOT EXISTS workflow_runs (
                run_id TEXT PRIMARY KEY,
                graph_id TEXT NOT NULL,
                workflow_name TEXT,
                execution_kind TEXT,
                status TEXT NOT NULL,
                created_at REAL,
                updated_at REAL,
                current_checkpoint TEXT,
                resume_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                metadata_json TEXT NOT NULL,
                claim_json TEXT,
                wait_json TEXT
            )
            """
        )
        _exec(
            conn,
            "CREATE INDEX IF NOT EXISTS idx_workflow_runs_status ON workflow_runs(status)",
        )

    def _get_run_with_conn(self, conn: sqlite3.Connection, run_id: str) -> WorkflowRunRecord | None:
        row = _fetchone(
            conn,
            """
            SELECT run_id, graph_id, workflow_name, execution_kind, status, created_at, updated_at,
                   current_checkpoint, resume_count, last_error, metadata_json, claim_json, wait_json
            FROM workflow_runs
            WHERE run_id = ?
            """,
            (run_id,),
        )
        return _record_from_row(row)

    def get_run(self, run_id: str) -> WorkflowRunRecord | None:
        with self._managed_conn() as conn:
            return self._get_run_with_conn(conn, run_id)

    def delete_run(self, run_id: str) -> bool:
        with self._managed_conn() as conn:
            return bool(
                _exec_rowcount(conn, "DELETE FROM workflow_runs WHERE run_id = ?", (run_id,))
            )

    def save_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        record.updated_at = store_time_ms()
        if record.created_at is None:
            record.created_at = record.updated_at
        return self._write_run(record)

    def restore_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        """Write verbatim, keeping the record's own timestamps (#174)."""
        return self._write_run(record)

    def _write_run(self, record: WorkflowRunRecord) -> WorkflowRunRecord:
        with self._managed_conn() as conn:
            self._write_run_with_conn(conn, record)
        return record

    def _write_run_with_conn(self, conn, record: WorkflowRunRecord) -> None:
        """The upsert, on a connection the caller owns -- so a check and a
        write can share one transaction (`update_claimed_run`)."""
        _exec(
            conn,
            """
            INSERT INTO workflow_runs (
                run_id, graph_id, workflow_name, execution_kind, status, created_at, updated_at,
                current_checkpoint, resume_count, last_error, metadata_json, claim_json, wait_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                graph_id=excluded.graph_id,
                workflow_name=excluded.workflow_name,
                execution_kind=excluded.execution_kind,
                status=excluded.status,
                created_at=excluded.created_at,
                updated_at=excluded.updated_at,
                current_checkpoint=excluded.current_checkpoint,
                resume_count=excluded.resume_count,
                last_error=excluded.last_error,
                metadata_json=excluded.metadata_json,
                claim_json=excluded.claim_json,
                wait_json=excluded.wait_json
            """,
            _serialize_record(record),
        )

    def create_run(
        self,
        *,
        run_id: str,
        graph_id: str,
        workflow_name: str | None,
        execution_kind: str | None,
        metadata: dict[str, object] | None = None,
    ) -> WorkflowRunRecord:
        now = store_time_ms()
        record = WorkflowRunRecord(
            run_id=run_id,
            graph_id=graph_id,
            workflow_name=workflow_name,
            execution_kind=execution_kind,
            status=RUN_STATUS_PENDING,
            created_at=now,
            updated_at=now,
            metadata=dict(metadata or {}),
        )
        with self._managed_conn() as conn:
            existing = self._get_run_with_conn(conn, run_id)
            if existing is not None:
                return existing
            _exec(
                conn,
                """
                INSERT INTO workflow_runs (
                    run_id, graph_id, workflow_name, execution_kind, status, created_at, updated_at,
                    current_checkpoint, resume_count, last_error, metadata_json, claim_json, wait_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                _serialize_record(record),
            )
        return record

    def claim_run(
        self,
        run_id: str,
        *,
        owner: str,
        expected_statuses: tuple[str, ...] = (
            RUN_STATUS_PENDING,
            RUN_STATUS_RUNNING,
            RUN_STATUS_WAITING,
            RUN_STATUS_RETRY_SCHEDULED,
        ),
    ) -> WorkflowClaim | None:
        now = store_time_ms()
        with self._lock, self._managed_conn() as conn:
            _exec(conn, "BEGIN IMMEDIATE")
            record = self._get_run_with_conn(conn, run_id)
            if record is None or record.status not in expected_statuses:
                conn.rollback()
                return None
            claim = record.claim
            # A legacy `expires_at` (pre-#725) resolves the other way from a
            # deadline: a claim is a liveness marker, and one written by a
            # process whose clock we cannot read is a process that is gone.
            # Honouring it forever would strand the run; letting it be stolen is
            # what claims exist to allow.
            if (claim is not None and claim.expires_at is not None
                    and is_store_time(claim.expires_at) and claim.expires_at > now):
                conn.rollback()
                return None
            fresh = WorkflowClaim(
                token=f"claim_{uuid.uuid4().hex[:12]}",
                owner=owner,
                claimed_at=now,
                expires_at=now + self.claim_ttl_ms,
            )
            record.claim = fresh
            record.updated_at = now
            _exec(
                conn,
                "UPDATE workflow_runs SET updated_at = ?, claim_json = ? WHERE run_id = ?",
                (
                    record.updated_at,
                    _state_json(fresh.to_dict()),
                    run_id,
                ),
            )
            conn.commit()
            return fresh

    def release_claim(self, run_id: str, token: str | None) -> WorkflowRunRecord | None:
        with self._lock, self._managed_conn() as conn:
            _exec(conn, "BEGIN IMMEDIATE")
            record = self._get_run_with_conn(conn, run_id)
            if record is None:
                conn.rollback()
                return None
            if token is None or record.claim is None or record.claim.token == token:
                record.claim = None
                record.updated_at = store_time_ms()
                _exec(
                    conn,
                    "UPDATE workflow_runs SET updated_at = ?, claim_json = NULL WHERE run_id = ?",
                    (record.updated_at, run_id),
                )
            conn.commit()
            return record

    def renew_claim(self, run_id: str, token: str) -> WorkflowClaim | None:
        # Read and write inside one BEGIN IMMEDIATE, as `claim_run` does, so a
        # claimant in another process cannot take the run between the check
        # and the extension.
        now = store_time_ms()
        with self._lock, self._managed_conn() as conn:
            _exec(conn, "BEGIN IMMEDIATE")
            record = self._get_run_with_conn(conn, run_id)
            if (record is None or record.claim is None or record.claim.token != token
                    or record.status in TERMINAL_RUN_STATUSES):
                # #912: a cancelled run's claim is void, so a holder renewing it
                # learns it is no longer the run's to continue.
                conn.rollback()
                return None
            renewed = WorkflowClaim(token=token, owner=record.claim.owner,
                                    claimed_at=record.claim.claimed_at,
                                    expires_at=now + self.claim_ttl_ms)
            _exec(
                conn,
                "UPDATE workflow_runs SET updated_at = ?, claim_json = ? WHERE run_id = ?",
                (now, _state_json(renewed.to_dict()), run_id),
            )
            conn.commit()
            return renewed

    def update_claimed_run(self, run_id: str, token: str, mutate) -> WorkflowRunRecord | None:
        with self._lock, self._managed_conn() as conn:
            _exec(conn, "BEGIN IMMEDIATE")
            record = self._get_run_with_conn(conn, run_id)
            if (record is None or record.claim is None or record.claim.token != token
                    or record.status in TERMINAL_RUN_STATUSES):
                conn.rollback()
                return None
            mutate(record)
            record.updated_at = store_time_ms()
            self._write_run_with_conn(conn, record)
            conn.commit()
            return record

    def register_wait(
        self,
        run_id: str,
        *,
        event_type: str,
        correlation_key: str | None = None,
        payload: dict[str, object] | None = None,
        deadline_ms: float | None = None,
        schema: dict[str, object] | None = None,
        on_timeout: str = "fail",
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _register_wait_on_record(
            record,
            event_type=event_type,
            correlation_key=correlation_key,
            payload=payload,
            deadline_ms=deadline_ms,
            schema=schema,
            on_timeout=on_timeout,
        )
        return self.save_run(record)

    def claim_waiting_run_for_resume(
        self,
        run_id: str,
        *,
        owner: str,
        event_type: str | None = None,
        correlation_key: str | None = None,
    ) -> WorkflowClaim | None:
        record = self.get_run(run_id)
        if record is None or record.wait is None or record.status != RUN_STATUS_WAITING:
            return None
        if event_type is not None and record.wait.event_type != event_type:
            return None
        if correlation_key is not None and record.wait.correlation_key != correlation_key:
            return None
        return self.claim_run(run_id, owner=owner, expected_statuses=(RUN_STATUS_WAITING,))

    def clear_wait(self, run_id: str, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _clear_wait_on_record(record, next_status=next_status)
        return self.save_run(record)

    def schedule_retry(
        self,
        run_id: str,
        *,
        task_id: str | None,
        step_name: str | None,
        attempt: float | None,
        max_retries: float | None,
        delay_ms: float | None,
        next_attempt_at: float | None,
        classification: str | None,
        last_error: str | None,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _schedule_retry_on_record(
            record,
            task_id=task_id,
            step_name=step_name,
            attempt=attempt,
            max_retries=max_retries,
            delay_ms=delay_ms,
            next_attempt_at=next_attempt_at,
            classification=classification,
            last_error=last_error,
        )
        return self.save_run(record)

    def clear_retry(self, run_id: str, *, next_status: str = RUN_STATUS_RUNNING) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        _clear_retry_on_record(record, next_status=next_status)
        return self.save_run(record)

    def retry_due(self, run_id: str, *, now_ms: float | None = None) -> bool:
        record = self.get_run(run_id)
        if record is None:
            return False
        return _retry_due_for_record(record, now_ms=now_ms)

    def list_due_retry_runs(self, *, now_ms: float | None = None) -> list[WorkflowRunRecord]:
        due: list[WorkflowRunRecord] = []
        for record in self.list_runs():
            if _retry_due_for_record(record, now_ms=now_ms):
                due.append(record)
        return _sorted_run_records(due)

    def expire_wait_timeout(
        self,
        run_id: str,
        *,
        now_ms: float | None = None,
        next_status: str = RUN_STATUS_DEAD_LETTERED,
        release_schedules: bool = False,
    ) -> WorkflowRunRecord | None:
        record = self.get_run(run_id)
        if record is None:
            return None
        expired = _expire_wait_timeout_on_record(
            record,
            now_ms=now_ms,
            next_status=next_status,
            release_schedules=release_schedules,
        )
        if expired is None:
            return None
        return self.save_run(expired)

    def expire_wait_timeouts(
        self,
        *,
        now_ms: float | None = None,
        release_schedules: bool = False,
    ) -> list[WorkflowRunRecord]:
        # #380: only runs that are actually waiting can expire. This used to call
        # expire_wait_timeout() for every run, and that re-reads the file it was
        # just handed — two full reads of the whole directory per sweep, on a
        # background timer. Filtering first makes the common case (nothing
        # waiting) cost one pass instead of two.
        expired: list[WorkflowRunRecord] = []
        for record in self.list_runs():
            if record.status != RUN_STATUS_WAITING:
                continue
            updated = self.expire_wait_timeout(
                record.run_id, now_ms=now_ms, release_schedules=release_schedules
            )
            if updated is not None:
                expired.append(updated)
        return _sorted_run_records(expired)

    def list_runs(self) -> list[WorkflowRunRecord]:
        with self._managed_conn() as conn:
            rows = _fetchall(
                conn,
                """
                SELECT run_id, graph_id, workflow_name, execution_kind, status, created_at, updated_at,
                       current_checkpoint, resume_count, last_error, metadata_json, claim_json, wait_json
                FROM workflow_runs
                """,
            )
        records = [record for record in (_record_from_row(row) for row in rows) if record is not None]
        return _sorted_run_records(records)

    def list_rehydratable_runs(self) -> list[WorkflowRunRecord]:
        return _rehydratable_run_records(self.list_runs())

    def list_terminal_runs(self) -> list[WorkflowRunRecord]:
        return _terminal_run_records(self.list_runs())

    def store_info(self) -> dict[str, object]:
        return {
            "backend": "sqlite",
            "path": self.path,
            "coordination_mode": "sqlite",
        }


#: Environment overrides for the store backend. Read **here** rather than at each
#: consumer: `nodus serve` honoured these while the default runner every embedder
#: gets hardcoded `LocalWorkflowStore`, so the same question had two answers and
#: only one of them could be configured (#174).
WORKFLOW_STORE_BACKEND_ENV = "NODUS_WORKFLOW_STORE_BACKEND"


def workflow_store_backend_from_env() -> str | None:
    """The configured backend name, or None when unset/blank."""
    value = os.environ.get(WORKFLOW_STORE_BACKEND_ENV)
    return value if value else None


def workflow_store_path_from_env() -> str | None:
    """The configured store path, or None when unset/blank."""
    value = os.environ.get(WORKFLOW_STORE_PATH_ENV)
    return value if value else None


def migrate_workflow_store(
    source: WorkflowStore,
    target: WorkflowStore,
    *,
    dry_run: bool = False,
    overwrite: bool = False,
) -> dict[str, object]:
    """Copy every run from *source* into *target*, timestamps intact (#174).

    This is the thing that has to exist before the default store can move from
    `local` to `sqlite`. Runs recorded in the JSON store are **invisible** to a
    SQLite one, so flipping the default without this would silently make every
    in-flight `waiting` run unresumable at the moment of upgrade — a data-loss
    bug that looks like nothing at all until someone waits for a webhook that
    never lands. `nodus workflow migrate-state` does not cover it: that migrates
    graph *snapshots*, not stores.

    **The source is never modified.** A migration that empties the old store
    before the new one is proven has no way back, and the whole point here is
    that the old store may hold the only copy of a run someone is waiting on.
    Delete it by hand once the new store is serving.

    **Idempotent.** A run already present in the target is skipped unless
    `overwrite=True`, so a re-run after an interruption finishes the job rather
    than duplicating or clobbering it. Skipped ids are reported, not hidden — a
    silent skip is how a partial migration passes for a complete one.

    Returns a report naming what moved, what was skipped, and — separately —
    how many **waiting** runs were carried, because that is the population the
    default flip endangers and the number an operator should check.
    """
    migrated: list[str] = []
    skipped: list[str] = []
    waiting: list[str] = []
    failed: list[dict[str, str]] = []

    # #869: `list_all_runs()`, not `list_runs()`. A migration is the one
    # operation that must be exhaustive, and the local store's `list_runs()`
    # trims finished history — so a run older than `terminal_max_age_days` was
    # neither carried NOR reported as skipped (`migrated=0 skipped=0 failed=0`),
    # while `_unmigrated_local_runs` counts raw files and went on naming it. That
    # is how a downstream store reached 549 warned / 114 migrated / 435
    # v6-flip: default-store-sqlite
    # permanently stranded, with a warning that could never be cleared and
    # becomes an error at 6.0.0.
    for record in source.list_all_runs():
        run_id = record.run_id
        try:
            existing = target.get_run(run_id)
            if existing is not None and not overwrite:
                skipped.append(run_id)
                continue
            if record.status == RUN_STATUS_WAITING:
                waiting.append(run_id)
            if not dry_run:
                target.restore_run(record)
            migrated.append(run_id)
        except Exception as exc:  # noqa: BLE001 - reported, never swallowed
            # One unreadable record must not abandon the rest: a migration that
            # stops at the first bad row leaves the operator with two partial
            # stores and no report of which.
            failed.append({"run_id": run_id, "error": str(exc)})

    return {
        "dry_run": dry_run,
        "source": source.store_info(),
        "target": target.store_info(),
        "migrated": migrated,
        "migrated_count": len(migrated),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "waiting_migrated": waiting,
        "waiting_count": len(waiting),
        "failed": failed,
        "failed_count": len(failed),
    }


# v6-flip: default-store-sqlite
#: The backend used when nothing chose one. "sqlite" since 6.0.0 (#797, #174);
#: "local" (the JSON store) through 5.x. `NODUS_WORKFLOW_STORE_BACKEND=local`
#: keeps the JSON store, and stays supported.
DEFAULT_WORKFLOW_STORE_BACKEND = "sqlite"


class StrandedRunsWarning(UserWarning):
    """SQLite was chosen explicitly and the JSON store holds runs it lacks.

    A warning, not `StrandedRunsError`: a host that set the backend itself
    chose the switch. The CLI renders it as `warning: ...`.
    """


class StrandedRunsError(RuntimeError):
    """The default store is SQLite and the JSON store holds runs it lacks (#797).

    Raised instead of switching silently, which is the harm the flip was staged
    for: a parked run in the JSON store is invisible to a SQLite one, so it
    would stop existing for every command with nothing said.
    """

    def __init__(self, run_ids: list[str], root: str, sqlite_path: str) -> None:
        self.run_ids = list(run_ids)
        self.root = root
        self.sqlite_path = sqlite_path
        shown = ", ".join(self.run_ids[:5]) + ("..." if len(self.run_ids) > 5 else "")
        super().__init__(
            f"the default workflow store is SQLite ({sqlite_path}), and "
            f"{len(self.run_ids)} run record(s) in the file-backed JSON store at "
            f"{root} are not in it, so they would be invisible to every "
            f"`nodus workflow` command and a parked run among them could not be "
            f"resumed: {shown}. Copy them with `nodus workflow migrate-store "
            f"--to sqlite` (non-destructive; supports --dry-run), or set "
            f"NODUS_WORKFLOW_STORE_BACKEND=local to keep the JSON store. Runs you "
            f"do not want can be deleted from {os.path.join(root, 'runs')}."
        )


class WorkflowStoreConfigError(ValueError):
    """The store settings name something that cannot be built as asked.

    A `ValueError`, which is what an unknown backend has always raised. Its own
    type so the CLI can print it as one line from whichever command opened the
    store, as it does `StrandedRunsError`.
    """


def unmigrated_local_runs(root: str, store: "WorkflowStore") -> list[str]:
    """Run ids in the JSON store at *root* that *store* does not have.

    Read off the filesystem rather than by constructing a local store: this runs
    while the SQLite store is being set up, and building a second live store to
    ask it a question is how two sweepers came to race one directory (#632).

    Only ids *store* lacks count. The migration is non-destructive, and the
    migration guide tells people to keep the old store until they have checked
    the new one, so a JSON store that still has records is the expected state
    after a correct migration.
    """
    runs_dir = os.path.join(root, "runs")
    try:
        local_ids = {
            os.path.splitext(name)[0]
            for name in os.listdir(runs_dir)
            if name.endswith(".json")
        }
    except OSError:
        return []
    if not local_ids:
        return []
    # `list_all_runs`, not `list_runs`: a run aged out of the listing is still
    # a run the JSON store holds (#869).
    try:
        known = {str(record.run_id) for record in store.list_all_runs()}
    except OSError:
        return []
    return sorted(local_ids - known)


def default_sqlite_path(root: str | None) -> str:
    """Where the SQLite store goes when nothing chose the backend.

    Beside the JSON store's root, which is where the default SQLite file has
    always been (`<run state>/workflow_framework.sqlite3` next to
    `<run state>/workflow_framework/`). Deriving it from *root* means a host
    that moved the JSON store, with `root=` or `NODUS_WORKFLOW_STORE_ROOT`,
    gets its SQLite store moved with it, instead of one in the working
    directory beside an argument that silently stopped mattering.
    """
    if root is None:
        return workflow_sqlite_path()
    return sqlite_path_beside(root)


def create_workflow_store(
    *,
    backend: str | None = None,
    root: str | None = None,
    path: str | None = None,
    claim_ttl_ms: float = 30_000.0,
    terminal_max_age_days: float = 30.0,
    refuse_stranded: bool = True,
) -> WorkflowStore:
    """Build the store *backend* names, or the default one.

    With no *backend*, the default is SQLite (#797). Then, and only
    then, *root* is the JSON store's root: the SQLite file goes beside it, and
    if that JSON store holds runs SQLite lacks this raises `StrandedRunsError`
    rather than hiding them. `refuse_stranded=False` is for the migration,
    which is the remedy and must be able to run.

    An explicit `backend="sqlite"` keeps its 5.x meaning: *root* is ignored and
    *path* defaults to `workflow_sqlite_path()`, so an existing database does not
    move.

    *path* is a SQLite file, so `backend="local"` with a *path* is refused
    (#1209). It used to be dropped, and two services given different paths
    shared one store. It is not read as the JSON store's root either: that
    would move the store away from the runs already in the default one and say
    nothing, which is the harm `StrandedRunsError` exists for.
    """
    chosen = backend is not None and str(backend).strip() != ""
    backend_name = str(backend).strip().lower() if chosen else DEFAULT_WORKFLOW_STORE_BACKEND
    if backend_name == "local":
        if path:
            raise WorkflowStoreConfigError(
                f"the local workflow store does not take a store path ({path}): a path names "
                f"a SQLite file, and the local store is a directory. Use the sqlite backend with "
                f"that path, or remove the path (--workflow-store-path or "
                f"{WORKFLOW_STORE_PATH_ENV}) and set {WORKFLOW_STORE_ROOT_ENV} to move the "
                f"local store."
            )
        return LocalWorkflowStore(root=root, claim_ttl_ms=claim_ttl_ms, terminal_max_age_days=terminal_max_age_days)
    if backend_name == "sqlite":
        if chosen:
            return SQLiteWorkflowStore(path=path, claim_ttl_ms=claim_ttl_ms)
        local_root = os.path.abspath(root or workflow_store_root())
        store = SQLiteWorkflowStore(path=path or default_sqlite_path(root), claim_ttl_ms=claim_ttl_ms)
        if refuse_stranded:
            # v6-flip: default-store-sqlite
            # Refused since 6.0.0 rather than switched silently (#797).
            stranded = unmigrated_local_runs(local_root, store)
            if stranded:
                raise StrandedRunsError(stranded, local_root, store.path)
        return store
    raise WorkflowStoreConfigError(f"Unknown workflow store backend: {backend}")
