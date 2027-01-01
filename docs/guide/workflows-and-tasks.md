# Workflows and Tasks

Workflows let you declare named steps with explicit dependencies and run
them as a graph. Nodus schedules independent steps in parallel, enforces
ordering for dependent steps, and provides persistent state, checkpoints,
and retries. For the full DSL grammar, see
[docs/runtime/WORKFLOWS.md](../runtime/WORKFLOWS.md).

---

## 1. When to use workflows

Reach for a workflow when you have multiple independent steps that benefit
from parallel execution, a pipeline where ordering must be explicit, or
long-running work that needs retries, timeouts, or checkpoints.

Don't reach for a workflow when simple sequential logic is fine — a chain
of function calls is clearer and faster. Workflows compile through an extra
AST rewrite, spin up a task graph scheduler, and persist snapshots to
`.nodus/graphs/`. That overhead pays off when you need the runtime
guarantees; it doesn't pay off for one-off scripts.

`nodus run` stops the whole program after 200 ms of wall time by default. A
small workflow fits, but one that runs several passes, nested workflows or a
resume can go over, especially on a busy machine. Pass `--time-limit SECS`
when it does.

---

## 2. A minimal workflow

```nd
// hello_workflow.nd
workflow hello {
    step greet {
        print("hello from the workflow")
    }
}

run_workflow(hello)
```

```
$ nodus run hello_workflow.nd
hello from the workflow
```

`workflow hello { ... }` declares the workflow. `step greet { ... }` declares
one step whose body is a function that runs when scheduled. `run_workflow(hello)`
builds the task graph, executes it, and returns a result dict.

---

## 3. Steps and dependencies

```nd
workflow build {
    step compile { print("compile") }

    step test after compile { print("test") }
    step package after compile { print("package") }

    step deploy after test, package { print("deploy") }
}

run_workflow(build)
```

```
compile
test
package
deploy
```

- `step name { ... }` — no dependencies; eligible immediately
- `step name after dep1 { ... }` — runs after `dep1` completes
- `step name after dep1, dep2 { ... }` — runs after both complete

Nodus computes a topological sort and schedules steps level by level. Steps
in the same level have no dependency on each other and can run in parallel.
`test` and `package` above are in the same level.

To see the execution plan before running:

```nd
let plan = plan_workflow(build)
print(plan["levels"])
// [["compile"], ["test", "package"], ["deploy"]]
```

The plan is exact for a workflow with no guards. Once any step carries a
`when` (§5.3) the levels become a **superset** — every step that *could* run,
not every step that will.

### 3.1 An `after` edge carries the dependency's value

`after` is not only ordering. **Inside a step's body, each name it declared with
`after` is bound to that step's return value** — so data flows along the declared
edges and does not have to be routed through `state`.

```nd
workflow report {
    step fetch { return {"rows": 42i} }

    step summarize after fetch {
        return "rows: \(fetch["rows"])"
    }
}

fn main() {
    let r = run_workflow(report)
    print(r["steps"]["summarize"])
}
```

```
$ nodus run report.nd
rows: 42
```

The binding is scoped to the edge: a step that did **not** declare the
dependency cannot read it, even though the step ran.

```
Name error at report.nd:3:38: Undefined variable: fetch
```

That is the same rule `plan_workflow` shows — reading a value you did not declare
a dependency on would be reading it at an unordered moment.

**A skipped dependency binds `nil`.** If a dependency is `skipped` (its `when`
guard did not hold) and the dependent opted in with `on: ["completed", "skipped"]`,
the name is bound to `nil` — indistinguishable from a step that returned `nil`.
Use `r["statuses"]` to tell them apart; `r["steps"]` omits skipped steps entirely.

```nd
workflow report {
    step gate { if (false) { checkpoint "fresh" } return 1i }
    step fetch after gate when reached("fresh") { return {"rows": 42i} }
    step summarize after fetch with { on: ["completed", "skipped"] } {
        print("fetch -> \(fetch)")
        return 0i
    }
}

fn main() {
    let r = run_workflow(report)
    print(r["statuses"])
    print(r["steps"])
}
```

```
$ nodus run skipped.nd
fetch -> nil
{"gate": "completed", "fetch": "skipped", "summarize": "completed"}
{"gate": 1, "summarize": 0}
```

**Unknown dependency name** — caught at compile time:

```
Syntax error at bad.nd:2:5: Unknown workflow dependency: nonexistent
```

**Cyclic dependency** — caught at runtime. `run_workflow()` returns an err
record with `kind = "workflow_error"`. Check with `type(r) == "error"`.
`nodus workflow run` exits 1.

---

## 3.2 Parameters — one workflow, several variants

A workflow can declare parameters, bound when you run it:

```nd
workflow build(mode) {
    step compile { return "compiling in \(mode)" }
    step test after compile { return "\(compile), then testing" }
}

fn main() {
    print(run_workflow(build, {mode: "lite"})["steps"]["test"])
    print(run_workflow(build, {mode: "full"})["steps"]["test"])
}
```

```
$ nodus run build.nd
compiling in lite, then testing
compiling in full, then testing
```

Each parameter is in scope in every step body. Both `{mode: "lite"}` (a record)
and `{"mode": "lite"}` (a map) bind.

### Why not a module-level `let`

Reading a module-level variable from inside a step works, and was the only way
to do this before. It has three problems, and the third is the one that bites:

1. **One value per module, per process.** Two runs with different settings
   cannot coexist — they read the same variable.
2. **It is not part of the run.** `nodus workflow inspect` cannot tell you what
   a run was run *with*.
3. **The spelling silently decided whether it survived a resume.** `state x = mode`
   was captured into the run and restored; a bare `mode` read inside a step was
   re-derived when the module was rebuilt. Nothing marked which was which.

A declared parameter is durable by construction: on a resume it is read back
from the run record, not re-derived, so nothing the second execution does can
change it.

### Refused where it is written

An argument that does not match the declaration is an error at the call, not a
step quietly receiving `nil`:

```
workflow 'build' declares parameter(s) 'mode' but none were given. Pass them as a map: run_workflow(build, {mode: ...})
workflow 'build' has no parameter(s) 'node'. It declares: 'mode'
workflow 'build' declares no parameters, so it takes no arguments. Declare them: `workflow build(name) { ... }`
```

A parameter may not share a name with a step or a state cell in the same
workflow, and `plan_workflow` needs no arguments — it reports shape, not values.

**A `goal … over …` cannot bind them.** That form names the workflow it pursues
and has no slot for arguments, so pursuing a parameterised workflow is refused,
naming both.

---

### 3.3 `returns:` — declaring a step's output type

A step can declare what it returns, and `nodus check` verifies it:

```nd
workflow report {
    step fetch with { returns: "map" } { return {"rows": 42i} }
    step count after fetch with { returns: "int" } { return len(keys(fetch)) }
}

fn main() { print(run_workflow(report)["steps"]["count"]) }
```

```
$ nodus run report.nd
1
```

A mismatch is a check-time error, the same one a function's return type gives:

```
Type error at report.nd:3:41: expected int but got string
```

`returns:` is **optional and static-only** — it does not change what runs, and a
step without it is checked exactly as before. The type name must be quoted and
must be a real one; unlike a function annotation, a misspelling here is an
**error** rather than a warning, because the option is new and nothing can be
relying on it being ignored:

```
step `returns:` names unknown type 'itn' -- did you mean 'int'? Known types: any, bool, float, function, int, list, map, nil, record, string.
```

**It describes the step, not the edge.** A step that declares `returns: "int"`
and is then *skipped* still binds `nil` in its dependent — that is the edge's
behaviour (§3.1), and `on: ["skipped"]` is how a dependent opts into it.
`returns:` says what the step produces **when it completes**; whether it ran is
what `r["statuses"]` is for. So it does not imply nullable, and declaring it on
a step that may be skipped is not an error.

---

## 3.4 Mapping a step over a list

A step can run once per item another step produced:

