---
description: "The recurring Nodus bug shape: a correct check on one path with a sibling path that bypasses it. Instance table and worked examples; read before fixing a defect of this shape."
---

# The recurring bug shape

> Moved out of the root `CLAUDE.md` on 2026-11-05 so it loads on demand. "This file" in the text
> below may mean the root file as it was. A section it names may now be in another file:
> release rules in `.claude/commands/release-sequence.md`, the bug shape in
> `.claude/commands/recurring-bug-shape.md`, embedding in `.claude/commands/nodus-embedding.md`.

## The recurring bug shape — a check on one path, a sibling path that bypasses it

This codebase's most common defect is not a wrong check. It is a **correct check that only one
of several paths goes through**. It has surfaced **once per row of the table below**, from
v5.0.0 onward — count the rows rather than trusting a word here, which had gone stale by one,
and note that the range is deliberately open-ended for the same reason. That frequency is why
it gets its own section: when you find one, the next question is
always *"what else has this shape?"* — not *"is this fixed?"*

Instances, all confirmed by reading the code rather than inferred:

| # | The check | The path that skipped it |
|---|---|---|
| #392/#393 | retry-vs-defer decision | lived in an `inline_retries` wrapper argument passed by **1 of 5** callers |
| #405 | sandbox / authority | a **derived** VM built a fresh VM and shed the parent's limits |
| #405 | capability policy | consulted at `_invoke_host_function` but **not** `VM.call_builtin` — where `subprocess`/`http` live |
| #427 | formatter round-trip | `nodus fmt` corrupted files whose nodes it did not know |
| #353 | `--help` handling | a per-command guard, so every new subcommand shipped unguarded — recurred **four** times |
| #411 | `@exactly_once` / `@retry` envelope | lowerings called **shadowable** names; a program could replace its own envelope |
| #411 | workflow state | same defect via `workflow_state()` — found only by asking what else had the shape |
| #453 | auto-run-`main` suppression | read the AST; a **cached** module has none, so it ran `main()` twice from the second run on |
| #387 | call-depth cap | lived in wrappers; a directly constructed `VM()` had none |
| #424 | every timeout | all of them bound the **instruction stream**; a host agent handler is not in it |
| #185 / #390 | per-tenant memory, run ownership | module-scope globals, so every participant in a process shared them |
| #487 | which node declares a name | four sites enumerated declaration forms; three had never heard of `goal … over …` |
| #518 | workflow-state rewriting | `_StateRewriter` knew `=`, `x[i] =`, `x.f =` — and not `+=`, so it read `nil` |
| #521 | which program `run_source` runs | the `isfile` branch **and** the path+mtime bytecode cache, read **and** write |
| #473 | the capability policy | consulted for the **four sandbox groups only**; `tool_call`, `syscall`, `agent_call` and the whole memory store were invisible to it |
| #457 | module-memo identity | **three** memo-consult sites (`_build_metadata`, `_parse_module`, `_load_module`), each deciding for itself |
| #476 | a run's lifecycle | a run is **two stores** (`.nodus/graphs/` + the workflow store) and each was cleaned without the other — in **both** directions |
| #400 | does inspection execute | `nodus graph` **and** `graph show`, plus the bytecode cache underneath — the #521 shape again |
| #401 | does static analysis enter a step body | **two** walkers skipped it: the type analyzer and the LSP diagnostics engine |
| #394 | may this closure be entered | **four** doors, one of them outside `vm.py` — and then the bytecode cache, which dropped the mark and reopened it on run 2 |
| #584 | which graph is this request's | two copies of `_graph_metadata`; the one that had **not** learned to read the VM's own events leaned on a process-global fallback instead |
| #632 | stop the background work before the directory goes | **two** sweepers; #591 stopped the workflow one and left `_worker_sweeper_loop` running, so the symptom outlived its own fix |
| #480 | is this word a keyword | `each` matched by a bare literal in `parser.py`, so `lexer.ALL_KEYWORDS` — which editors, docs and `--consumers` all read — never named it |
| #657 | does `fmt` render this node | the completeness guard walks **node types**; `each` and `budget { limits }` are new **fields**, so every node had a case and `fmt` dropped them silently |
| #662 | what names are bound in a step body | the lowering binds `after` / `each` / `compensates` deps; the analyzer pushed the same scope and bound **none** — two answers to one question, drifted |
| #671 | where does this name live | `SymbolTable._resolve_upvalue_in` and `VM.store_name` disagreed, and **neither fix alone is reachable** — fixing the resolver makes the read correct and still loses the write; fixing the VM is dead code while the compiler emits `STORE_LOCAL_IDX`. Named once as `VM.binding_namespace` now |
| #691 | which chunk was this closure compiled against | the detached module VM wrapped caller closures in a `_ClosureProxy`; the in-VM cross-module frame (the path a **step body** always takes) wrapped nothing and checked nothing |
| #696 | the same question, for a closure going the **other way** | all three of #691's context sources record something a call is still *inside* of; a **returned** closure is called after the frame has popped, so all three are empty |
| #704 | which program is this cache entry for | #521 fixed the branch, the cache **read** and the cache **write** — and the key itself still answered by path + mtime, so an edit inside the platform's timestamp resolution was invisible to all three |
| #754 | how is a VM for this service confined | `RuntimeService.graph` passed the path settings to `run_source` by hand instead of using the shared guard — a second implementation that *structurally could not* learn a capability flag, since `run_source` builds its own VM and takes none |
| #167 | is this a valid extension name | the VM refused at construction and `NodusRuntime` did not refuse until its first `run_source` — the two agreed on the **answer** and disagreed on the **moment**, which is the same shape with a different disguise |
| #182 | where does the scheduler get time | `clock_fn` was injectable; the idle path called `time.sleep` directly. Half a seam, and the unsafe half — inject a clock and `run_loop()` **hangs** |
| #769 | which VM did this construct build | a test helper patched `VM.__init__` process-wide and returned the first VM **any** thread built |
| #770 | who stops the background work | two tests started a server and two sweepers and stopped none; #632's lesson, in two more places |
| #791 | is this flag one this command takes | `commands.py` declares every subcommand's flag set correctly and **nothing consulted it at dispatch**, so an unknown flag was dropped in silence — and the flag people type on `workflow cleanup` to avoid destroying state is `--dry-run`, which that command does not have. The fix needed **two** layers, because six commands take no flags and so never reached a parser at all, and `nodus test` parsed in a second module with its own copy of the names |
| #797 | does a user see this deprecation | the notice was correct, careful, named the exact command to type — and was a `DeprecationWarning` raised outside `__main__`, which Python's default filter **discards**. Not two places disagreeing: one place, and a filter downstream of it that threw the answer away |
| #609 | which command warns about an annotation that becomes an error | `nodus check` and the LSP both read `parser.unknown_type_names`; the **run** path threw the parser away — so the one command that will start *failing* at 6.0.0 was the one saying nothing |
| #778 | how long has this task run against its timeout | one question, **four** sites — two stamping `task_started_at`, two comparing against it — each reading `runtime_time_ms()` for itself, so #182's seam could not reach any of them |
| #822 | did this step write this state cell | `cell = v` went through `TrackedState.__setitem__`; `cell[i] = v` lowered to a **read** of the cell plus an in-place mutation, so the tracker never saw it — no conflict warning, no `merge:` policy, no fold-cell refusal. The *documented* spelling for updating one element was the unwatched one |
| #394 / #180 | may this function's body run outside its workflow (`guard_step_entry`) | stage 3's `restore_continuation` rebuilt frames from data, a **fifth door** into a function; the resume re-checks only the entry closure, so a deeper frame naming a step body would have run it. Caught before merge by `test_step_entry_guard`'s Frame-construction enumeration, not by reading the code |
| #173 (compile-to-Python) | is compilation on for this VM | `NodusRuntime(compile_functions=True)` and `nodus run --compile` set it on the top-level VM; a call into an imported module runs on a **child VM**, which read only `NODUS_COMPILE_FUNCTIONS`. Every benchmark and CI's `compiled` job used the variable, so the user-facing switches compiled nothing imported and nothing noticed. A second door: `run_closure` enters a function at `fn.addr`, past the `CALL` hook. Fixed by making `_pycompile` host state (`derive_child_vm`, the one place children inherit from) and compiling in `run_closure`; the tests run imports through the flag with the variable unset. Lesson: **a test harness that switches a feature on its own way does not test the user's way** |
| #964 | what does this constant expression evaluate to | the optimizer had its **own copy** of each operator (Python `==`, `/`, bool-to-int), which drifted from the VM's handlers while nothing ran it: `5i / 2i` folded to 2.5, `1i == true` to true, `true + 1i` to 2. Fixed by folding with the VM's handler on a scratch VM, so there is one answer. Its `FunctionInfo` rebuilds named their fields and dropped the three added later (`replace` now); `SETUP_TRY`'s second address was the operand nobody remapped |
| #1086 | is there a coroutine to suspend here (`sleep`, `recv`, `yield`) | each asked `current_coroutine is None`; the module loader's **auto-run of `main()`** enters through `run_closure`, whose temporary coroutine is not None, so all three yielded and failed with "Task yielded during graph execution" where an explicit `main()` call got each one's own message. Fixed by marking that coroutine `top_level` and asking one question, `VM.outside_coroutine()`. The first attempt ran it with **no** coroutine, and a `RETURN` then crashed in Python: the coroutine is also what ends a frame with no return address. A parity table (auto-run vs explicit `main()`, interpreted and compiled) caught both |
| #1098 | what tier is this surface | `nodus stability` printed its **own prose copy** of `LANGUAGE_STABILITY_INDEX.md`, written once and never moved: by 6.1.0 it called `break`/`continue` unimplemented (shipped 4.1.0) and coroutines experimental (graduated 4.0.5), while the index was right. The species is a document and a command answering one question, so no source scanner sees it. Fixed by making the command's summary data that names the index rows it covers, with a test that parses the index and compares tiers. The same test found `std:loop` missing from the index for nine releases |
| #1101 | does this `let` shadow, or write the outer binding | a function's block local gets a **frame slot**, so shadowing held there (#957); top-level code has no frame, its block locals were stored **by name beside the globals**, and `let x` in a top-level `if`/`for`/`while`, a `for` or `catch` variable, and destructuring all overwrote the global, in imported modules too. Fixed by giving a shadowing top-level block local its own storage name, decided once in `SymbolTable.define`, with every store routed through it (four sites emitted the raw name). Fixing it exposed a sibling: a closure resolved **past** the block local to the global, so the #416 capture error now fires for a shadow too. The self-hosted compiler is a second compiler; its parity fixture had no top-level shadow, so the test stayed green until one was added |
| #1117 | did spawned work fail | `NodusRuntime` read the scheduler's failure list as `spawned_errors`; the runner the CLI uses **never asked**, so `nodus run` printed the failure and exited 0 (the #675 shape again, one sentence over). The list was also **reset by every `run_loop()`**, so the embedded answer lost an earlier loop's failures. Fixed with `Scheduler.spawned_failures()`, cumulative, read by both doors; `run`, `profile` and `debug` exit 1 on it. `nodus test` was a third door (#1119): a case whose spawned coroutine failed passed. Fixed by attributing by difference, a case owns what failed while it ran, the rest is the file's. Two things the first cut missed: a case already failing must still claim the failure, and an async case's own body is a spawned coroutine too, so it must be claimed and not counted twice |
| #1106 | where does this import resolve | `resolve_import_path` answers it on a cold run; a **cached** run reused the resolution stored in the bytecode unit, and staleness asked only about **mtimes** of the importer and of the files already resolved to. A module added at a path that resolves first changes neither, so it was ignored until the importer was touched. Fixed by recording each import as written in `deps.json` and asking the resolver again on the cache path. Note: `deps.json` looked like it had a second writer (`tooling/diagnostics.py`), but that graph is in-memory only, for the LSP; a test aimed at it passed without the change and was dropped |
| #1110 | was this resume refused | the workflow runner answers a refusal by **returning** `{"ok": false}`; `tooling.runner` wrapped every answer in a success result, so the outer `ok` was true. The CLI had its **own** look inside (#920); the HTTP endpoints and embedders did not. Fixed by deciding it in the runner (`_runner_answer_result`) and having the CLI read only the outer `ok`. Fixing it found the fourth door, `resume_graph_in_vm`, wrapped the same way |
| #1108 | is this tool here | `std:tools` answers from Nodus's own tool registry (`execute`, `available`, `describe`); `has`, added later as a **copy of `std:tool.has`**, called `tool_has` and so asked the *other* registry. A module whose functions answer one question from two places. Fixed by asking through `describe`, so the answer has one source; the docs that said `std:tools` reaches host-registered tools were wrong for the same reason |
| #1107 | which spawned processes does this runtime own | `subprocess_spawn` recorded each on **its VM**; `reset()`/`shutdown()` drained `active_vm()` only, so every earlier run's VM -- and any `new_vm()` or sweep VM -- was a sibling the cleanup never reached. Fixed by making the answer the runtime's: `_build_vm`, the one place a runtime configures a VM, hands each VM the runtime's list. Holding it past the run needed pruning, or a never-reset runtime keeps a handle per process it ever spawned |
| #1109 | is this thrown value an error being re-raised | `THROW` asked only "string, primitive, or structured", and a caught error record is structured, so a re-throw became a new `thrown` error at the `throw` line. `try`/`finally` without `catch` is lowered to a catch-and-rethrow (#415), so it went through the same door unnoticed. Fixed by marking the record where the catch creates it and having `THROW` rebuild that error from the record's fields |
| #1111 | which retry policy is this name | the bridge called nodus-retry's `resolve_retry_policy`, which answers a **different** question (policy for an execution type, keyword-only), so every name crashed. The names live in nodus-retry as constants; fixed by reading them from the package rather than restating them here. A test against a stand-in module runs on CI, which has no nodus-retry |
| #1112 | is there a coroutine to suspend here (again) | #1086 fixed the auto-run `main()` door with `as_top_level`; three more doors reach `run_closure` from top-level code -- a module call (child VM), a closure proxy, and the foreign-closure fallback for a callback nested in a container -- and none passed it. Fixed with `VM.run_closure_for(asker, ...)`, which asks the *asking* VM, and a source check naming all three |
| GHSA-6qxw-vwfr-mxqv | is this import path inside the project root | `resolve_import_path` asked only for paths beginning with `.`; the project-relative and absolute branches joined and normalised the path without asking, and the `.nodus/modules` fallback joined it again. Fixed by asking once, after normalisation, for every non-`std:` non-package form (`_is_within`). The test iterates the path *forms*, not the branches, in CLI and embedded mode |
| #1142 | how does a CLI command reach the server | `snapshot`, `snapshots`, `restore` and `worker` each opened their own connection through `_json_post`/`_json_get`, so a refused connection escaped as a traceback; #1141 had just given the memory/tool/agent commands a helper (`_server_call`) that answers that in one line. Fixed by routing every client through it and deleting the old pair; a source test counts `HTTPConnection(` in `cli.py` (one, inside the helper). The worker also never flushed its id line, so a piped reader saw nothing |
| #1167 | what is this syscall payload | the `syscall` builtin and `call_syscall` each answered it with `isinstance(payload, dict)`, so a record (`{key: "a"}`) was emptied to `{}` twice and the syscall reported a missing field; the tool path already asked `schema_contract.as_dict`. Fixed by deleting the builtin's check and asking `as_dict` once in `call_syscall`, which refuses anything else by name. A source test asserts the builtin no longer inspects the payload |
| GHSA-jcm2-32jj-vqcq | is this write into the runtime's own state | `is_inside_run_state` compared path **text**, so each other spelling of `.nodus/` was a path around it, and its list of roots omitted the SQLite file and the snapshot directory. A subprocess `stdout` redirect was a second door: a file write that reached the path jail and neither the floor nor the policy. Fixed by resolving the path and then asking the filesystem for identity, by stores registering where they keep state, and by sending redirects through `check_capability`. Lesson: **a deny-list on a path must compare the file, not the string** |
| #1164 | may this guest see this host tool | 6.3.0 taught `tool_invoke` to refuse a host tool under a withheld `tool` group; `tool_list`, `tool_lookup`, `tool_has`, `tool_unregister` and `tool_register`'s conflict each read the registry themselves and kept describing it. Fixed with `tool_module._hidden_from_guest`, asked by all six verbs; a source test splits `register()` into its verbs and requires each to ask, so a seventh verb that reads the registry directly fails |
| #1179 | does running this program bind its imports | the workflow rebuild in `vm.py` had stopped running `ModuleLoader.compile_only` output because it is import-blind; the DAP `launch` still compiled with it and ran the bytecode on a reset VM, so every program with an import failed with `Undefined variable` (and nodus-jupyter's kernel did the same, nodus-jupyter#7). Fixed by loading through `load_module_from_source`, as `nodus run`/`nodus debug` do. A source test (`CompileOnlyCallersTests`) names every `compile_only` caller with the reason it is safe, so a new one fails. Sibling found on the way: `nodus debug`'s entry stop paused inside the first import; it now asks the loader's `running_import` (#1021) |
| #1190 | who is told that this coroutine settled | the graph runner handed its callbacks to the **loop**, and one scheduler serves every loop in a program: a nested `run_graph`, the program's `run_loop()`, a top-level `wait`. So an outer step that settled while an inner loop was driving reported to the wrong graph, or to nobody, and a coroutine that was nobody's step stopped the run. Fixed by putting the graph on the step's coroutine (`Coroutine.graph`) and asking once, in `Scheduler._settled`. It stayed invisible because a run with an unfinished step was reported as a success; that is an error now |
| #1191 | which VM and which code does this coroutine, or this closure, run in | #691/#696/#783 again, at three more doors. `spawn()` recorded both and the graph runner, which starts a step's coroutine itself, recorded **neither**, so no imported workflow ran. `tool.register` recorded the **root** VM's code as every handler's. And three places took the *calling* VM to own any closure that was not theirs. Fixed with one `adopt_coroutine`, the handler's origin asked of the VM registering it, and ownership (`_caller_origin`) wherever "the caller" was assumed. Found by updating an example project: every test here declared its workflow in the entry file |
| GHSA-v7q6-mggc-hf2m | whose output is this | `capture_output` answered it per **run**, by replacing `sys.stdout`, which is per **process**: right for every caller that runs one program at a time, so every test. `nodus serve`'s built-in server and a threaded host run several, and got each other's. The #185/#390 shape on a stream instead of a global. `nodus serve` with FastAPI happened to serialise requests, so the two server backends differed and only one was ever tested. Fixed with `support/run_output.py`: one switch, and a `ContextVar` saying which run a thread is in. A thread started *for* a run must be told (`in_this_run`); a source test names them. Found by a probe whose own `print` vanished. A second door, found the next day: a resume under `serve` ran on `last_vm`, whichever client's that was, so two at once drove one scheduler |
| #1199 | may this step suspend | a step run by the scheduler may; a step run through a worker dispatcher went through `run_closure`, which has no coroutine to suspend. `serve` installs a dispatcher always, so `nodus run` took one path and `nodus serve` the other, and every workflow test of suspension used the first. Fixed by dispatching only when there is something to dispatch to, and by running the dispatched step as a coroutine too |
| #1205 | how is a file under `.nodus/` replaced safely | the run store and the graph state each used a unique temp name; the bytecode cache shared one per entry and `deps.json` had none, so a cache write could fail the program. `publish_cache_file` is the one writer for both now |
| #1207 | which workflow runner owns this VM's runs | #390 gave the VM `resolve_workflow_runner()`; the no-payload resume went through it, and in the same function the resume **with** a payload, and every replay, asked for the process default. A second service in the process replaces that default |
| #1211 | whose VM does this request run on | GHSA-v7q6 taught `services/server.py` to ask for the request's session; `services/api.py`, a second HTTP app over the same runner, kept one `last_vm` for everybody. Fixed by deleting it: it had no user, and #584 had already come from this pair |
| GHSA-wrxh-g24r-p8xc | is this program in `allowed_commands` | `_do_run` asked; `_do_spawn` did not, so `subprocess_spawn` started anything. Present from the release that added the list, because its tests named `run` and `shell`. Fixed with `_authorize_program`, called by both |
| GHSA-wrxh-g24r-p8xc | what are this program's imports confined to | the loader confined them to a root and worked that root out from the `filename`, which the confined code or an HTTP client supplies. Three tools, every server route and the resume each reached it. Fixed in the loader, with `import_root.py` holding the limit |
| GHSA-wrxh-g24r-p8xc | is this host allowed | asked about the first address; a redirect is another request. Not two functions: one request, several hops |
| GHSA-wrxh-g24r-p8xc | is this write into the runtime's own state (again) | the floor is asked inside `check_capability`, which the host-function route called only when a policy was set. **Found by listing the routes, not by a report: `tests/test_authority_matrix.py` starts from every authority-bearing builtin, so the next sibling fails the suite** |

