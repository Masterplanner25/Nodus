"""Coroutine scheduler and event loop for Nodus."""

from __future__ import annotations

import heapq
import sys
import time
from collections import deque
from typing import Any

from nodus.runtime.coroutine import Coroutine
from nodus.runtime.diagnostics import LangRuntimeError, RuntimeLimitExceeded, format_error
from nodus.runtime.runtime_stats import runtime_time_ms
from nodus.runtime.time_source import HostTimeSource, TimeSource, _CallableTimeSource
from nodus.runtime.runtime_events import RuntimeEvent

TASK_STEP_BUDGET = 1000
SLEEP_KEY = "__sleep_ms"
CHANNEL_WAIT_KEY = "__channel_wait"
# #180 stage 4b: a durable coroutine suspended at `checkpoint "label"`.
CHECKPOINT_KEY = "__durable_checkpoint"


class SleepRequest:
    def __init__(self, ms: float):
        self.ms = ms


class CheckpointRequest:
    """Returned by the checkpoint builtin inside a durable coroutine (#180).

    It suspends the coroutine so that its continuation is on the coroutine,
    not in the VM's registers, which is the only point stage 3 can capture.
    """

    def __init__(self, label: str):
        self.label = label


#: `Scheduler.program_path` before a loader has run a program on it (#1021).
NO_PROGRAM = object()


