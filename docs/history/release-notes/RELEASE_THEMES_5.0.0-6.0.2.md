# Release themes, 5.0.0 to 6.0.2

> **A dated record. Do not update it.** Until 2026-11-29 the top of the
> repository `README.md` carried one paragraph per release, each one added
> above the last, until they filled most of the page. They were moved here
> word for word, with a heading added before each release. References to "the
> box above" mean the README's upgrade notice at the time.
>
> The full record of every release is [`CHANGELOG.md`](https://github.com/Masterplanner25/Nodus/blob/main/CHANGELOG.md). This
> file is only the theme of each release, as it was told when it shipped.

## 6.0.2 and 6.0.1

6.0.2 fixes two `nodus fmt` defects that changed programs
silently. It deleted every `@exactly_once` and `@retry` annotation (since
4.0.1), so a formatted `@exactly_once` function ran its effect on every call,
and it dropped a workflow's and a goal's parameters (since 5.6.0). A file
already rewritten has lost them, so restore them by hand. A workflow that
raises, such as one refused for a `worker:` nothing dispatches, is now stored
`failed` instead of being left `running`. And a library function that takes a
callback or calls another module now runs compiled when another module calls
it, up to 10× faster. 6.0.1 made the SQLite workflow store recover from a
deleted file and errors read `Workflow error at ...`; `nodus check --staged`
targets 7.0.0, with nothing staged yet.

## 6.0.0

6.0.0 is the major the 5.x warnings were for: see the box above
and the migration guide. Plain `nodus check` now reports what the old staged
scans found, as an error where the scan is exact and a warning where the run
decides. Durable coroutines need no setup now that SQLite is the default
store.

## 5.21.0

5.21.0 is the last 5.x release, and it carries the notice for one
more change coming in 6.0.0. A `run_loop()` call from library code (any module
but your program's entry file) now prints a warning, and becomes an error at
6.0.0, because it runs every coroutine the caller has spawned, not only the
library's own. Use `wait(task)` instead. `std:async.parallel` and `series` no
longer call it themselves. `nodus check --staged` now scans the files your
program imports as well as the entry file, as it always said it did. `nodus test
--coverage` no longer counts a line that never ran. What 6.0.0 changes is listed
in `docs/migration/v6.0-staged-flips.md`.

## 5.20.0

5.20.0 compiles hot functions to Python by default in
`nodus serve`, `nodus test` and the tools layer too, as 5.19.0 did for
`nodus run` and `NodusRuntime`. Results are unchanged; only speed differs, and
`NODUS_COMPILE_FUNCTIONS=0` still turns it off for a whole process.
`nodus test --coverage` now measures coverage. It had reported
`0.0% (0/0 lines)` for every program since 4.0.0, because nothing sent it the
lines that ran. It now counts the lines your tests execute in the modules they
import, and `--coverage-min` judges real figures.

## 5.19.0

5.19.0 made compiling hot functions to Python the default, in `nodus run` and
`NodusRuntime`. A compiled function behaves exactly as interpreted code does,
with the same results, errors, stack traces, step counts and limits. A
300,000-iteration loop runs in 0.91 s instead of 2.08 s. To run interpreted,
use `nodus run --no-compile`, `NodusRuntime(compile_functions=False)` or
`NODUS_COMPILE_FUNCTIONS=0`. The three fused instructions from 5.17.0 became
stable, and the `max_memory_mb` error quotes the limit you set.

## 5.18.0

5.18.0 closed a gap in `max_memory_mb`. The ceiling was checked
every 256 instructions and nowhere else, so a program that went past it and
ended within one interval reported success; every return from running Nodus
code is now checked too. `std:strings.join` and `std:strings.repeat` became
linear instead of quadratic, through a new `str_join` builtin.

## 5.17.0

5.17.0 added compiling hot functions to Python, opt-in until 5.19.0. With it
on, the Nodus parser written in Nodus parses its own source about 2.3× faster (1.00 s against
2.28–2.41 s). A call into a module, the standard library included, no longer
builds a new VM: a loop of 2,000 standard-library calls runs about 8× faster.
Code in an imported module now counts against the caller's step limit and
deadline, `let` is lexical (#957), and `substring`, `str_span` and
`str_span_until` are new string builtins.

## 5.16.0

5.16.0 added durable coroutines: work that survives the process dying,
without being written as a workflow.

```
fn worker(job) {
    let rows = fetch(job)
    checkpoint "fetched"
    upload(rows)
    return len(rows)
}
durable_spawn("ingest-42", worker, ["job-42"])
run_loop()
```

`durable_spawn(key, fn, args)` runs a function as a coroutine backed by a run
record in the workflow store, and each `checkpoint` it reaches is written down
before it goes on. Kill the process and run the program again, and the same key
resumes from the last checkpoint: the fetch does not run twice. The contract is
**at-least-once between checkpoints**, and it needs a store whose claims are
exclusive across processes (`NODUS_WORKFLOW_STORE_BACKEND=sqlite`, the default
from 6.0.0). A checkpoint inside a `for` loop over a list keeps its place,
deadlines carry across the restart, `nodus workflow cancel --key` stops one from
outside, and `nodus workflow sweep` resumes unfinished ones from a long-lived
host. It is **Experimental**; the guide is `docs/guide/durable-coroutines.md`.

Resuming any stored run rebuilds the program by re-running its top level. That
no longer re-runs `main()` or restarts spawned work, and any other top-level call
with an effect now warns, naming the call and its line (`StagedFlipWarning`; it
is refused at 6.0.0, and `nodus check --staged` finds them from source). Also:
`nodus run` shows output as it is written instead of when the program ends; an
error raised by a call points at the call rather than its last argument;
`nodus workflow resume` and `replay` exit 1 when they fail; and the VM's
dispatch loop is ~1.6× faster on CPython on compiler-like code.

## 5.15.1

5.15.1 closes a path out of the run-state directory and makes the declared Python 3.10 floor real.

A run-state id — a `graph_id`, a snapshot id, a workflow `run_id` — named a
`<id>.json` file under a state root with nothing checking it, so an id like
`../../x` escaped the directory. Guest `.nd` code reached the graph case through
`resume_workflow(id)`, reading or deleting a file outside the state dir; the
snapshot case arrived over the server's `/restore`. A single validator in
`state_paths.py` now gates every run-state path builder, and read and delete
treat a bad id as "not found", so a traversing id is indistinguishable from an
unknown one. Filesystem, network and subprocess access were already denied; this
was confined to `.json`/`.pkl` state.

And `nodus-lang` now installs on the Python 3.10 it has always claimed to
support. One TOML loader did a bare `import tomllib` — standard library only from
3.11 — while its sibling had the `tomli` fallback, and `tomli` was not a
dependency, so an import failed by either path. Both loaders share the guard now,
`tomli` is pulled in below 3.11, and a CI job installs the wheel on 3.10 and runs
it, so the floor is tested rather than merely asserted.

## 5.15.0

5.15.0 is about what a run loses when it stops and starts again.

A workflow that parks at `workflow_wait` and resumes in another process crosses a
boundary, and on the far side of it the runtime had been quietly dropping things.
The resumed steps ran on a VM that had not been given the host's tool registry,
so `tool.call` returned an error *value* a step could hand back as its result —
a run finished reporting every step complete while the handler was never called.
Twelve attributes were being lost there, not one: the injected effect store, so
`@exactly_once` lost durability exactly where it exists to provide it; the
tenant's agent registry; and every bound the host had set, so a guest escaped its
instruction budget and its deadline by parking and resuming. Data came back
reordered, because state was persisted with sorted keys, and anything derived
from a step's result — a draft, a hash, an idempotency key — differed after a
restart.

The run could also stop existing. A record parked longer than the store's
30-day scan bound was skipped before the file was opened, and the bound could not
tell a finished run from one waiting on a human. It vanished from `nodus workflow
runs`, from the sweep that would have resumed it, from the migration that would
have carried it, and from the warning whose entire job is to say *these runs will
be stranded*. And `resume_workflow(id, "checkpoint", {feedback})` — reject a
draft, replay it with a comment — had been refused since 5.5.0 on the stated
grounds that the payload was discarded. It was not; it reached the replayed step.

Each is fixed, and what a derived VM inherits is now named once rather than
hand-copied at four sites. Every one of these was reported by a project building
on Nodus, which is the part worth saying out loud: they were invisible here
because the suite, the gates and the release probes all exercise a program that
runs start to finish.

## 5.14.0

5.14.0 is about the paths nothing had ever walked.

Two example directories in this repo had not been executed end to end since
they were written, and each was standing on a runtime defect. A judge-panel
orchestration could not run because a coroutine spawned by a module function
reached *through* a closure from another module was handed to the wrong VM and
dropped without an error. A webhook bridge submitted to `nodus serve` ran its
workflow **twice**, because `POST /workflow/run` executed the program and then
ran the workflow it found in it again; it then timed out *after* posting,
because every program under `serve` ran at the CLI's 200 ms default and no
flag or payload key could raise it — and, tested one level further, a step that
exceeded that budget under a service did not time out at all: it hung the
request forever. `while (true)` in a step was a one-line denial of service.

Each is fixed. `/workflow/run` reports the program's own run instead of starting
another. `nodus serve --time-limit SECS` is the server's ceiling, a request may
ask for less with `timeout_ms` and never for more, and a breach returns `ok:
false`. The one place the trust store was loaded per VM — half a second on every
runtime's first HTTP call, every server request — is once per process now. And
the examples run, with their output in their READMEs.

## 5.13.0

5.13.0 is about the gap between what something reports and what it
actually did.

`fs.ensure_dir` returned the path whether or not it made a directory — with a
file already at that path it created nothing, said the path, and the *next*
write failed somewhere else entirely. `nodus serve` accepted code over a socket
and let it read and write anywhere the server process could; worse, the
documented mitigation was broken too, because `--allow-paths` compared roots it
had not normalised and so refused every path including the ones it was given. A
workflow `state` cell handed out a live reference, so a step could change a cell
without ever writing to it, and the conflict detection, the `merge:` policies and
the staged 6.0.0 error all watched the assignment that never came.

Each of those reported success. None of them was doing the thing it said.

The language half is the same question one level down. Lists, maps and records
**alias** — assignment binds a second name to one container, at any depth and
across a call boundary — and nothing said so, nothing tested it, and there was no
way to opt out. `copy(value)` is the way out: a deep copy that preserves shared
structure rather than expanding it, terminates on a cycle, and refuses a value
holding a function, channel or task, naming where it found it. State cells now
own what they hold, so writing a container into one stores a copy and reading one
hands a copy back.

The rest of the release is machinery for finding this class again. Several gates
were checking that a document *stated* the right number rather than that it
documented the thing — the opcode inventory is now compared against the live VM
dispatch table in every document that enumerates it, not one of four; a stdlib
wrapper can no longer call something that returns an error record and drop the
result; every `nodus` import written in the documentation must resolve; and every
document under `docs/` must be reachable from an index.

## 5.12.0

5.12.0 is about a promise being kept — every warning that says
something will break can now be seen, listed, and acted on.

Four behaviours are staged to change at 6.0.0, and each of them warns today. Two
of those warnings reached nobody. The default workflow store's notice was a
Python `DeprecationWarning` raised where the default filters discard it, so no
CLI user had ever seen it — on the one staged change that costs *state* rather
than a build. Unknown type names reached `nodus check` and not `nodus run`,
which is the command that will actually start failing. Both are visible now.

`nodus check --staged` reports what in a project breaks at the next major,
without running anything, and it is careful about what it does not know: four of
the five can be answered from source, the fifth cannot, and a clean run says
*"nothing found in the 4 flip(s) checked; 1 could not be checked from source"* —
never *"ready"*. For that fifth, `NODUS_STAGED_FLIP_REPORT=<path>` collects what
a run actually hits, so a test suite leaves an exposure list rather than stderr
that scrolled past.

The concurrent-write check turned out **stronger than the runtime warning it
supplements**: which step writes which state cell is known at compile time, so it
reports every pair that could race, where the warning reports the pair that did
on the interleaving that happened.

Three real defects came out of building it. An unknown CLI flag was silently
ignored, which meant `nodus workflow cleanup --dry-run` **deleted** — `--dry-run`
belongs to a neighbouring subcommand and was dropped in silence while the output
read like a preview. Switching to the SQLite workflow store hid the runs the JSON
store already had: a run parked at `workflow_wait` simply stopped existing, with
`0 runs` and exit 0. And four `nodus test` flags — `--watch`, `--parallel`,
`--seed`, `--coverage-per-test` — were declared, printed by `--help`, and read by
nothing.

[The migration guide](https://github.com/Masterplanner25/Nodus/blob/main/docs/migration/v6.0-staged-flips.md)
covers all six staged changes, what each costs and how to fix it.

## 5.11.0

5.11.0 is about time — reading it, waiting for it, and agreeing on
which clock is being talked about.

A Nodus program can now drive its own timers. `sleep_until(deadline_ms)` waits
to an instant rather than for a duration, `spawn_after(ms, fn)` defers a spawn,
and `std:loop` builds `every` / `until` / `run_after` on top of them **in
Nodus**, with no host code underneath. The reason to want an absolute form is
drift: a relative sleep adds whatever happened before it to every period, so
five iterations of 30 ms of work cost 650 ms with `sleep` and 500 ms with
`every`, each wake landing on a fixed instant.

Underneath that, the scheduler's clock became a seam that can actually be
replaced. Reading time and waiting for it were split — one was injectable and
the other called `time.sleep` directly — which is worse than no seam at all,
because installing a virtual clock made `run_loop()` hang rather than fail. They
are one object now, so a host can run a schedule deterministically: a coroutine
sleeping 800 ms finishes in 44 ms of real time, and the program measures 800 ms,
because `runtime.time_ms()` reads that same clock. Three defects were fixed by
asking which clock a value belongs to — a step's `timeout_ms` was compared across
two of them, so a task that slept past its deadline never timed out.

Closures crossing a module boundary got the same treatment from the other side.
A closure is an address plus a chunk, and the runtime could name the chunk for
every case except its own program — so a module that spawned a wrapper around a
caller's function failed with `Stack underflow`, and only from inside a
coroutine. Three related cases went with it, including a closure owned by one
module being called from a sibling.

`state` cells also learned to declare their own join: `state total = 0i with {
barrier: true }` makes every step that reads the cell wait for every step that
writes it, inferred rather than restated as `after` clauses that go stale when a
fourth writer arrives. And every CLI command stopped paying for a web server it
never used — `nodus run`, `fmt`, `check` and `--version` are about **700 ms**
faster.

## 5.10.0

5.10.0 is about the boundary between a host and the code it runs —
who may do what, and who is still around to say so.

Confinement reached the server. Code sent to `nodus serve` ran on the same
permissive path as a script you typed yourself, so `POST /execute` could shell
out, open sockets and read the environment, and **no flag could stop it**. It is
denied by default now, with `--allow-subprocess`, `--allow-network`,
`--allow-env` and the narrower `--allowed-commands` / `--allowed-hosts` to grant
what a deployment actually needs. Separately, a host can now choose which domain
surfaces a runtime carries at all: `NodusRuntime(extensions=["workflow"])` keeps
orchestration and withholds tools, agents, syscalls and memory actions — 33
builtins that every runtime used to carry whether or not anything could reach
them. An embedder can also bound how much a run grows the process
(`max_memory_mb`), and a program can ask what it is permitted to do before it
tries, with `runtime.capabilities()`.

Workflows learned to wait across a process boundary. A `workflow_wait` deadline
declared `on_timeout: "resume"` is a **schedule**: the run parks, the process
exits, and a later `nodus workflow sweep` — an ordinary system cron is enough —
carries it on. For events rather than clocks, `nodus workflow deliver order.paid`
finds the run parked on that event type, which a webhook receiver could not do
before: every resume path wanted a run id it had no way to obtain.

And `nodus fmt` stopped rewriting programs. Five defects, all found by running
constructs through it rather than reading it: comments moved to the wrong
statement or vanished, `--keep-trailing` applied to only some statements, closure
bodies were indented for where the closure was declared rather than where it sat,
and formatting a file twice could produce a third result — so a file could pass
`fmt --check`, be formatted, and then fail it.

The embedding documents also said the capability switches "default to
permissive". They have denied by default since 5.0.0; the prose was corrected
three releases ago and the **table above it** was not, so the row a reader scans
told them to opt out of a capability they must opt into. Both are right now, and
a test derives the defaults from the constructor so the next flip cannot leave a
copy behind.

## 5.9.0

5.9.0 is about programs doing what they say. Three defects are fixed
that all failed the same way — **silently, while reporting success**. A closure
handed to an imported module's function, or returned from one, ran at its own
address in the wrong chunk: inside a workflow step that truncated the step and
reported no failures. And the bytecode cache keyed only on path and modification
time, so an edit landing inside the filesystem's timestamp resolution ran the
*previous* program. `std:fs` also gains binary I/O (`fs.read_bytes`,
`fs.write_bytes`), which is what a Nodus program needs to write a compiled
artifact.

An installed Nodus could not tell you where its own documentation was. The wheel
shipped code and the stdlib; the guide, the machine-readable index and the agent
skills were repo-only, no command mentioned them, and PyPI silently drops the
relative links a README uses — so an agent working inside a virtualenv had no
next step at all. `nodus docs` answers that from the install itself, `llms.txt`
now ships in the package, and every link here is absolute. The skill that ships
for Claude Code and Codex had described 4.1.1 for nine releases: it taught a
200 ms embedding deadline that no longer exists and said nothing about the
capability defaults that inverted in 5.0.0, which made its advice backwards
rather than merely old.

The editor got the same treatment. Hover, go-to-definition and completions were
blind inside a workflow step body; a destructured `let [a, b]` was reported as
an *undefined variable* on correct code; and a typo inside a string
interpolation, a compound assignment or an `action` payload was accepted in
silence. The editor and the runtime also disagreed about what an import meant —
two resolvers, and the one the editor used could not see a pip-installed
companion, so `import "nodus-mcp"` ran fine and read as "Import not found" on
screen.

Underneath, three guarantees stopped being conditional. A workflow step body can
no longer be called out of order — `step B after A` is enforced at every door
into a step, not just the routed one. A step's `timeout_ms` now bounds an
`action agent` handler, which it had never done: the budget was read from
scheduler state the handler's own thread had already left behind, so whether the
bound applied was a race. And both halves of a run's state relocate together
under `NODUS_RUN_STATE_ROOT`, with the capability floor following them — the
supported way to move the store had been moving it out of the floor's reach.

## 5.4.0

5.4.0 is about a resume that tells the truth, and an inspection that
costs nothing.

A resume used to answer questions it had not been asked. It replayed the source
stored with the run — the right rule — but said nothing when the file had moved
on since, while a run persisted before source recording rebuilt from disk
instead: the opposite rule, equally silent. Both announce themselves now. A
rebuilt graph whose *shape* has drifted is refused with the real reason, in place
of a manufactured `Dependency cycle detected` in code that has no cycle. A resume
from a mid-step checkpoint no longer double-counts a folded `state` cell's
contributions, and a checkpoint resume of a run that is *waiting* — which could
only ever re-wait — is refused instead of reporting success. What a run persists
is also now written down: every run stores its whole program text as the rebuild
handle, `nodus workflow cleanup` bounds that by default, and an embedder can
decline it with `persist_workflow_source=False`.

`nodus graph` and `nodus graph show` no longer execute the file they are asked to
inspect. The plan is built from the workflow declarations alone, so pointing them
at an untrusted or generated `.nd` file runs none of its code — `--execute`
restores the old behaviour for graphs constructed at runtime. `nodus check` now
enters workflow step bodies, which had been invisible to both the type checker
and the editor diagnostics, and what it does and does not guarantee is stated in
its `--help`.

Three things that could not be said before, can be: `step … with { allow_failure:
true }` for a step whose failure is not the run's failure, `try { } finally { }`
without the `catch e { throw e }` boilerplate, and a bounded `channel(n)` that
makes a fast producer *wait* for its consumer rather than raise.

## 5.3.0

5.3.0 is about declarations that bind. A run of surfaces accepted
something that read as a decision and enforced none of it, and each is now either
enforced or refused where it is written.

A `CapabilityPolicy` that denied everything used to deny nothing outside the four
sandbox flags: tool invocation, syscalls, agent dispatch and the whole memory
store were invisible to it, and `DenyList("tool.invoke")` raised *unknown
capability*. Five capability names close that, `SyscallSpec.capability` is
enforced rather than merely published, and every builtin is now classified as
carrying authority or explicitly not — so a new one fails the suite until someone
decides which.

`allowed_paths` gains a write dimension: `writable_paths=["/repo/src"]` inside
`allowed_paths=["/repo"]` gives read-only context and an editable subtree, the
split an agent editing a repository actually wants. `nodus.toml` refuses tables
and keys it does not read instead of discarding them silently, and `entry` now
selects what `nodus run` starts. A `step … with { worker: "sandboxed" }` that
nothing can honour warns rather than running in-process and reporting success.
And a conditional workflow edge finally says so in the plan and the diagram —
`nodus graph show` labels an `on:` filter and dashes a `when` guard, where both
were plain arrows before.

## 5.2.0

5.2.0 closed the write-merge gap at a join. Two concurrent steps that
read a `state` cell, do something slow, and write it back used to lose one of the
writes silently. A cell can now declare how concurrent writes combine —
`state total = 0i with { merge: "sum" }`, or `"append"` / `"union"` for lists — and
under a fold `total += 1i` *contributes* a value applied at the join rather than
assigning into a slot another branch is halfway through reading. A plain
`total = ...` on a folded cell is a compile error, because a final value cannot be
combined with another branch's. Where no policy is declared the runtime warns, and
only when an update was genuinely lost.

It also adds three commands — `nodus graph show` renders a planned workflow as
Mermaid or DOT, `nodus doctor` reports which package and version your `nodus`
actually resolves to, and `nodus completion` emits shell completions — and makes
ordinary runs about twice as fast by no longer retaining a telemetry event for
every function call and return.

## 5.1.0

5.1.0 gave the workflow DSL the vocabulary it was missing at a join: a step can
carry a guard (`step ship after review when reached("approved")`) and declare which
dependency outcomes satisfy it (`with { on: ["failed"] }`). Every task in a run
reports a status — `completed`, `failed`, `upstream_failed`, `skipped`, `omitted`,
`cancelled` or `abandoned` — where before, anything that never got a turn was simply
absent from the result. A failed step no longer tears the scheduler down: the run
drains and then reports, so a timed-out step gets its `finally` blocks and siblings
finish.

**One behaviour change to know about, and it is worth a minute if you embed Nodus.**
`run_source(source, filename=...)` used to run the *file* named by `filename`
whenever one existed, discarding the `source` you passed and returning `ok=True`
with the other program's output — so which program ran depended on the process CWD
([#521](https://github.com/Masterplanner25/Nodus/issues/521), present since v0.4.0).
`filename` is now purely a label, as the guide always said it was; a real path still
resolves relative imports against its directory, and `run_file` is unchanged. If you
were relying on the old behaviour to run a file, call `run_file`.

## 5.0.4

5.0.4 repairs one thing 5.0.3 broke — constructing a
`nodus_sdk.NodusSDKRuntime` raised, because 5.0.3 assigned a `memory_store`
attribute that subclass already defines as a read-only property. **If you use
`nodus-sdk`, skip 5.0.3.**

## 5.0.3

5.0.3 is seven fixes with a common shape — a guarantee that held on one
path and not its sibling. A script ending in `main()` ran it **twice** on every run
after the first, because the guard against that read the AST and a cached module has
none. A directly constructed `VM()` had **no call-depth cap**, so runaway recursion
grew until the OS killed the process instead of raising. A host **agent handler had
no timeout at all** — every other bound in the runtime is a property of the
instruction stream, and a host handler is not in it. And two runtimes in one process
**shared memory**, so one request's script could read another's.

Also: `nodus check` now reports a workflow dependency cycle, resuming a run that does
not exist says so instead of blaming a claim, and workflow runs have an owner rather
than a process-global one.

**Multi-tenant hosts should upgrade** — the shared-memory fix is the one with a
security edge. One behaviour change to know about: each `NodusRuntime` now gets its
own memory store; pass `share_process_state=True` if you were relying on the old
sharing. No new syntax, no bytecode change.

## 5.0.1

5.0.1 is additive — it publishes the capability surfaces embedders were previously
reaching by scraping our source (`GATED_BUILTINS`, `active_vm()`, and a stated
denial contract), and it is the release that makes the companion ecosystem
installable alongside 5.0.0.

## 5.0.0

5.0.0 is the first major. It carries exactly one breaking change —
the deny-by-default above — and the bytecode format is untouched
(`BYTECODE_VERSION` stayed 4, the 49-opcode set unchanged), so the major bump
does not imply recompilation. Alongside it: `goal … over …` gives a goal a real
stopping condition, so it is a workflow *plus a predicate and a budget* rather
than a workflow with different event names; `retries: N` now means the same thing
for goals and workflows; and `nodus fmt` refuses to write a file it cannot fully
represent instead of corrupting it. See the [changelog](https://github.com/Masterplanner25/Nodus/blob/main/CHANGELOG.md).