**#182 adds the variant that is worst to inherit: half a seam.** `clock_fn` was
injectable and the test harness overrode it, so the tree *looked* like it could
run on a supplied clock. It could not — the idle path waited through
`time.sleep`, so a supplied clock was read and never waited on, and
`run_loop()` spun forever on a `now` that never moved. Measured: a coroutine
sleeping 800 ms finishes in 926 ms on the host clock, **never** on a frozen one,
and 44 ms once waiting went through the same object.

The lesson generalises past clocks. **A seam that covers the read and not the
write is worse than no seam**, because the missing half is invisible until
someone uses the half that exists — and the failure is a hang rather than an
error. When you make something injectable, ask what else has to move with it;
here the pair is obvious in hindsight and was split for years. The fix was one
object with both operations, so an implementation answers both or neither.

**And two clocks legitimately remain, which is the part worth copying.** Event
timestamps, `created_time` and `last_resume` still read the host clock: they
answer *when did this really happen*, which a simulated clock would falsify.
That is a real distinction, so it is stated in the code rather than left for a
reader to infer — and the one member of that group which did **not** fit the
reasoning (the task-timeout comparison) was filed as #778 rather than quietly
left. A split you can justify is fine; a split nobody wrote down is the next row
of this table.

**#778 then sharpened the criterion, which is the more useful half.** The
grouping was *scheduling clock vs. wall-clock fact*, and the task timeout was
inside it and uncomfortable. The line that actually holds is **reported vs.
compared**: the other three are only ever read out, so a virtual reading merely
looks odd in a log, while the timeout was *subtracted from* — and a comparison
across two clocks is not approximate, it is a different question. Anything you
put on the host clock for good reasons, check whether something subtracts it.