```nd
workflow publish {
    step discover { return ["intro.md", "guide.md", "api.md"] }
    step render each page in discover { return "rendered \(page)" }
    step index after render { return "indexed \(len(render)) pages" }
}

fn main() {
    let r = run_workflow(publish)
    print(r["steps"]["render"])
    print(r["steps"]["index"])
    print(r["statuses"])
}
```

```
$ nodus run publish.nd
["rendered intro.md", "rendered guide.md", "rendered api.md"]
indexed 3 pages
{"discover": "completed", "render": "completed", "index": "completed"}
```

`each page in discover` reads as it looks: `page` is bound to one item, and
`discover` is the step whose result is the list. **`in` is itself a
dependency** — there is no need to also write `after discover`, and no way for
the two to disagree.

Three things follow from that one line, and they are the reason to write it
instead of a `for` loop inside a single step:

* **The items run concurrently.** Four items that sleep 120ms each finish in
  about the time one does, not 480ms (measured with the run's own overhead:
  one item 218ms, four items 265ms).
* **`render` is still one step.** `steps`, `statuses` and `failed` all name
  steps, so `render` appears once in each however many items it ran over. Its
  result is the list of item results, **in the producer's order** rather than
  the order they happened to finish.
* **A dependent joins the whole fan-out.** `index after render` waits for every
  item and receives the list — one argument, exactly as if `render` were an
  ordinary step that had returned it.

### An empty list is not a failure

Zero items is a legitimate answer, and it is reported as `skipped` rather than
`completed`:

```nd
workflow publish {
    step discover { return [] }
    step render each page in discover { return "rendered \(page)" }
    step index after render with { on: ["completed", "skipped"] } { return "nothing to index" }
}
```

```
$ nodus run empty.nd
skipped
[]
nothing to index
```

`skipped` rather than `completed` because "ran nothing, reported success" is
the wrong default for a step with a join behind it: a dependent has to opt in
with `on: [..., "skipped"]` to see it, which is the same rule §3.1 gives for
every other skipped step. The step's own result is `[]` — it ran, and the
answer was no items.

### A producer that returned no list at all

That is a different thing from an empty fan-out, and is not reported as one:

```nd
workflow publish {
    step discover { return nil }
    step render each page in discover { return "rendered \(page)" }
}
```

```
$ nodus run bad.nd
["render"]
step 'render' maps over 'discover', which returned nil rather than a list
```

The fan-out could not be computed, so the step **fails** and leaves no result
behind, exactly as any other failed step does. The message names `discover`,
because that is where an author can act.

### The bound is on the producer

A fan-out expands to at most 1024 instances. Over that, the run fails before
anything runs:

```
step 'render' would expand to 2000 instances, over the limit of 1024. The bound is on what 'discover' returned -- narrow it there.
```

Charged to the producer and checked the moment its list arrives, rather than
reported against the scheduler afterwards.

### What a mapped step does to the graph

Nothing, in the sense that matters. `plan_workflow` runs before anything
executes, and shows the step once:

```nd
workflow publish {
    step discover { return ["intro.md", "guide.md", "api.md"] }
    step render each page in discover { return "rendered \(page)" }
    step index after render { return "indexed \(len(render)) pages" }
}

fn main() { print(plan_workflow(publish)["levels"]) }
```

```
$ nodus run plan.nd
[["discover"], ["render"], ["index"]]
```

The node is in the source; only its **cardinality** is discovered at run time.
That is what lets a resume rebuild the run: a completed producer's result is
restored, so the fan-out re-derives to the same items even if the source has
since been edited to return a different list.
---

## 4. State and data flow

Steps share a mutable state map declared at the workflow level.

```nd
// etl.nd
workflow etl {
    state records = []
    state summary = ""

    step extract {
        records = ["alice", "bob", "carol"]
        print("extracted " + str(len(records)) + " records")
    }

    step transform after extract {
        records = [records[0] + "@example.com", records[1] + "@example.com", records[2] + "@example.com"]
        print("transformed")
    }

    step load after transform {
        let s = workflow_state()
        let i = 0
        while (i < len(s["records"])) {
            print("load: " + s["records"][i])
            i = i + 1
        }
        summary = "loaded " + str(len(s["records"])) + " records"
    }
}

let r = run_workflow(etl)
print(r["state"])
```

```
extracted 3 records
transformed
load: alice@example.com
load: bob@example.com
load: carol@example.com
{"records": ["alice@example.com", "bob@example.com", "carol@example.com"], "summary": "loaded 3 records"}
```

- `state name = expr` declares an initial value
- In a step body, assigning `records = new_value` writes to state
- `workflow_state()` returns the current state as a plain map
- Final state is in `r["state"]`; step return values are in `r["steps"]`

A step reads a dependency's return value through its `after` edge (§3.1). Use
state for data that is not on an edge, or that must survive a resume.

A state cell owns its value: reading one hands back a copy. So
`list_push(records, x)` in a step changes only that copy and the cell is
unchanged, with no error. Assign the cell (`records = ...`), or contribute with
`+=` under `merge: "append"` (§4.0).

### 4.0 State policies — `merge` and `durable`

A cell can declare how concurrent writes combine and whether it is checkpointed,
using the same `with { ... }` form steps take:

```nd-expect=output
workflow deployment {
    state attempts = 0i with { merge: "once" }
    state client = nil with { durable: false }

    step connect {
        client = "live-handle"
        attempts = 1i
        return "connected"
    }
}

let r = run_workflow(deployment)
print(r["state"])
```

Output:

```
{"attempts": 1, "client": "live-handle"}
```

**`merge`** — what happens when two steps that the graph does not order both
write the same cell:

| value | meaning |
|---|---|
| *(undeclared)* | last write wins; **warns if an update was lost** |
| `"any"` | last write wins, and the warning is silenced |
| `"once"` | a second concurrent writer is an **error** |
| `"sum"` | concurrent writes **add** |
| `"append"` | concurrent writes **concatenate** |
| `"union"` | concurrent writes concatenate, **dropping duplicates** |

Declaring `"any"` changes no behaviour — it says *I know these branches agree*,
and silencing the warning by stating that is the point.

An undeclared cell is refused only when something was actually lost, which is either:

- the two branches wrote **different values** — one was overwritten; or
- a branch **read the cell before writing it** — a read-modify-write, which loses
  an update whatever the values are.

Two branches writing the same constant, neither reading first, lose nothing and
are silent.

> The run fails with `kind: "workflow_error"` (#547; through 5.x it warned and
> the last write won). Declare a fold to combine the writes, or `merge: "any"`
> if last-write-wins is what you meant. `nodus check` warns about every unordered
> pair of writers before you run anything.

The read-before-write case is worth understanding, because it is the one that
looks fine in testing:

```nd-no-run
step a { let seen = counter; sleep(20i); counter = seen + 1i }
step b { let seen = counter; sleep(20i); counter = seen + 1i }
```

Both branches write `1`, so the *values* agree — and that is exactly when an
update was lost. Comparing what was written cannot detect this; only noticing
that each branch read the cell first can.

#### Folding — `sum` and `append`

Without a fold, two branches that read a cell, do something slow, and write it
back lose one of the writes:

```nd-no-run
step a { let seen = counter; sleep(20i); counter = seen + 1i }
step b { let seen = counter; sleep(20i); counter = seen + 1i }
// counter would be 1, not 2 — one increment is gone, so the run is refused
```

The refusal names what happened:

```
steps a and b both wrote state 'counter' while running concurrently and each read it before writing, so one update was lost; only b's write would survive. Declare `with { merge: "sum" }` (or "append") to combine them, or `merge: "any"` if you meant last-write-wins.
```

It is raised from the `run_workflow` call, so the script stops unless you catch
it; the caught error's `kind` is `"workflow_error"`.

Nothing atomic about the assignment can fix that: the read and the write are
separated by arbitrary code, so the window is opened by the *step*, not by the
statement. A fold closes it by changing what a write is.

