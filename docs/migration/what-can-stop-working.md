# What can stop working when you upgrade (5.0.1 onward)

**Last reviewed:** 2027-01-01, against 6.9.0. Releases append to this file; it
is the record maintainers write a release's rows into, so it is current with the
latest release, not a snapshot.

Most releases only add things. This page lists the changes since 5.0.0 that
can make a setup that worked stop working, release by release, and what to do
about each. It answers one question fast: **is this symptom a release, or is it
my change?**

The two majors have their own guides, which go into more depth than a table row:

- **5.0.0**: [v5.0-deny-by-default.md](v5.0-deny-by-default.md). Embedded
  runtimes deny subprocess, network and environment access unless granted.
- **6.0.0**: [v6.0-staged-flips.md](v6.0-staged-flips.md). Seven behaviours that
  warned through 5.x became errors, and four deprecated surfaces were removed.

Every other change in these releases is additive, or repairs something that did
not work, so nothing could have depended on it. Each release below with no row
is listed under [Releases with no rows](#releases-with-no-rows), with the reason.

**A release with a row is a minor, even if it adds no feature**, so a patch
release can be taken without reading this page. Two patches broke that rule
before it was enforced: 6.0.1 and 6.0.2 each have one row.

---

## Read these before upgrading

- **Running code you did not write, in `NodusRuntime` or `nodus serve`: do not stay below
  6.9.0.** Before it, a confined program could start commands that `allowed_commands` did
  not list, follow a redirect to a host that `allowed_hosts` did not, and load Nodus files
  from outside the project (GHSA-wrxh-g24r-p8xc). Before 6.8.0, a confined program could write into Nodus's own state and have code
  run outside the sandbox later (GHSA-jcm2-32jj-vqcq). If such code has already run in a project,
  run `nodus cache clear` there, and do not resume runs that were waiting at the time
  unless you can check them.
- **Running `nodus serve`, or `NodusRuntime` on more than one thread: do not stay below
  6.7.0.** Before it, programs running at once could receive each other's output, and a
  client of the server could reach another's session memory (GHSA-v7q6-mggc-hf2m).
- **Running workflows: use 6.6.1 or later.** Before 6.6.0, a workflow could drop
  steps and report success: one declared in an imported file never ran at all (#1191),
  and a failing spawned coroutine ended the run (#1190).
- **Running untrusted code in `NodusRuntime` or `nodus serve`: do not stay below
  6.3.0.** Before it, `tool_call("nodus_execute", ...)` ran code with none of the
  runtime's confinement (GHSA-q4rf-c4xg-8hf5), and `extensions=` did not reach
  module functions or host-registered tools (GHSA-23q4-82vg-4x2v).
- **Embedding with a capability policy: do not stay below 5.6.0.** Before it, a
  policy could be bypassed by calling the async form of a gated function (#616).
- **CI or scripts that read `nodus`'s exit code: read 6.2.0.** A spawned
  coroutine failing with nobody waiting on it now fails `nodus run` and `nodus test`,
  and an extra positional argument to any command is refused. Each exited 0 before.
- **Importing a module from outside the project root: read 6.2.0.** It is refused
  now, in every mode.
- **Running `nodus serve`: read 5.10.0 and 6.1.0.** Code submitted to the server
  is denied subprocess, network and environment access, and from 6.1.0 that
  covers the builtins called directly as well as the `std:` modules. Grant with
  `--allow-subprocess` / `--allow-network` / `--allow-env`, narrowed with
  `--allowed-commands` / `--allowed-hosts`. `nodus run` is unchanged.
- **Workflow runs in the JSON store: read the 6.0.0 store row before upgrading.**
  It is the one row about stored *state* rather than code. Run
  `nodus workflow migrate-store --to sqlite --dry-run` first to see what it would
  move.
- **Embedding with `run_source(source, filename=...)` against a real file name:
  read 5.1.0.** Before it, the file ran instead of `source`.

## Superseded releases

Do not pin any of these. Each is on PyPI for good.

- **5.0.3** breaks `nodus-sdk`: it assigns a `memory_store` attribute that
  `NodusSDKRuntime` defines as a read-only property, so every construction of
  that subclass raises. Fixed in 5.0.4.
- **5.7.0**: `nodus check` rejects correct code (#662). Fixed in 5.7.1.
- **6.6.0**: a tool written in Nodus and called with `tool.invoke` from a workflow step
  or a coroutine fails with `Task yielded during graph execution` if it runs past about
  1,000 instructions (#1194). Fixed in 6.6.1.

---

## Release by release

Newest first. "Intended" means the old behaviour was the defect.

| Release | What stopped working | Restore / fix |
|---|---|---|
| 6.9.0 | `allowed_commands` applies to `subprocess_spawn` and `subprocess_spawn_shell`, so a command it does not list is refused there, and every shell command is (GHSA-wrxh-g24r-p8xc) | intended: both ignored the list. Add the command, or start it from a host function |
| 6.9.0 | with `allowed_commands` set, a bare name in the list allows only the program the host's `PATH` finds under that name. A program given by path must be that same file or be listed by its full path; one found only in the working directory, or through a `PATH` the program passes in `env`, no longer runs (GHSA-wrxh-g24r-p8xc) | intended: any file with an allowed name ran, one the program wrote included. List the full path |
| 6.9.0 | with `allowed_commands` set, `LD_*` and `DYLD_*` are refused in a subprocess's `env` (GHSA-wrxh-g24r-p8xc) | intended: they load other code into the allowed program. Set them in the host's own environment |
| 6.9.0 | a `filename` outside the project no longer lets submitted code import from that folder: in `tool_call` to `nodus_execute`, `nodus_check` and `nodus_dis`, and in every `nodus serve` route that takes one (GHSA-wrxh-g24r-p8xc) | intended: the code or the client chose the folder it was confined to. Start the server in the project, or name the folder with `--allow-paths` |
| 6.9.0 | with `allowed_hosts` set, a redirect to a host it does not list is refused. A `capability_policy` is also asked about each redirect, so it can be asked more than once for one request (GHSA-wrxh-g24r-p8xc) | intended: only the first address was checked. Add the host the redirect leads to |
| 6.9.0 | a host function registered with `requires="fs.write"` is refused a path inside Nodus's own state when no `capability_policy` is set, as it already was with one (GHSA-wrxh-g24r-p8xc) | intended: the rule was skipped without a policy. Give guest files a directory of their own |
| 6.8.0 | a program can no longer write to a SQLite workflow store or snapshot directory kept outside `.nodus/`, to `.nodus/` through a link, or to a directory spelled like it in another case (`.NODUS`), on any platform (GHSA-jcm2-32jj-vqcq) | intended: a forged run record or cache entry ran outside the sandbox. Give guest files a directory of their own. Reading is unchanged |
| 6.8.0 | a subprocess `stdout` or `stderr` redirect to a file is shown to `capability_policy` as `fs.write`, so a policy that denies `fs.write` refuses it (GHSA-jcm2-32jj-vqcq) | intended: it was a file write no policy saw. Allow `fs.write` for the redirect's path, or capture the output and let the host write it |
| 6.8.0 | the `local` workflow store with a store path (`--workflow-store-path`, `NODUS_WORKFLOW_STORE_PATH`, `workflow_store_path=`, or `create_workflow_store(path=...)`, with or without `root=`) is refused (#1209) | intended: the path was ignored, so two services given different paths shared one store. Remove the path, and move the local store with `NODUS_WORKFLOW_STORE_ROOT` or `root=` |
| 6.8.0 | `import nodus.services.api` fails: the module is removed (#1211) | intended: it ran every request against whatever program ran last. Use `nodus serve`, or `nodus.services.server` |
| 6.7.0 | `nodus serve`: `/memory`, `/tool/call`, `/agent/call`, `/runtime` and `/runtime/events` no longer reach a session's memory or events unless the request names the session. A resume, replay or event delivery that does not name one no longer runs in it either. There is no error: they use the server's shared memory (GHSA-v7q6-mggc-hf2m) | intended: they used whatever ran last, so any client reached any session. Add `"session": "<id>"` to the JSON body, or `?session=<id>` to the URL |
| 6.7.0 | what a thread started by a tool handler or host function prints is no longer in `result["stdout"]`: it goes to the process's own stdout (GHSA-v7q6-mggc-hf2m) | intended: it could land in another run's result. Return the text instead, or print it on the handler's own thread |
| 6.7.0 | `nodus serve` with no worker registered: steps that do not depend on each other overlap, where each used to finish before the next began (#1199) | intended: it is how `nodus run` runs them. A step that relied on another going first should say so with `after` |
| 6.6.0 | a workflow, goal or graph declared in an imported file runs, side effects included (#1191) | intended: its steps never ran and the run reported success. If you had worked around it by running the steps some other way, they now happen twice |
| 6.6.0 | a workflow whose step spawned a coroutine that fails carries on: the steps after it run, and a step that `wait`s on that coroutine fails unless it catches the error (#1190) | intended: the run stopped there with `failed` empty and the remaining steps `abandoned`. Catch the failure inside the coroutine, or around `wait(t)` |
| 6.6.0 | `run_workflow`, `run_goal` and `run_graph` return an error, "ended with steps that did not finish", instead of a result map with an `abandoned` step (#1190) | intended: it read as a success. Nothing is known to cause it now, so one is worth reporting. Check `type(r) == "error"` before indexing the result, as for any refused run |
| 6.5.0 | a `nodus dap` client that never sends `configurationDone` gets no run: the program is held at its first line after `launch` (#1176) | intended: every launch paused at entry whatever it asked for, so VS Code stopped on line 1 before the first breakpoint. The adapter reports `supportsConfigurationDoneRequest: true`; send `configurationDone` after `setBreakpoints`, as VS Code does. Pass `"stopOnEntry": true` in `launch` for the old pause on line 1 |
| 6.5.0 | `nodus debug` on a program with an import: the first pause is on the program's first line, after each imported module's top-level code has run, so that code can no longer be stepped through from the start (#1179) | intended: the first pause came inside the first imported module, shown as `<unknown>`. Debug the imported file itself to step through its top level |
| 6.4.0 | a syscall whose payload is neither a map nor a record (`nil`, a list, a string, a number) returns an error envelope, "Syscall payload must be a map or record, got nil" (#1167) | intended: it ran as if given `{}`, so a record payload lost its fields and a wrong one went unnoticed. Pass `{}` to a syscall that takes no fields. A record payload (`{key: "a"}`) now works |
| 6.4.0 | with `extensions=` leaving out `"tool"`, a tool the host registered with `runtime.tool_registry.register(...)` is absent from the guest's `tool_list`; `tool_has` is `false`, `tool_lookup` and `tool_unregister` report it not registered, and a guest `tool_register` of its name is refused without details (#1164) | intended: the guest could read the host's tool names, descriptions and schemas, and remove the tool for the run. Add `"tool"` to `extensions=` if the guest should see them. The host's own `runtime.tool_registry` view is unchanged |
| 6.4.0 | a tool record a guest receives (`tool_lookup`, `tool_list`, `tool_register`, `tool_unregister`) has no `handler` field, for guest and host tools alike (#1164) | intended: a host tool's record printed the host's Python function and its address. Call a tool with `tool_invoke(name, args)` |
| 6.3.0 | code run with `tool_call("nodus_execute", ...)` (or `std:tools.execute("nodus_execute", ...)`) is refused what the calling program is refused: capability flags, `capability_policy`, `allowed_paths`, withheld surfaces, and its remaining step budget | intended (GHSA-q4rf-c4xg-8hf5): it ran with none of them, so a guest denied `subprocess_run` could run it as source. Grant the capability to the caller. Under `nodus run` nothing changes unless `--allow-paths` is set |
| 6.3.0 | with `extensions=` leaving a group out, a function in an imported module (`std:tools`, `std:agent` included) is refused that group's builtins | intended (GHSA-23q4-82vg-4x2v): only top-level code was refused. Add the group to `extensions=` |
| 6.3.0 | with `extensions=` leaving out `"tool"`, `tool_invoke` on a tool the host registered with `runtime.tool_registry.register(...)` is refused | intended (GHSA-23q4-82vg-4x2v): the host's tools stayed reachable. Add `"tool"` to `extensions=`. A tool the guest registered itself still runs |
| 6.2.0 | an import whose path resolves outside the project root fails with `Invalid import: path ... escapes the project root.` | intended (GHSA-6qxw-vwfr-mxqv): the check now covers every import form, in the CLI, `NodusRuntime(project_root=...)`, the LSP and the tooling loader. Move the module inside the project, or install it as a package |
| 6.2.0 | `nodus run`, `nodus profile` and `nodus debug` exit 1 when a spawned coroutine fails with nobody waiting on it (#1117) | intended: the failure was printed and the run exited 0, so CI read it as success. Catch the error inside the coroutine, or `wait(t)` and catch it there. An embedded `result["ok"]` is still `true` |
| 6.2.0 | `nodus test` fails a case whose spawned coroutine failed (#1119) | intended: such a case passed. To expect the failure, `wait(task)` on it and check what is thrown |
| 6.2.0 | every command refuses a positional argument it does not read, and exits 1 (#1077); `nodus add pkg "^1" stray` and a second package to `nodus remove` are refused (#1064) | intended: the extra word was dropped and the command exited 0, so it never reached anything. Remove the word. This is the positional form of 5.12.0's unknown-flag refusal (#791) |
| 6.2.0 | `nodus memory-put`/`memory-get`/`memory-delete`/`memory-keys`, `tool-call` and `agent-call` need a running `nodus serve`, and exit 1 without one (#1141) | intended: they acted on a store that ended with the CLI process, so nothing they did outlived the command. Start `nodus serve` and pass `--host` / `--port` / `--auth-token` |
| 6.2.0 | a refused workflow resume, replay, goal resume or graph resume returns an outer `ok: false` from `nodus.tooling.runner` and `nodus serve` (#1110) | intended: the refusal was nested under an outer `ok: true`. A client reading `result["result"]["ok"]` is unaffected; one checking the outer `ok` now sees the refusal |
| 6.2.0 | re-throwing a caught error (`throw e` in a `catch`, and `try`/`finally` without `catch`) raises the original error, so the outer handler sees its kind, not `"thrown"` (#1109) | intended: the kind, line and stack were lost. Match on the original kind; `err.payload.kind` is now the original payload, usually `nil`. `throw copy(e)` keeps the old behaviour |
| 6.2.0 | a `let` inside a top-level `if`, `for` or `while` shadows a global instead of overwriting it (#1101) | intended: it differed from the same code in a function. Assign without `let` (`x = 10i`) to write the global. A closure in such a block naming the shadowed variable is now the #416 `Cannot capture` error: move the block into a function |
| 6.2.0 | `rt.typeof` returns `"float"` for a whole-number float, and `"bytes"` for a byte string (#1102) | intended: it disagreed with `type()`. Test `type(x) == "int"` for an integer, or `x == math.floor(x)` for a whole number |
| 6.2.0 | `std:tools.has(name)` is `false` for a tool registered with `std:tool` (#1108) | intended: `has` said true for tools `std:tools.execute` could not run. Use `tool.has(name)` for that registry |
| 6.2.0 | `sleep`, `recv` or `yield` reached through a module call from top level raises the `... outside coroutine` refusal, which a `try` in the same call can catch (#1112) | intended: it raised the internal `Task yielded during graph execution`, which nothing inside the call could catch. Text and catchability only |
| 6.2.0 | a capability refusal's message adds `(nodus serve: --allow-env)` (or `--allow-network` / `--allow-subprocess`) after the `allow_*=True` keyword (#1071) | text only. `kind` (`"sandbox"`) and the keyword, the documented denial contract, are unchanged; a test matching the whole old sentence needs the parenthesis |
| 6.2.0 | `math.pow` errors no longer carry CPython's text (`math range error`, `math domain error`), and `math.idiv`'s type error names the actual types (#1092) | text only; kinds are unchanged. Match on the kind, or on the new `math.pow overflow:` / `math.pow domain error:` prefixes |
| 6.2.0 | `nodus dis`, `nodus run --dump-bytecode`, the REPL's `:dis` and the server's text disassembly list each function under its own header, number instructions by absolute index and print locations only with `--loc` (#1083) | intended: the listing did not match the bytecode. Text only; the structured form keeps `offset` and gains an absolute `ip` |
| 6.1.0 | code submitted to `nodus serve` can no longer call `subprocess_run`, the `http_*` builtins or `env_*` directly; and a workflow resumed under a `NodusRuntime` that denies them no longer gets them either | intended, and the reason this is a minor and not a patch. 5.10.0 (#754) refused only the `std:` module forms; the direct calls kept working. Grant with `--allow-subprocess` / `--allow-network` / `--allow-env`, or `allow_*=True` embedded. `nodus run` is unchanged |
| 6.0.2 | `NodusRuntime.sweep(rebuild_effects=...)` with an unknown mode raises `ValueError` even when no run needs resuming (#1043) | intended: it was checked only when a run was resumed, so a misspelt mode passed every empty sweep and failed on the first real one. Pass one of the modes the error lists |
| 6.0.1 | an error with an underscored kind prints `Workflow error at ...`, not `Workflow_error error at ...` | intended; only the text. Match on `error["kind"]` (unchanged, `"workflow_error"`), never on the rendered prefix. Every other prefix (`Type error`, `Syntax error`, ...) reads as before |
| 6.0.0 | with no backend configured, workflow runs go to SQLite, and if the JSON store holds runs SQLite lacks, opening the default store fails with `StrandedRunsError` (every `nodus workflow` command, `nodus run` of a workflow, `nodus serve`, embedded `run_workflow()`) (#797) | intended, and the one row about *state*. `nodus workflow migrate-store --to sqlite` (non-destructive; the refusal does not stop it), or `NODUS_WORKFLOW_STORE_BACKEND=local` to keep the JSON store. An explicit `sqlite` keeps its 5.x path and only warns |
| 6.0.0 | an unrecognised type name is a syntax error (`fn f(a: itn)`) (#609) | fix the spelling; the error names the near miss and the known types |
| 6.0.0 | two distinct records with equal fields are `==` (#545) | intended; only `false` becomes `true`. Code using `==` as an identity test compares a unique field. `Record` is unhashable on the Python side; use `id(record)` |
| 6.0.0 | two unordered steps writing one undeclared cell, losing an update, fail the run with `workflow_error` (#547) | declare `with { merge: "sum" }` / `"append"` to combine, or `merge: "any"` for deliberate last-write-wins |
| 6.0.0 | a `worker:` declaration with no registered dispatcher fails the workflow before any step runs (#798) | run under `nodus serve` with a worker, pass `worker_dispatcher=`, or remove the declaration |
| 6.0.0 | resuming a stored run refuses a top-level effect instead of repeating it (#917) | move the effect into `main()` or mark the host function `rebuild_safe=True`; `NODUS_REBUILD_EFFECTS=allow` for a run stored before the fix |
| 6.0.0 | `run_loop()` from library code raises a runtime error (#1021) | `wait(task)`; `run_loop()` in the entry file is unchanged |
| 6.0.0 | `.tl` files, `language.py` / `.bat` / `nodus.main.language`, `nodus.tooling.tiny_vm_lang_functions` and `NodusRuntime._last_vm` are gone (D2, D3) | rename to `.nd`; use the `nodus` command; import from `nodus`; `active_vm()` |
| 5.21.0 | `std:async.parallel` and `series` no longer finish the caller's other coroutines: a coroutine spawned before the call may still be pending when they return (#1021) | intended. They called `run_loop()`, which drained the whole program's queue; they now stop when their own tasks settle. Return value, failure reporting and the running of every task are unchanged. Call `run_loop()` (or `wait(task)`) yourself after them for work of your own. Inside a coroutine they now park instead of re-entering the scheduler |
| 5.20.0 | `nodus serve`, `nodus test` and the tools layer (`runner.run_source`, which the service's API uses too) compile hot functions to Python by default (#976 follow-up) | intended, and as for 5.19.0 results are unchanged by design; timing differs, and so does `vm._pycompile` on those VMs. `NODUS_COMPILE_FUNCTIONS=0` restores the old behaviour for the whole process. An observer keeps it off: `nodus profile`, and `nodus test --coverage` |
| 5.19.0 | `nodus run` and `NodusRuntime` compile hot functions to Python by default (#976) | intended, and results are unchanged by design: the same output, errors, stack traces, instruction counts and limits. What can differ is timing, and anything reading `active_vm()._pycompile`, which is now set. To restore the old behaviour: `nodus run --no-compile`, `NodusRuntime(compile_functions=False)`, or `NODUS_COMPILE_FUNCTIONS=0` for the whole process. If a program behaves differently with that variable set, that is a defect to report |
| 5.18.0 | an embedded run with `max_memory_mb` that goes past the ceiling and then ends, or returns from a coroutine or module call, within 256 instructions now fails with kind `sandbox` (#999) | intended: it returned `ok=True` with the oversized value, so the ceiling was not a ceiling. Raise `max_memory_mb` if the run genuinely needs the memory. The CLI has no memory flag, so `nodus run` is unaffected |
| 5.18.0 | `std:strings.join` on a map of two or more entries is a `type` error, not a `key` error; a non-string separator's message names `str_join` (#998) | the kinds of every other error, and every result that worked, are unchanged. Nothing could depend on joining a map: it failed either way |
| 5.17.0 | code in an imported module, the stdlib included, now runs within the caller's step limit and deadline, so a program that finished under `nodus run` only because its stdlib calls went uncounted now stops: on the 200 ms deadline, or on the 10,000,000-instruction step budget | intended: a module call's child VM inherited no bounds and its instructions were never counted. `--time-limit N` (seconds) **and** `--step-limit N`: `s.repeat("a", 800000i)` (~10.4M instructions) stops on the step budget even with a generous time limit. Embedded, raise `max_steps` / `timeout_ms` |
| 5.17.0 | `let` is lexical (#957): a read of a name before a block's own `let` of it sees the outer value, and `fn f(x) { let x = x + 1i }` reads the parameter | intended: each of these read `nil` silently, so nothing that *worked* breaks unless it depended on that `nil`. Two local closures that call each other now fail with `Undefined function` instead of calling `nil`; use top-level `fn`s |
| 5.17.0 | a durable-coroutine continuation saved by an earlier version refuses to resume (#969) | `BYTECODE_VERSION` moved 4 → 5, which changes the program fingerprint. Durable coroutines are Experimental; finish or cancel parked ones before upgrading. Cached bytecode simply recompiles once |
| 5.16.0 | `nodus workflow resume` / `replay`, `goal-resume` and the legacy `workflow-resume` **exit 1** when the run is not found, cannot be rebuilt or is not a workflow (#920) | intended: they printed `{"ok": false, ...}` and exited 0, so a script testing the exit code read every failure as success. The answer is still printed. A script that relied on 0 was reading a failure as a pass |
| 5.16.0 | resuming a stored run prints a `StagedFlipWarning` for each top-level call with an effect (#917) | a warning, not a refusal, until 6.0.0. The call really did run again on every resume; it was silent. Move it into `main()`, register a host function with `rebuild_safe=True`, or pass `rebuild_effects="allow"` to the sweep for a run stored before the fix |
| 5.16.0 | `let checkpoint = 1; checkpoint "x"` **on one line** is a syntax error | the only program refused: it evaluated a variable and discarded a string. `checkpoint` is otherwise not reserved, so a variable, function, parameter or field of that name still works |
| 5.15.0 | a program doing **two or more** `resume_workflow` calls under the `nodus run` default now times out (#873) | intended: a resume child inherited no bounds at all, so a guest escaped its instruction budget *and* its deadline by parking and resuming. A resume costs ~99 ms against the 200 ms default, so one still fits and two do not. `--time-limit N` (seconds) is the fix, as it already is for anything else needing more than 200 ms |
| 5.15.0 | `max_terminal_runs` deletes **more** than it used to (#875) | it is the documented hard ceiling on a store's size and was not one: a cap of 2 left 6 files, and the survivors were the oldest. Opt-in: the default is `None`, and an unset cap still deletes nothing, so only a host that asked for a ceiling is affected. Live runs are untouched at any age. Unset the cap to keep the old retention |
| 5.15.0 | `resume_workflow(id, "checkpoint", {payload})` on a waiting run replays instead of being refused (#870) | a restoration, not a restriction: the refusal (#482) was based on the payload being "silently discarded", and it was not. Nothing can have depended on an error. `resume_workflow(id, "checkpoint")` with no payload is still refused |
| 5.14.0 | `POST /workflow/run`, `POST /goal/run`, `nodus workflow run` and `nodus goal-run` no longer run a self-running program's flow a second time (#858) | intended; the second run was the defect (two Slack posts per webhook). A program that *defines* a flow is run for it as before; one that calls `run_workflow(w)` itself now gets its own run reported |
| 5.14.0 | the hidden legacy `workflow-run --time-limit N` means N **seconds**, as every other `--time-limit` does (#857) | it passed the value through as milliseconds, so `--time-limit 30` was a 30 ms budget that timed out every real workflow. A script that passed a large number to get a real budget now gets a much larger one; nothing that *worked* breaks |
| 5.14.0 | a step past the budget under `nodus serve` returns `ok: false` instead of hanging the request (#862) | a repair: the request thread used to wedge |
| 5.13.0 | code submitted to `nodus serve` can no longer read or write outside the server's working directory (#843) | `--allow-paths` widens it. It did not work before 5.13.0 either: the roots were compared unnormalised, so on Windows it refused every path, including the ones it was given |
| 5.13.0 | a workflow `state` cell **owns** its value (#822) | intended, and the reason the conflict checks work: a step can no longer change a cell by mutating what it read or what it assigned from. `cell[i] = v` is recorded as a write now, so a program relying on the untracked mutation behaves differently |
| 5.13.0 | `fs.ensure_dir` returns `io_error` where it used to return the path (#845) | it reported success for every failure, so nothing that *worked* breaks, but code that ignored the result now has a result worth checking. An existing directory still succeeds; a **file** at the target is the case that now refuses |
| 5.12.0 | an **undeclared CLI flag is refused** instead of silently dropped (#791) | remove it, or spell it correctly. `--help` lists what each command takes and the error suggests a near miss. This is the fix for `workflow cleanup --dry-run` **deleting**, but any script passing a flag that did nothing now exits 1, including `--flag=value`, which was taken as the *filename* |
| 5.12.0 | four `nodus test` flags are gone: `--watch`, `--parallel`, `--seed`, `--coverage-per-test` (#794) | nothing to restore: they were declared, printed by `--help`, and read by no code. `nodus test --watch` ran once and exited |
| 5.11.0 | `runtime.time_ms()` reads the **scheduler's** clock, not the host clock (#182) | only observable to a host that installs a non-default `TimeSource`; on the default `HostTimeSource` it is the same clock |
| 5.10.0 | code submitted to `nodus serve` can no longer run subprocesses, open sockets or read the environment (#754) | `--allow-subprocess` / `--allow-network` / `--allow-env`, narrowed with `--allowed-commands` / `--allowed-hosts`. `nodus run` is unchanged |
| 5.10.0 | an unconfigured local workflow store holding runs warns once per process (#174) | migrate with `nodus workflow migrate-store --to sqlite`, or set `NODUS_WORKFLOW_STORE_BACKEND=local` to mean it |
| 5.8.0 | a function assigning to a module-top-level `let` now updates it, where the write used to vanish (#671) | intended; nothing can have depended on a write disappearing |
| 5.8.0 | a named import of a builtin name is refused at load instead of silently ignored (#680) | import the module and qualify: `import "std:async" as async` |
| 5.7.0 | `nodus check` rejects a dependency read in any file declaring an `extern` (#662) | upgrade to 5.7.1 |
| 5.6.0 | an unrecognised type name is reported, not silently `any` (#609) | a **warning** until 6.0.0, an error from it: fix the annotation |
| 5.5.0 | a step body can no longer be called directly: `build["steps"][1]["fn"](nil)` raises (#394) | never supported; call the workflow |
| 5.5.0 | `nodus.tooling.loader` dropped `resolve_with_extensions` / `try_resolve_with_extensions` (#598) | nothing outside the runtime consumed them |
| 5.4.0 | `nodus graph` no longer executes the file it inspects (#400) | `--execute` for a graph built at runtime |
| 5.4.0 | `nodus workflow cleanup` gained a **30-day default retention**; unset used to mean forever | `NODUS_WORKFLOW_RETENTION_SECONDS=0` |
| 5.3.0 | `nodus.toml` refuses a table or key Nodus does not read (#490) | the error names the word and suggests the match |
| 5.1.0 | `run_source(filename=)` is a label and no longer selects the program (#521) | intended: if a file of that name existed, it ran instead of `source`. `run_file` runs a file; `filename` only decides where relative imports resolve from |
| 5.0.3 | two `NodusRuntime` instances in one process no longer share `memory_put` / `memory_get` state (#185) | intended: one runtime's guest could read another's. `share_process_state=True` restores the shared store, or pass the same `memory_store=` to both. Agents and the workflow runner stay shared by default; the CLI and a bare `VM` keep the process-global store |
| 5.0.3 | a directly constructed `VM()` is capped at 10,000 call frames (#387) | intended: it had no cap, and unbounded recursion grew until the OS killed the process. Pass `max_frames=` to raise it. `nodus run` and `NodusRuntime` already had this cap |

## Releases with no rows

Checked, not assumed. Each adds surface or repairs something that did not
work.

| Release | Why nothing that worked stops working |
|---|---|
| 5.0.1 | adds `GATED_BUILTINS`, `active_vm()` and the stated denial contract (#441, #442, #444) |
| 5.0.2 | `@exactly_once` and `@retry` can no longer be redirected by a user `fn` named after their machinery (#411), and the bytecode cache is keyed on the version (#449), so cached files recompile once |
| 5.0.4 | the fix for 5.0.3's `nodus-sdk` break |
| 5.2.0 | adds folded state cells, `nodus doctor`, `nodus completion` and `nodus graph show`. `nodus publish --project-root` publishes that directory instead of the current one (#532), which is what the flag always claimed; the concurrent-write warning fires only when an update was actually lost |
| 5.7.1 | the fix for 5.7.0's `nodus check` regression |
| 5.9.0 | additive only |
| 5.15.1 | a run-state id that traverses out of its directory is treated as not found (#891), and the declared Python 3.10 floor works (#893) |
| 6.6.1 | the fix for 6.6.0's tool-handler regression (#1194) |
| 6.7.1 | a run that failed because its bytecode cache could not be written or re-read now runs (#1205, #1206), and a resume with a payload, or a replay, finds runs it answered "not found" for (#1207) |

---

## Telling a release from your change

Pin the previous version in a scratch environment and run the same thing:

```bash
python -m venv /tmp/nodus-prev
/tmp/nodus-prev/bin/pip install "nodus-lang==6.0.2"
/tmp/nodus-prev/bin/nodus run your_script.nd
```

If the old version behaves differently, find the releases between the two
versions in the table above. If none of their rows explains it, it may be a
regression: [open an issue](https://github.com/Masterplanner25/Nodus/issues)
with both outputs.

**For maintainers:** write a release's rows here before choosing its version
number (`.claude/commands/release-sequence.md`, step 2), or add it to *Releases
with no rows* with the reason. `tests/test_migration_upgrade_table.py` fails if
a released version in `CHANGELOG.md` is in neither table.