**#167 adds a variant worth naming, because it is not a disagreement.** Its two
sites agreed completely about which extension names are valid. They disagreed
about *when* they would say so: the VM refused at construction, `NodusRuntime`
not until its first `run_source` — where it surfaced as a bare `ValueError`
instead of the result dict that method promises. Every other row above is two
places giving different **answers**; this is two places giving the same answer at
different **moments**, and only one of those moments is the one a caller
experiences. So "do these agree?" is not the whole question — ask *when* each one
speaks.

It also shows how the shape survives a full green suite: every test constructed a
`VM` directly, while the documented entry point is `NodusRuntime`. **The tested
path and the documented path were different ones**, which is #691's lesson on a
different construct. Gate 10b caught it against the built wheel, before anything
immutable existed — which is the argument for writing those probes before the
tag, not after.

**#696 is the one to read on "did I fix the whole shape?"** It was found by
probing the neighbourhood of #691's fix on the *day* that fix merged, and it is
the #476 lesson again: the asymmetry ran in both directions, and fixing "into a
module" left "out of a module" untouched and still silent. But it adds something
#476 does not. The two directions could not share a fix, because #691's answer is
*"find the context this call is still inside of"* and a returned closure is called
when there is no such context — the frame popped, the proxy was for an argument,
the caller VM is gone. **Finding a second instance of a shape is not the same as
finding a second instance of the fix**; check whether the mechanism you wrote can
even reach the new case before assuming symmetry.