```nd-expect=output
workflow tally {
    state counter = 0i with { merge: "sum" }
    state log = [] with { merge: "append" }

    step a { sleep(10i); counter += 1i; log += ["a"]; return "a" }
    step b { sleep(10i); counter += 1i; log += ["b"]; return "b" }
    step done after a, b { return "done" }
}

let r = run_workflow(tally)
print(r["state"]["counter"])
print(len(r["state"]["log"]))
```

Output:

```
2
2
```

**Under a fold policy, `+=` contributes and `=` is refused.**

`counter += 1i` means *contribute one*, folded at the join. It never reads the
cell, which is what removes the window. Both branches contribute, both land.

`counter = 5i` is a **compile-time error** — `nodus check` catches it. A plain
assignment names a *final value*, and two final values cannot be combined:
folding them would double-count. There is no reading of `counter = seen + 1i`
that means "add one", so the form is rejected rather than reinterpreted.

Two consequences worth knowing:

- A contribution is not visible to a plain read of the same cell inside the same
  step — it lands at the join, not at the statement. Read the value you
  contributed from your own local, not from the cell.
- The contribution must match the policy: a number for `sum`, a list for
  `append`. Anything else fails the step with a message naming both.

#### A reader must join every contributor

**A step that reads a folded cell has to run after every step that contributes
to it.** Otherwise it reads a partial fold — and *which* partial one would depend
on scheduling, so the same program would answer differently on a fast and a slow
machine.

That is refused at compile time, so `nodus check` catches it:

```nd
workflow tally {
    state counter = 0i with { merge: "sum" }
    step a { counter += 1i; return "a" }
    step b { counter += 1i; return "b" }
    step reader after a { return counter }
}
```

```
Syntax error at tally.nd:5:5: step 'reader' reads state 'counter', declared
merge: "sum", but does not run after step 'b', which also contributes to it. It
would read a partial fold, and which one depends on scheduling. Add 'b' to
'reader's dependencies, declare the cell barrier: true so the edges are
inferred, or read the cell from the run result after the flow completes.
```

`after a, b` fixes it. So does anything that orders both transitively — `after
mid` where `mid after a, b` is accepted, because the contributors are finished
before the reader starts.

Three things this does **not** refuse:

* **Contributing without joining.** `counter += 1i` never reads the cell, which
  is the whole point of a fold — two branches that do not know about each other
  are exactly the case `merge:` exists for.
* **A mapped contributor.** `step render each page in discover` implies `after
  discover`, and a dependent joins the whole fan-out, so `step index after
  render` sees every instance's contribution.
* **Reading the final value after the run.** `r["state"]["counter"]` is the
  complete fold; the rule is about reading *from inside a step*.

#### `barrier: true` — let the cell declare the join

`after a, b` is correct and gets stale. Add a third contributor and every reader
of the cell needs editing; miss one and the failure is a value that depends on
scheduling.

`barrier: true` says it once, on the cell: **every step that reads it waits for
every step that writes it**, inferred.

```nd-expect=output
workflow tally {
    state counter = 0i with { merge: "sum", barrier: true }

    step a { counter += 1i; return "a" }
    step b { counter += 1i; return "b" }
    step c { counter += 1i; return "c" }
    step reader { print("counter=\(counter)"); return "r" }
}

fn main() {
    let r = run_workflow(tally)
    print("failed=\(len(r["failed"]))")
}
```

```
counter=3
failed=0
```

The writers still run concurrently — the barrier orders the *reader*, not them.
A fourth contributor needs no edit anywhere.

Four things worth knowing before reaching for it:

* **It composes with `merge:`, and with nothing else required.** A plain cell can
  be a barrier too; the fold is a separate question about how writes combine.
* **The edges are ordering, not data.** `step d after b, c` also *binds* `b` and
  `c` as parameters of the step body. A barrier does not: the reader takes its
  value from the cell, so its body stays zero-parameter.
* **Writers must write unconditionally.** A write inside an `if`, a loop or a
  `match` arm — or a step carrying a `when` guard — is refused at declaration:

  ```
  Syntax error: step 'a' writes state 'x', declared barrier: true, but not on
  every pass: the write is inside an `if`, a loop or a `match` arm, so it may
  not happen on a pass the step does run.
  ```

  The reason is that a barrier's readers wait for every declared writer, so a
  writer that may not write leaves them waiting for something that never comes.
  Assign a neutral value on the branch with nothing to say, or drop
  `barrier: true` and join with `after`.
* **Two cells cannot wait on each other.** If step `a` reads a barrier cell that
  `b` writes and `b` reads one that `a` writes, the inferred edges close a cycle
  and that is refused at compile time, naming both steps — rather than surfacing
  at run time as a dependency cycle over a join nobody wrote.

#### `union` and what counts as the same element

`union` is `append` minus elements already present:

```nd-expect=output
workflow scan {
    state seen = [] with { merge: "union" }

    step a { sleep(10i); seen += ["x", "y"]; return "a" }
    step b { sleep(10i); seen += ["y", "z"]; return "b" }
    step done after a, b { return "done" }
}

let r = run_workflow(scan)
print(len(r["state"]["seen"]))
```

Output:

```
3
```