class Scheduler:
    def __init__(self, vm, *, trace: bool = False, trace_output=print, time_source: TimeSource | None = None):
        self.vm = vm
        # #1021: whose queue this is, so `run_loop()` can tell the program's own
        # call from a library's (`VM.running_library_code`). Set by
        # `ModuleLoader._execute_module`, the one place that knows whether it
        # is running an import's top level or the entry file's.
        self.program_path: object = NO_PROGRAM
        self.running_import: bool = False
        self.ready_queue: deque[Any] = deque()
        self.queue = self.ready_queue
        self.timers: list[tuple[float, int, Coroutine]] = []
        self.sleeping_tasks: set[int] = set()
        self.completed_tasks: list[object] = []
        self._completed_ids: set[int] = set()
        self.total_tasks_spawned = 0
        self.total_resumes = 0
        self.tasks: dict[int, object] = {}
        self.current_task: object | None = None
        self._next_id = 1
        self.trace = trace
        # #182: where "now" comes from *and* how idling waits, together. The
        # two were split -- `clock_fn` was injectable and the idle path called
        # `time.sleep` directly -- and a clock nothing can wait on is not a
        # seam: installing a virtual one and calling `run_loop()` hangs, because
        # the idle path waits for a `now` that never moves.
        self.time_source: TimeSource = time_source or HostTimeSource()
        # **Two clocks, on purpose, and this is the whole of the distinction.**
        #
        # `time_source` is the *scheduling* clock: when is the next timer due,
        # and how do we get there. Virtualising it makes a run deterministic.
        #
        # `runtime_time_ms()` is still called directly for three wall-clock
        # *facts* -- an event's timestamp, a coroutine's creation time, and its
        # last resume. Those answer "when did this really happen", which a
        # simulated clock would falsify: an event bus that reported virtual
        # timestamps would make a trace unreadable against a log. None of the
        # three is compared against anything; they are reported.
        #
        # The task timeout was a fourth, and did not fit that reasoning -- a
        # task that virtually slept past its deadline did not time out, because
        # the comparison read the host clock while the sleep advanced the
        # virtual one (#778). It is on `time_source` now, stamped and compared
        # through `mark_task_started` / `task_elapsed_ms` below so that no
        # caller can supply the other clock.
        self.trace_output = trace_output
        self._counter = 0
        self.task_ages: dict[int, int] = {}
        self._io_channels: list = []
        self._recv_channels: set = set()
        # #402: channels with senders parked on a full queue, mirroring
        # `_recv_channels`. Keeps the loop alive while a blocked send could
        # still be woken, and feeds the deadlock diagnosis when it cannot.
        self._send_channels: set = set()
        self._run_loop_called: bool = False
        self._spawned_without_loop: int = 0
        self._coroutine_errors: list = []
        # #1117: the subset of `_coroutine_errors` from coroutines the program
        # spawned itself, not workflow steps. See `spawned_failures`.
        self._program_failures: list = []
        # #395/#157: coroutines parked in `wait`, keyed by the id of the task
        # they are waiting on. Kept here rather than on the target so a task
        # that is never resumed still has its waiters reachable for the deadlock
        # report, and so `release_waiters` is one place rather than a branch in
        # every completion path.
        self._waiters: dict[int, list] = {}

    def _trace(self, message: str) -> None:
        if self.trace:
            self.trace_output(message)

    def _emit_event(self, event_type: str, coroutine=None, data: dict | None = None) -> None:
        if not hasattr(self.vm, "event_bus") or self.vm.event_bus is None:
            return
        coroutine_id = None
        name = None
        if coroutine is not None:
            self._ensure_metadata(coroutine)
            coroutine_id = coroutine.id
            name = coroutine.name
        self.vm.event_bus.emit(RuntimeEvent(event_type, runtime_time_ms(), coroutine_id=coroutine_id, name=name, data=data))

    def _owner(self, coroutine):
        """The VM a coroutine runs on — the one that spawned it (#339).

        Identical to ``self.vm`` for everything spawned outside a module.
        """
        return getattr(coroutine, "owner_vm", None) or self.vm

    def _ensure_metadata(self, coroutine) -> None:
        if coroutine.id is None:
            coroutine.id = self._next_id
            self._next_id += 1
            self.total_tasks_spawned += 1
            self.tasks[coroutine.id] = coroutine
            self.task_ages[coroutine.id] = self.total_tasks_spawned
        if coroutine.name is None and getattr(coroutine, "closure", None) is not None:
            coroutine.name = coroutine.closure.function.display_name
        if coroutine.name is None:
            coroutine.name = "<anonymous>"
        if coroutine.module is None and getattr(coroutine, "closure", None) is not None:
            # #339: a coroutine spawned inside a module has an `addr` into that
            # module's chunk, not this VM's. Reading self.vm.code_locs raised
            # "list index out of range" for every module coroutine once the
            # caller's scheduler started driving them.
            owner = self._owner(coroutine)
            addr = coroutine.closure.function.addr
            code_locs = owner.code_locs
            module_path = code_locs[addr][0] if 0 <= addr < len(code_locs) else None
            coroutine.module = module_path or owner.source_path
        if coroutine.created_time is None:
            coroutine.created_time = runtime_time_ms()

    def collected_failures(self) -> list:
        """Every coroutine failure nobody was handed: `spawned_errors` (#1117).

        Cumulative for the VM's life. `run_loop()` used to empty the list each
        time it was called, so a program with two loops lost the first loop's
        failures. A joined failure (`wait(task)`) belongs to the code that
        asked for it and is not here; nor is a workflow step's attempt that is
        retried. A step's final failure is, as embedders have always seen it.
        """
        return list(self._coroutine_errors)

    def spawned_failures(self) -> list:
        """The collected failures of coroutines the program spawned (#1117).

        What `nodus run` exits 1 on. A workflow step's failure is left out: it
        is returned to the program in `run_workflow`'s `failed`, so somebody
        asked for it, as with `wait`. `nodus run` printed these and exited 0,
        so a script testing the exit code read them as success.
        """
        return list(self._program_failures)

    def unrun_task_warning(self) -> str | None:
        """"You spawned and never drove the scheduler" — or None if you did (#675).

        The counter has always lived here; the *sentence* used to live in
        `runtime/embedding.py`, so only `NodusRuntime` callers ever saw it. The
        CLI builds a `VM` directly and never constructs a `NodusRuntime`, so
        `nodus run` on a program that spawns and forgets `run_loop()` printed
        nothing, exited 0, and silently did none of the work. Same runtime, two
        doors, two answers.

        This repo has a deliberate CLI-vs-`NodusRuntime` asymmetry, and it does
        **not** cover this. Deny-by-default splits the two because it is a
        decision about authority over work you did not fully author, and a
        developer running a script they just wrote is not that. A warning that
        the work you spawned never ran is worth exactly the same through both
        doors.

        The decision is here so there is one of it. Delivery necessarily differs
        — the embedding accumulates stderr into a `Result`, the CLI prints it —
        and that difference is real rather than a second answer to this question.
        """
        unrun = self._spawned_without_loop
        if unrun <= 0:
            return None
        noun = "task" if unrun == 1 else "tasks"
        return (
            f"\nWarning: {unrun} spawned {noun} never executed"
            " — call run_loop() after spawn() to run them.\n"
        )

    def run_task_graph(self, graph) -> object:
        return self.vm.builtin_run_graph(graph)

    @property
    def clock_fn(self):
        """The reading half, kept as a callable (#182).

        Two places in this tree assign it and downstream code may too, so it
        stays writable -- but there is one implementation underneath now rather
        than an attribute each caller sets for itself. Assigning a bare callable
        says how to read time and nothing about how to wait, so waiting stays on
        the host: the pre-#182 behaviour, preserved deliberately rather than
        silently upgraded.
        """
        return self.time_source.now_ms

    @clock_fn.setter
    def clock_fn(self, now_fn) -> None:
        self.time_source = _CallableTimeSource(now_fn)

    # -----------------------------------------------------------------
    # The task-timeout clock (#778)
    # -----------------------------------------------------------------
    #
    # One question -- "how long has this task been running against its
    # timeout" -- and it used to be answered in four places, two of which
    # stamped the start and two of which compared against it, all reading
    # `runtime_time_ms()` directly. That is fine while there is one clock and
    # wrong the moment there are two: #182 made the *scheduling* clock
    # injectable, and a task's sleeps advance that one. A stamp from the host
    # clock compared against a virtual `now` does not merely drift, it goes
    # negative, so the timeout never fires.
    #
    # Both halves live here so nothing outside can pick a different clock:
    # the stamp and the comparison come from the same `time_source` by
    # construction rather than by two callers agreeing. `task_started_at` is
    # therefore a reading on the *scheduling* clock, unlike `last_resume` and
    # `created_time`, which stay on the host clock because they answer when
    # something really happened.

    def mark_task_started(self, coroutine) -> float:
        """Stamp `task_started_at` on the clock its timeout is measured against."""
        now = self.time_source.now_ms()
        coroutine.task_started_at = now
        return now

    def task_elapsed_ms(self, coroutine) -> float | None:
        """Milliseconds `coroutine` has spent against its timeout, or None.

        None means the task has not been stamped yet — not that it has spent
        no time — so a caller must not read it as zero.
        """
        started = getattr(coroutine, "task_started_at", None)
        if not isinstance(started, (int, float)):
            return None
        return self.time_source.now_ms() - float(started)

    def spawn(self, coroutine) -> None:
        if coroutine.state == "finished":
            return
        self._ensure_metadata(coroutine)
        self._spawned_without_loop += 1
        self.ready_queue.append(coroutine)
        self._emit_event("coroutine_spawn", coroutine)
        self._trace(f"spawn coroutine #{coroutine.id} {coroutine.name}")
        if coroutine.id is not None:
            self.task_ages[coroutine.id] = self.total_tasks_spawned

    def schedule(self, coroutine) -> None:
        if coroutine.state == "finished":
            return
        self.ready_queue.append(coroutine)
        if coroutine.id is not None:
            self.task_ages[coroutine.id] = self.total_resumes

    def _schedule_sleep(self, coroutine, ms: float) -> None:
        delay = max(0.0, ms) / 1000.0
        self._counter += 1
        heapq.heappush(self.timers, (self.clock_fn() + delay * 1000.0, self._counter, coroutine))
        if coroutine.id is not None:
            self.sleeping_tasks.add(coroutine.id)

    def schedule_delay(self, coroutine, ms: float) -> None:
        if coroutine.state == "finished":
            return
        self._ensure_metadata(coroutine)
        self._schedule_sleep(coroutine, ms)

    def _drain_timers(self) -> None:
        now = self.clock_fn()
        while self.timers and self.timers[0][0] <= now:
            _wake, _seq, coroutine = heapq.heappop(self.timers)
            if coroutine.state != "finished":
                if coroutine.id is not None:
                    self.sleeping_tasks.discard(coroutine.id)
                self.ready_queue.append(coroutine)
                self._emit_event("coroutine_wake", coroutine)

    def _extract_sleep_ms(self, value):
        if isinstance(value, dict) and SLEEP_KEY in value:
            return value[SLEEP_KEY]
        return None

    def _extract_channel_wait(self, value):
        if isinstance(value, dict) and CHANNEL_WAIT_KEY in value:
            return value[CHANNEL_WAIT_KEY]
        return None

    def _mark_completed(self, coroutine) -> None:
        if coroutine.id is None:
            return
        if coroutine.id in self._completed_ids:
            return
        self._completed_ids.add(coroutine.id)
        self.completed_tasks.append(coroutine)
        # #180: a durable coroutine records how it settled, here, because
        # this is the one place every settling path passes through.
        if getattr(coroutine, "durable", None) is not None:
            from nodus.runtime.durable import on_settled
            on_settled(coroutine)
        # Every path that settles a task goes through here, so this is the one
        # place a waiter has to be released from (#157/#395).
        self.release_waiters(coroutine)

    def park_waiter(self, waiter, target, *, takes_outcome: bool = True) -> None:
        """Suspend *waiter* until *target* settles (#157/#395 D8, inside-a-coroutine case).

        `takes_outcome=False` is `__settle` (#1021): the waiter wants to know
        *when*, not *what*. It resumes with nil whatever happened, and a failure
        stays the scheduler's to report, exactly as if nobody had waited.
        """
        waiter.state = "suspended"
        waiter.blocked_on = target
        waiter.blocked_reason = "task_wait"
        waiter.wait_takes_outcome = takes_outcome
        self._waiters.setdefault(target.id, []).append(waiter)

    def release_waiters(self, target) -> None:
        """Wake everything parked on *target*, now that it has settled.

        Called from every path that finishes a coroutine — normal return, failure,
        cancellation. Missing one would leave a waiter parked forever on a task
        that is already done, which is the deadlock this makes impossible rather
        than diagnosable.

        The waiter is handed the outcome here: `last_result` on success, or a
        pending error that `resume` delivers into it (D6 — a joined failure is
        raised into the code that asked, and reported once).
        """
        if target.id is None:
            return
        waiters = self._waiters.pop(target.id, [])
        failure = getattr(target, "cancelled_error", None) or getattr(target, "failure", None)
        for waiter in waiters:
            waiter.blocked_on = None
            waiter.blocked_reason = None
            takes_outcome = waiter.wait_takes_outcome
            waiter.wait_takes_outcome = True
            if not takes_outcome:
                pass  # `__settle`: resumes with the nil it parked with
            elif failure is not None:
                waiter.pending_wait_error = failure
            elif waiter.stack:
                waiter.stack[-1] = target.last_result
            if waiter.state == "suspended":
                self.ready_queue.append(waiter)

    def has_parked_waiters(self) -> bool:
        return any(self._waiters.values())

    def drive_until_settled(self, target) -> None:
        """Run the loop until *target* settles — the top-level `wait` (D8).

        Delegates to `run_loop` with a stopping condition rather than driving
        coroutines itself. Two loops that resume coroutines would be two answers
        to one question, and the second would be the one that forgot the timeout
        check, or the module-context restore, or the error path -- which is the
        defect shape this codebase catalogues. There is one driver.

        A **bounded** drive, not an isolated one, and the distinction is the
        point. It still runs other coroutines, because a task can depend on its
        siblings and refusing to run them would deadlock a join on a queue it
        declined to drain. What it bounds is the *stopping condition*: it returns
        when the target settles rather than when the deque empties, so a library
        function no longer runs its caller's unrelated long-running work to
        completion as the price of waiting for its own.
        """
        self.run_loop(until=lambda: target.state == "finished")

    def unpark(self, coroutine) -> None:
        """Remove *coroutine* from every registry that could later wake it (#395).

        Cancelling a parked coroutine has to unpark it first, and there are five
        places it can be parked: the ready deque, the timer heap, a channel's
        receiver queue, a channel's sender queue, and the thread-backed IO wait.
        An unpark that clears four of five is a cancel that silently hangs on the
        fifth — which is why `BLOCKED_REASONS` exists as a named set (D4) and why
        this is one method rather than a branch at each call site.

        Deliberately total rather than dispatching on `blocked_reason`: the
        reason records *why* it parked, and a coroutine that has been requeued
        may sit in the deque with a stale reason. Clearing everything is cheap
        and cannot be half-right.
        """
        try:
            self.ready_queue.remove(coroutine)
        except ValueError:
            pass

        if self.timers:
            remaining = [entry for entry in self.timers if entry[2] is not coroutine]
            if len(remaining) != len(self.timers):
                self.timers = remaining
                heapq.heapify(self.timers)
        if coroutine.id is not None:
            self.sleeping_tasks.discard(coroutine.id)

        blocked_on = getattr(coroutine, "blocked_on", None)
        if blocked_on is not None:
            receivers = getattr(blocked_on, "waiting_receivers", None)
            if receivers is not None:
                for waiter in [w for w in receivers if w is coroutine]:
                    try:
                        receivers.remove(waiter)
                    except ValueError:  # pragma: no cover - concurrent drain
                        pass
            senders = getattr(blocked_on, "waiting_senders", None)
            if senders is not None:
                for entry in [e for e in senders if e[0] is coroutine]:
                    try:
                        senders.remove(entry)
                    except ValueError:  # pragma: no cover - concurrent drain
                        pass
            # Deregister the channel once nothing is parked on it. Removing the
            # waiter alone leaves the channel in `_recv_channels`/`_send_channels`,
            # so the loop still believes a blocked operation is pending and
            # reports "Deadlock: 0 coroutine(s) blocked on recv()" -- a deadlock
            # of nobody. Found by the test for exactly this case, which is what
            # D4's named set is for: the deque is not the only place a task waits.
            if receivers is not None and not receivers:
                self._recv_channels.discard(blocked_on)
            if senders is not None and not senders:
                self._send_channels.discard(blocked_on)

        coroutine.blocked_on = None
        coroutine.blocked_reason = None

    def _drain_io_channels(self) -> None:
        """Wake coroutines blocked on thread-backed channels that now have data."""
        if not self._io_channels:
            return
        for ch in list(self._io_channels):
            while ch.queue and ch.waiting_receivers:
                value = ch.queue.popleft()
                receiver = ch.waiting_receivers.popleft()
                if getattr(receiver, "state", None) != "suspended":
                    continue
                if receiver.stack:
                    receiver.stack[-1] = value
                receiver.blocked_on = None
                receiver.blocked_reason = None
                self.ready_queue.append(receiver)
            if ch.closed:
                while ch.waiting_receivers:
                    r = ch.waiting_receivers.popleft()
                    if getattr(r, "state", None) == "suspended":
                        if r.stack:
                            r.stack[-1] = None
                        r.blocked_on = None
                        r.blocked_reason = None
                        self.ready_queue.append(r)
                self._io_channels.remove(ch)
                self._recv_channels.discard(ch)
            elif not ch.waiting_receivers:
                self._recv_channels.discard(ch)

    @staticmethod
    def _settled(coroutine, on_settle: str, loop_callback, graph, *args) -> bool:
        """Tell whoever owns `coroutine` that it settled; True to stop this loop.

        A step belongs to its graph, whichever loop resumed it (#1190). The
        scheduler is shared, so an inner `run_graph` resumes an outer workflow's
        steps. Asking the *loop's* graph dropped those steps, and asking it
        about a coroutine that is nobody's step stopped the run.

        A failure can ask for the graph's loop to stop. One that is not running
        here is only marked, and stops when its own loop next looks.
        """
        owner = getattr(coroutine, "graph", None)
        if owner is not None:
            stop = bool(getattr(owner, on_settle)(coroutine, *args))
            if stop and on_settle == "on_error":
                owner.stop_requested = True
            return stop and owner is graph
        return bool(loop_callback(coroutine, *args)) if loop_callback is not None else False

    def run_loop(self, on_complete=None, on_error=None, until=None, graph=None) -> None:
        """Drive coroutines until there is no work, or until `until()` holds.

        `until` is the top-level `wait`'s stopping condition (#157/#395 D8).
        It is a parameter rather than a second loop so there is exactly one
        place that resumes a coroutine, applies its timeout, restores its
        module context and routes its failure.

        `graph` is the task graph this loop was started for, if any. Its steps
        report to it through `_settled`, as any other graph's do; the loop also
        stops once it asks to.
        """
        self._run_loop_called = True
        self._spawned_without_loop = 0
        stop = False
        # Note: _spawned_without_loop is also reset at the end of this method.
        # Coroutines spawned *during* run_loop (e.g. by task callbacks) go into
        # ready_queue and are drained by the loop below, so they are not unrun.
        while (self.ready_queue or self.timers or self._io_channels
               or self._recv_channels or self._send_channels
               or self.has_parked_waiters()):
            if until is not None and until():
                break
            if graph is not None and graph.stop_requested:
                break
            self._drain_timers()
            self._drain_io_channels()
            if not self.ready_queue:
                if not self.timers and not self._io_channels and not self._recv_channels and not self._send_channels:
                    break
                if self.timers:
                    wake_time = self.timers[0][0]
                    now = self.clock_fn()
                    if wake_time > now:
                        poll = 0.001 if self._io_channels else (wake_time - now) / 1000.0
                        _t0 = time.monotonic()
                        self.time_source.wait(min(poll, (wake_time - now) / 1000.0))
                        if self.vm.deadline is not None:
                            # Real elapsed, deliberately: the execution budget
                            # is a wall-clock allowance (SCHED-001), so a
                            # virtual wait costs it nothing and credits nothing.
                            self.vm.deadline += time.monotonic() - _t0
                elif self._io_channels:
                    _t0 = time.monotonic()
                    self.time_source.wait(0.001)
                    if self.vm.deadline is not None:
                        self.vm.deadline += time.monotonic() - _t0
                elif self._recv_channels or self._send_channels:
                    # No runnable coroutines, no timers, no system channels — only blocked
                    # channel operations remain. Nothing can ever wake them: deadlock.
                    # Senders too, since #402 — a send parked on a full channel with no
                    # receiver left is the mirror image of the recv case.
                    def _blocked(reason: str) -> list[str]:
                        return [
                            getattr(c, "name", None) or f"<coroutine #{getattr(c, 'id', '?')}>"
                            for c in self.tasks.values()
                            if getattr(c, "state", None) == "suspended"
                            and getattr(c, "blocked_reason", None) == reason
                        ]

                    recv_names = _blocked("channel_recv")
                    send_names = _blocked("channel_send")
                    parts = []
                    if recv_names or not send_names:
                        detail = f": {', '.join(recv_names)}" if recv_names else ""
                        parts.append(
                            f"{len(recv_names)} coroutine(s) blocked on recv() with no "
                            f"possible sender{detail}"
                        )
                    if send_names:
                        detail = f": {', '.join(send_names)}" if send_names else ""
                        parts.append(
                            f"{len(send_names)} coroutine(s) blocked on send() with no "
                            f"possible receiver{detail}"
                        )
                    raise LangRuntimeError("deadlock", "Deadlock: " + "; ".join(parts))
                self._drain_timers()
                self._drain_io_channels()
                if not self.ready_queue:
                    continue

            coroutine = self.ready_queue.popleft()
            if coroutine.state == "finished":
                continue
            elapsed = self.task_elapsed_ms(coroutine)
            if coroutine.task_timeout_ms is not None and elapsed is not None:
                if elapsed > coroutine.task_timeout_ms:
                    err = LangRuntimeError("timeout", "Task timed out")
                    # #502: unwind before dropping. This used to discard the
                    # coroutine where it stood, so its pending `finally` blocks
                    # never ran -- a step holding a lock or an open transaction
                    # lost its release in exactly the circumstances cleanup exists
                    # for, contradicting runtime invariant I-VM-06.
                    #
                    # Only when there is something to run: a coroutine with no
                    # pending handlers takes the original path untouched, so the
                    # common case gains no extra resume. `cancelling` guards
                    # re-entry, since a `finally` that suspends would otherwise be
                    # timed out again and unwound twice.
                    if coroutine.cancelling is None and any(
                        finally_ip for _h, finally_ip, _s, _f in coroutine.handler_stack
                    ):
                        owner = self._owner(coroutine)
                        owner.task_step_budget = TASK_STEP_BUDGET
                        owner._budget_exceeded = False
                        try:
                            owner.unwind_cancelled_coroutine(coroutine, err)
                        except Exception:
                            # The unwind delivers the timeout, or a `finally` threw
                            # something else. Either way the coroutine is done and
                            # `err` is what the step failed on.
                            pass
                        finally:
                            owner.task_step_budget = None
                            owner._budget_exceeded = False
                    self._mark_completed(coroutine)
                    if coroutine.id is not None:
                        self.sleeping_tasks.discard(coroutine.id)
                    stop = self._settled(coroutine, "on_error", on_error, graph, err)
                    if stop:
                        break
                    continue
            if getattr(coroutine, "durable", None) is not None:
                from nodus.runtime.durable import keep_claim
                if not keep_claim(self, coroutine):
                    continue
            try:
                self.current_task = coroutine
                self.total_resumes += 1
                coroutine.resume_count += 1
                now = runtime_time_ms()
                coroutine.last_resume = now
                coroutine.last_run_time = now
                if coroutine.task_timeout_ms is not None and coroutine.task_started_at is None:
                    self.mark_task_started(coroutine)
                self._emit_event("coroutine_resume", coroutine)
                self._trace(f"resume coroutine #{coroutine.id}")
                owner = self._owner(coroutine)
                owner.task_step_budget = TASK_STEP_BUDGET
                owner._budget_exceeded = False
                result = owner.builtin_coroutine_resume(coroutine)
            except RuntimeLimitExceeded:
                # Execution-limit breaches (deadline, step-limit) are not recoverable
                # per-coroutine errors — they must propagate so the host (run_source /
                # run_file / CLI) can return ok=False and a nonzero exit code.
                # Do NOT swallow with the broad except below.
                raise
            except Exception as _e:
                # #395 D6: recorded on the task so a waiter can be handed it.
                # It still goes to _coroutine_errors -- an UNjoined failure keeps
                # today's behaviour byte for byte; `wait` is what removes it from
                # that list, not the failing.
                coroutine.failure = _e
                self.release_waiters(coroutine)
                self._mark_completed(coroutine)
                if coroutine.id is not None:
                    self.sleeping_tasks.discard(coroutine.id)
                stop = self._settled(coroutine, "on_error", on_error, graph, _e)
                # D6: reported once. A joined failure belongs to the code that
                # asked for the outcome; duplicating it to stderr and the error
                # list would make one failure look like two. #1117: recorded
                # after `on_error`, which is what decides a graph step will be
                # retried -- an attempt that is retried is not a failure, and was
                # listed as one, for a step that then completed.
                if not getattr(_e, "_retry_pending", False) and not coroutine.waited_on:
                    self._coroutine_errors.append(_e)
                    # A workflow step's failure is returned to the program in
                    # `run_workflow`'s `failed`, so the program asked for it, as
                    # with `wait`. Only a coroutine the program spawned itself
                    # can fail with nobody asking (#1117).
                    if not coroutine.step_authorized:
                        self._program_failures.append(_e)
                    print(format_error(_e, path=self.vm.source_path), file=sys.stderr)
                if stop:
                    break
                continue
            finally:
                self.current_task = None
                owner = self._owner(coroutine)
                owner.task_step_budget = None
                owner._budget_exceeded = False

            if coroutine.state != "suspended":
                if coroutine.state == "finished":
                    self._mark_completed(coroutine)
                    self._emit_event("coroutine_complete", coroutine)
                    self._trace(f"complete coroutine #{coroutine.id}")
                    stop = self._settled(coroutine, "on_complete", on_complete, graph) or stop
                continue

            if isinstance(result, dict) and CHECKPOINT_KEY in result:
                from nodus.runtime.durable import on_checkpoint
                self._trace(f"checkpoint coroutine #{coroutine.id} {result[CHECKPOINT_KEY]!r}")
                on_checkpoint(self, coroutine, result[CHECKPOINT_KEY])
                if coroutine.state != "finished":
                    self.ready_queue.append(coroutine)
                continue

            channel_wait = self._extract_channel_wait(result)
            if channel_wait is not None:
                self._trace(f"block coroutine #{coroutine.id} channel")
                continue

            sleep_ms = self._extract_sleep_ms(result)
            if sleep_ms is not None:
                if isinstance(sleep_ms, bool) or not isinstance(sleep_ms, (int, float)):
                    err = LangRuntimeError("type", "sleep(ms) expects a number")
                    if hasattr(self.vm, "emit_runtime_error"):
                        self.vm.emit_runtime_error(err)
                    print(format_error(err, path=self.vm.source_path), file=sys.stderr)
                    continue
                self._trace(f"sleep coroutine #{coroutine.id} {float(sleep_ms)}")
                self._emit_event("coroutine_sleep", coroutine, {"ms": float(sleep_ms)})
                self._schedule_sleep(coroutine, float(sleep_ms))
                continue

            self._trace(f"yield coroutine #{coroutine.id}")
            self._emit_event("coroutine_yield", coroutine)
            self.ready_queue.append(coroutine)
            if stop:
                break
        # Any coroutines spawned during this run_loop were drained above.
        # Reset so the embedding's unrun-task check only catches spawns that
        # happen after the loop exits (i.e. genuinely unexecuted tasks).
        self._spawned_without_loop = 0