What generalised instead was the *predicate*: `_is_foreign_closure` already
detected the returned closure correctly, because #691's widening made it
chunk-relative rather than `_caller_vm`-relative. Only the resolution was missing.
A correct question with no available answer is a much better place to be than a
question nobody asks, and it is worth widening a predicate past its immediate
caller for that reason alone.

**And the pair is the first exception to "the bytecode cache is always one of the
paths" — with a reason that generalises.** Both were checked the way that rule
demands (each repro run three times against a warming cache, `.nbc` files
confirmed present, plus three runs in one `NodusRuntime` and a second runtime in
the same process): stable every time. That is not luck. The cache broke #394
because its fix **marked** something — a mark survives compilation and not
serialization, so the bypass came back on run 2. #691 and #696 mark nothing; they
**resolve** at call time from objects that are live either way (frames, and the
module's own `functions` table). **A resolve-don't-mark fix cannot have a
cache-shaped sibling path**, because there is nothing to serialize. Worth knowing
which kind of fix you have written before spending the second run — and worth
still spending it, since knowing *why* it passed is the point.

**The cache made it five, and this one was caught in the fix rather than after
it.** #609's first fix warned on a cold compile and went silent on every run
after, because the loader's parse is skipped on a cache hit — #521, #400, #394
and #348 are the earlier instances, and #348 is the closest, since
`--trace-imports` also printed nothing once the cache was warm. **A warning that
stops on the second run is worse than no warning: it looks like something
someone fixed.** The diagnostics ride in the cache entry now and are replayed on
a hit, the way #394's step mark does.

It was found by running the repro three times rather than once, which is the
rule this file already states. Worth noting *why* it applies here even though
#691/#696 were exempt: the exemption is for a fix that **resolves** at call time
from live objects. This one **records** a compile product — and anything
recorded at compile time has to survive serialization or it is a cold-run-only
answer.

**#704 shipped in the same release and is the rule holding from the other side.**
There the cache *was* the whole defect: `cache_key` was `sha256(abspath + mtime_ns)`,
so "is this entry for this program" was answered by a clock. Two edits inside the
platform's timestamp resolution are one program to that key, and the second run
silently executed the first program — the #521 question again, on the one path
#521 did not reach. The key is content now (`source_sha256`), which is the same
move as resolve-don't-mark: stop storing a proxy for the answer and compute the
answer.

**#691 adds the one about how a symptom count reads.** It presented as five
unrelated failures — a silent truncation reporting success, `Stack underflow`,
`Cannot call non-function: nil`, `Iterator is not supported`, a coroutine that
never ran — and that spread was not five bugs, nor even evidence of complexity. A
closure's address indexes the chunk it was compiled from; run it against a
different chunk and **the symptom is whatever happens to sit at that address**. So
the number of symptoms measured the number of module shapes tried, and nothing
else. When one construct produces symptoms with no family resemblance, suspect a
single wrong address or index before you suspect several defects.

It also shows the shape's other tell. `_is_foreign_closure` *implied* `_caller_vm
is not None`, and two callers in `coroutine.py` leaned on that implication instead
of stating it — so "detached module VM" quietly became the definition of "running
foreign code", and the other way of getting there was invisible to every reader
including the ones who wrote the guards. Widening the predicate broke both callers
immediately, which is how they were found. **An unstated implication between two
predicates is a duplicated question wearing a disguise.**

**#662 adds the one about blast radius: a drifted duplicate is as harmful as its
consumers make it, and wiring a new consumer is what detonates it.** The analyzer had
never bound a step's dependencies — confirmed against published **5.6.0** — so reading
`after a` inside the step body reported `Undefined variable` on correct code. That was
*editor squiggles*: noise, easy to ignore, nobody filed it. Then #489 wired `nodus check`
to that same analyzer for files declaring an `extern`, and the identical wrong answer
became **`nodus check` rejecting correct programs**. Nothing about the defect changed; a
new consumer did.

So when you point a new surface at an existing implementation of a question, the review
is not "does this surface work" — it is **"is this the copy that is right?"** Check what
the *other* implementations of that question answer before you promote one of them from
advisory to authoritative. And note what caught it: not the suite, not Gate 10's 71 green
probes, but **Stage 5**, using both new features in one program. Neither was broken alone.

**#632 adds the sharpest version of the follow-up question.** The symptom -- a test
racing its own tempdir cleanup -- had already been diagnosed and *fixed*, by #591, which
stopped the default runner's sweep daemon. It kept happening, because there are two
sweepers and nothing stopped the other. So "is this fixed?" was answered yes for months
by a fix that was real, correct, and covered one of two paths. When a known-fixed symptom
recurs, the question is not whether the fix regressed; it is **how many things do that**.

**#584 adds the variant worth naming separately: the missing case gets papered over
rather than left broken.** Two copies of one question drifted — `server.py` learned to
resolve a graph from the VM's own events, `api.py` never did — and the copy that could not
answer correctly did not fail. It reached into the process-global `.nodus/graphs/` and
returned *something*, which was right whenever the directory held exactly one graph and a
cross-request data leak otherwise. So the drift was invisible for as long as the
substitute looked plausible, and removing the substitute broke a feature nobody knew it
was providing. When you find two implementations of one question, the one that looks
*simpler* may be the one silently standing in for the case it never handled.

**#394 is the fullest worked example — read it before the older ones.** Three things it
teaches that the rest only hint at. **Count the doors before designing**: the issue implied
one, and an AST sweep for every `Frame(` built over a caller-supplied closure found four —
including the coroutine's first resume, which lives in `builtins/coroutine.py`, is invisible
to a `grep` of `vm.py`, and is the door *the runner itself* uses. **Never gate on which path
called**: "refuse `call_closure`, allow `run_closure`" mistakes the door for the authority,
since `run_closure` has two dozen callers a guest can reach — `std:retry`, `std:test`, tool
handlers, the iterator protocol. The fix is a positive capability the owner grants for one
entry. And **the bytecode cache is always one of the paths**: the mark survived compilation
but not serialization, so the bypass returned on the *second* run of any script — refused
cold, allowed warm. That was found by running the repro twice, not by reading it, which is
now the third time the cache has been a sibling path (#521, #400, #394). **Run the repro a
second time, always.**

**The tail of this table is not "more of the same" — read what each one adds.** #518/#521 are
*three of four*: an enumeration of node types with one member missing. #457 and #401 are the
plainest form — N sites asking one question, N answers. #476 is the one to study if you think
you have found the shape and fixed it: the asymmetry ran in **both** directions, so fixing
"cleanup leaves records" left "the record cap leaves state" untouched and still a bug.

The fix that generalises is not "add the case": it is to **name the set once**
(`FLOW_DECLARATIONS`, `ASSIGNMENT_FORMS`, `TASK_STATUSES`) and make a test drive off the tuple,
so a fifth form fails the suite until somebody handles it. #415 shows the same instinct applied
*before* a defect exists: adding a catch-less `try` made `catch` fields nullable, and rather
than trust that, the fix enumerated the **seven** consumers reading those fields and put each
under a regression test — the shape prevented rather than discovered.

**#521 is worth studying as the fullest example.** Three paths shared one question, and each
had to be found separately: the explicit branch, the cache *read*, and the cache *write* —
which was found only because a probe went red after the first two were fixed, not by
inspection. And the decision belongs where it can be *computed*, not declared: a flag at each
call site would have been wrong, because the CLI legitimately passes a file's own text and
must keep its cache. The question is not "did the caller supply source" but "is it the same
source".

**There is a gate for this now — `nodus_gate --shapes`.** It will not find the shape for you in the sense of telling you what is broken; it finds *places where one question is answered in more than one voice*, which is where every instance above came from. Its first run produced #597 and #598. `tools/shape_manifest.json` holds the ones it already knows about, so what it reports is the ones that are new. The count is deliberately not written here: the gate prints it every run, and the two previous revisions of this sentence each went stale — one by four. When you add a second implementation of anything, expect to justify it there.

**The fix is always the same: move the decision to one place, then assert on the source.** A
behaviour-only test passes on whichever path is already correct. Working examples to copy:
`test_retry_path_unification.py` asserts where the retry branch *lives*;
`test_vm_authority_inheritance.py` reads `VM.__init__`'s signature so a **new** parameter nothing
propagates fails; `test_annotation_forgery.py` fails if any lowering emits an unbound
`Call(Var(...))`; `test_workflow_runner_ownership.py` fails if a **sixth** builtin resolves the
runner from module state while the other five stay routed; `test_name_resolution_agreement.py`
pins the two sites of #671 to one rule, and keeps the negative cases (a `catch` var, a
parameter, a loop variable and a function-local `let` must all still shadow a same-named
global) that a fix in either site alone would have broken.

**A source assertion can be unfalsifiable — check that it fails.** Three written in one session
could not: one matched a substring of the very function it tested (`"detect_cycle"` is inside
`_detect_cycle_task_ids`), and one asserted `ok is False` that was true for an unrelated reason
(the script never imported `std:fs`, so the Floor was never reached). For every negative
assertion, run it against the unfixed tree and confirm it goes red.

**Testing a project against itself cannot find what it breaks in consumers.** #185's fix assigned
`self.memory_store` on `NodusRuntime`; `nodus_sdk.NodusSDKRuntime` subclasses it with
`memory_store` as a read-only property. Gate 10 passed 5.0.3 with 32 green probes and nodus-sdk
was broken at construction. That is why the dependent suites now run *before* the upload — see
the release sequence.
