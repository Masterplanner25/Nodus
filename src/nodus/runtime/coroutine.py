"""Coroutine runtime state for Nodus."""

from dataclasses import dataclass, field

# Sentinel for "no deferred return / no deferred re-raise pending". Defined here
# rather than in vm.py because the deferred state is per-coroutine: it is saved
# and restored with the rest of a coroutine's execution context, and `None` can
# not stand in for "nothing pending" (a function may defer a return of nil).
DEFERRED_NONE = object()

# Every reason a coroutine can be parked, named once (#395, decision D4).
#
# These were six string literals in five modules, and nothing related them. The
# scheduler's deadlock report enumerated two of them by hand; anything that has
# to reason about "is this coroutine waiting, and on what" had to know the whole
# vocabulary and could not be told when it grew. That is the enumeration half of
# this codebase's recurring shape -- one vocabulary, N enumerations, one of them
# missing a member (#518, #487).
#
# `cancel` is the reason it could not stay implicit: cancelling a parked
# coroutine has to unpark it, and an unpark that handles five of six reasons is
# a cancel that silently hangs on the sixth. The design record requires the set
# to land with -- or before -- the first verb that reads it.
#
# `tests/test_blocked_reason_vocabulary.py` reads the assignments out of `src/`
# and fails if a literal appears that is not named here.
BLOCKED_REASONS: tuple[str, ...] = (
    "channel_send",
    "channel_recv",
    "http_async",
    "subprocess_async",
    "subprocess_wait_async",
    "agent_async",
    "task_wait",
)

BLOCKED_REASON_SET = frozenset(BLOCKED_REASONS)

# What a suspension inside `VM.run_closure`'s temporary coroutine is: an error.
# Named once because the interpreter and compiled code both raise it (#1050).
TEMPORARY_SUSPENSION_MESSAGE = "Task yielded during graph execution"


class SuspendedInTemporaryCoroutine(BaseException):
    """Compiled code reached a suspension inside a temporary coroutine (#1050).

    The interpreter cannot suspend there either: `run_closure` turns the
    `yield` status into an error once `execute` returns, so a guest `try`
    between the two never sees it. Compiled code cannot return a status, so it
    raises this instead, carrying the error built where the suspension
    happened, and `run_closure` raises that error. A `BaseException`, so that
    nothing on the way (`execute`'s handlers, which route an `Exception` to a
    guest `catch`) can intercept it.
    """

    def __init__(self, error):
        super().__init__(error)
        self.error = error


@dataclass
class Coroutine:
    closure: object
    state: str = "created"
    ip: int | None = None
    stack: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    handler_stack: list[tuple[int, int, int, int]] = field(default_factory=list)
    # Actions owed to a finally block this coroutine suspended inside: a return
    # deferred by RETURN, or an exception deferred by a raising catch (#361).
    # Per-coroutine, so two coroutines suspended in a finally cannot consume each
    # other's pending action (#371).
    deferred_return: object = DEFERRED_NONE
    deferred_return_depth: int = 0
    deferred_error: object = DEFERRED_NONE
    deferred_error_depth: int = 0
    # The VM this coroutine must be resumed on — the one that spawned it. Set by
    # the `spawn` builtin. Only differs from the scheduler's own VM for a
    # coroutine spawned inside a module function, whose code, builtins and
    # `functions` table belong to that module's detached VM (#339).
    owner_vm: object | None = None
    id: int | None = None
    name: str | None = None
    module: str | None = None
    resume_count: int = 0
    created_time: float | None = None
    last_resume: float | None = None
    last_run_time: float | None = None
    blocked_on: object | None = None
    blocked_reason: str | None = None
    initial_args: list = field(default_factory=list)
    last_result: object | None = None
    task_timeout_ms: float | None = None
    task_started_at: float | None = None
    # #502: a timeout the coroutine has been told about but not yet unwound for.
    # The scheduler used to drop a timed-out coroutine where it stood, so its
    # pending `finally` blocks never ran -- a step holding a lock lost its release
    # in exactly the circumstances cleanup exists for, and runtime invariant
    # I-VM-06 says `finally` always executes. Set here instead, so the coroutine
    # is resumed once more to unwind before the error is delivered.
    cancelling: object = None
    # #395: why this task settled without a value -- a cancellation, or the
    # error it failed with. `wait` raises it into the waiter (D6); nothing else
    # reads it. Distinct from `cancelling`, which is live only during the unwind.
    cancelled_error: object = None
    failure: object = None
    # #395 D6: a joined task's failure, handed to this coroutine by
    # `release_waiters` and delivered on its next resume. Carried rather
    # than raised at release time because the waiter is suspended: there is
    # no stack to raise into until it is resumed.
    pending_wait_error: object = None
    # #395 D6: someone has asked for this task's outcome. Set by `wait`
    # before the task can settle, and read by the scheduler's failure path
    # so a joined failure is reported ONCE -- to the waiter, not also to
    # stderr and `_coroutine_errors`. An UNjoined failure is untouched.
    waited_on: bool = False
    # #1021: while parked on a task, whether this coroutine is to be handed
    # that task's outcome (`wait`) or only woken when it settles (`__settle`).
    wait_takes_outcome: bool = True
    workflow_context: dict | None = None
    # #1050: the one `VM.run_closure` makes for a module call, a builtin's
    # callback or a graph task, and by nothing else. Nothing suspends inside
    # it: a `yield` there is the error `TEMPORARY_SUSPENSION_MESSAGE`. So a
    # dynamic function may run compiled inside it, as outside any coroutine.
    temporary: bool = False
    # #1086: a temporary coroutine standing in for top-level code -- the module
    # loader's auto-run of `main()`. `VM.outside_coroutine` reads it, so `sleep`,
    # `recv` and `yield` there refuse as they do at top level.
    top_level: bool = False
    # #394: set by the graph runner on the coroutine it creates for a step, and
    # by nothing else. A guest's own `coroutine(step_fn)` carries False, so the
    # coroutine door into a step body is closed while the runner's stays open.
    # It rides on the coroutine for the same reason `workflow_context` does --
    # the runner creates it here and the scheduler enters the closure later.
    step_authorized: bool = False
    # #1190: the graph whose step this is (`task_graph.GraphLoop`), set by the
    # graph runner. Whichever loop resumes the step reports how it settled to
    # this, not to callbacks of its own: the scheduler is shared, so the loop
    # running may be another graph's, or the program's `run_loop()`.
    graph: object | None = None
    # #180 stage 4b: the run record this coroutine is durable against
    # (`nodus.runtime.durable.DurableBinding`), set by `durable_spawn` and by
    # nothing else. None for every ordinary coroutine.
    durable: object | None = None
    # #180 stage 4c (design 08a, D6): added to the scheduler's clock for every
    # reading *this* coroutine makes (`runtime.time_ms()`, `sleep_until`). Zero
    # except on a durable coroutine resumed in a process whose clock started
    # later, where it makes the guest's timeline continue across the restart, so
    # a deadline held in a local still means what it meant. Per coroutine,
    # because two runs checkpointed at different times need two timelines.
    clock_offset_ms: float = 0.0
    # ASYNC-MOD-001 (#105): the module execution context (code/functions/globals/
    # ...) this coroutine should run in. Captured at spawn and on every suspend,
    # restored on resume — so a coroutine suspended inside a cross-module call
    # does not leak its swapped context to other coroutines on the shared VM.
    module_ctx: object | None = None
