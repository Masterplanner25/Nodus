# External Audit Findings Ledger

Verification record for audits performed **against** Nodus by an outside reader,
as distinct from [AUDIT_INDEX.md](../audits/AUDIT_INDEX.md), which holds the prompts we run
*ourselves*, and from [CORPUS_SYNTHESIS.md](../history/CORPUS_SYNTHESIS.md), which reads the whole
research corpus as one body of evidence about the language rather than verdict-by-verdict.

Every finding in an external audit gets a verdict here — **confirmed**,
**wrong**, **partly wrong**, or **reframed** — with the command or code
reference that settled it. Two reasons this file exists:

1. **A finding is a claim, not a fact.** The first audit in the series was
   directionally sound and factually wrong in five places, all in the same
   direction: *"Nodus does not have X"* where X existed in a file the auditor
   did not think to open. An unverified negative finding turns into work we do
   not need, or a doc correction that makes the docs worse.
2. **Later audits should start here.** Repeat findings across audits are a
   signal about the codebase; repeat *errors* across audits are a signal about
   what the codebase fails to make discoverable. Both are worth more than any
   single audit's conclusions.

---

## Audit 01 — "Nodus: a durable workflow runtime that happens to be a language"

| | |
|---|---|
| **Source** | `C:\codev\Claude Code research\docs\nodus-architecture-audit.md` |
| **Type** | Adversarial architecture audit, comparator Claude Code (grounded), Temporal + LangGraph (conceptual) |
| **Audited at** | commit `3376702`, v4.1.1 |
| **Verified at** | commit `6205e72`, 2026-08-15 |
| **Hypothesis under test** | *"An orchestration DSL and embedded runtime for building agentic systems"* |

The audit's headline verdict — *embedded capability-confined runtime is the
defensible claim; "orchestration DSL" understates where orchestration actually
lives; "for building agentic systems" is not supported* — **survives verification
intact.** Every error found below is in a negative finding, and none of them
changes that conclusion.

### Confirmed

| § | Finding | How it was verified |
|---|---|---|
| 06 | No model anywhere in the core | grep for openai/anthropic/llm/inference across `src/nodus/`: **0 hits** |
| 15 | No cancellation | grep `cancel` across `src/nodus/`: **1 hit**, `print("Login cancelled.")` → **#395** |
| 18 | Step ordering is bypassable | Executed: `build["steps"][1]["fn"](nil)` ran `test` with `lint` never having run → **#394**. **Correct when made; fixed since** — a step body is now enterable only by the graph runner, at all four sites that can enter a closure |
| 04 | No orchestration opcodes | See below — verified from emitted bytecode, not from the dispatch table |
| 04 | `workflow`/`goal` lower to a plain map before compilation | `workflow_lowering.py:78`; confirmed by printing `keys(build)` from guest code |
| 13 | A goal's completion is structural, never semantic | Confirmed — nothing evaluates an objective |
| 23 | Cycles are not caught at compile time | `nodus check` passes a cyclic workflow → **#396** (narrower than the audit states, see below) |

#### §04 in detail — the orchestration-opcode claim

Worth recording how this one was settled, because the first attempt used the same
method that produced every error in the **Wrong** table below: a grep of the two
directories where the answer *ought* to live.

The claim is that no orchestration semantics reach the instruction set. Verified
by compiling a program that exercises every relevant construct:

```
workflow ship {
    step build { return 1i }
    step test after build { return 2i }
    step review after test { return action agent "reviewer" with { diff: "x" } }
}
let c = coroutine(fn() { return 1i })
spawn(c)
let ch = channel()
send(ch, 1i)
let v = recv(ch)
let r = run_workflow(ship)
```

`nodus dis` emits 13 opcodes, all ordinary — `BUILD_LIST BUILD_MAP CALL
FRAME_SIZE HALT JUMP LOAD MAKE_CLOSURE POP PUSH_CONST RETURN STORE STORE_ARG` —
with every construct appearing as a builtin call (`CALL coroutine 1`, `CALL spawn
1`, `CALL channel 0`, `CALL send 2`, `CALL recv 1`, `CALL __action_agent 2`,
`CALL run_workflow 1`). The workflow is `BUILD_MAP`/`BUILD_LIST`/`MAKE_CLOSURE`
— a data structure. **Confirmed.**