Sameness is ordinary Nodus `==`, which is **structural** for every value,
however deeply nested, so `{"id": 1i}` contributed twice deduplicates to one.
Records included, since 6.0.0
([#545](https://github.com/Masterplanner25/Nodus/issues/545)): through 5.x
records compared by identity, so `union` refused them rather than silently
behaving as `append`. A record in a state cell still cannot be *persisted*, so
a cell holding records declares `durable: false`.

Note that the *order* of a folded list depends on which branch finished first,
for `append` and `union` alike. Membership is deterministic; position is not.

**`durable: false`** keeps a cell out of the checkpoint. A cell holding a live
handle — a connection, a channel — has no meaning after a resume, and every cell
was previously persisted, so a value that cannot be serialised failed the run at
the first checkpoint. A non-durable cell is **absent** from restored state rather
than restored as `nil`, so a resumed step re-derives it instead of reading a
value that looks set.

> **Durable state and step returns must be serialisable** (#498). Every run
> persists its state cells and step return values to the workflow store, so a
> closure, a channel, or a record in either aborts the run at persist time —
> after the step's effects have happened. The error names the workflow, the
> cell or step, and the fix: build live values inside the step (or declare the
> cell `durable: false`), and use a map where you reached for a record. Return
> plain data — numbers, strings, lists, maps — from steps.

---

## 5. Failure and recovery

**Unhandled step error** — prints to stderr, stops dependent downstream
steps, independent siblings continue, exit code is 0:

```nd
workflow with_failure {
    step good { print("good ran") }

    step will_fail after good {
        let x = 1 / 0
    }

    step downstream after will_fail {
        print("this does not run")
    }
}

let r = run_workflow(with_failure)
print(r["error"])   // "Float division by zero"
print(r["failed"])  // ["will_fail"] -- step names, not task ids
```

**Catching expected failures** — `try/catch` inside a step body prevents
the error from reaching the scheduler:

```nd
step risky {
    try {
        let x = 1 / 0
    } catch err {
        print("caught: " + err.message)
    }
    print("risky completed")
}
```

Downstream steps run normally when the step completes without re-throwing.

**Retries** — `with { retries: N }` retries the step on any throw. State
mutations from failing attempts persist into the next attempt — design retry
logic with this in mind.

One `run_workflow()` call exhausts the retries. The step below fails twice and
succeeds on the third attempt, all inside the one call:

```nd
workflow with_retries {
    state attempt = 0

    step flaky with { retries: 2, retry_delay_ms: 1 } {
        attempt = attempt + 1
        let s = workflow_state()
        if (s["attempt"] < 3) {
            throw "not ready"
        }
        print("succeeded on attempt " + str(s["attempt"]))
    }
}

let r = run_workflow(with_retries)
print(r["steps"])
print(r["failed"])
```

Output:

```
succeeded on attempt 3.0
{"flaky": nil}
[]
```

When the attempts run out, the run fails: `r["failed"]` names the step and
`r["retry"]["classification"]` is `"exhausted"`, and the last error is also
printed to stderr with a stack trace. A retry that eventually succeeds writes
nothing to stderr — measured, both streams, 2026-08-16.

`goal` behaves identically here — `run_goal()` retries the same way
`run_workflow()` does (#393).

> **One exception: under a running service, retries are deferred, not immediate.**
> `nodus serve` runs a sweeper, and a step retry is handed to it rather than
> taken in-process: `run_workflow()` returns straight away with
> `status = "retry_scheduled"` and a `graph_id`, the step's result is not yet in
> `r["steps"]`, and the sweeper resumes the run when the delay is up (or you call
> `resume_workflow(graph_id)` yourself). Nowhere else — `nodus run`,
> `nodus workflow-run`, `NodusRuntime`, in-language `run_workflow`/`run_goal` —
> does this happen, because nothing there would resume the run. Nor does a bare
> `run_graph([...])` ever defer, in a service or out of one: task graphs built
> that way are not registered in the workflow store, so there would be no record
> for a sweeper to find.
>
> The trap if you do embed in a service: on that deferred return `r["failed"]` is
> `[]` and `r["steps"]` is `{}`, so a caller that only checks `failed` sees a
> *clean* result and never learns the step has not finished. Check `r["status"]`
> too. Before #392 this deferral happened on every entry point and nothing
> resumed it, so the retry was simply dropped.

**Step options** (`with { ... }`): `retries` (max retry count), `retry_delay_ms`
(ms between retries), `timeout_ms` (per-step timeout), `cache` (skip on re-run
if result is cached), `cache_key` (override the cache key), `on` (which
dependency outcomes satisfy this step's join — see below), `allow_failure`
(this step failing, after its retries, does not fail the run — see §5.2).

### 5.2 `allow_failure` — a step the run tolerates failing

`with { allow_failure: true }` declares that this step's failure (after its
retries are exhausted) is not the run's failure (#475). The semantics keep
history and verdict separate:

- the step's **status** still says `failed` — what happened is not rewritten;
- **dependents are unaffected by the tolerance**: a default join becomes
  `upstream_failed`, and `on: ["failed"]` fires, exactly as for any failure —
  tolerance is the run's verdict, not downstream readiness;
- the **run completes**, `r["failed"]` stays `[]`, and the step is listed under
  `r["tolerated"]` instead (a key present only when something was tolerated).

Use it for side-quests — a notification, a best-effort cache warm, an optional
enrichment — not for steps whose value a dependent needs.

### 5.1 `on` — running a step when something failed

`step b after a` means *run b once a has produced a value*. `on` is how a step
says otherwise:

```nd-expect=output
workflow deployment {
    step deploy { throw "rollout rejected" }
    step rollback after deploy with { on: ["completed", "failed"] } {
        print("rolling back")
        return "rolled back"
    }
    step announce after deploy { return "announced" }
}

let r = run_workflow(deployment)
print(r["statuses"])
```

Output:

```
rolling back
{"deploy": "failed", "rollback": "completed", "announce": "upstream_failed"}
```

`rollback` ran because it declared that a failed dependency satisfies it.
`announce` did not, because it did not.

The valid outcomes are **`completed`**, **`failed`** and **`skipped`** — the three
states a dependency can reach while the run is still going. The default is
`["completed"]`, which is what `after` has always meant, so existing workflows are
unchanged. An outcome that is not one of those is refused rather than quietly
never matching. The refusal comes when `run_workflow` builds the graph, before
any step runs; `nodus check` does not catch it:

```
workflow step 'b' option on: unknown outcome 'upstream_failed'. Valid outcomes are completed, failed, skipped.
```

`skipped` pairs with [`when`](#53-when--running-a-step-only-under-a-condition):
`step cleanup after ship with { on: ["skipped"] }` runs exactly when `ship`'s guard
was not met.

`upstream_failed`, `omitted`, `cancelled` and `abandoned` are **not** admissible
here, and the distinction is not arbitrary — they are conclusions drawn by walking
the finished graph, so a step waiting on one could never become ready and the option
would be a knob that never fires.

**A step whose condition is not met is `omitted`, not failed.** If `deploy`
above had succeeded and `rollback` declared `on: ["failed"]`, the run would
complete normally with `"rollback": "omitted"`. That is different from
`upstream_failed`, which means something above the step broke — the distinction
is the point of declaring a policy at all.

**A failure stops the run scheduling new work**, but a step that declared it
tolerates failure is exempt — otherwise the option would be unreachable in
exactly the situation it exists for.

A dependency that failed passes `nil` to the step, since it produced no value.
The step is not told *why*; see
[#468](https://github.com/Masterplanner25/Nodus/issues/468).

### 5.3 `when` — running a step only under a condition

`on` is about *how a dependency finished*. `when` is about whether the step
should run at all:

```nd-expect=output
workflow deployment {
    state score = 0
    step review {
        score = 92
        let s = workflow_state()
        if (s["score"] > 80) { checkpoint "approved" }
        return s["score"]
    }
    step ship after review when reached("approved") { return "shipped" }
    step escalate after review when !reached("approved") { return "escalated" }
}

let r = run_workflow(deployment)
print(r["statuses"])
```

Output:

```
{"review": "completed", "ship": "completed", "escalate": "skipped"}
```

The guard goes between `after` and `with`, and takes the **same restricted
predicate grammar** as a goal's `until`: `reached("label")`, composed with
`&&`, `||`, `!` and parentheses. Not a general expression — for the same
reason `until` is not one. Because the labels are literals, a guard naming a
checkpoint its workflow never records is a **compile error**:

```
Syntax error at w.nd:4:35: step 'deploy' waits on checkpoint "aproved", which
'deployment' never records. It records "approved".
```

A step whose guard does not hold is **`skipped`**, and the skip **cascades** —
a step whose dependency was skipped is skipped too, because `after` reads as
*needs*. Say `on: ["completed", "skipped"]` to run anyway.

**`plan_workflow` is now a superset, not an exact prediction.** Levels list
every step that *could* run; guards are evaluated during the run, so which of
them actually will is not known beforehand. The plan is still exact about
structure — nothing appears or disappears — and every step reaches a reported
status, so the result map tells you what happened.

`when` is contextual, so it remains usable as an identifier.

---

## 6. Print, logging, and observability

`print()` inside a workflow step works as in any other function:

```nd
workflow observable {
    step a { print("a: starting") }
    step b after a { print("b: done") }
}
run_workflow(observable)
// a: starting
// b: done
```

**`--trace` with workflows** shows VM bytecode instructions, not step-level
events. For following execution order, `print()` is more useful.

**`--step-limit` applies globally** across the entire workflow run — not
per-step. A multi-step workflow burns through the limit faster than a
single-file script.

**Execution levels** from `plan_workflow()` show which steps run in parallel:

```nd
let plan = plan_workflow(build)
print(plan["levels"])
// [["compile"], ["test", "package"], ["deploy"]]
```

---

## 7. workflow vs goal

`goal` has two forms. The **stopping-condition** form (§7.1) is a genuinely
different construct: it declares *when you are done* and runs a workflow until
that holds. The original form, below, is the same feature as `workflow` with a
different name.

### The original form — a naming convention

`workflow` and `goal NAME { step … }` use identical syntax and have identical
runtime behavior. They are the same feature with two names:

```nd
goal release {
    step tag { print("tagging") }
    step publish after tag { print("publishing") }
}
run_goal(release)
```

`goal` is a naming convention for "desired end states" rather than
pipelines. The distinction is semantic, not technical.

As a convention: reach for `goal` when the emphasis is on the **outcome**
— the steps are implementation details of achieving something (`goal summarize`,
`goal release`, `goal validate`). Reach for `workflow` when the emphasis is on
the **process** — the pipeline itself is the point, and callers care about the
step sequence and dependencies (`workflow research`, `workflow build_and_deploy`,
`workflow ingest_and_index`).

Code that follows this convention reads like the problem it solves: a
`goal release` communicates intent differently from a `workflow release`,
even though the runtime treats them identically.

CLI commands mirror the keyword: `nodus workflow run` / `nodus workflow plan` /
`nodus workflow resume` for workflows; `nodus goal-run` / `nodus goal-plan` /
`nodus goal-resume` for goals. There is no `nodus goal` command. `nodus workflow
checkpoints <graph_id>` lists a run's checkpoints. (`workflow plan` and
`workflow checkpoints` were added in #1145; `workflow-plan` and
`workflow-checkpoints` still work.) `nodus workflow run` prints step stdout then
a JSON result payload. Using `nodus run` with `run_workflow()` in the script
gives you control over what to print.


### 7.1 `goal … over …` — a stopping condition (Experimental)

A workflow finishes when **every step has run**. A goal finishes when **its
condition holds**, or its budget runs out. It does not contain steps: it names a
workflow, and the checkpoints that workflow records are the waypoints it watches.

```nd
workflow tune {
    state score = 0
    step adjust {
        score = score + 40
        let s = workflow_state()
        print("score is now " + str(s["score"]))
        checkpoint "adjusted"
        if (s["score"] >= 100) { checkpoint "good_enough" }
        return s["score"]
    }
}

goal reach_quality over tune {
    until reached("good_enough")
    budget { max_iterations: 5, deadline_ms: 30000 }
}

let r = run_goal(reach_quality)
print(r["goal_satisfied"])
print(r["iterations"])
print(r["reached"])
```

Output:

```
score is now 40.0
score is now 80.0
score is now 120.0
true
3.0
["adjusted", "good_enough"]
```

Each pass resumes the workflow from the last checkpoint it reached, so `state`
carries forward and successive passes differ — that is what stops the loop
repeating itself. Run it with `nodus run --time-limit`, since several passes
exceed the 200 ms default.

**A pass that ends `failed` cannot satisfy the goal**, whatever checkpoints it
recorded before failing (#642). The loop treats it as an unsuccessful attempt and
tries again, which is what a goal is for; if every pass fails, the goal ends with
`exhausted its budget … without satisfying its condition` rather than a
success-shaped result.

A **tolerated** failure is different: `allow_failure` means the run *completes*,
so such a pass can satisfy the goal normally.

**The unconditional `checkpoint "adjusted"` above is load-bearing, not
decorative.** Because each pass resumes from the last checkpoint reached, the
workflow must record a checkpoint on *every* pass — including passes where the
goal's condition is not met. Checkpoint only on success and the goal halts
after one pass with nothing to resume from (#500). The compiler refuses that
shape: a `goal … over …` whose workflow has only conditional checkpoints is a
compile error naming the fix — add a waypoint `checkpoint` at statement level
in a step body, the way both examples in this section do.

**`until` takes `reached("label")`**, composed with `&&`, `||`, `!` and
parentheses. The label is a string literal, like `checkpoint`'s own.

**The compiler checks your waypoints exist.** Naming a checkpoint the workflow
never records is a compile error, not a goal that quietly never finishes:

```
Syntax error at g.nd:12:11: goal 'ship' waits on checkpoint "verifed", which
'deploy' never records. It records "attempted", "verified".
```

That check is exact rather than best-effort, because neither `checkpoint` nor
`reached` accepts a computed label. It is also the thing a library cannot do for
you — a planner can watch checkpoints as they happen, but it cannot refuse to
start.

**`budget` is mandatory**, with at least one bound (see *Bounding a goal by what
it spends* below). An unbounded goal is a hang.

**Running out of budget is a failure.** The goal returns an err record rather
than a result, so it cannot be mistaken for success:

```nd
workflow probe {
    state tries = 0
    step look {
        tries = tries + 1
        let s = workflow_state()
        checkpoint "looked"
        if (s["tries"] > 99) { checkpoint "found" }
        return s["tries"]
    }
}

goal find_it over probe {
    until reached("found")
    budget { max_iterations: 2, deadline_ms: 5000 }
}

let r = run_goal(find_it)
if (type(r) == "error") {
    print(r.message)
    print(r.payload["category"])
    print(r.payload["reached"])
}
```

Output:

```
goal 'find_it' exhausted its budget (after 2 iteration(s)) without satisfying its condition
budget_exhausted
["looked"]
```

Note that `probe` still has to *contain* `checkpoint "found"` even though this
run never reaches it — the compile-time check is about what the workflow can
record, not what it did.

**`retry from "label"`** pins where each pass re-enters. The default is the last
checkpoint reached, which keeps progress monotonic; pin it earlier when a failed
pass leaves work that must be redone.

Current limits, all of which would extend the surface and so are not yet
implemented: the workflow must be declared in the same file as the goal; `until`
reads *which* checkpoints were reached, not the state at them, and not their
order; and a cost bound needs a meter the host registers (below). See
[`docs/design/v5/01-goal-stopping-condition.md`](../design/v5/01-goal-stopping-condition.md).

---

### Bounding a goal by what it spends

`budget` takes three kinds of bound, and **at least one** is required:

| | |
|---|---|
| `max_iterations: N` | how many passes |
| `deadline_ms: M` | wall-clock |
| `limits: { meter: N }` | **host-registered meters** |

```
goal reach over tune {
    until reached("good_enough")
    budget { max_iterations: 5, limits: { tokens: 100000 } }
}
```

Nodus does not know what a token is, and deliberately never will — there is no
model invocation anywhere in the core, and that absence is what forces every
semantic decision across a typed boundary to your handler. So the **host counts**
and the goal declares a ceiling:

```python
runtime.register_meter("tokens", lambda: session.total_tokens)
```

The reader takes no arguments and returns a number. The runtime compares it to
the declared limit before each pass and stops the loop when it is reached; the
breach names the meter:

```
goal 'reach' exhausted its budget (meter 'tokens' reached 300 of 300.0) without satisfying its condition
```

**A limit with no registered meter is an error, not an unbounded run** — refused
before the first iteration, so nothing is spent:

```
goal 'reach' declares budget limit(s) 'tokens' but no accountant is registered for them. Register one on the runtime (`runtime.register_meter(name, reader)`) or drop the limit. A declared bound nobody can measure is not a bound.
```

Two things worth knowing. A meter is only a bound while it **moves** — if none of
your declared bounds is reached within an implicit cap of 10,000 iterations, the
goal stops anyway and says so, which usually means a counter is stuck. And the
bound is per-*iteration*: a single pass making many host calls is yours to cap,
at the altitude that owns the meter.


## 8. Checkpoints

`checkpoint "label"` inside a step records a named recovery point. The
runtime writes a snapshot to `.nodus/graphs/<graph_id>.checkpoint.json`:

```nd
workflow long_job {
    step phase1 {
        print("phase1 done")
        checkpoint "after-phase1"
    }

    step phase2 after phase1 {
        print("phase2 done")
        checkpoint "after-phase2"
    }
}

let r = run_workflow(long_job)
print(r["checkpoints"])
// [{"label": "after-phase1", "step": "phase1", "timestamp": ..., "task_id": "task_1"}, ...]
```

To resume after a partial failure, completed steps are skipped:

```
$ nodus workflow resume <graph_id>
$ nodus workflow resume <graph_id> --checkpoint after-phase1
```

> **A checkpoint is a re-entry label for its whole step, not a position
> marker.** Resuming from it re-enters the step that recorded it **from the
> top** — every statement before the `checkpoint`, side effects included, runs
> again on every resume (#486). An `http.post`, `subprocess.run` or payment
> placed before a mid-step checkpoint fires once per resume. Completed sibling
> steps are *not* re-run; the re-execution unit is exactly the step containing
> the checkpoint (plus everything downstream of it).
>
> If you mean *"come back here and skip the setup"*, split the step at the
> checkpoint — that is the supported spelling, because a completed step is not
> re-entered:
>
> ```nd-no-run
> step setup   { do_expensive_setup(); return 1i }
> step risky after setup { checkpoint "ready"; do_the_risky_part(); return 2i }
> ```
>
> State, by contrast, re-derives deterministically on re-entry: plain
> assignments re-apply onto the restored base, and a folded cell's
> contributions (`merge: "sum"` / `"append"` / `"union"`) are re-made onto the
> committed base they originally landed on, so `counter += 1i` before a
> checkpoint yields the same total on every resume rather than climbing. Put
> effects after the checkpoint or in their own step; trust the state.
>
> **A nested run is inside the re-entry region too.** A `run_graph` or
> `run_workflow` call in the step body runs again on every resume, re-doing
> all of its work and creating a **new child run** each time (#501). The
> child records where it came from (`parent_graph_id`, `parent_step` in its
> metadata, shown by `nodus workflow list`), and `nodus workflow cleanup`
> removes children with their parent — but the re-execution itself is the
> step-re-entry rule above. A fan-out whose items do real work belongs after
> the checkpoint, or in its own step.

> **Keep module top level side-effect-free in a script you intend to resume.**
> A resume in a *different process* has nothing in memory, so it rebuilds the
> graph by **re-executing your module** to re-bind the workflow and function
> definitions. During that rebuild `fn main()`, `print`, `run_workflow`,
> `run_goal`, `durable_spawn` and the scheduling builtins (`spawn`,
> `spawn_after`, `run_loop`, `wait`) are skipped. Any other top-level call that
> reaches outside the program, such as an `fs.write`, `http.post`,
> `subprocess.run` or host function, is **refused**, and the resume fails naming
> the call and its line (#917, since 6.0.0; through 5.x it ran again once per
> resume):
>
> ```
> {"ok": false, "error": "Could not rebuild run 'g_3ddb8f23': re-executing the module to rebuild 'job' failed: LangRuntimeError: a rebuild re-ran builtin `append_file` at /abs/path/fx.nd:2:1, which reaches outside the program, and rebuild effects are refused. To resume a run whose stored source does this, set NODUS_REBUILD_EFFECTS=allow (or pass rebuild_effects=\"allow\"); to stop doing it, move the call into `fn main()`, which a rebuild skips.", "graph_id": "g_3ddb8f23", "category": "workflow_rebuild_failed"}
> ```
>
> `nodus check` warns about such calls before you run anything. Put effects
> inside steps, where the graph tracks whether they already ran, or in
> `fn main()`. Definitions, imports and pure setup at top level are fine — that
> is what the re-execution is for.
>
> If the rebuild fails, the resume now tells you why
> (`Could not rebuild run '<id>': …`). Before #399 every rebuild failure was
> reported as `Unknown graph`, including for runs that plainly existed.

> **A workflow run persists your whole program, verbatim.** The rebuild handle
> that makes cross-process resume work is the module source itself, stored in
> plaintext in `.nodus/graphs/<graph_id>.json` — everything in the file,
> including string literals, comments, and functions unrelated to the workflow
> (#499). The directory follows the working directory, and its contents are
> kept until `nodus workflow cleanup` removes them (terminal runs older than
> 30 days by default; `NODUS_WORKFLOW_RETENTION_SECONDS` overrides, `=0`
> disables). An embedder running code it did not author can opt out with
> `NodusRuntime(persist_workflow_source=False)` — a `run_file` run then
> resumes from the file as it is on disk, and a `run_source` run cannot be
> resumed in another process.

> **A resume replays the source stored with the run — not the file on disk.**
> Edits made between the run and the resume are not in the resume. When the
> file has changed, the resume says so: a warning on stderr, a
> `workflow_source_drift` event, and `source_drift: true` on the result map
> (#497). To run the edited workflow, start a new run. **Its imports are not stored**:
> they are read from disk at the resume, and a changed one is not reported
> (known issue, #1217).
>
> **A resume also refuses a run whose step structure no longer matches what it
> was planned for.** Every run records its topology — step names and `after`
> edges — and the rebuild compares (#470). A mismatch (possible for runs
> persisted before source recording, for hand-edited state files, or across a
> lowering change) fails with
> `planned against a different version of workflow '<name>'` naming what moved,
> instead of a manufactured diagnosis like `Dependency cycle detected` in
> source that has no cycle. Step **bodies** and `when` guards are deliberately
> not compared — editing them does not refuse a resume.

### What a replayed step observes

A resume from a label **re-executes** the step that recorded it, from its first
line. Checkpointed `state` is restored faithfully; every *fresh read* is taken
again and may come back different — the clock, randomness, the environment, a
file, an HTTP response.

```nd
import "std:time" as time

workflow report {
    state started_at = 0i
    step gather {
        // Fresh read: different on every replay.
        let now = time.now().epoch_ms
        // Checkpointed read: stable across replays.
        if (started_at == 0i) { started_at = now }
        print("fresh now      = \(now)")
        print("state started_at = \(started_at)")
        checkpoint "gathered"
        return now
    }
}

fn main() {
    let r = run_workflow(report)
    let again = resume_workflow(r["graph_id"], "gathered")
    print("returned by the step after resume = \(again["steps"]["gather"])")
}
```

```
fresh now      = 1788019818831
state started_at = 1788019818831
fresh now      = 1788019818896
state started_at = 1788019818831
returned by the step after resume = 1788019818896
```

`started_at` held because it went into `state` before the checkpoint. `now` moved
because it was read fresh — and note the **step's return value is the replay's
reading**, so a caller reading `steps["gather"]` after a resume gets the second
one.

**The rule: if a replay must agree with the first run about something, write it
into `state` before the checkpoint.** That is the supported answer; there is no
replay-safe clock and no divergence detection (#494).

Two things make this easier to hit than it looks. A mid-step `checkpoint` is a
re-entry label for the **whole step**, so reads placed before it — where an
author might reasonably think they were done — run again. And a labelled resume
re-runs every step **downstream** of the label's step too, whatever their saved
status; only steps *upstream* of it are skipped.

A step that merely *records* a fresh value is fine. The hazard is a step that
**branches** on one: a replay can take the other path.

---

## 8.1 Compensation — undoing work when a run fails

`run_workflow` returns rather than throwing on failure, so the caller keeps the
result. What it could not do until 5.7.0 is say what should be **undone**: a
reservation made, a card charged, a lock taken — work that already succeeded when
a later step failed.

A step can now declare the handler that undoes it:

```nd
workflow saga {
    step reserve { return "res-1" }
    step charge after reserve { return "ch-1" }
    step ship after charge { throw "carrier down" }

    step release compensates reserve { return "released \(reserve)" }
    step refund compensates charge { return "refunded \(charge)" }
}
```

When the run ends failed, each completed step's handler runs in **reverse
completion order** — the work that finished last is undone first:

```
compensation=[{"step": "refund", "of": "charge", "result": "refunded ch-1", "status": "completed"},
              {"step": "release", "of": "reserve", "result": "released res-1", "status": "completed"}]
```

The compensated step's value is bound by its own name inside the handler, exactly
as `after` binds a dependency — `refund` reads `charge` and gets `"ch-1"`.

**A handler is not part of the forward graph.** It never runs in the forward
pass, and never appears in `steps`, `statuses` or `failed`. Because that is
derivable from the declaration, `plan_workflow` already shows it: a handler is absent
from its `nodes` and `levels`, which list the forward steps only.

What is refused at declaration, because each could only be inert or ambiguous: a
handler with `after` (there is nothing in the forward graph for it to wait on),
with `each` (it inherits the fan-out of the step it compensates), with `when`
(its trigger is the run ending failed), and a step compensating itself.

Four behaviours worth knowing:

- **A tolerated failure does not unwind.** `allow_failure` means the run
  *completes*, and a completed run has nothing to undo. Use `on: ["failed"]` to
  react to the tolerated step instead.
- **A failing handler is recorded and does not cascade.** It reports
  `"status": "failed"` with its error and does not change the run's verdict,
  which is already `failed`.
- **A compensated run is terminal.** Resuming it is refused: its completed work
  has been undone, and a resume *re-executes* (see *What a replayed step
  observes* above), so it would run those steps again against a remote that has
  already been refunded.
- **Ends no step caused** — budget exhaustion, cancellation — reach the caller
  with the result map rather than triggering compensation. That is what
  `run_workflow` returning instead of throwing is for.

---

## 9. Common patterns

**Fan-out / fan-in:** One setup step, parallel processors, one aggregator.
Declare `proc_a`, `proc_b`, `proc_c` all `after input` with no dependency
on each other, then `aggregate after proc_a, proc_b, proc_c`. Collect results in
a state list declared `with { merge: "append" }`, and have each processor
contribute with `results += [value]`. Not `list_push(results, value)`: that
changes a copy and the cell stays empty (§4).

**Step caching:** Add `with { cache: true, cache_key: "v1-label" }` to any
expensive step. On re-runs, the step is skipped and the cached result is
used. The result dict shows which steps were skipped: `r["cache_hits"]`.

### Plan then act — one actor produces, a second consumes

The most common multi-actor shape. A planner emits something; an editor acts on
it. Write it as a workflow, not as glue:

```nd
workflow plan_then_act {
    state plan = ""

    step plan_it {
        plan = "1. rename the symbol  2. update the callers"
        checkpoint "planned"
        return plan
    }

    step act_on_it after plan_it {
        return "applied: \(plan_it)"
    }
}

fn main() {
    let r = run_workflow(plan_then_act)
    print(r["steps"]["act_on_it"])
}
```

```
applied: 1. rename the symbol  2. update the callers
```

In production each body is an `agent_call`, and nothing else changes:

```nd-no-run
step plan_it   { plan = agent_call("planner", request); checkpoint "planned" }
step act_on_it after plan_it { return agent_call("editor", plan) }
```

**Why a workflow rather than a `handoff(planner, editor, request)` helper.** The
value of writing it this way is that the handoff becomes *inspectable state on
disk* — `.nodus/graphs/<id>.json` — and resumable through `resume_workflow`,
instead of in-process glue that dies with the process. A wrapper function would
hide the workflow and take that property with it. It would also fix the shape at
two actors and one hop, when real handoffs grow a third actor, a validation gate,
or a conditional re-plan.

The plan reaches the second step **two ways, and they do different jobs**: as the
dependency value `plan_it`, which is what *orders* them, and as `state`, which is
what *survives a resume*. A run interrupted after planning re-enters at the
`planned` checkpoint rather than re-planning.

**It composes with `goal … over …`,** which is the point of leaving it as a
declaration:

```nd-no-run
goal until_valid over plan_then_act {
    until reached("edit_ok")
    budget { max_iterations: 3i }
}
```

The same handoff re-runs until the edit validates, with the failure carried in
`state` for the next pass to read. For a bounded validated retry around a *single
call* rather than a whole workflow, see `retry.until` in
[ai-primitives.md](ai-primitives.md) — the same idea one altitude down.

A runnable version is `examples/plan_then_act.nd`.

**Low-level task graph:** Use `task()` / `run_graph()` for programmatic
graph construction — tasks built in a loop, dynamic dependency wiring:

```nd
fn process() { print("processing") }
fn report()  { print("reporting") }

let t1 = task(process, nil)
let t2 = task(report, t1)
let r  = run_graph([t1, t2])
```

When a step needs multiple dependencies via the options map, use **quoted
string keys** to create a map — bare identifier keys create a record, not
a map, and `task()` expects a map:

```nd
// WRONG: {deps: ...} is a record, not a map: "task(fn, deps) expects a task"
let t3 = task(my_fn, {deps: [t1, t2]})

// RIGHT: quoted key creates a map
let opts = {"deps": [t1, t2]}
let t3 = task(my_fn, opts)
```

**Conditional routing and iteration via composition:** A single workflow is a
static, acyclic DAG — a step can be skipped by its `when` guard (§5.3), but
no step is added at run time, and `after` deps cannot form a cycle (§11). To *route* to one of several multi-step pipelines, or to *loop* a
pipeline, compose: call `run_workflow` (or `run_goal`) on a sub-workflow from
inside a step, chosen by ordinary control flow. Only the selected sub-workflow
runs, and each is a real DAG with its own steps.

```nd
import "std:memory" as memory

workflow billing_pipeline {
    step validate {
        return "ok"
    }
    step refund after validate {
        return "refunded"
    }
}
workflow technical_pipeline {
    step reproduce {
        return "ok"
    }
    step escalate after reproduce {
        return "escalated"
    }
}
workflow router {
    step classify {
        memory.put("kind", "billing")
        return memory.get("kind")
    }
    step dispatch after classify {
        // conditional subgraph selection — only ONE pipeline runs
        let sub = match memory.get("kind") {
            "billing" => run_workflow(billing_pipeline),
            _ => run_workflow(technical_pipeline),
        }
        return sub["steps"]
    }
}
let r = run_workflow(router)
print("ran: \(r["steps"]["dispatch"])")
```

```
ran: {"validate": "ok", "refund": "refunded"}
```

The same shape iterates a sub-workflow with a `while` — each pass is a real
sub-DAG (this is how you express a "loop back to an earlier node" that the acyclic
`after` graph cannot). Four workflow runs go over `nodus run`'s 200 ms default,
so run it with `--time-limit`:

```nd
import "std:memory" as memory

workflow revise_pass {
    step revise {
        memory.put("n", memory.get("n") + 1i)
        return "revised"
    }
}
workflow refine {
    step start {
        memory.put("n", 0i)
        return 0i
    }
    step loop after start {
        while (memory.get("n") < 3i) {
            run_workflow(revise_pass)
        }
        return memory.get("n")
    }
}
let r = run_workflow(refine)
print("passes: \(r["steps"]["loop"])")
```

```
passes: 3
```

> **Durability caveat.** Composition is safe for *execution* and each sub-workflow
> checkpoints independently. Resuming the outer workflow no longer re-runs a nested
> `run_workflow` by rebuilding the module (#322, fixed). But a nested
> `run_workflow` is part of the step that calls it: when that step is **replayed**,
> from a checkpoint inside it or after a crash part-way through it, the nested
> workflow runs again as a new graph and **repeats its side effects**. That is the
> at-least-once rule every effect in a step follows, so make the nested workflow
> safe to repeat.

---

## 10. Embedding workflows

Workflows run normally under `NodusRuntime`. Step print output appears in
`result["stdout"]`:

```python
from nodus import NodusRuntime
rt = NodusRuntime(timeout_ms=None, max_steps=None)
result = rt.run_source('''
workflow hello {
    state name = "world"
    step greet {
        let s = workflow_state()
        print("hello " + s["name"])
    }
}
run_workflow(hello)
''')
print(result["ok"])      # True
print(result["stdout"])  # "hello world\n"
```

There is no separate workflow mode. `run_source()` compiles and runs the
script including the `run_workflow()` call.

---

## 11. Known limits

**A single workflow is a static, acyclic DAG** — a step's `when` guard (§5.3)
can skip it, but cannot add one, and `after` deps cannot form a cycle. This is
not a routing/iteration limit: express **conditional routing** and **iteration** by
*composition* — control flow (`match`/`while`) selecting nested `run_workflow`
calls (see §9). Within a single step body you can also branch/loop with plain
`if`/`while`, but that only changes what that one step computes; it cannot skip a
sibling step or re-run an upstream one. For a graph whose *shape* is built at
runtime, drop to `task()` / `run_graph()`.

**Cyclic dependency returns an err record** — a cyclic `after` graph is rejected
when the graph is built (before the scheduler runs); `run_workflow()` returns an
err record with `kind = "workflow_error"`. Check `type(r) == "error"`.
`nodus workflow run` exits 1.

**Retry state is not isolated** — state mutations from a failed attempt
persist into the next retry. See section 5.

---

## 12. See also

- [docs/runtime/WORKFLOWS.md](../runtime/WORKFLOWS.md) — full DSL grammar,
  CLI reference, action expressions, checkpoint recovery
- [docs/runtime/TASK_GRAPHS.md](../runtime/TASK_GRAPHS.md) — `task()` /
  `run_graph()` API and all task options
- [docs/guide/error-handling.md](error-handling.md) — `try/catch` and
  `throw` patterns for use inside step bodies
- [docs/guide/debugging.md](debugging.md) — `--trace`, `--step-limit`,
  print-based debugging applicable to workflow execution
- [docs/guide/embedding-nodus.md](embedding-nodus.md) — `NodusRuntime` API
  and sandbox configuration

---

<!--
TESTED SCRIPTS (originally run against nodus-lang v2.1.1; reviewed for v3.0 —
23 workflow test files in /tmp/workflow-tests/):

01: wf01_minimal.nd         → "hello from step"  BUG-022 confirmed fixed
02: wf02_sequential.nd      → 3 steps in declared order
03: wf03_parallel.nd        → 3 independent steps + join step
04: wf04_state.nd           → workflow_state() returns initial declared values
05: wf04b_state_write.nd    → assignment in step updates state; next step sees it
06: wf05_data_flow.nd       → ETL via state; final state in r["state"]
07: wf06_cycle.nd           → exit 0, no stderr, r["error"]="Dependency cycle or missing tasks"
08: wf07_missing_dep.nd     → Syntax error at compile time: Unknown workflow dependency
09: wf08_diamond.nd         → A→B, A→C, B+C→D; correct order
10: wf09_step_failure.nd    → stderr runtime error; downstream skipped; r["failed"]=["will_fail"]; exit 0
11: wf10_try_catch_step.nd  → try/catch inside step; downstream continues
12: wf11_goal.nd            → goal DSL identical to workflow; run_goal() works
13: wf12_cli_workflow_run   → nodus workflow-run: step stdout then JSON result
14: wf13_step_options.nd    → retries:2; each failed attempt logs to stderr; state accumulates
15: wf14_checkpoint.nd      → checkpoint recorded in r["checkpoints"] with label/step/task_id
16: wf15_trace.nd           → --trace shows VM bytecode for lowered workflow, not step-level events
17: wf16b_task_graph.nd     → task()/run_graph() API; bare {deps:...} creates a record in v3.0, use {"deps":...} map
18: embedded (python3)      → NodusRuntime.run_source() captures step stdout in result["stdout"]
19: wf17_fan_out.nd         → fan-out/fan-in via state accumulation
20: wf18_limits.nd          → --step-limit global across all steps; Sandbox error fires
21: wf19_plan.nd / wf20     → workflow-plan CLI and plan_workflow() builtin both work
22: wf21_cache.nd           → cache:true skips on re-run; r["cache_hits"]=["task_N"]
23: wf22_result_shape.nd    → r["steps"] maps step names to return values
24: wf23_retry_state.nd     → state mutations from failed attempts persist into next retry

BEHAVIORAL FINDINGS:
F34: OBSOLETE as of v4.1.0 (#323) — do not follow this entry. It described the
     pre-4.1.0 behavior: exit 0 with r["error"]="Dependency cycle or missing
     tasks". That guidance is now actively WRONG: run_workflow() returns an
     **err record**, so `r["error"]` raises "Indexing is only supported on
     lists, maps, and strings". Re-verified 2026-08-05 on 4.1.1: a cyclic
     `after` graph is rejected when the graph is built, and run_workflow()
     returns an err record with kind="workflow_error" and
     message="Dependency cycle detected: a -> b -> a". Detect it with
     `type(r) == "error"`. Sections 3 and 11 already document this correctly.

F36 (2026-08-05, DOC FIXED — then SUPERSEDED 2026-08-16 by the #392 fix): The
     §5 retry example originally claimed a single run_workflow() call prints
     "succeeded on attempt 3.0". At the time it did not: the first
     run_workflow() returned status="retry_scheduled" with a graph_id and each
     retry needed an explicit resume_workflow(graph_id) — so §5 was rewritten
     as a three-call sequence.

     That deferral turned out to be the #392 bug, not the design: nothing on
     those entry points ever resumed the run, so a caller who did NOT make the
     extra resume calls silently lost the retries and got ok:True. Deferral now
     happens only under a running service, which has a sweeper to resume it.
     §5 is back to a single run_workflow() call, re-measured verbatim.

     The trap the finding names still holds wherever deferral does happen: on a
     deferred return r["failed"] is [] and r["steps"] is {}, so a caller
     checking only `failed` sees a clean result while the step has not run to
     completion. Check r["status"].

F35: State mutations in a failed retry attempt persist into the next attempt.
     Undocumented; can cause surprising counter accumulation in retry loops.
     Documented in section 5 and known limits. Recommend adding to WORKFLOWS.md.

WORKFLOW DSL READINESS VERDICT:
Operationally ready for sequential and parallel step pipelines. BUG-022 print fix,
retry/cache/checkpoint features all work correctly. Two gaps before production use:
(1) cyclic dependency detection is silent, and (2) retry state is not isolated per
attempt. Both are documented above and workable with care.
[2026-12-02: (1) is no longer true; see F34. A cycle returns an err record
"Dependency cycle detected: a -> b -> a" and `nodus workflow run` exits 1.]

RE-VERIFIED 2026-12-02 against nodus-lang 6.1.0 (main, working tree), Windows,
default SQLite store, every nd block run in its own scratch directory; fragments
run in a minimal harness. Box had 1.8 GB free, so timings are loose.

F37: The etl example printed "extracted 3 records" / "loaded 3 records", not
     "3.0": len() returns an int and str() of an int has no ".0". Fixed.
F38: §4 said steps do not receive prior steps' return values, contradicting
     §3.1 (`after` binds them). Fixed. Also: a state cell hands back a copy, so
     list_push(cell, x) in a step leaves the cell unchanged with no error
     ({"a": 0, "b": 0}, state {"records": []}). §4 and §9's fan-in pattern,
     which said "each processor appends to it", now say to use merge: "append".
F39: The folding example's comment "counter is 1, not 2" predates #547: since
     6.0.0 the run is refused, raised from run_workflow (catchable, kind
     workflow_error). Message added verbatim.
F40: §8's top-level-effects note said only run_workflow/run_goal/print are
     suppressed and fs/http/subprocess calls re-run per resume. Since 6.0.0
     (#917) such a call is refused and the resume fails naming it; nodus check
     warns. Rewritten with the real output (fs.append at top level).
F41: CLI names: there is no `nodus goal` command and no `nodus workflow plan`.
     The commands are workflow-plan, goal-run, goal-plan, goal-resume (hidden
     from `nodus --help`). Fixed. Later: #1145 added `nodus workflow plan` and
     made goal-plan and goal-resume visible; §7 names the visible forms.
F42: §7.1 said budget needs max_iterations and deadline_ms both; the section
     below says at least one, and a goal with only deadline_ms ran. Fixed.
     "there is no cost bound" contradicted budget limits:; fixed.
F43: Budget-exhausted message is "exhausted its budget (after 2 iteration(s))
     without ..." (parenthesised); the no-accountant message continues past
     "for them." and the meter message prints the limit as 300.0. Fixed verbatim.
F44: on: with an inadmissible outcome is refused when run_workflow builds the
     graph, not by `nodus check` (it reports OK). Doc said "at declaration".
F45: Section numbers: three subsections of §5 were numbered 4.1/4.2/4.2 and two
     sections were 3.3. Renumbered to 5.1-5.3 and 3.4; the one in-file anchor
     link updated (no other file links to these anchors).
F46: §9 and §11 said every declared step runs and there is no per-step `when`
     clause; `when` exists (§5.3). Fixed.
F47: retry.until is documented in ai-primitives.md, not standard-library.md.
     Link fixed.
F48: plan_workflow does NOT show compensation handlers (keys: workflow,
     graph_id, nodes, edges, conditional_edges, edge_conditions, levels,
     parallel_groups, tasks; nodes lists only forward steps). §8.1 now says the
     plan shows a handler by leaving it out, which is what "shows it" meant.
F49: At the 200 ms nodus run default, the nested refine loop timed out 3/3
     and the resume and goal examples timed out intermittently. Note added in
     §1 and at the refine example.
F50: Fan-out timing: 1 item 218 ms, 4 items 265 ms, 8 items 312 ms (scheduler
     clock, overhead included) - concurrent, but not "about 120ms". Reworded.
-->