Doing it properly surfaced a defect in our own tracker: **#336 asserted a `SPAWN`
opcode that does not exist**, in both its title and its "no new opcode" scoping
note. It was the only thing in the repo contradicting §04, and as written it
would have sent a v5 implementer looking for a dispatch entry that isn't there —
and, if they concluded they had to add one, into the frozen-set amendment
process (#366) for no reason. Corrected and retitled.

| § | Claim | Reality |
|---|---|---|
| 23 | No compile-time check for undefined `after` targets, and duplicate step names "not found" — billed as *"the audit's most significant negative finding"* | Both exist **at the audited commit**: `parser.py:528` duplicate-name, `:534` unknown-dependency. Only cycle detection is genuinely missing from `check`, and #323 already moved it to graph-build time, ahead of the scheduler. 1 of 4 missing, not 4 of 4 |
| 22, 24 | No disassembler; "a `disasm` command was not found" | The command is **`nodus dis`** — a full disassembler with source positions |
| 22 | No bytecode version field or compatibility policy | `BYTECODE_VERSION = 4` at `compiler.py:68`; `COMPATIBILITY_MODEL.md`, `BYTECODE_REFERENCE.md` |
| 10 | No idempotency keys or exactly-once machinery | `@exactly_once` + `effect_action_id`/`effect_resolve`, present at the audited commit. The audit's *conclusion* stands — it is not a distributed guarantee, which the code's own comment states — but the fact is wrong |
| 04 | "Forty-three opcodes" | **49.** The list omits EQ/NE/LT/GT/LE/GE, all emitted at `compiler.py:967–972`. Conclusion unaffected |
| 13 | goal ≡ workflow except for event names | False, and materially so — see below |

### Missed

**The `goal`/`workflow` divergence — the single most consequential finding, and
the audit reported its opposite.** `run_task_graph` branches on `execution_kind`
at `task_graph.py:1101` for **retry scheduling**: a `workflow` defers
(`retry_scheduled`, run ends, a sweeper must resume it) while a `goal` retries
in-process. Same source, same step, same options, one `nodus run` → workflow **1
attempt**, goal **3 attempts**. The result maps also differ in key set.

Two issues came out of it, and they share a root:

- **#392** — step-level `retries` are honoured only by `nodus workflow-run`; the
  embedding API returns `ok: True` after one attempt with the retry dropped. That
  is the path `nodus-mcp-server` uses, and it is the same success-shaped-failure
  signature as #376.
- **#393** — unify the retry path. **Decision taken: unify**, rather than
  document the difference.

Both **fixed 2026-08-16**. The `execution_kind` branch is gone; the retry
decision now reads whether a sweeper is registered to resume a deferred run,
which is the only thing that ever made deferral correct. This is the audit
series' best yield so far — a structural claim the auditor read correctly out of
the code, whose behavioural consequence none of the three predicted.

`CLAUDE.md` asserted the audit's error as fact — *"Runtime treats them
identically; convention is semantic"* — which is what a contributor or agent
reads before writing host wrappers. Corrected.

### Reframed rather than fixed

**§00/§06: "for building agentic systems does not hold — there is zero model
invocation in the core."** Factually correct, and **not a defect.** The absence
of a model is what makes the semantic boundary unblurrable: because the runtime
cannot perform inference, every semantic decision *must* cross a typed boundary
to a host handler. The audit itself identifies this as the cleanest architectural
argument in Nodus's favour (§05) and then scores it as a failed claim, because it
is testing the tagline rather than the design.

The resolution is positioning, not code: Nodus is **an ecosystem for building
agentic hosts**, not a framework for building agents. Hosting is the verb. See
the open decision below.

---

## Audit 02 — "Nodus Language Architecture Audit — In Light of Modern Agent Systems"

| | |
|---|---|
| **Source** | `C:\codev\Codex research\NODUS_LANGUAGE_ARCHITECTURE_AUDIT.md` |
| **Type** | Adversarial architecture audit, comparative baseline `openai/codex@9afb96fa` |
| **Audited at** | commit `3376702`, v4.1.1 — **the same commit as Audit 01** |
| **Verified at** | commit `75221c7`, 2026-08-15 |
| **Hypothesis under test** | identical to Audit 01 |

Materially more rigorous than Audit 01: line-level citations throughout, explicit
`[Observed]` / `[Inferred]` / `[Unknown]` labels, and 23 numbered findings. Its
verdict — *"capability-gated guest language for host-supervised workflow
execution"* — agrees with Audit 01's on the substance.

### Confirmed, and filed

| F | Finding | Verification | Issue |
|---|---|---|---|
| **F6** | `action agent` blocks the scheduler; concurrent agent steps serialise | Measured: two 1.0s agent calls in independent steps took **2.73s**, handler overlap **−0.01s** | **#398** |
| **F8** | Resume re-executes the module source | Confirmed — and worse than stated, see below | **#399** |
| **F14** | `nodus graph <file>` executes the file | `fs.write` probe fired while the command reported "No graph plan produced" | **#400** |
| **F11** | Static analysis never enters a workflow body | Confirmed, and wider — `nodus check` reports no undefined symbol in ordinary code either | **#401** |
| **F17** | `waiting_senders` is dead code; no backpressure | One grep hit, the declaration; `send` on a full channel raises | **#402** |
| F13 | Cycles detected at run time, not parse time | Already filed from Audit 01 | #396 |
| F16 | No cancellation, no compensation | Already filed from Audit 01 | #395 |
| F19 | Embedding isolation is per-script, not per-orchestration; process-globals shared | Independently corroborates the root cause behind #376 | #390 |
| F12 | Parse-time dependency-name validation is the best argument for the language | **Independently confirms the correction to Audit 01 §23** | — |
| F5 | Zero model integration, *and this is correct* | 0 grep hits; and note this audit calls the restraint a design virtue rather than a failed claim | D1 |
| F10 | Persistence engineering is genuinely careful | `_atomic_write_json` + dir `fsync` confirmed | — |

### Wrong

| F | Claim | Reality |
|---|---|---|
| **F3** | *"`goal` is `workflow` with a different marker string… same execution path"* | The same error Audit 01 made at §13. `task_graph.py:1101` branches on `execution_kind` for retry: workflow **1 attempt**, goal **3**. See #393. **Wrong when made; true since the #393 fix on 2026-08-16** — the verdict stands as a record of what held at commit `3376702`, and the finding is why the branch was found and removed |
| **F9** | *"Dependency ordering… none is bypassable from Nodus code. This is the project's strongest and most defensible claim."* | Ordering **was** bypassable — `build["steps"][1]["fn"](nil)` ran a step whose dependency never ran (#394). Audit 01 got this right at §18. **Wrong when made; true since the #394 fix** — the claim the audit asserted without checking is now the one the runtime makes, enforced at every closure-entry site and pinned by `tests/test_step_entry_guard.py`. Worth keeping as a record that a *correct-sounding* claim was, at the time, unverified |
| **F2** | *"The full 39-opcode set"* | **49.** Audit 01 said 43. Two auditors, same commit, two different undercounts |

### Beyond F8 — what chasing it found

F8 says resume re-executes the module source. Verified, and it produces a failure
the audit did not reach:

**Cross-process resume fails for any script that uses the `run_workflow` return
value** — which is how every guide example is written. Suppression during rebuild
makes `run_workflow` return nil, the script's next line indexes nil and raises, a
bare `except Exception: return None` swallows it, and the caller reports
`Unknown graph` for a run that `nodus workflow runs` lists as `waiting`. Discard
the result and the identical workflow resumes correctly.

**And every failed attempt performs the module's side effects.** Suppression
covers `run_workflow`, `run_goal` and `print` — nothing else. Five resumes, all
returning `ok: false`, produced five filesystem writes. Filed as **#399**.

---

## Audit 03 — "Nodus Architecture Audit Hermes"

| | |
|---|---|
| **Source** | `C:\codev\Hermes research\Nodus Architecture Audit Hermes.md` |
| **Type** | Adversarial architecture audit; **also audits 8 capability satellites** (~7,050 LOC), which the first two did not |
| **Audited at** | commit `3376702` — **the same commit again** |
| **Verified at** | commit `2e96776`, 2026-08-15 |
| **Method stated** | *"keyword set → AST → opcode set → lowering → runtime enforcement. Where the claim and the code disagree, the code wins."* |

Verdict: *"two-thirds confirmed and one-third misdescribed"* — agrees with 01 and
02 on substance. Proposes the tagline **"for orchestrating agentic systems."**

### The finding four readers each got wrong differently — and the record correction

**Audit 03 §16** flagged, honestly, that it could not tell from reading whether a
waiting step re-executes on resume or its dependents proceed with `nil`, and asked
for a test:

> *"I could not convince myself from reading alone… If dependents can observe nil
> from a waiting step, that's a correctness bug in the durability story."*

Dependents **do** observe `nil` — and it is **the design**, not a bug. The resumed
value reaches later steps through `workflow_resume_payload()`, a separate channel
from the dependency edge, documented in
`docs/guide/real-world-integration.md`. Verified end-to-end against unmodified
source: `steps: {'gate': None, 'finish': 'finish_saw=alice'}`.

**Scorecard for this one area, across four independent readers:**

| Reader | Claim | Verdict |
|---|---|---|
| Audit 01 §16 | *"the waiting step's body runs again from the top"* | **wrong** — it does not re-execute |
| Audit 02 F7 | *"On resume the step body re-executes from the top"* | **wrong** — same error |
| Audit 03 §16 | *"dependents observing nil ⇒ correctness bug"* | **wrong** — that is the design |
| This ledger, first pass | filed **#404 (critical)**, called it release-blocking | **wrong** — my error |

My verification reproduced a symptom by reading the *dependency value* rather than
the payload channel, and never exercised the documented path — the P4 error
described three sections below, committed while writing the section that describes
it. The "fix" I wrote broke 7 existing tests, which is what settled it; those tests
encode the correct design. #404 is closed as invalid and the source is unmodified.

**There is no code defect here, and the strike rate is still the finding.** Four
independent readers, four different wrong conclusions about the same twenty lines.
Nothing in the runtime distinguishes the two channels at use time: a dependent that
reads a waited step's value gets `nil` silently — no error, no diagnostic, no
event. `tests/test_workflow_wait_resume.py` now pins the contract in executable
form, including the mistake case.

**Method note for the next audit.** An explicitly-flagged uncertainty is still
worth more than a confident claim — Audit 03 was right to doubt. But "reproduce
the symptom" is not verification. The test has to exercise the **documented,
supported path**, not the path that produces the surprising output.

### Confirmed

| § | Finding | Verification | Issue |
|---|---|---|---|
| Final | `_invoke_host_function` is a single unbypassable, **ungoverned** chokepoint | 8 lines at `embedding.py:878`; no policy check; `register_function` takes no permission metadata; `allow_subprocess/network/env` all default `True` | **#405** |
| §6 | No agentic machinery in the core | Third independent confirmation | D1 |
| F1 | Two orchestration engines — *"two engines is not a position you can defend"* | **Misattributed — see below.** The audit was reading the standalone `C:\dev
odus-workflow` package, not the in-tree module | **#483** |
| §19 | `register_function` has no permission metadata | Confirmed at `embedding.py:384` | #405 |

#### F1 re-verified at 5.0.4 — right conclusion, wrong artifact

The row above was the one confirmed finding in this audit with no issue attached,
and re-checking it during the 2026-08-18 corpus sweep showed why: **the literal
claim is wrong, and was wrong when written.**

There is one execution engine. `nodus_lang_workflow/runner.py` imports and calls
`run_task_graph` (`:17`, `:782`, `:929`), so it is a durability layer around the
core engine rather than a competing one. And the core *does* import it —
`cli.py:55`, `services/server.py:53`, `tooling/runner.py:35`, `vm/vm.py:1220` —
directly contradicting *"nothing in the core imports nodus_workflow."*

What the audit was reading was the **standalone `C:\dev
odus-workflow` package.**
Its LOC figure — 682 — matches that tree exactly, and `FlowExecutor`, `FlowRun` and
`WorkflowWaitSignal` are all there and appear nowhere in `src/nodus_lang_workflow/`.
So the claim was true of a different artifact, and true by design: the in-tree
module was renamed away from that name in NAME-COL-001 precisely so the two would
not collide.

**The conclusion survives its own evidence.** *"A language whose flagship
abstraction has a competing implementation in its own ecosystem cannot be explained
to users"* still holds — the competitor is a PyPI listing rather than a fork in the
tree. `pip install nodus-workflow` returned a package that cannot run a `.nd`
workflow, has no `nodus-lang` dependency, and shares no code with the engine.
Filed as **#483**.

**Corrected 2026-08-26, and the correction matters to the fix.** An earlier
revision of this paragraph — and #483 itself — attributed the phrase *"…for Nodus
AI systems"* to the package's published **summary**. It is not there. The
summary is *"Declarative DAG workflows with WAIT/RESUME, priority scheduling, and
distributed rehydration"*, full stop; the *"for Nodus AI systems"* clause is in
the **README**, which is the PyPI long description. Verified against the live
index. The distinction is the whole argument for renaming rather than rewording:
the metadata a reader would have to open was never what misled anyone.

**Resolved 2026-08-26.** The package is **`nodus-flow`** as of 0.2.0. The old
name is kept as a deprecation alias that depends on it, warns once on import, and
whose project page's first line says it is not the engine behind the `workflow`
keyword. The general rule is now `COMPANION_LIBRARY_CONTRACT.md` §8b: a
first-party distribution may not take the name of a language construct it does
not implement. **F1's recommendation is therefore satisfied** — by the rename,
not by the misattribution it argued from.

This is a fourth instance of the pattern this ledger already records — *claims about
what the code **is**, read directly, held every time; claims about what it **does**,
inferred, failed every time.* F1 is a third kind: a claim about **which file you are
looking at**, which no amount of careful reading of that file can correct. The two
packages differ by one path segment.

### Wrong

| § | Claim | Reality |
|---|---|---|
| **§8** | *"`nodus graph` renders the DAG from source… inspectable without executing anything. This is real, and it's the one thing graph APIs structurally cannot match"* | **It executes the file** — #400, proved with an `fs.write` probe. This is Hermes's *first* argument for owning a compiler, and it rests on a false premise |
| §23 | *"`after` naming a nonexistent step ❌"* | Caught at `parser.py:537`. **Second audit to miss this**; Audit 02 F12 found it and called it the best argument for the language |
| §23 | *"Undefined symbols ✅ symbol_table.py + BUILTIN_NAMES"* | `nodus check` reports none — #401 |
| Final | *"'Run A before B' becomes unviolatable"* | Bypassable — #394. **Second audit to get this wrong**; Audit 01 §18 got it right |
| Final | *"Zero of **48** opcodes"* | **49.** Third audit, third different count |

---

## What the three audits together are worth

Three independent auditors, **the same commit** (`3376702`), the same hypothesis.
Three samples is enough to say something the individual audits cannot.

### Convergence is not corroboration — but it depends on the *kind* of claim

| Claim | 01 | 02 | 03 | Truth |
|---|---|---|---|---|
| Opcode count | 43 | 39 | 48 | **49** |
| `goal` ≡ `workflow` | §13 ✓ | F3 ✓ | — | Diverged on retry at audit time — #393; unified 2026-08-16 |
| Waiting step re-executes on resume | §16 ✓ | F7 ✓ | *flagged unverified* | **False** — #404 |
| Host-function chokepoint is single and ungoverned | §19 ✓ | F21 ✓ | Final ✓ | **True** — #405 |
| No model in the core | ✓ | ✓ | ✓ | **True** |

The split is clean, and it is not "convergence is unreliable":

- **Claims about what the code *is*, read directly** — the chokepoint exists, no
  model exists, `register_function` has no permission metadata, `waiting_senders`
  is unused — **held every time, including unanimously.**
- **Claims about what the code *does*, inferred from what it is** — `goal` ≡
  `workflow`, the waiting step re-executes, ordering is unbypassable, agent calls
  overlap — **failed every time they were asserted, in all three audits.**
- **Counts and inventories** — all three wrong, all three different, none matching
  the docs (which said 47 at that commit: the #366 bug, since fixed and now
  gate-enforced).

So: trust a convergent *structural* claim. Test every *behavioural* one, however
many auditors agree. And never take a count on trust — generate it.

### Where they disagreed, the disagreement marked a real defect — every time

| Question | 01 | 02 | 03 | Truth |
|---|---|---|---|---|
| Is step ordering bypassable? | **yes** | no | no | 01 — #394 |
| Do concurrent agent calls overlap? | yes | **no** | — | 02 — #398 |
| Does a waiting step re-execute? | yes | yes | **unsure** | 03 — #404 |

Three for three. None of the errors was careless: each auditor read real code
correctly and drew the natural inference from it.

### The best single finding came from an auditor saying "I don't know"

Audit 03 §16 flagged the waiting-step question as unverifiable by reading and
asked for a test. That produced **#404**, the most severe defect in the series —
a `critical` correctness bug in the durability feature, silently returning
`ok: true`. The two audits that were *confident* about the same question were both
wrong.

An explicitly-flagged uncertainty is worth more than a confident finding, because
it is already pointing at the exact experiment to run. When reading a future
audit, **sort the unverified flags to the top.**

## Patterns across the series

*Status after three audits. P1 partly refuted, P2/P3/P4 confirmed, P5 added.*

**P1 — Negative findings cluster on "searched the expected location."** All five
factual errors in Audit 01 are the same shape: validation was sought in the
analyzer and lowering but lives in the parser; the disassembler was sought as
`disasm` and is `dis`; idempotency was sought in the graph engine and lives in a
compiler lowering; the version field was sought in a bytecode header and lives in
the compiler. No error came from misreading code that was found — every one came
from not finding code that exists.

P1 is not only an auditor's problem. **#336 asserted a `SPAWN` opcode that does
not exist** — written by us, about our own instruction set, and it sat there
through the opcode-freeze work of #366. The audit was right and our tracker was
wrong. Treat P1 as a property of the codebase's discoverability, not of any
particular reader's care.

The method that settles these is not grep. For §04 it was *compile a program
using every construct and read the emitted opcodes*; for §13 it was *run the same
source as a `goal` and as a `workflow` and compare*; for §18 it was *call the step
closure and see whether the dependency ran*. Each took a few minutes and each
produced an answer a search could not.

**Audit 02 largely refutes P1 as an auditor property.** It cited line numbers
throughout, found the parse-time validation Audit 01 missed (F12), and made only
one location error — the opcode count, which Audit 01 also got wrong, differently.
Its errors are a different shape: **reading a capability's existence as its
reachability** (F9, F3, and Audit 01's §06 all have this form). `agent_call_async`
exists but `action agent` cannot reach it; `ready_tasks()` gates dispatch but the
step closure is reachable around it; `goal` and `workflow` share a lowering
function but not an execution path. So keep P1 as a statement about *the codebase
being hard to search*, and read the newer failure mode as P4.

**P2 — The missing artifact behind P1: nothing states where a guarantee is
enforced.** An auditor asking "is ordering an invariant?" or "is there a version
field?" has to reconstruct the answer from the source every time, and a
reconstruction can miss a file. `EXECUTION_INVARIANTS.md` is the natural home and
does not currently carry this. The shape that would have prevented four of the
five errors:

| Guarantee | Enforced at | Bypassable? | Test |
|---|---|---|---|
| filesystem confinement | `vm.py:_ensure_path_allowed` (after `realpath`) | no route from guest code | … |
| step ordering | `task_graph.ready_tasks()` | **yes** — via the lowered map (#394) | … |
| duplicate step names | `parser.py:528` | no | … |

This is worth building *before* the next audit lands, so subsequent audits check
it rather than re-derive it — and so a claim of the form "Nodus has no X" is
cheap to settle.

**P3 — Closed issues are not proof.** Four closed issues appeared to cover
findings that verification suggested were still live. Three were genuinely fixed
(#323, #240, #109); **#226 was fixed on one entry point out of five** and its
closing comment overstated the scope ("used by `nodus run`" — it is
`workflow-run`). Same shape as #106 earlier this cycle: closed while half-broken.
When an audit contradicts a closed issue, re-test before trusting either.

Audit 02 supplies a fourth instance from a different direction: **#294 added
`agent_call_async` and the capability is real, but `action agent` — the documented
way to call an agent — never reaches it** (#398). A feature can be delivered,
tested, and closed on a path nobody uses. The generalisation across #226, #294 and
#106 is the same: *closing an issue on one entry point is not closing the issue.*

**P4 — Existence read as reachability.** The dominant error in Audit 02, and one
of Audit 01's two: a mechanism is found in the source and assumed to be on the
path that matters. `agent_call_async` exists → "concurrent agent calls overlap"
(false: `action agent` calls the sync builtin, and the async one falls back to sync
in graph contexts anyway). `ready_tasks()` gates dispatch → "ordering is not
bypassable" (false: the step closure is reachable through the lowered map).
`workflow` and `goal` share `_lower_flow_ast` → "identical execution path" (false:
`run_task_graph` branches on `execution_kind`).

This is a harder error to avoid than P1, because the code that was read was read
correctly. The only reliable defence is to **exercise the documented path**, not
the mechanism — call `action agent` from a workflow step and time it; call
`run_workflow` and `run_goal` on the same source and compare. Every P4 error in
both audits fell in under five minutes to a test of the user-facing path.

**P4 has a mirror, and we made it ourselves.** Fixing #398 on 2026-08-16: Audit
02 was *right* that agent calls serialised, and wrong about why. It read
`agent_call_async`'s docstring caveat — *"falls back to sync in graph
contexts"* — as proof the async path was **unreachable** from a workflow step,
and prescribed a large fix on that basis: dispatch agent steps onto the
worker-thread path, or make step bodies yieldable. Measured, a step body **is** a
scheduler coroutine (`spawn_task` → `Coroutine(task.function)` →
`scheduler.spawn`), so calling `agent_call_async` inside a step already overlapped
by a full second. The fix was one line of wiring.

**Existence read as reachability, and a caveat read as unreachability, are the
same error with the sign flipped.** Both are claims about behaviour taken from
source without running it, and both cost a wrong remedy. The parenthetical in the
paragraph above — *"and the async one falls back to sync in graph contexts
anyway"* — is itself an instance: this ledger repeated the claim while cataloguing
the error it exemplifies. It stood for a day, in the issue and in `TECH_DEBT.md`,
until the fix was attempted. The defence is unchanged and applies to us: **time
the documented path.**

It also predicts where to look next: any capability whose issue was closed on one
entry point (P3) is a candidate to be unreachable from the documented one (P4).

Audit 03 confirms P4 twice more — *"`nodus graph` renders the DAG from source…
inspectable without executing anything"* (it executes: #400) and *"'Run A before
B' becomes unviolatable"* (it doesn't: #394). **P4 is now the dominant error mode
across the series**, and the first argument in Hermes §8 for owning a compiler
rests on one of these.

**P5 — The tests that would catch this class of defect assert the wrong thing.**
Every wait/resume test in the suite has a downstream step that returns a constant:

```nodus
step gate   { return workflow_wait("approval.granted", "req-42", {kind: "approval"}) }
step finish after gate { return "done" }
```

The suite covers the state transition, the persistence, the claim/lease, the
deadline sweeper and replay — and never asserts what a dependent *receives*. So
#404 was untestable-by-existing-coverage, not merely untested.

The same shape as #226 (fixed on one entry point, tested on that one) and as the
repo's own long-running "a check that cannot fail" theme. The generalisation:
**a feature's tests must exercise the reason the feature exists**, not the
mechanism it uses. Wait/resume exists so a value arrives from outside; no test
asserted a value arriving.

This is the pattern most worth acting on, because unlike P1–P4 it is not about how
outsiders read the code — it is about coverage we own.

---

## Open decisions

> **Both are settled** (checked 2026-12-03): D1 was decided 2026-08-26 (#474, below).
> D2's #409 is closed, and its Part A, `goal … over …`, shipped in 5.0.0 and is
> Experimental in `LANGUAGE_STABILITY_INDEX.md`. The heading is kept so links to it work.

### D1 — Positioning: "agentic host ecosystem", not "for building agentic systems"

The tagline claim the audit rejects is a wording problem, not a capability gap.
Candidate framing: *an ecosystem for building agentic hosts* — the runtime
supplies durable, inspectable, capability-jailed orchestration and a clean
handoff to externally-supplied semantic actors; the model loop belongs to the
host.

**DECIDED 2026-08-26 (#474). The clause is "for building agentic hosts".**

Full line: *"An orchestration DSL and embedded runtime for building agentic
hosts."* Applied to `pyproject.toml` (the PyPI summary), `llms.txt`,
`llms-full.txt` and `README.md`.

The deferral condition was met — the series converged rather than producing new
positioning objections — and the decision rests on the separation the evidence
review drew: *a substrate should own orchestration, durability, isolation,
idempotency and scheduling* is the claim six corpora support and none
contradicts, and it is a claim about **hosts**. The model loop belongs to the
host, and the absence of a model in the core is what makes that boundary
unblurrable.

**Two things found while applying it, both worth more than the wording.**

A partial sweep had already run: `pyproject.toml`, `llms.txt` and `README.md`
said *"hosting agentic systems"* while **`llms-full.txt` still said "building
agentic systems"**. One file out of four, and it is the file that was not
scanned by `nodus_gate` until 2026-08-26 (#483). A positioning claim that is
spread across four files and checked in none of them will drift again, so
`tests/closed_issues/issue_474.py` now pins the four together.

And **"32-package companion ecosystem" was wrong in seven places** — the live
count is 35. Same class as the version strings this project already refuses to
carry in prose: a hand-maintained number nothing checks.

**Still open, and out of scope here: the wiki.** It contains no positioning
clause, so it needed nothing for this decision — but `Home.md` and `Roadmap.md`
both still name a release from the v4 line as the stable one, four minors and a
major behind what ships, and repeat the 32-package count. That is a wiki-wide version sweep, not
a wording change, and a partial update would be worse than none.
*(Since done: as of 2026-12-03 both pages name v6.1.0, wiki commit `aa1c6a6`.)*

### D2 — `goal` after unification — proposed as #409

#393 landed 2026-08-16, so `goal` and `workflow` are now the same construct with
two spellings — the event prefix and the entry-point names are all that differ.
**Proposed direction: make `goal` a stopping condition** — a declared predicate
plus a budget, which the runtime loops on. That is also the answer to Audit 02's
F22 (*"the plan→act→verify→replan loop is inexpressible… the defining control
structure of agentic systems cannot be written in the orchestration language for
agentic systems"*) and to Audit 01 §13 (*"no representation of an objective, no
predicate over world state, no success criterion"*).

It does not weaken the acyclicity invariant: a goal loop re-runs the DAG rather
than being a cycle in it, so `_detect_cycle_task_ids` is untouched.

#409 carries the proposal, together with the larger thesis it exposed — that all
three audits circle without naming: the language is *incidental* to the
orchestration (Audit 03's word), joined to it "by a MapLit and a convention", and
the test is Audit 01 §04's demolition — *hand `run_task_graph` a list of
`TaskNode`s built from Python callables and the orchestration is unchanged*. The
measure of success is that this stops being true.

---

## Audit 04: Codex repository audit, 2026-12-30

| | |
|---|---|
| **Source** | [`docs/audits/Codex audit/`](<../audits/Codex audit/EXECUTIVE_SUMMARY.md>), kept as delivered. Its copy of the 6.7.0 source (`artifacts/disposable/`) is not committed |
| **Type** | Read-only inspection with bounded experiments |
| **Audited at** | commit `6bcedc6`, v6.7.0 |
| **Verified at** | commit `6bcedc6`, 2026-12-31 (TD09, TD16); commit `550ac4a`, 2027-01-01 (the rest) |

Its debt register has sixteen entries. Most describe limits it calls intentional or
structural, and for most that is right: the question was whether the limit is real,
whether the docs say so, and whether a defect sits next to it.

| Finding | Verdict | What settled it |
|---|---|---|
| **TD09**: cache writers share one temp file per entry, and `deps.json` is written in place | **Confirmed, and worse than stated** | It offered this as a risk it could not reproduce consistently. Measured on Windows with no cache yet, 12 of 36 `nodus run` processes and 41 of 60 threaded runs failed. #1205, #1206; fixed in PR #1208 |
| **TD01**: annotations are not enforced when a program runs | **True, and the documented design** | `f(x: int)` given a string returned it. `LANGUAGE_SPEC.md` and the types guide §9.1 both say annotations are static-only |
| **TD02**: a bare `VM` is permissive, `NodusRuntime` is not | **True, and deliberate** | Read off both: the three capability flags are on for a bare VM and off for `new_vm()`, and only the second has a path jail. The embedding guide and the durable guide §7.1 warn against a bare VM |
| **TD03**: a timed-out agent handler keeps running | **True, and documented** | A handler timed out at 100 ms, was counted as abandoned, and still finished its effect afterwards. `agent-host-boundary.md` says so |
| **TD04**: a crash repeats the work after the last checkpoint | **True, and the stated contract** | At-least-once between checkpoints, in `durable.py` and the durable guide. `tests/test_durable_spawn.py` kills a real process to pin it |
| **TD05**: `@exactly_once` is narrower than its name | **True, and documented** | Two `nodus run`s of one program each ran the body. `ai-primitives.md` states the single-run scope and how to widen it. One correction: the "compiler scope warning" it cites is a source comment, not something a user sees |
| **TD06**: a continuation covers a subset of live state | **True; the guide was missing a case** | The refusals are listed in the durable guide §8. That editing the program ends a saved run's ability to resume under it was not. Added |
| **TD07**: persistent control data is trusted executable state | **True; and the floor that guards it from a guest had a security defect** | Another spelling of `.nodus/`, a moved store and a subprocess redirect each got past the floor, and a forged cache entry ran a host command on the next `nodus run`. GHSA-jcm2-32jj-vqcq; fixed in 6.8.0 (PR #1227) |
| **TD08**: a rebuild can see changed context | **Confirmed, and a defect** | An import edited while a run was parked changed the run's result with no `source_drift` and no warning. #1217 |
| **TD10**: compiler edits within one version keep old bytecode | **Confirmed**, for source checkouts only | A patched compiler had no effect until `nodus cache clear`. #1218 |
| **TD11**: green self-host parity can hide skipped inputs | **Possible by design, not happening** | The harness exits 0 on unsupported files, but prints the counts. CI on 2027-01-01: 94 identical, 1 refused with the same error, 0 unsupported, 6 refused by the module loader before either compiler, 0 disagreements |
| **TD12**: two execution engines must agree | **True as an obligation; no difference found** | Nine programs over errors, positions, step and depth limits, coroutines and a denied call gave the same result on both. CI's `compiled` job runs the whole suite on the second engine |
| **TD13**: shared memory and output need an owner | **True as an obligation; owners hold** | `MemoryStore`'s whole-store copy does fail under a concurrent writer when called directly. Its only caller is a session snapshot, which takes the session's lock: snapshots requested during a run waited for it |
| **TD14**: a gate can test the source, not the wheel | **True historically, and guarded** | The release probes refuse to run against a source tree (`--require-installed`), and CI runs them that way from outside the checkout |
| **TD15**: scaffolds can be mistaken for published packages | **True; one page invited it** | `packages/README.md` called libraries that are published "proposed". Corrected. Their names were separated in #1154 |
| **TD16**: `durable.py` says clock continuity and sweeps are not present | **Confirmed** | The docstring predated the code. Corrected in PR #1208 |

---

## How to add an audit

1. Record source, audited commit, and verification commit.
2. Verify each finding by execution or a code reference — **not by agreement.**
   A finding that reads plausibly and cites a real file can still be wrong.
3. Give every finding a verdict. Withdraw your own verification errors in place;
   there is one in Audit 01 (a cycle result read as a bare string is in fact a
   structured `error` value with `kind`/`message`).
4. File issues for confirmed findings; record reframings and decisions here.
5. Add to **Patterns** only what two audits support, or mark it as awaiting
   confirmation, as P1–P3 are.
