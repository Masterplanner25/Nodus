# Changelog

## [Unreleased]

## [6.9.0] - 2027-01-01

### Fixes

- **Security (GHSA-wrxh-g24r-p8xc): four limits on a confined program could be passed by another path.**
  Each was a correct check that a second path did not go through.

  - **`allowed_commands` was not read by `subprocess_spawn` or `subprocess_spawn_shell`**, which
    started any program. It also compared only the last part of a path, so a program's own file
    named like an allowed one ran. An entry now means the program the host's `PATH` finds under
    that name, or the exact file when the entry is a path.
  - **A program or a client could choose the folder its imports were confined to**, by sending a
    `filename` outside the project: through the `nodus_execute`, `nodus_check` and `nodus_dis`
    tools, and through every `nodus serve` route that takes `filename`. It could load any readable
    `.nd` file, and the run left a `.nodus/` folder there. Imports now stay inside the calling
    program's import root, or the server's project and its `--allow-paths` folders. A resumed run
    imports from the root it started with.
  - **`allowed_hosts` checked only the first address**, and redirects are followed. Every redirect
    is checked now, and a `capability_policy` is asked about each one.
  - **The runtime-state floor was not asked about host functions when no policy was set.**

  Four consequences. A program given by path must be the one on the host's `PATH`, or be listed
  by its full path. With `allowed_commands` set, `LD_*` and `DYLD_*` cannot be passed in `env`.
  A policy can be asked more than once for one request. And a refused command or redirect inside a
  coroutine returns an error with kind `sandbox`, where the coroutine used to wait forever.

### Tooling

- **`tests/test_authority_matrix.py` checks every function that carries authority against every
  limit**, starting from `BUILTIN_CAPABILITIES` rather than from the paths someone remembered, and
  scans guest-reachable code for a process, file, request or module loader with no check in front.

## [6.8.0] - 2027-01-01

### Changed

- **#1211: `nodus.services.api` is removed.** It was an internal FastAPI app that ran
  every request against whatever program ran last, so one client's request could read
  another's memory. `nodus serve` never used it. Use `nodus serve`, or
  `nodus.services.server`.

- **#1210: `nodus memory-get`, `memory-put`, `memory-delete`, `memory-keys`, `tool-call`
  and `agent-call` take `--session ID`.** Since 6.7.0 the server uses a session's memory
  only for a request that names it, and these commands had no way to name one. Without
  the flag they use the server's shared memory, as before.

### Fixes

- **Security (GHSA-jcm2-32jj-vqcq): a confined program could write into the runtime's own state.** The floor that
  refuses such writes compared path text, and a path has more than one spelling. On Windows
  `.NODUS/`, a short name, a `:stream` suffix and a trailing dot or space all reached
  `.nodus/`; so did a link, on any platform. A program that got there could forge a run
  record, or a bytecode cache entry that the next `nodus run` of an unchanged script
  executed with the command line's authority. The floor also did not know a SQLite store
  placed by `NODUS_WORKFLOW_STORE_ROOT`, `NODUS_WORKFLOW_STORE_PATH`,
  `--workflow-store-path` or `path=`, or snapshots moved by `NODUS_SNAPSHOT_DIR`, and a
  subprocess `stdout`/`stderr` file redirect never asked it. It now asks which file the
  write reaches, every store tells it where it keeps state, and a redirect is checked as
  the file write it is.

  Three consequences. A redirect to a file is refused by a policy that denies `fs.write`.
  A directory spelled like `.nodus` in another case is refused on every platform. And text
  that mentions `.nodus/` can be written to an ordinary file, which the floor used to
  refuse because it read the content as a path. A guest file write costs more: about 2 ms
  on the Windows machine it was measured on.

- **#1209: the `local` workflow store refuses a store path instead of ignoring it.**
  `--workflow-store-path`, `NODUS_WORKFLOW_STORE_PATH`, `workflow_store_path=` and
  `path=` name a SQLite file. With the `local` backend they were dropped without a word,
  so two services given different paths shared one store. The error names the setting to
  remove, and `NODUS_WORKFLOW_STORE_ROOT`, which does move the local store.
  `nodus workflow migrate-store` is unaffected by the variable, except that
  `--to local --store-path ...` is refused for the same reason. An unknown backend name
  in `NODUS_WORKFLOW_STORE_BACKEND` is also one line on the command line now, where
  `nodus workflow runs` and its siblings printed a traceback.

## [6.7.1] - 2027-01-01

### Fixes

- **#1205: a program no longer fails because its bytecode cache could not be written.**
  Runs of one project at the same time wrote each cache entry through one shared temp
  file, and the resulting `PermissionError` or `FileNotFoundError` was reported as the
  program's own failure. On Windows, 12 of 36 `nodus run` processes started together on
  a project with no cache yet failed that way, and 41 of 60 `NodusRuntime` runs on
  threads. Each writer has its own temp file now, `deps.json` is replaced whole rather
  than rewritten in place, and a write that still fails means the module is compiled
  again next time. A program with no workflow also runs when `.nodus/` cannot be written;
  a workflow still saves its run state there, unless `NODUS_RUN_STATE_ROOT` names another
  directory.

- **#1206: a load no longer fails when its cache entry goes away part-way through.**
  Each entry was read twice, and a load failed with "not available for compilation" if
  another run replaced it, or `nodus cache clear` removed it, in between. It is read
  once.

- **#1207: resuming with a payload, and any replay, use the workflow runner the VM
  belongs to.** Both used the process's default runner instead. With two services in one
  process, the first answered "not found" for its own runs once the second had started,
  because it looked in the second one's store. A resume without a payload was already
  right.

## [6.7.0] - 2026-12-10

### Fixes

- **GHSA-v7q6-mggc-hf2m (security): programs running at once no longer get each other's
  output.** A run collected what its program printed by replacing `sys.stdout`, which is
  one per process. So with two runs on different threads, a program's output was returned
  in the other's result, or in neither, and one program's output counted against the
  other's `max_stdout_chars`. When they ended out of order, `sys.stdout` was left
  replaced, and everything the process printed afterwards was lost. Affected: `nodus
  serve` when FastAPI is not installed, where one client could be sent another's output,
  and a host that runs `NodusRuntime` on more than one thread. Each run has its own now.

  **Not additive: a thread a host starts itself no longer prints into the result.** If a
  tool handler starts a thread and that thread prints, the text goes to the process's own
  stdout and not into `result["stdout"]`. What the handler prints on its own thread is
  still in the result, and so is an agent handler's. A host that wants the rest should
  return it.

  **And clients of `nodus serve` no longer run each other's steps.** A resume, replay or
  event delivery that named no session ran on whichever VM ran last, so two at once
  shared one, and a client's steps could run in, and print into, another's request. Each
  runs on its own VM now. Two requests for the same session take turns. `/graph/run`
  could also answer with the graph id and tasks of another request's run.

  **And a session's memory on `nodus serve` is no longer open to requests that do not name
  it.** `/memory`, `/tool/call`, `/agent/call`, `/runtime` and `/runtime/events` used
  whichever VM ran last, a session's included, so any client could read, change or delete
  its memory and read its events. They take a `session` now.

  **Not additive: a client that uses a session has to name it on those requests too.**
  Running code in a session and then calling `/memory` without naming it used to reach
  that session's memory. It now reaches the server's shared memory instead, with no error.

- **#1199: a workflow step can sleep, receive or wait under `nodus serve`.** Any step
  that suspended failed with `Task yielded during graph execution`, on the first run or
  on a resume, though `nodus run` ran the same program. It also works on a worker. Without
  a worker registered, independent steps under `nodus serve` now run concurrently, as they
  do under `nodus run`.

- **#1200: `nodus check` no longer rejects a variable that starts as `nil`,** or is set to
  `nil`, or changes between `int` and `float`, unless it is annotated. It took the type
  from the first value, so `let found = nil` then `found = "x"`, and `let total = 0` then
  `total = total + 0.5`, were errors. It also took `int / int` to be a float and a `catch`
  variable to be a string.

## [6.6.1] - 2026-12-09

### Fixes

- **#1194: a tool called from a workflow step or a coroutine can run for as long as it
  needs.** In 6.6.0, a tool whose handler is a Nodus function failed with `Task yielded
  during graph execution` once the running slice reached 1,000 instructions. #1191 had
  moved handlers onto the program's VM, where the scheduler's time slice applied to code
  that cannot be interrupted. `cb.call` and the `tool_invoke` builtin had the same fault
  before 6.6.0.

## [6.6.0] - 2026-12-09

### Fixes

- **#1190: a coroutine that fails inside a workflow step no longer ends the run.** If a
  coroutine a step had spawned failed, the whole workflow stopped there: the steps after
  it were left `abandoned`, `failed` was `[]`, and nothing said why. A step waiting on
  that coroutine was never resumed, so its `catch` did not run and the program exited 0.
  The same happened to a step that failed or retried while another step was inside a
  nested `run_graph`. The run now carries on; the failure is reported in
  `spawned_errors`, or raised where it is waited on, and there it fails the step.

- **#1190: a workflow or graph that ends with a step unfinished is an error.** It was
  reported as a success with that step `abandoned`, which is what hid #1190 and #1191.
  `run_workflow`, `run_goal` and `run_graph` now return a `workflow_error` naming the
  steps.

- **#1191: a workflow, goal or graph declared in an imported file runs.** Its steps never
  ran, and it reported success, whoever started it. A task graph a module built and ran
  itself failed the same way when called from top level.

- **#1191: a tool whose handler is in an imported file runs its own code.** Registered
  from that file and invoked from a workflow step, it ran whatever function the entry file
  had at that address: `tool.invoke` could reach `tool.unregister`. A handler now runs on
  the program's VM instead of one made for the call.

## [6.5.0] - 2026-12-08

### Fixes

- **#1177: documented `--time-limit` values are in seconds.** `examples/tiny_vm.nd`
  (`15000`), `examples/benchmark.nd` (`5000`), `docs/projects/PROJECTS.md` (`30000`) and
  seven commands in the agent skills under `skills/` (`5000`) gave milliseconds, but the
  flag takes seconds, so each set a limit of hours. They still ran, and taught the wrong
  unit: scaling `5000` down to `500` set eight minutes, not half a second. They now read
  `10`, `5`, `30` and `5`, with the unit beside them. `tests/closed_issues/issue_1177.py`
  fails on a documented value of 1000 or more.

- **#1176: a `nodus dap` launch runs to the first breakpoint unless it asks for
  `stopOnEntry`.** Every launch paused on the program's first line with reason
  `entry`, and the adapter had no `configurationDone`, so in VS Code a launch with a
  breakpoint stopped on line 1 and reached the breakpoint only after Continue. The
  adapter now follows the standard handshake: it reports
  `supportsConfigurationDoneRequest: true`, `launch` loads the program and holds it at
  its first line, and `configurationDone` (which VS Code sends after its
  breakpoints) starts it. `stopOnEntry: true` keeps the old pause. A client that
  never sends `configurationDone` now leaves the program waiting. `nodus debug` is
  unchanged: it still starts paused. **That is a row for
  `docs/migration/what-can-stop-working.md` in the release that ships this**, so that
  release is a minor: a DAP client that ignores `supportsConfigurationDoneRequest`
  stops running the program.

- **#1179: `nodus dap` can debug a program that imports anything.** The adapter's
  `launch` compiled the program with `ModuleLoader.compile_only`, which does not load
  imports, so the first use of an imported name failed with `Undefined variable` and the
  session ended; in VS Code, Debug File failed on any file with an import. The program
  now loads through `load_module_from_source`, as `nodus run` and `nodus debug` load it:
  imports are bound, breakpoints after them stop, and the debug console can evaluate
  imported names. A program that does not compile, or whose import is missing, still
  fails the `launch` request. **The sibling in `nodus debug`:** its entry stop paused on
  the first imported module's first instruction (shown as `<unknown>`), before the
  program. The entry stop now waits for the program's own code, using the loader's
  record of whether an import is running (`running_import`, #1021); an imported
  module's top-level code has run by then.

## [6.4.0] - 2026-12-06

### Fixes

- **#1160: a schema's `"integer"` (`int`) accepts a whole number written in
  Nodus.** Every number literal without `i` is a float, so `tool_invoke("t",
  {x: 21})` against an `"integer"` property was refused with "argument 'x' must
  be an integer", while the handler would have received the `int` 21 (F31). The
  tool checker (`schema_contract.check_json_type`) and the syscall/extension
  checker (`nodus_lang_schema.validation.validate_payload`) each tested
  `isinstance(value, int)`; both now ask one `is_json_integer`, which takes a
  non-bool int or a finite whole-number float. A syscall handler receives the
  accepted value as an `int` (`coerce_integers`), as a tool or host function
  already did. `register_function` checked the converted value and was right
  all along. `21.5` is still refused everywhere.

- **#1167: a syscall reads a record payload by its fields, and refuses a payload
  that is neither a map nor a record.** `syscall("sys.v1.memory.get", {key:
  "a"})` (a record, the form most Nodus code writes) reached the handler as `{}`
  and returned "Missing required field: 'key'"; only the map form `{"key": "a"}`
  worked. The `syscall` builtin and `call_syscall` each replaced a non-`dict`
  payload with `{}`. Now `call_syscall` alone decides: a record is read as a
  tool's args are (`schema_contract.as_dict`), and anything else returns an error
  envelope, "Syscall payload must be a map or record, got nil". **A syscall
  called with `nil` or a list used to run as if given `{}`**; a syscall with no
  required fields called that way now returns an error, so pass `{}`.

- **#1164: with the `tool` group withheld, a guest cannot see host tools, and no
  tool record carries its `handler`.** Under `NodusRuntime(extensions=[])` a
  host tool (`runtime.tool_registry.register(...)`) could not be invoked since
  6.3.0 (GHSA-23q4-82vg-4x2v), but `tool_list`, `tool_lookup` and `tool_has`
  still returned its name, description, schema and metadata, `tool_unregister`
  removed it and returned it, and a `tool_register` of its name quoted its
  description in the conflict. Each verb read the registry itself. Now all six
  ask one `_hidden_from_guest`: the tool is absent from the list, reported not
  registered, cannot be removed or shadowed, and `tool_invoke` raises the group's
  refusal before checking arguments, so a validation message cannot describe it.
  Separately, the record a guest receives from any of them omitted only
  `_`-prefixed keys, so a host tool's entry printed the host's Python function
  (`<function <lambda> at 0x...>`). **`handler` is no longer in that record, for
  guest tools too**; call a tool with `tool_invoke`. The host's own
  `runtime.tool_registry` view is unchanged. A host with the `tool` group
  present sees no difference except the missing `handler`.

- **#1132: the deadline tests no longer fail on a stall, and `nodus serve`'s
  resume and replay routes get a fresh deadline per request.** #1132 recurred on
  PyPy CI after its clock fix, and the clock was not the cause: the deadline is
  checked every 100 instructions, so one stall longer than the 200 ms margin (a
  JIT compile, a GC pause) between two checks let the test's 400 ms loop end
  first, and the run kept `ok: true`. One 450 ms stall injected mid-loop
  reproduces it on CPython.

  **That is the deadline's design, now written down and pinned: it stops a run
  that is still working, and does not fail one that has finished.** A check at
  exit, as #999 added for the memory ceiling, was tried and reverted: it failed
  ordinary `nodus workflow run` and `run_workflow_code` runs on CI, because the
  200 ms CLI and runner default also covers compiling and store I/O, which run no
  instructions. The tests that need a timeout now use a loop that ends 4.8 s past
  the deadline, which no stall covers. The decision is recorded in
  `VM.execute`'s docstring, and `tests/test_two_execution_paths.py` asserts both
  halves.

  Trying the exit check exposed a real defect: **`nodus serve` resumed and
  replayed runs on a reused VM carrying the deadline of the run that built it**,
  long past, so a resumed step longer than one check interval timed out at once.
  `_apply_runtime_policies`, the service's one place for a VM's bounds, now sets
  a fresh deadline from the server's `timeout_ms` for every request.

### Tooling

- **`check_publish_drift` no longer reports line endings as drift.** At the 6.3.0
  cut it reported nodus-sdk (7 files) and nodus-workflow-ai as drifting from what
  they had published that day; every file was identical once `\r` was removed,
  because the sdists were built on Windows with CRLF and the checkouts had LF.
  The published sdist, the published wheel and the checkout now all hash through
  one `_digest`, which normalises CRLF to LF. A real content change, or a bare
  `\r` inside a line, is still drift. `tests/test_publish_drift_line_endings.py`
  drives `_compare` against an in-memory sdist, with no network.

## [6.3.0] - 2026-12-05

### Security

- **GHSA-q4rf-c4xg-8hf5: code run through `nodus_execute` carries the calling
  program's authority.** `tool_call("nodus_execute", {"code": ...})` built a fresh
  VM with the CLI's defaults, so a guest refused `subprocess_run` by
  `NodusRuntime()` or `nodus serve` could pass the call as source and have it run,
  and `allowed_paths`, `allow_env`, `allow_network`, a `capability_policy` and the
  step budget were escaped the same way. `call_tool` now hands the tool the
  calling VM, and `run_source(parent_vm=...)` derives the new VM from it with
  `derive_child_vm`, as every other derivation site does. Called from the host
  with no calling VM, it is unchanged. The advisory carries the details and is
  published with the release. `tests/test_derived_execution_authority.py` covers
  `NodusRuntime`, `nodus run --allow-paths` and `nodus serve`.

  **Not additive.** Code that relied on `nodus_execute` running with more than
  its caller now gets the caller's refusal. Grant the capability to the caller.

- **GHSA-23q4-82vg-4x2v: `extensions=` withholds a surface everywhere the guest's
  code runs.** It replaced the withheld builtins on the top-level VM only, so a
  function in an imported module, `std:tools` and `std:agent` among them, ran
  with the whole surface. `extensions` is now in `AUTHORITY_ATTRIBUTES`, read
  from the VM's installed stubs (no new instance attribute). Separately,
  `tool_invoke` reached tools the host registered with
  `runtime.tool_registry.register(...)` with the `tool` group withheld; it now
  refuses them with the group's error, and still runs guest-registered tools.
  `DOMAIN_SURFACE_DIVERGENCES` and `docs/guide/embedding-nodus.md` said
  `tool_invoke` reached only guest tools; both are corrected.

  **Not additive.** A module function, or a host tool through `tool_invoke`, that
  used a surface `extensions=` left out is refused. Add the group.

### Tooling

- **`nodus_gate --closed-issues --installed` accepts a relative interpreter path.**
  `--installed .venv-validation/Scripts/python.exe`, as `release-sequence.md`
  writes it, failed with `could not run ...: [WinError 2]`: the interpreter was
  run from an empty probe directory, and later from the copied tree, where a
  relative path names nothing. It failed as a refusal, so no run was misreported.
  The path is made absolute once, where the phase receives it. Found at the 6.2.0
  cut.

## [6.2.0] - 2026-12-04

### Security

- **GHSA-6qxw-vwfr-mxqv: import paths of every form are confined to the project
  root.** The containment check in `resolve_import_path` now runs once on the
  normalised path, for every non-`std:`, non-package import, in the CLI,
  `NodusRuntime(project_root=...)`, the LSP and the tooling loader alike. The
  advisory carries the details and is published with the release.
  `tests/test_import_containment_all_forms.py` covers both modes, and that
  paths inside the root still resolve.

  **Not additive.** An import that resolved outside the project root now
  fails with `Invalid import: path ... escapes the project root.` Move the
  module inside the project, or install it as a package.

### Changed

- **`nodus.tooling.loader.run_source()` is now due for removal in 7.0.0, not
  v4.0.** Its `DeprecationWarning` had promised removal in v4.0 since 3.0.1,
  and the function survived three majors. The removal is re-dated rather than
  done in a minor, and registered in `staged_flips.json` as
  `loader-run-source` (tracked in #1138), so `nodus_gate --flips` holds the
  promise. It still works and still warns; use `NodusRuntime(...).run_source(...)`.

  `nodus check --staged` lists it under a new `[host API]` label: a change to
  the Python API that `.nd` source cannot reach and a run report cannot
  observe. It is not counted as "could not be checked", and does not prompt for
  `NODUS_STAGED_FLIP_REPORT`. A clean project now reads "No behaviour changes
  are staged for 7.0.0 in .nd source; the host API change(s) above affect
  embedders." A register entry declares this with a `host_api` field.

### Fixes

- **#1145: every hidden command is an alias of a visible one.** The hidden
  commands were described as legacy aliases, and four were aliases of nothing:
  `workflow-plan`, `workflow-checkpoints`, `goal-plan` and `goal-resume` had no
  visible form, and the workflows guide told users to run them. `package-list`
  and `test-examples` were hidden too, though no other command lists packages
  and `llms.txt` points users at `test-examples` to check an install. Now
  `nodus workflow plan <file>` and `nodus workflow checkpoints <graph_id>` exist,
  running the same code as their hyphenated forms, which stay as hidden aliases;
  and `goal-plan`, `goal-resume`, `package-list` and `test-examples` appear in
  `nodus --help`, each with a stability row. `tests/closed_issues/issue_1145.py`
  fails for a hidden command that does not name an existing visible form.

- **#1144: a command's usage line names its arguments.** `nodus memory-get
  --help` printed `Usage: nodus memory-get`, with no `<key>`, and so did
  `memory-put`, `memory-delete`, `tool-call`, `agent-call`, `snapshot` and
  `restore`. The usage line is the command table's `signature`, and theirs named
  only the command, while the parser knew they took an argument and `cli.py`
  printed the full form when it was missing. They now read, for example,
  `memory-put <key> --json <value>` and `snapshot <session>`. `nodus --help`
  widens each group's column to its longest signature, which also realigns the
  Execution, Project and Tooling groups, already ragged where a signature was
  wider than the fixed 18 columns. `tests/closed_issues/issue_1144.py` fails for
  any command that takes an argument and does not show one.

  Found alongside: tests that read a source file through `nodus.__file__` named
  the repo root whenever the repo-root `nodus.py` shim held `nodus`, which
  depends on test order. They use `nodus.__path__[0]` now, and a test refuses
  `nodus.__file__` in a closed-issue test.

- **#1143: `nodus --help`, `LANGUAGE_SPEC.md` and `EMBEDDING.md` point at the
  stability index instead of restating it.** Each kept its own copy of the
  tiers, and each had drifted. The `--help` footer called orchestration
  (workflow, goal, coroutine, channel) Experimental, which the index has had as
  Mostly Stable since 4.0.5, and "stdlib I/O" Stable, where `std:http`, `std:env`
  and `std:subprocess` are Experimental. The spec gave Coroutines, Channels and
  Projects And Packages their pre-4.0.5 tiers, and `EMBEDDING.md` §10 called
  every constructor parameter stable. The footer now lists the tier names and
  sends the reader to `nodus stability`, which a test holds to the index
  (#1098); each of the spec's fourteen `Stability:` lines names the index rows
  it relies on; and §10 points at the index's §3. `tests/closed_issues/issue_1143.py`
  fails if a tier is written back into any of them, or if a pointer names a row
  the index no longer has.

- **#1142: `nodus worker`, `snapshot`, `snapshots` and `restore` report a missing
  server in one line.** With no `nodus serve` listening they printed a raw
  `ConnectionRefusedError` traceback. Each made its own HTTP requests; they now go
  through the helper #1141 added for the memory, tool and agent commands, so all
  ten server clients print `Error: cannot reach a Nodus server at HOST:PORT (...)`
  and exit 1, and a worker whose server goes away mid-run does the same. The old
  `_json_post`/`_json_get` pair is gone, which also retires two tracked entries
  in `tools/shape_manifest.json` (an HTTP helper duplicated between the CLI and
  the server), and a test checks that `cli.py` opens a connection in one place
  only. The worker also flushes its `worker_id=...` line:
  piped to a supervisor or a log collector it sat in the output buffer, so the id
  never appeared.

- **#1141: `nodus memory-*`, `tool-call` and `agent-call` talk to a running
  server.** They acted on the CLI process's own memory store and registries,
  which end with the process: `nodus memory-put k --json '"v"'` printed `"v"`
  and the next `nodus memory-get k` printed `null`, and `agent-call` could never
  succeed, since no CLI process can register an agent. The only test ran the
  commands inside one process, where the store survives. They are now clients of
  `nodus serve`, which holds the store and registries for its lifetime and
  already serves each operation (`/memory`, `/memory/{key}`, `/tool/call`,
  `/agent/call`), and take `--host`, `--port` and `--auth-token` like
  `nodus snapshot`. With no server listening they print `Error: cannot reach a
  Nodus server at HOST:PORT (...)` and exit 1, with no traceback. The stdlib
  server's `DELETE /memory/{key}` now decodes the key, as the FastAPI route does,
  so a key with a space can be deleted.

  **Not additive.** The six commands need a running server. Without one they
  exit 1 where they used to succeed against a store that was then discarded, so
  nothing they did outlived the command. Start `nodus serve` and point them at it.

- **#1116: `--help` lists every option a command accepts.** The parser reads
  its flags from the command table in `cli/commands.py`, while the help is
  written by hand beside it. Nothing checked that every accepted flag was in
  the help, and they had drifted. These all worked but were not listed:
  - `nodus workflow cancel --key`, which names a durable coroutine;
  - `workflow sweep --rebuild-effects`;
  - four `workflow runs` filters;
  - the `--path` alias on store subcommands;
  - `run --trace-json`, `--trace-file` and `--compile`;
  - `init --project-root`.

  `nodus test --format json` was also missing from the format list. Commands
  with no hand-written help said only that none had been written; they now
  list the flags from the table. A new test checks that every declared flag
  of every visible command appears in its help. The one exception is
  `check`'s trace flags, which `check` declares only so it can refuse them by
  name. The other two directions of this check already existed.

- **#1115: a module's exports enumerate in sorted order.**
  `rt.module_fields(m)` listed a module's exports in an order that changed
  from run to run, such as `["clamp", "get", "coalesce"]` and then
  `["coalesce", "clamp", "get"]`. The exports dict was built by iterating a
  set of names, and a set of strings is ordered by the process's hash seed.
  `ModuleLoader._build_exports` now builds it sorted, so every enumeration of
  a module's exports agrees across runs and processes. The older
  `tooling.loader` path sorts its alias maps the same way. The test runs
  separate processes under different hash seeds.

- **#1114: a directory passed to `std:fs` is reported as a directory on
  Windows too.** Windows raises `PermissionError`, not `IsADirectoryError`,
  when a directory is opened or removed as a file. `fs.read` and
  `fs.read_bytes` checked for a directory in that branch, but `fs.write`,
  `fs.write_bytes`, `fs.append` and `fs.delete` did not. So on Windows they
  said `permission denied: "d"` for a directory, where Linux said
  `expected a file, got a directory` (`cannot delete a directory with fs.delete`
  for `delete`). All six now ask one helper, and a real permission failure
  still says `permission denied`. The test forces the Windows error, so it
  runs on CI's Linux runners as well.

- **#1113: an import or re-export of a name that is not exported names the
  file that asked.** Take `import { hidden } from "./base"` or `export { hidden }
  from "./base"`, where `base.nd` does not export `hidden`. The import error took
  its line and column from the import statement but its path from `base.nd`, so
  it pointed at `base.nd:3:1` for a `base.nd` two lines long. It now points at
  the importing or re-exporting file, and the message still names the module
  that lacks the name. `nodus run`, `nodus check` and the older
  `tooling.loader` path are all fixed.

- **#1112: `sleep`, `recv` and `yield` reached through a module call from top
  level give their own refusal.** Outside a coroutine they refuse with a
  message saying what to do (`sleep(ms) outside coroutine — wrap your code in
  spawn(...)`). When they were reached through a module call from top-level
  code, they failed instead with the internal `Task yielded during graph
  execution`. Examples: `async.sleep(1)`, a user module's `recv`, and a
  callback passed to `col.map` or nested in a list. The call runs in a
  temporary coroutine, which the suspension tried to suspend. #1086 fixed the
  same thing for the auto-run `main()`. `VM.run_closure_for(asker, ...)` now
  decides it once: the temporary coroutine stands in for top level exactly
  when the code that made the call was outside a coroutine. The module call,
  the closure proxy and the foreign-closure fallback all go through it. So do
  the builtins that call back into Nodus, which were the same door: an
  iterator's `__next__`, a tool handler, and `std:retry` and
  `std:circuit_breaker` callbacks. Inside a coroutine these calls still run in
  the coroutine's own loop and suspend. A module function called through a
  variable inside a coroutine still meets the temporary-coroutine error, as
  before, and the #1050 tests now drive that case.

  **Not additive, text and catchability only.** From top level the error is
  now the `... outside coroutine` refusal, and like that refusal at top level,
  a `try` inside the same module call catches it. Before, nothing inside the
  call could catch it.

- **#1111: a named retry policy works.** `retry.call(f, {"name": "..."})` and
  `@retry(name: "...")` called `resolve_retry_policy(name.upper())`. That
  function is keyword-only and takes an execution type, not a policy name, so
  every named policy failed with `resolve_retry_policy() takes 0 positional
  arguments but 1 was given`. A name now selects one of nodus-retry's named
  policies, read from the installed package and matched case-insensitively:
  `flow_node_default`, `agent_low_medium`, `agent_high_risk`,
  `async_job_default`, `nodus_scheduled_default` and `no_retry`. An unknown
  name is refused with the known ones listed. A name given together with other
  fields is refused instead of the fields being dropped. Needs
  `nodus-lang[retry]`, as `retry.call` always has.

- **#1109: re-throwing a caught error raises that error again.** `throw e` in
  a `catch` treated the error record like any structured value. The outer
  handler got kind `"thrown"`, the record as its payload, and the line and
  stack of the `throw e`. So it could not match on the kind (`"type"`,
  `"io_error"`), and it did not know where the error had happened.
  `try`/`finally` without `catch` compiles to a catch that re-throws (#415),
  so it lost the inner frame too. A record that a catch hands out is now
  marked, and throwing it raises the error it describes. The kind, message,
  payload, line and stack come from the record as it stands, so an edit such
  as `e.message = "context: " + e.message` is kept. Throwing any other value,
  including `copy(e)`, is unchanged. The interpreter and compiled code share
  the one `THROW` path. Decided by the maintainer on 2026-12-02; the spec's
  "all explicit throws are `thrown`" now names this exception.

  **Not additive.** An outer handler that matched `err.kind == "thrown"` on a
  re-thrown error now sees the original kind, and one that read
  `err.payload.kind` to recover it gets `nil` (the original payload) instead.

- **#1107: `NodusRuntime.shutdown()` and `reset()` kill every run's spawned
  processes.** `subprocess_spawn` records each process on its VM, and
  `shutdown()`/`reset()` drained only `active_vm()`, the most recent run's VM.
  A process an earlier `run_source` on the same runtime had spawned kept
  running after `shutdown()`, despite the docstring promising "kills any
  subprocesses started by subprocess_spawn". Every VM the runtime builds
  (`run_source`, `run_file`, `new_vm`, and the sweep VMs) now appends to one
  list the runtime owns, and that list is what is drained. A process that
  has exited, with its output pumped, is dropped from the list when the next
  VM is built. Otherwise a long-lived runtime that never resets would keep an
  entry for each process it ever spawned. Separate runtimes still have
  separate lists.

- **#1108: `std:tools.has` asks the same registry as `execute`.** `std:tools`
  is the adapter for Nodus's own four tools (`nodus_execute`, `nodus_check`,
  `nodus_ast`, `nodus_dis`); `execute`, `available` and `describe` answer
  from them. `has` was added in #238 as a copy of `std:tool.has` and looked
  in the `std:tool` registry instead. So after
  `tool.register({name: "myapp.greet", ...})`, `tools.has("myapp.greet")` was
  true while `tools.execute("myapp.greet", ...)` returned `Unknown tool`.
  Meanwhile `tools.has("nodus_ast")` was false even though `available()`
  listed it. `has` now asks through `describe`, so the two cannot disagree. A
  non-string name is still `false`. `std:tool.has` is unchanged. The README
  and the stability index said `std:tools` reaches tools the embedding host
  registers. It does not: host and script tools belong to `std:tool`. The
  standard-library guide's section is rewritten to say so.

  **Not additive.** `tools.has(name)` for a name registered with `std:tool`
  is now `false`; use `tool.has(name)` for that registry.

- **#1110: a refused resume, replay, goal resume or graph resume is a failed
  result.** The workflow runner answers a refused call by *returning*
  `{"ok": false, "error": ...}`. Examples are a run that does not exist, a
  checkpoint alone on a waiting run, a payload that fails its schema, and a
  run another process has claimed. `nodus.tooling.runner` wrapped that answer
  in a success result, so the caller saw an outer `ok: true` with the refusal
  nested in `result`. Anything that checked `ok` read a refused resume as one
  that worked: `nodus serve`'s `/workflow/resume`, `/workflow/replay`,
  `/goal/resume` and `/graph/resume`, and every embedder of the module. Only
  the CLI looked inside (#920). The runner now makes that decision once. The
  outer `ok` is `false`, `error` is a `workflow_error` with the refusal's
  message, and the answer stays under `result`. The CLI prints the same JSON
  and exits 1 as before.

  **Not additive.** A client that checked the outer `ok` now sees `false` for
  a refusal, where it saw `true`. A client that read `result["result"]["ok"]`
  is unaffected.

- **#1106: a cached run checks where each import resolves.** The bytecode
  cache is keyed on the importing file's path and modification time, and its
  staleness check followed the modification times of the files the imports
  had resolved to. Neither changes when a module is added at a path that
  resolves first. So after one run, a project-local `m.nd` added next to a
  cached `.nodus/modules/m/`, or a `.nodus/modules/<name>/` copy added after an
  installed package, was ignored until the importing file was touched. This
  broke the documented "local always wins". `.nodus/deps.json` now records
  each import as written next to what it resolved to, and a cached run asks
  `resolve_import_path` again for each. An unchanged project still runs from
  the cache. An entry written by an earlier version has no record of the
  imports, so it recompiles once.

- **#1119: `nodus test` fails a case whose spawned coroutine failed.** A case
  that spawned a coroutine which failed, with nobody waiting on it, was reported
  as passed, and `nodus test` exited 0. The trace was printed above the summary
  and nothing else noticed. The runner now reads the record #1117 added,
  `Scheduler.spawned_failures()`. A failure that settles while a case runs,
  including during its hooks and fixtures, makes a passing case an error
  (`a spawned coroutine failed: <message>`). One that settles outside every
  case (top-level code, `before_all`, `after_all`) is reported once against the
  file, and `--filter` does not hide it. A case that already failed keeps its
  own failure, and an async case's own body is not counted twice.

  **Not additive.** A suite that passed with a coroutine failing in the
  background now fails. To expect a failure, `wait(task)` on it and check
  what is thrown.

- **#1117: `nodus run` exits 1 when a spawned coroutine fails with nobody
  waiting on it.** The failure was printed to stderr and the program carried
  on to the end, so the run exited 0. A script or CI step testing the exit code
  read every such failure as success. `nodus run`, `nodus profile` and
  `nodus debug` now print `Error: N spawned coroutine(s) failed (reported
  above).` and exit 1. The record is one list,
  `Scheduler.spawned_failures()`, which the CLI and `NodusRuntime` both read.
  It is now cumulative for the run. `run_loop()` used to empty it on every
  call, so an embedded `spawned_errors` lost the failures from any earlier
  `run_loop()` in the same program. `run_loop()` still returns only the
  failures from its own loop. A failure joined with `wait(t)` still goes only
  to the waiter, and an embedded `result["ok"]` is still `true`. A workflow
  step's failure does not change the exit code, because `run_workflow` returns
  it in `failed`. A step attempt that is retried is no longer listed in
  `spawned_errors`; a step that failed twice and then completed listed two
  errors. `nodus test` is covered by the #1119 entry.

  **Not additive.** This reverses the "exit 0" recorded in
  `docs/design/v5/06-task-handle.md` and `FAILURE_AND_DEGRADATION_MODEL.md`
  §9.1; the maintainer decided it on 2026-12-02. A program that tolerates a
  coroutine failing should catch the error inside the coroutine, or `wait(t)`
  for the task and catch it there. Reading `run_loop()`'s return value no
  longer keeps the exit code at 0.

- **#1102: `rt.typeof` returns `"float"` for a whole-number float, as `type()`
  does.** `rt.typeof(1.0)` and `rt.typeof(42)` returned `"int"`: the function
  kept its own copy of `type()`'s classification, and the copy still sorted a
  float by its value, as before 3.0 made int a type of its own. The standard
  library guide already said `"float"`; two tests pinned `"int"`. `typeof` now
  asks `type()` and adds only `"module"`, so the two cannot disagree again. A
  byte string, which `typeof` called `"unknown"`, is now `"bytes"`, as in
  `type()`.

  **Not additive.** Code that branched on `rt.typeof(x) == "int"` to find a
  whole number now sees `"float"` for a float; test `type(x) == "int"` for an
  integer value, or `x == math.floor(x)` (`std:math`) for a whole one.

- **#1101: a `let` in a top-level block shadows a global instead of
  overwriting it.** Module-level code has no frame, so a top-level block's
  locals are stored by name next to the globals, and `let x = 10i` inside a
  top-level `if`, `for` or `while` wrote the global `x`: after the block,
  `x` was 10 where the same code in a function left it 1. `for` loop
  variables, `catch` variables, destructuring and a nested `fn` took the same
  path, and so did imported modules. A block local that shadows a visible name
  is now stored under a name of its own, decided once in the symbol table.
  The self-hosted compiler (`examples/selfhost/compiler.nd`) has the same
  change, and its parity fixture now covers it.

  **Not additive.** A program that relied on the overwrite now sees the outer
  value after the block; rename the block's variable or assign without `let`
  (`x = 10i`), which still writes the global. A closure created in a top-level
  block that names a shadowed variable is now the #416 compile error, `Cannot
  capture 'x'`, as it already was for a block local that shadows nothing. It
  used to resolve past the shadow to the global, which was the same variable
  only because of this bug. Move the block into a function.

- **#1098: `nodus stability` agrees with `LANGUAGE_STABILITY_INDEX.md`.** It
  printed text written on 2026-05-31 that never moved with the index: it listed
  `break` / `continue` as not implemented (they shipped in 4.1.0), called
  coroutines, channels and the workflow DSL experimental (Mostly Stable since
  4.0.5), left out `match`, and pointed an installed user at three
  `/nodus-*-freeze` commands that exist only in this repo's `.claude/`. The
  summary is data now (`nodus.cli.stability`), each line naming the index rows it
  covers, and a test parses the index and fails on any tier that differs. It ends
  with a link to the index pinned to the installed version. The index gains the
  `std:loop` row it never had (added 5.11.0), and its compound-assignment note no
  longer says closures need the map-mutation pattern (untrue since 5.8.0, #671).

- **#1064: `nodus add <package> "<constraint>"` honours the constraint.** It
  was dropped: `add` pinned the latest local-registry version exactly, even
  when the range excluded it, and exited 0. The constraint is now written to
  `nodus.toml` as given, and the newest version it admits is installed. It is
  checked first, with the matcher `install` uses, so a constraint nothing
  satisfies, or one that does not parse, is refused before the manifest
  changes. Without a constraint, `add` still pins the latest version.

  **Not additive, so the next release is a minor.** An argument past the
  constraint, as in `nodus add pkg "^1" stray`, is refused by name; so is a
  second package to `nodus remove`, which used to remove the first and ignore
  the rest. Both exited 0 before. This is the positional form of the unknown
  flag refusal in 5.12.0 (#791).

- **#1092: `math.pow` and `math.idiv` errors are in Nodus's words.**
  `math.pow` put CPython's exception text into `err.message` (`math.pow error:
  math range error`, `... math domain error`), which the Replace contract in
  `docs/policy/error-surfaces.md` rules out. It now says `math.pow overflow:
  result is too large`, or `math.pow domain error:` followed by the reason
  (zero to a negative power, a negative base with a fractional exponent).
  `math.idiv`'s type error said "got float" whatever it was given; it names
  the actual types (`got string`, `got int and bool`). Kinds are unchanged,
  and every message for a float argument reads as before. `math.log` had the
  same interpolation on a path its argument checks make unreachable; it is a
  fixed sentence too, and a source check now refuses `{exc}` in a `std:math`
  message.

- **#1084: `nodus profile` sees code in imported modules.** A function imported
  from another file reported its call count and `0.0` ms, and none of the
  instructions it executed were counted, so a profile pointed away from the
  expensive code whenever it lived in a module. Module code runs on its own
  module VM (#987), and only the entry file's VM had the profiler.
  `derive_child_vm` already handed the coverage observer down for the same
  reason (#1015); it hands down the profiler too, so every derived VM is
  covered. Measured: the same 20,000-iteration loop reports 430 ms imported and
  438 ms local, where the imported one read 0.0 ms.

  Also: `--json` puts the program's own output in a new `stdout` field (it was
  dropped; printing it would have broken the JSON), and `nodus profile --help`
  lists the command's options. In `nodus run --help` and `nodus serve --help`,
  `--output-limit` now says it fails the run (it never truncated), and
  `--allow-paths` says paths are separated by `;` on Windows and `:` elsewhere
  (they are split on `os.pathsep`; the help said colon-separated).

- **#1086: `sleep`, `recv` and `yield` in an auto-run `fn main()` give their own
  "outside coroutine" message.** Each failed instead with "Task yielded during
  graph execution", naming a graph the program did not have, while the same
  body called as `main()` at the end of the file got the right message. The
  loader runs `main()` inside the temporary coroutine used for module calls,
  callbacks and graph tasks (#1050), and the three checks asked
  `current_coroutine is None`. That coroutine is now marked as standing in for
  top-level code, and the three ask one question, `VM.outside_coroutine()`.
  Only the message changes: these calls failed before and still fail, with
  the same kind (`runtime`). Everything else an auto-run `main()` does was
  already identical to an explicit call, and is checked to stay so.

- **#1085: `RuntimeEventBus(history=None)` keeps every event, as documented.**
  `None` was also the constructor's default, so it resolved to
  `NODUS_EVENT_HISTORY` or `DEFAULT_HISTORY` (50,000) and there was no way to
  ask for an unbounded history; a negative `NODUS_EVENT_HISTORY`, documented in
  the code as unbounded, ended at 50,000 too. A sentinel default now separates
  "not given" from `None`. Not given still means the environment or 50,000, so
  every `RuntimeEventBus()` is unchanged; only an explicit `None` or a negative
  environment value behaves differently, and both now do what they said. The
  existing `test_history_none_is_unbounded` emitted 200 events, far under the
  cap, which is why it passed on the bug; it now checks the limit itself.

- **#1083: `nodus dis` prints a listing that matches the bytecode.** Three
  defects: every section header was printed first and every body after, so
  each function's instructions sat under `Function main:`; each section was
  numbered from 0 while jump operands are absolute indices, so
  `JUMP_IF_FALSE 8` pointed at the line shown as `7:`; and locations were
  printed whether or not `--loc` was given. The listing now puts each
  function under its own header and numbers every instruction by its absolute
  index, the number a jump names; locations appear only with `--loc`. The same
  formatter feeds `nodus run --dump-bytecode`, the REPL's `:dis` and the
  server's disassemble endpoint, whose text listing changes the same way. The
  structured form keeps its section-relative `offset` and gains an absolute
  `ip`. The listing in `docs/guide/debugging.md` was the defective one, and it
  also predated `ENTER` (5.17.0); it is regenerated.

- **#1071: a capability refusal also names the `nodus serve` flag that grants
  it.** On a server, submitted code calling a withheld builtin was told to
  `pass allow_env=True to NodusRuntime`, an argument a server operator never
  passes. The message now reads
  `... pass allow_env=True to NodusRuntime (nodus serve: --allow-env) to allow it`,
  for `allow_env`, `allow_network` and `allow_subprocess`. It is one message
  for every context, so embedded runtimes show the parenthesis too. The
  keyword stays in the sentence because it is the denial contract downstream
  matches on, and `kind` is still `"sandbox"`.

  **Not additive, text only** (as 6.0.1's error prefix was). A test that
  matched the whole old sentence needs the parenthesis; one matching `kind`
  and the keyword, as documented, is unaffected. A domain extension's refusal
  (`extensions=["workflow"]`) is unchanged: the server has no flag for it.

- **#1077: every command refuses a positional argument it does not read.**
  `nodus install stray`, `nodus run a.nd stray`, `nodus init somewhere` and
  most other commands dropped the extra word and exited 0; nothing passes it
  to the program, so `run a.nd x` never gave the script an `x`. Each command in
  the table (`nodus/cli/commands.py`) now declares how many positionals it
  reads (`max_args`, and `subcommand_args` for `workflow`, `graph` and
  `cache`). Dispatch refuses the rest centrally, before the command's body
  runs, as #791 does for flags:
  `Error: 'nodus run' takes at most 1 argument (usage: nodus run [file]); unexpected: 'stray'.`
  The per-command checks #1064 added to `add` and `remove` are folded into it.
  A command added without a declaration takes no arguments, so it is refused
  by default. `fmt` is still variadic.

  **Not additive.** A command line with an extra word exits 1 where it exited
  0. Anything that passes one, such as `nodus-run-action`'s `args` input given
  a bare word, was already being ignored; remove the word. The usage hint
  after any argument error now reads `Run 'nodus X --help' to see what it
  takes.`

- **#1065: a path dependency that is not a Nodus project is refused with the
  reason, not a bare `[Errno 2]`.** `locallib = { path = "../locallib" }` naming
  a directory with no `nodus.toml` failed `install` and `update` with
  `[Errno 2] No such file or directory: '.../locallib/nodus.toml'`, and a
  missing directory or a path naming a file failed with the same text. Each
  now gets its own message, naming the dependency, the path as declared and the
  manifest that declares it; the no-manifest case shows the `[package]` table to
  add. The check is where every path dependency resolves, so a nested one is
  covered too. The exit code is 1, as before.

- **#1063: `nodus repl` runs every snippet of a session, not only the first.**
  Since 5.4.0, every input after the first failed with `module '<repl>' was
  already compiled from different source by this loader`, so a function
  defined at the prompt could not be called and `let x = 1i` then `print(x)`
  failed. The REPL reuses one module loader per session and resolved each
  snippet's imports under the fixed name `<repl>`. #571 made a reused loader
  refuse different source under one name, which is correct for the loader.
  Each snippet now resolves its imports under its own name, `<repl:N>`.
  Compilation still uses `<repl>`, so bindings and functions carry across
  snippets. An import error now names the snippet: `Import error at <repl:4>`.
  Every earlier REPL test ran a single snippet on a fresh loader. The new tests
  run several in one session, and one drives `nodus repl` through piped stdin.

### Tooling

- **The stability index gives a tier to 46 surfaces that had none.**
  `LANGUAGE_STABILITY_INDEX.md` is meant to classify every public surface, and
  `extern`, the workflow step forms added in 5.x (`each`, `when`, `compensates`,
  `state` options), 25 CLI commands and 13 `NodusRuntime` constructor parameters
  had no row. Each row now gives the release the surface was added in and what has
  changed since, so its tier can be checked against its history. The
  `memory-*`, `agent-call` and `tool-call` commands were classified Internal
  because they did not work from the command line; #1141 then made them server
  clients, Experimental. `tests/test_stability_index_complete.py` fails
  when a visible command or a constructor parameter has no row.

- **`nodus_gate --closed-issues --installed <python>` runs the regression tests
  against an installed wheel.** Gate 4 asked for this, and the way it was done
  tested the source tree whatever was installed: the gate put `src/` on
  `PYTHONPATH`, `tests/conftest.py` and most test files insert it (49 by this
  machine's absolute path), and from the repo `import nodus` resolves to the
  `nodus.py` shim. `.venv-validation` had no pytest either, so the step as
  written had never run. Installed mode copies the tracked tree with `src/` made
  of the installed packages and no shim, so a source assertion reads what
  shipped, and sets `NODUS_TEST_INSTALLED`, which makes `tests/conftest.py`
  import the packages before any test can insert a path and exit 2 if one is not
  installed. Checked by falsification: against the 6.1.0 wheel it fails the 26
  `[Unreleased]` tests whose fixes 6.1.0 lacks; against a wheel built from HEAD,
  all 28 pass. `RELEASE_GATES.md` Gate 4, `PLAYBOOK_PATCH_MINOR.md` Stage 3b and
  the release sequence now use it.

  Tests that passed vacuously or read `src/` by path in that setting were fixed:
  `issue_77` asserted only that an error was absent, so it passed when nothing
  ran; `issue_77`, `issue_975`, `issue_1115` and `test_serve_execution_budget`
  ran the `nodus.py` shim and now run `python -m nodus`; eleven closed-issue
  tests read files from the imported package rather than `src/`.

- **`docs/guide/` checked against 6.1.0 by running its claims.** Every example
  and printed output in the 17 guides was re-run, and the prose checked against
  the code. `ai-primitives.md` was the worst: most of its examples failed. It
  taught `std:effects`, `std:retry` and `std:sys` call shapes that do not
  exist, retry policy keys that are silently ignored, and a circuit-breaker
  key that does not exist. Among the rest:
  - `workflows-and-tasks.md` named CLI commands that do not exist
    (`nodus goal run`, `nodus workflow plan`).
  - `embedding-nodus.md` said `initial_globals` does not inject names and
    `run_file` raises on a missing file. Both are false, and its result-dict
    and error-kind tables were out of date.
  - `real-world-integration.md`'s store setup could not find any waiting run
    since 6.0.0 made SQLite the default store.
  - `library-entry-points.md` taught a `get_nd_root()` that returned the wrong
    directory.
  - `standard-library.md` described `clock()` as milliseconds (it is seconds),
    and `http.post`'s second argument as the body (it is the options map). It
    now lists the functions each module exports that it had left out.
  - `getting-started.md` showed 4.1.1 as the current version, and its guide
    index missed two files.

  All seven allowlisted `ai-primitives.md` blocks now run, and twelve dead
  allowlist entries are gone. Stale `spawn()` advice ("takes a coroutine, not
  a function", false since 5.10.0) is corrected in the shipped skills. Twelve
  bugs turned up along the way. Reported (open): #1106 to #1117.

- **`docs/language/` checked against 6.1.0 by running its claims.**
  `LANGUAGE_SPEC.md` had never been reviewed. It said `nodus check` does not
  check types and that a `--strict` flag would; `nodus check` does check them,
  unannotated variables included, and there is no `--strict`. It also listed
  eight type names of ten, required `catch` before `finally`, said every
  non-string throw keeps its payload (ints, floats and bools do not), listed
  eight of the VM's error kinds, called an import cycle a syntax error, claimed
  an import-depth limit that nothing enforces, showed task options as a record
  `task` refuses, required both goal budget bounds, and said `std:async.parallel`
  runs the event loop. It gains string interpolation, comments, record `==`,
  `@exactly_once` / `@retry`, `extern`, the `run_loop()` rule, `spawn(fn)` and the
  newer workflow forms (parameters, `each`, `when`, `compensates`, state options,
  `on` / `allow_failure` / `returns`). `DESIGN.md` described compile-time,
  flattened imports, replaced by runtime module objects in 0.4.0, and a compiler
  with "minimal optimization"; `LANGUAGE_VISION.md` called 4.1.1 current and 5.0
  planned. `FORMAT.md` gave the map rule with unquoted keys (a record), an `Int`
  return type (a syntax error since 6.0.0) and the wrong place for a trailing
  comment, and now states the rules for annotations, `match`, `else if`, option
  blocks and step-modifier order. Four `STYLE_GUIDE.md` examples did not parse
  or run. Two bugs were found and filed, not fixed here: at module top level a
  block's `let` overwrites an existing global (#1101), and `rt.typeof(1.0)`
  returns `"int"` (#1102). The stability index's annotations row and
  `nodus stability` no longer point at `--strict`.

- **`docs/migration/what-can-stop-working.md`: every change since 5.0.0 that
  can break a working setup, release by release.** The table was in
  `.claude/commands/release-sequence.md`, a maintainer file that
  `COMPATIBILITY.md` and `CLAUDE.md` sent users to. It moved to the migration
  guides, with a "read before upgrading" section and the two superseded
  releases (5.0.3, 5.7.0). It gains two rows it never had, both from 5.0.3: two
  `NodusRuntime`s in one process no longer share `memory_put` state (#185,
  `share_process_state=True` restores it), and a bare `VM()` is capped at 10,000
  frames (#387). Releases with nothing to list (5.0.1, 5.0.2, 5.0.4, 5.2.0,
  5.7.1, 5.9.0, 5.15.1) are named with the reason, and
  `tests/test_migration_upgrade_table.py` fails if a released version is in
  neither table, or if a copy of the table reappears in the maintainer file.
  `docs/migration/README.md` says which guide covers which upgrade path, and
  `llms.txt` lists the 5.0, 6.0 and new guides.

- **`docs/onboarding/` checked against 6.1.0, and the doc gate now scans it.**
  `NODUS.md`, which `llms.txt` links as the project summary, said the current
  version was 4.1.1, listed `foreach` (removed at BUG-014), called channels
  typed and `std:fs` "full filesystem access" (it is confined to the project
  root), counted 32 companions where the ecosystem guide counts 36, and said
  `nodus test` finds `test_*.nd` files (only `*_test.nd`). Its embedding example
  used undefined names; the new one runs. Both files told Claude Code users to
  put `nodus.skill` in `.claude/commands/`, where a non-`.md` file is not
  loaded; they now say `.claude/skills/nodus/SKILL.md`, and so do `README.md`,
  `skills/project-CLAUDE.md`, `docs/guide/getting-started.md`, `llms.txt` and
  `nodus docs`, which gave the same instruction or none. The README is the PyPI page, so the correction shows
  there from the next release.

- **`docs/policy/error-surfaces.md` checked against 6.1.0, by running each
  claim.** Every listed function's failure kind and message, the export counts
  (`fs` 11, `math` 26, `path` 7), `ensure_dir` against `mkdir`, the two
  "still throws" classes, the embedding boundary and `--trace-errors` all held.
  One correction: the two sandbox messages depend on how the program runs,
  `nodus run` saying *"escapes the project root"* and every `NodusRuntime`,
  default jail included, saying *"blocked for path"*; the doc had tied the first
  to any project-root fallback. Two `std:math` messages break the document's
  own no-Python-text guarantee, and were filed rather than folded in: #1092.

- **`docs/runtime/` checked against 6.1.0, by running each claim.** About 600
  claims across the 14 documents were executed (programs, single instructions
  against a hand-built VM, `NodusRuntime`, a live `nodus serve`); roughly 90
  were wrong or stale, and each was corrected in place. The ones a reader
  would act on:
  - three runbook/embedding recipes that never fired: `spawned_errors` read
    from `result["extras"]` (it is top-level), a limit-hit check testing
    `"RuntimeLimitExceeded" in result["error"]` (the error is a dict, the class
    name never appears), and a virtual-clock snippet that crashed on a fresh
    runtime (there is no public form; the section now says so);
  - `max_stdout_chars` fails the run, it does not truncate; the three
    capability flags default to `False` (`EMBEDDING.md` §8 and the
    `NodusRuntime` docstring still said `True`); `NODUS_ALLOWED_PATHS` replaces
    the default jail rather than widening it;
  - `FAILURE_AND_DEGRADATION_MODEL.md` gave `error` as a string throughout,
    with the wrong kinds; a deadlock is `ok=false` with kind `deadlock`, and
    `recv` on a closed, empty channel returns `nil`;
  - `workflow cleanup --force` removes failed and running runs too (two
    documents said they survive), and a run's record lives in SQLite;
  - wrong stack transitions for `STORE_FIELD`, `INDEX_SET`, `STORE_ARG` and
    `YIELD`, `PUSH_CONST` carrying its value rather than a constant index, a
    builtin table naming functions that do not exist, and no mention anywhere
    of compile-to-Python (5.19.0).

  `ARCHITECTURE_ANALYSIS.md` was an audit result, not a reference, and moved to
  `docs/history/`; `nodus_gate --opcodes` no longer polices it. `nodus serve
  --help` now gives the store default as `sqlite`. Code bugs found on the way
  were filed, not folded in: #1083 (`nodus dis` listing), #1084 (`nodus
  profile` cannot see imported-module code), #1085 (`RuntimeEventBus` has no
  unbounded history), #1086 (`sleep()` in `main()` gives the wrong message).

- **`docs/security/SECURITY_MATRIX.md` checked against 6.1.0, by running each
  row.** Running the server rows with the direct builtin form, not only
  `import "std:..."`, found #1070, which 6.1.0 fixed before it was disclosed.
  Other corrections:
  - #843 (the server's unconfined filesystem) is fixed since 5.13.0, and was
    still listed as an open HIGH gap.
  - The server has a 200 ms per-request wall-clock limit (#857), not none.
  - The CLI takes `--writable-paths`.
  - The CLI's default jail with no `nodus.toml` is the script's directory.

  Rows now note where a capability is reachable two ways and check both. The
  test index has counts for every file, plus the five files it was missing.
  Filed (open): #1071, a server refusal that names the `NodusRuntime` argument
  instead of the server's flag.

## [6.1.0] - 2026-11-30

A minor for one security fix. It adds a "not additive" row, which makes it a
minor even with no feature: a default `nodus serve` now refuses calls it
used to run.

### Security

- **#1070: a capability flag set after a VM is built now withholds its builtins.**
  `allow_subprocess`, `allow_network` and `allow_env` withheld their builtins
  only when the VM was constructed; assigning one afterwards changed the flag
  and left the real builtins installed. Two places confine a VM that way:
  - **`nodus serve`.** A default server refused `import "std:subprocess"`,
    `std:http` and `std:env`, and ran the same capabilities called directly:
    `subprocess_run`, the `http_*` builtins and `env_get` all worked for
    submitted code, with no `--allow-*` flag. Present since 5.10.0, which
    introduced the server's denials (#754). That release's tests used only the
    module forms.
  - **A workflow resume under a confined `NodusRuntime`.** When a resume can't
    reuse the registered VM, it runs on a derived child, and the child held the
    real builtins whatever the runtime denied.

  The three flags are properties now, and setting one re-applies its gate
  through `BuiltinRegistry.register_gated_group`, the same call construction
  makes. `tests/test_gated_builtins_follow_the_flag.py` covers every gated
  builtin in both directions, a derived VM, the resume child and the direct
  form over the server. `nodus run` is unchanged: it was permissive, and still
  is.

### Tooling

- **The README describes Nodus again, instead of logging releases.** It is also
  the PyPI project page, and from 5.0.0 to 6.0.2 each release added a paragraph
  above the last. They filled 460 of its 793 lines, and the description of what
  Nodus is sat at line 548. The paragraphs moved word for word to
  `docs/history/release-notes/RELEASE_THEMES_5.0.0-6.0.2.md`. The README now
  opens with the description and keeps one `**Recent:**` paragraph, which each
  release replaces. `tests/test_readme_shape.py` fails if the paragraphs start
  piling up again. The release probes that required the README to name every
  past release's features now check `CHANGELOG.md` and that record for earlier
  releases, and still the README alone for the release being cut.
- **`docs/tooling/` checked against 6.0.2, by running each command.**
  `PACKAGE_MANAGER.md` documented two `nodus add` forms that do not exist: a
  version constraint (ignored) and `--path` for a local dependency (`--path`
  names the project). `LSP.md` and `DEBUGGING.md` showed VS Code settings and
  a launch configuration the extension does not use; it starts both servers
  itself. CI has six jobs, not three. `docs/README.md` no longer names a
  version (it said v4.0.7). Three defects found on the way are filed and
  marked in the docs where a reader would hit them: the REPL runs only the
  first snippet of a session, since 5.4.0 (#1063); `nodus add` ignores a
  constraint and pins the latest version, even outside it (#1064); and a path
  dependency with no `nodus.toml` fails with a bare `[Errno 2]` (#1065).

## [6.0.2] - 2026-11-29

Fixes found after 6.0.1, two of them in `nodus fmt`, which rewrote valid
programs into different ones. A file `fmt` already rewrote is not repaired by
upgrading: restore its annotations and flow parameters by hand. Nothing changes
behaviour a correct program relies on.

### Fixes

- **#1052: `nodus fmt` keeps `@exactly_once` and `@retry` annotations.** It
  deleted every annotation. The output still parsed and ran, but without the
  guarantee: an `@exactly_once` function ran its effect again on every call,
  and an `@retry` function failed on its first error. `fmt --check` reported
  the original as unformatted, so the format gate pushed the deletion on anyone
  who ran it. Present since annotations arrived in 4.0.1 (#101). A file already
  rewritten has lost its annotations, so restore them by hand. An exported
  annotated function prints as `export @retry(...)` followed by `fn name(...)`,
  the only order the parser accepts.
- **#1048: `nodus fmt` keeps a workflow's and a goal's parameters.** It wrote
  `workflow build(mode, label) {` back as `workflow build {`, and `goal`
  headers the same way. The output still parsed, but it was a different
  program: the parameters became undefined names, and a call passing arguments
  was refused with `workflow 'build' declares no parameters`. `fmt --check`
  reported the original as unformatted, so the format gate pushed the rewrite on
  anyone who ran it. Present since parameters arrived in 5.6.0 (#481). A file
  already rewritten has lost its parameters, so restore them by hand.
- **#1043: a workflow that raises is recorded as `failed`, not left `running`.**
  The runner marks a run `running` and records its outcome from what the graph
  returns. A raise skipped that step, so the run stayed `running`, with no error
  and no claim. `nodus workflow cleanup` removes terminal runs only, so it was
  never cleared. Every program refused for a `worker:` with no dispatcher
  (#798, since 6.0.0) left one of these. Now any raise out of the graph, on
  start or on resume, records the run `failed` with the error, and the error
  still propagates as before. A run cancelled meanwhile stays `cancelled`.
  Runs already left `running` by 6.0.0 or 6.0.1 are not changed by this.
  - **`NodusRuntime.sweep(rebuild_effects=...)` rejects an unknown mode even
    when there is nothing to resume.** Before, the mode was checked only when a
    run was resumed, so an empty sweep accepted any string. Its test passed only
    because the store held a run #1043 had left `running`, and it failed once
    that stopped.


### Performance

- **#1050: a library function that takes a callback or calls another module
  runs compiled when another module calls it.** Compile-to-Python ran such a
  function (one that can reach a call through a value or a module call)
  compiled only outside any coroutine. A module call, a builtin's callback and
  a graph task run inside the temporary coroutine `run_closure` makes, so it
  never compiled there, nor did anything calling it. A loop with one callback
  at the end ran 10× slower than it needed to (2.02 s against 0.21 s). Nothing
  can suspend in that coroutine either: a `sleep`, `recv` or `yield` there is
  the error "Task yielded during graph execution". Compiled code now raises
  that same error, with the same location and stack, and a `try` in the same
  call still does not catch it. Present since dynamic functions began
  compiling, opt-in in 5.17.0 and on by default since 5.19.0.

## [6.0.1] - 2026-11-28

Fixes found after 6.0.0. Nothing changes behaviour a program relies on: the one
text change is the error prefix, and `error["kind"]` is unchanged.

### Fixes

- **#1035: a server's sweeper no longer dies if its SQLite workflow store file
  is deleted.** Each store operation opens a new connection, and SQLite creates
  an empty file when the old one is gone, so the next sweep raised `no such
  table: workflow_runs`. That ended `RuntimeService`'s sweeper thread, and wait
  deadlines and retries stopped being enforced, with one traceback and nothing
  after. SQLite is the default store since 6.0.0, so a default deployment could
  hit this.
  - **The store recreates its schema** when it finds none, and warns once
    (`RuntimeWarning`) that it was recreated empty, since the runs it held are
    gone. It checks for the table, not the file: in WAL mode, deleting the
    database and then its `-wal` can leave a file that exists with no table.
    Under `-W error` the notice is dropped rather than raised, since raising it
    inside the connect that had just recovered would fail that operation and
    leak its connection.
  - **The server sweep records a SQLite error** in `GET /runtime`'s
    `workflow_sweep.error` and keeps running, as it already did for `OSError`.
    Any other error still raises.
- **The default runner's background sweep reports a failure.** Every 30 s, in
  a process holding the default runner, it settles waits past their deadline.
  It swallowed every exception in silence, real bugs included. It now warns once
  on the first failure, as `AutoSweepWarning` (which the CLI shows as
  `warning: ...`), naming the error, and keeps sweeping. A failure costs
  timeliness only: every resume, delivery and rehydration checks a wait's
  deadline itself, so an expired run is never resumed; it shows as `waiting`
  until a sweep succeeds. Under `-W error` (pytest's `filterwarnings = error`
  among them) the warning is dropped rather than raised, since raising on that
  thread would end it.
- **An error's prefix reads as words.** A kind with an underscore printed as
  `Workflow_error error at w.nd:8:13: ...`, which users meet more since 6.0.0,
  where #547 and #798 refuse with `kind: "workflow_error"`. It now prints
  `Workflow error at ...`, and `circuit_open` prints `Circuit open error`. Only
  the text changes. `error["kind"]`, which embedders match on, is untouched,
  and every other prefix (`Type error`, `Syntax error`, ...) reads as before.

### Tooling

- **The staged-flip register targets 7.0.0.** On 6.0.0 itself,
  `nodus check --staged` said "Staged for 6.0.0", naming the running version as
  the next major. It now says "Staged for 7.0.0". The seven 6.0.0 flips keep
  their `landed_in: 6.0.0` record.
  - **`nodus_gate --flips` past the cut:** a mention of the target (now 7.0.0)
    is still a promise and needs a registered flip. A mention of a landed flip's
    own `landed_in` version is history, so it needs no marker, and the lines its
    markers cover still count towards its `sites`. While the target is the
    landing version, nothing changes. The summary reports promise sites and
    landed sites separately, since "0 site(s) attributed" read as a scan that
    found nothing.
- **The dependent-suite gate runs each suite against empty run state of its
  own.** `tools.check_dependent_suites` sets `NODUS_RUN_STATE_ROOT` to a fresh
  directory per pytest invocation and drops `NODUS_WORKFLOW_STORE_ROOT`, `_PATH`
  and `_BACKEND`, so a suite sees the default configuration. At the 6.0.0 cut,
  nodus-mcp-server failed six tests because its checkout held 215 JSON run
  records, which the new default store refuses. That was leftover state, not a
  code break, and it now passes in place (78/78) with those records untouched.

## [6.0.0] - 2026-11-28

The major the 5.x staged warnings were for. It adds no features: seven
behaviours that warned through 5.x now apply, and four surfaces deprecated for
years are removed. Every change, with the error you will see and the fix, is in
`docs/migration/v6.0-staged-flips.md`. Migrate workflow run state first (#797).

### Changed

- **#917: a rebuild refuses a top-level effect instead of repeating it.** This is a
  6.0.0 flip, staged since 5.16.0. When a stored workflow run or durable
  coroutine is resumed, its program's top level is re-run to re-bind its
  definitions. A call there that reaches outside the program (a file write, a
  request, a subprocess, an unmarked host function) used to run again, with a
  warning. Now the resume fails, naming the call and its line, and the run is
  left as it was.
  - **A run stored before its program was fixed** carries the old source. To let
    it through, set **`NODUS_REBUILD_EFFECTS=allow`** in the resuming process.
    That works on every path: `nodus workflow resume`, `deliver`,
    `resume_workflow()`, `nodus serve` and the sweep. It is new, because a run
    waiting on an event has no other way through: a sweep does not resume it,
    and the other paths take no mode. A mode passed to `sweep()` or `new_vm()`
    wins over the variable. `"warn"` keeps the 5.x behaviour, with a plain
    `RuntimeWarning`.
  - **`nodus check` reports these calls from source**, as warnings, since a
    program that is never resumed runs correctly. `nodus check --staged` no
    longer lists the flip, because it has landed.
  - Migration: `docs/migration/v6.0-staged-flips.md` §6.
- **#609: an unrecognised type name is a syntax error.** This is a 6.0.0 flip,
  staged since 5.6.0. `fn f(a: itn)` used to make the annotation mean `any` in
  silence, and from 5.6.0 it warned. Now the parser refuses it at the
  annotation, naming the near miss:
  `Unknown type name 'itn' -- did you mean 'int'? Known types: ...`.
  `nodus run`, `nodus check` and the editor all report it as a syntax error,
  for the entry file and imports alike, and on a warm bytecode cache too.
  - **Removed with it:** the warning pipeline. That covers the parser's
    `unknown_type_names` list and `UnknownTypeName`, the cache field that
    replayed them on a warm run, the loader's recording, the `nodus run`
    stderr lines, and `scan(type_warnings=)`. `check_source` still returns a
    `warnings` key, now always empty.
  - Migration: `docs/migration/v6.0-staged-flips.md` §3.
- **#547: a concurrent state write that loses an update is refused.** This is a
  6.0.0 flip, staged since 5.2.0. When two steps the graph does not order both
  write one undeclared `state` cell, and either they disagree or one read the
  cell before writing it, one update is lost. Through 5.x that warned and the
  last write won. Now the run fails with `kind: "workflow_error"`, as
  `merge: "once"` already did, naming both steps and both remedies:
  `with { merge: "sum" }` (or `"append"`) to combine the writes, or
  `merge: "any"` for deliberate last-write-wins. Detection is unchanged since
  #544, so this only rejects a run that really lost an update.
  - The `workflow_state_write_conflict` event still fires, just before the
    refusal.
  - `nodus check` warns about every unordered pair of writers. It is a
    warning because the static answer is a superset: whether an update is lost
    depends on the values and the interleaving.
  - Migration: `docs/migration/v6.0-staged-flips.md` §2.
- **#798: a `worker:` declaration with no registered dispatcher is refused.** This
  is a 6.0.0 flip, staged since 5.3.0. `step s with { worker: "gpu" }` asks for
  the step to run somewhere else. With no dispatcher it ran in-process, with no
  isolation, and warned. Now the workflow fails with `kind: "workflow_error"`
  before any step runs. To fix it, run under `nodus serve` with a registered
  worker, pass `worker_dispatcher=` to `NodusRuntime`, or remove the declaration.
  - The `workflow_worker_unhonoured` event still fires, just before the refusal.
  - `nodus check` warns about each `worker:` declaration, since whether a
    dispatcher is registered is a deployment fact the source cannot show.
  - Migration: `docs/migration/v6.0-staged-flips.md` §4.
- **#1021: `run_loop()` called from library code is refused.** This is a 6.0.0
  flip, staged in 5.21.0. `run_loop()` runs every coroutine the program has
  spawned, so in a module the program imports it ran the caller's work at a
  moment the caller did not choose. A call from library code (a module
  function, inside a coroutine or not, or an imported module's top level) now
  raises a runtime error naming its line and `wait(task)` as the replacement.
  Inside a spawned coroutine that fails the coroutine and is reported, as any
  error a spawned task raises is. `run_loop()` in the entry file is unchanged.
  - **`nodus check` reports each call in an imported file as an error**, and
    exits 1. It is the one landed flip whose scan is exact.
  - **The `examples/orchestration/agent_typed.nd` library did it.** Its
    `fan_out` waits on each task now, with the same error contract and the same
    overlap: the judge-panel example ran in 709 ms against 2000 ms serial.
  - Migration: `docs/migration/v6.0-staged-flips.md` §7.
- **#545: record `==` compares by value.** This is a 6.0.0 flip, staged since
  5.4.0. Two records are equal when their kind and their fields are, compared
  the way maps and lists already were, at any depth. So
  `record {x: 1i} == record {x: 1i}` is `true`, and so is a map or list
  holding equal records. Through 5.x records compared by identity and a
  one-time warning fired when the answer was about to change. `datetime` still
  compares by instant and `duration` by length. A function-valued field
  compares by identity, and a record never equals a map.
  - **`merge: "union"` accepts records** and dedupes them by value. Through 5.x
    it refused them, because identity could not dedupe anything. A record in a
    state cell still cannot be persisted (#498), so such a cell needs
    `durable: false`. The persistence error says so now; it used to point at
    #545, which never covered persisting records.
  - **Python side:** `Record` is unhashable now (`__hash__ = None`), since a
    mutable value compared by value cannot keep a consistent hash. Records
    were never valid map keys. Use `id(record)` for identity.
  - There is no scan: whether a comparison's answer changed depends on the
    runtime types of both operands.
  - Migration: `docs/migration/v6.0-staged-flips.md` §5.
- **#797: the default workflow store is SQLite, and it refuses rather than hiding
  runs.** This is a 6.0.0 flip (#174), staged since 5.10.0. With no backend
  configured, runs are recorded in `.nodus/workflow_framework.sqlite3` instead of
  the JSON store in `.nodus/workflow_framework/runs/`. Runs in the JSON store are
  invisible to SQLite, so if it holds runs SQLite lacks, opening the default store
  raises `StrandedRunsError`, naming them. That covers `nodus run` on a program that
  runs a workflow, `nodus workflow ...`, `nodus serve` and an embedded
  `run_workflow()`. The CLI prints the message and exits 1.
  - **To fix it:** `nodus workflow migrate-store --to sqlite` (non-destructive, with
    `--dry-run`), which the refusal does not stop. Or set
    `NODUS_WORKFLOW_STORE_BACKEND=local` to keep the JSON store, which stays
    supported. A project with no runs sees nothing.
  - **Where the file goes:** beside the JSON store's root, so `root=` and
    `NODUS_WORKFLOW_STORE_ROOT` still relocate the default store. For the default
    root that is the path SQLite always had, so a host that already set
    `NODUS_WORKFLOW_STORE_BACKEND=sqlite` and the default share one database. An
    explicit `sqlite` keeps its 5.x meaning, and with stranded runs it warns
    instead of refusing, since the host chose the switch.
  - **`migrate-store --to sqlite`** copies from the JSON store into the file the
    runtime will open. Its source used to be the default runner's store, which is
    SQLite now.
  - **`WorkflowFrameworkRunner()`** with no store builds the default store. It used
    to build a `LocalWorkflowStore` of its own.
  - **Durable coroutines need no setup:** `durable_spawn` refused the JSON store,
    and it is no longer the default.
  - **Removed:** the 5.x transitional notice, and the `nodus check --staged` scan
    of the JSON store. No staged flips remain, so `--staged` reports none.
  - Migration: `docs/migration/v6.0-staged-flips.md` §1.
- **Removed: `.tl` source files, the `language` launchers, the
  `tiny_vm_lang_functions` shim and `NodusRuntime._last_vm`** (D2, D3). Each was
  deprecated with a warning for years.
  - **`.tl`:** `nodus run x.tl` exits 1, asking for the rename to `.nd`. An
    import naming a `.tl` file is an import error that says the same. An
    extensionless import no longer falls back to `.tl`.
  - **Launchers:** `language.py`, `language.bat` and `nodus.main.language` are
    gone. Use the `nodus` command.
  - **Shim:** `nodus.tooling.tiny_vm_lang_functions` re-exported `nodus`.
    Import from `nodus`.
  - **`_last_vm`:** use `active_vm()`, which returns the same VM without a
    warning.
  - The import error's "tried ..." list now comes from the same candidate list
    the resolver searches. It used to be a hand-written copy, and it omitted
    the stdlib `index.nd` candidate.
  - Migration: `docs/migration/v6.0-staged-flips.md` "Surfaces removed".

### Tooling

- **`nodus_gate --flips` no longer reads `version.py` as a promise.** At the cut
  it declares the target version itself (`__version__ = "6.0.0"`), which is the
  release, not a promise about it. The exemption is that one file; the same
  line anywhere else in `src/` is still an unregistered promise.

## [5.21.0] - 2026-11-27

### Changed

- **#1021: `run_loop()` called from library code warns, and becomes an error at
  6.0.0.** It is the seventh staged flip, decided as D4 of
  `docs/governance/V6_0_PLAN.md`. `run_loop()` drains the scheduler's whole
  queue, which the program shares, so a library that calls it runs every
  coroutine its caller spawned and had not started. Each call site now prints a
  `StagedFlipWarning` naming `wait(task)`, which stops when that task settles,
  and records it in the staged-flip report.

  "Library code" is any module but the program's entry file: a module function,
  called inside a coroutine or not, and an imported module's own top level.
  `run_loop()` in the entry file is unchanged, and so is a closure the program
  hands to a library. Migration: `docs/migration/v6.0-staged-flips.md` §7.

  **`std:async.parallel` and `series` no longer call `run_loop()`.** They drive
  with a new internal builtin, `__settle(task)`, which is `wait` without taking
  the task's outcome. Their contract holds: they return nil, a failing task is
  reported as before, and the others still run. One thing differs: the caller's
  unrelated coroutines are no longer guaranteed to have finished when they
  return. Inside a coroutine they now park until their tasks settle instead of
  re-entering the scheduler. `__settle` joins `BUILTIN_NAMES`, so a host can no
  longer register a function under that name. No companion uses it.

### Fixes

- **#1022: `nodus check --staged` scans the files the entry imports.** Its report
  has always said it checked "the entry file and what it imports", and it
  scanned only the entry. A workflow race, a `worker:` declaration, a top-level
  effect or an unknown type name in an imported module was reported `[ok]`. It
  walks each module's recorded imports now, so a warm bytecode cache gives the
  same answer as a cold one. The stdlib is left out.

- **#1018: `nodus test --coverage` no longer counts a line that never ran.**
  An instruction a statement emits after a nested block (a function's implicit
  `return nil`, an `if`'s jump, a loop's jump back, the program's closing
  `HALT`) took the location of the block's last line, and running it reported
  that line as covered. Two cases showed:
  - a module ending in an uncalled function had that function's last line
    covered, because loading the module runs the `HALT`;
  - `fn sign(x) { if (x > 0i) { print("pos") } }`, called with `0i`, had the
    `print` line covered, through the implicit return.

  These instructions now carry their own statement's line. The implicit return
  carries the `fn` line, and `HALT` carries none. Known issue in 5.20.0, the
  first release where `--coverage` counted anything (#1015).

## [5.20.0] - 2026-11-27

### Changed

- **#976: compile-to-Python is on by default for `nodus serve`, `nodus test`
  and the tools layer too.** 5.19.0 turned it on for `nodus run` and
  `NodusRuntime` and left these interpreted. Each now goes through the same
  `pycompile.enabled_for`:
  - the shared runner, which the tools layer and the service's API use;
  - every VM `nodus serve` runs code in, sessions and snapshots included;
  - `nodus test`'s per-file VM.

  `NODUS_COMPILE_FUNCTIONS=0` still turns it off for the whole process. **An
  observer keeps it off:** `nodus profile` under its profiler, and
  `nodus test --coverage`, which has to see every line the interpreter runs.
  Results are unchanged by design, as for 5.19.0; only speed differs.

### Fixes

- **#1015: `nodus test --coverage` counts lines.** It had never collected
  anything: the collector listened for a `line_executed` event that nothing
  emitted, so every report read `0.0% (0/0 lines)` and `--coverage-min`
  failed every run that set it. The VM now calls a line observer each time
  execution moves to another line. It runs in the instrumented loop the
  debugger and profiler already use, so a run without coverage pays nothing.
  Module VMs inherit it, so the module under test is counted, not only the
  test file. The totals are the lines the compiler emitted code for. A report
  leaves out `_test.nd` files, as before, and now the `std:` modules too.
  Present since v4.0.0.

## [5.19.0] - 2026-11-26

### Changed

- **#976: compile-to-Python is on by default for `nodus run` and
  `NodusRuntime`.** It was opt-in for one release (5.17.0), as the design
  decided, and CI's `compiled` job stayed green throughout. Hot functions now
  run as generated Python unless turned off. The design contract is unchanged:
  the same results, errors, stack traces, instruction counts and limits as
  interpreted code, with only speed different. Measured over a whole
  `nodus run`, a 300,000-iteration loop takes 0.91 s instead of 2.08 s, and
  short programs take within about 20 ms of what they did.

  **To turn it off:**
  - `nodus run --no-compile` for one run;
  - `NodusRuntime(compile_functions=False)` for one runtime;
  - `NODUS_COMPILE_FUNCTIONS=0` for every runtime in the process, with no code
    change.

  The variable, when set, overrides the other two either way. Any value other
  than a true one or `always` turns compilation off, which is what an
  unrecognised value always meant, so a typo cannot leave it on. `--compile`
  is still accepted and asks for the default. Given together with
  `--no-compile`, it is refused as a contradiction.

  The surface moves from Experimental to **Mostly Stable**. The contract above
  is stable. Which functions compile, the thresholds and the depth cap may
  change in any minor. `nodus serve`, `nodus test` and the tools layer are
  unchanged: they don't go through `nodus run` or `NodusRuntime`.
- **#969: the three fused instructions are stable.** `LOAD_LOCAL_FIELD`,
  `JUMP_IF_LOCAL_NE_CONST` and `ENTER` were added as provisional in 5.17.0. This
  is step 6 of the post-freeze extension process, after one release cycle. None
  changed or was reported broken in that time. All 52 opcodes are now stable,
  so their names, operands and stack effects are frozen, and a breaking change
  needs a major version. `BYTECODE_VERSION` stays 5, and the optimizer is still
  the only thing that emits them.

  Measured as #969 required before promotion: the self-hosted frontend parsing
  `parser.nd`, seven alternating runs each way. Fused, it runs 17.7% fewer
  instructions (2,857,900 against 3,471,761) and is 5.4% faster at the median
  (2.648 s against 2.800 s). Compile-to-Python relies on `ENTER`: without
  fusion it compiled none of the frontend's 42 hot functions.

### Fixes

- **#1007: compile-to-Python works without the optimizer.** Under `nodus run
  --no-opt --compile`, or `run_source(..., optimize=False)` with
  `compile_functions=True`, every function with a parameter stayed interpreted,
  with no notice. Compile-to-Python translated `ENTER`, the fused prologue, but
  not the `FRAME_SIZE; STORE_ARG…` sequence `ENTER` replaces, which is what runs
  without the optimizer. With fusion off, the self-hosted frontend compiled 0
  of its 42 hot functions. `STORE_ARG` is now handled in a function's prologue
  and still refused anywhere else. Across 617 functions in the tracked `.nd`
  files, the same 489 are eligible with the optimizer on and off. A test now
  fails if any function's eligibility depends on the optimizer. Results were
  never wrong: the skipped functions ran interpreted.
- **#1004: the `max_memory_mb` error quotes the limit the host set.** The
  ceiling bounds growth in process RSS since the run started, but the message
  quoted only the absolute figure, the baseline plus the limit. So
  `max_memory_mb=50` read "past its 76 MB ceiling", and `max_memory_mb=1` read
  "grew the process to 32 MB, past its 32 MB ceiling". The second case now
  reads "this run grew the process by 1.1 MB, past its 1 MB limit (36 MB
  resident)". Growth
  is rounded up, so the figure shown is always above the limit shown. The
  message still starts with "Memory limit exceeded", and the kind is still
  `sandbox`.

## [5.18.0] - 2026-11-26

### Security

- **#999: `max_memory_mb` is checked before a run can report success.** The
  ceiling was sampled every 256 instructions and nowhere else. So a run that went
  past it and then ended within one interval was never checked, and returned
  `ok=True` with the oversized value. Measured against a 50 MB ceiling, the
  escapes were:
  - one `"a" * 200000000i` (200 MB);
  - a 28-pass doubling loop reaching 268 MB;
  - a spawned coroutine or an imported module function that allocated and
    returned.

  `VM.execute` now checks the ceiling once more on the way out. Every exit from
  running Nodus code passes through it: a program ending, a coroutine yielding or
  returning, a module call returning, a resume. The check costs one RSS read per
  `execute`, only when a ceiling is set, and the guest cannot catch it.

  A single allocation is still served before it is checked; only an OS limit
  prevents that, as `SECURITY_POSTURE.md` §5 says. Also fixed: an allocation
  Python cannot satisfy reported a `runtime` error with an empty message. It
  now says "Out of memory: …" and a guest `try` can still catch it, and any
  other Python exception with no message is named by its type.

### Fixes

- **#991: `COMPATIBILITY.md`'s release timeline is frozen at v5.2.0, and says
  so.** It still called v5.0.0 current, 22 releases later, and labelled a 5.2.0
  change "Unreleased". Rather than backfill a second copy of the release
  history, it now ends with a note pointing to `CHANGELOG.md`, the "not
  additive" table and the *Deprecated* section, which is still maintained. The
  old release skill's instruction to add a `(current)` entry is gone, and
  `tests/closed_issues/issue_991.py` fails if either comes back.
- **#975: `nodus dis`, `nodus ast` and `nodus run --dump-bytecode` no longer
  crash on text stdout cannot encode.** On Windows, a redirected stdout uses
  the system code page, and these three printed with a bare `print()`, so a
  program holding `"→"` made them exit 1 with `UnicodeEncodeError`. `nodus run`
  already fell back to writing UTF-8. Every stdout write in the CLI, tooling
  and `nodus test` code now goes through one helper with that fallback
  (`nodus.support.console`). It replaces the three copies that existed, two of
  which could put the fallback bytes ahead of text still buffered. A test fails
  on any new bare `print()` to stdout in those packages. The console encoding
  itself is unchanged.

### Performance

- **#992: `std:strings.repeat` is linear in its output, not quadratic.** It
  appended one copy per loop pass, and each append recopied everything built so
  far: two million characters took 536 s. It now builds the result in one step.
  It returns what it did for every input: a fractional count still rounds up,
  `true` is still one copy, a count that is not above zero is still `""`, and a
  non-string is still a type error. It also counts a handful of instructions
  toward `max_steps` instead of about 13 per copy. Since 5.17.0 that budget
  includes module code, so a long `repeat` no longer trips `nodus run`'s
  10,000,000-instruction default.
- **#998: `std:strings.join` is linear in its output, not quadratic.** It
  appended one item at a time, recopying the result so far: 300,000 items took
  16.3 s, and now take 0.07 s. It calls a new builtin, `str_join(items, sep)`,
  and counts about a dozen instructions toward `max_steps` whatever the
  length, instead of about 25 per item. `join` returns what it did for every
  input that worked: each item still goes through `str()`, a string's
  characters are still its items, and fewer than two items still ignore `sep`. Two errors changed. A separator that
  is not a string is still a type error, now naming `str_join`. A map of two or
  more entries is a type error instead of a missing-key error. A program that
  defines its own `str_join` keeps it.

### Tooling

- **#978: `nodus_gate --shapes` recognises every standard mutable container as
  process-global state.** Species D counted a module-level container only when it
  was a literal or a bare `dict`/`list`/`set`/`defaultdict` call. So
  `OrderedDict()`, `deque()`, `Counter()`, `ChainMap()`, the `weakref`
  containers and any `collections.X()` form were never findings, however they
  were mutated. It now matches the constructor's final name, and it counts
  `insert`, `sort`, `reverse`, `popitem`, `move_to_end`, `appendleft`,
  `popleft`, `extendleft` and `rotate` as mutations. The first run found three,
  not the one the issue expected: #977's `_CODE_CACHE`, and #988's `_POOLS` and
  `_COROUTINE_OWNERS`, which landed after the issue was filed. All three are
  recorded `intentional` in `tools/shape_manifest.json`, each with its reason.

## [5.17.0] - 2026-11-22

### Changed

- **#969: three fused instructions, and `BYTECODE_VERSION` 5.** The optimizer
  replaces three common sequences with one instruction each:
  - `LOAD_LOCAL_IDX; PUSH_CONST; EQ; JUMP_IF_FALSE` with `JUMP_IF_LOCAL_NE_CONST`,
    as in `if (t.kind == "ID")`;
  - a function's `FRAME_SIZE; STORE_ARG…` prologue with `ENTER`;
  - `LOAD_LOCAL_IDX; LOAD_FIELD` with `LOAD_LOCAL_FIELD`.

  Each does exactly what its sequence did, so a program behaves the same; it
  counts fewer instructions toward `max_steps`. On the self-hosted frontend
  that is 17.7% fewer instructions and 8–9% less time; each fused instruction
  does the work of several, so time falls by less.
  - **These are the first opcodes added through the post-freeze extension
    process.** They are `provisional`, and become `stable` after one release
    cycle (`FREEZE_PROPOSAL.md`).
  - **Only the optimizer emits them.** `--no-opt` and a debugged run execute
    the stable sequences.
  - **`BYTECODE_VERSION` is 5**, so an older nodus refuses this bytecode with a
    version mismatch instead of `Unknown opcode`. The version is now defined
    once, in `nodus/runtime/module.py`. `nodus stability` used to print a
    hard-coded 4.
  - **Durable coroutines (Experimental):** the program fingerprint changes, so
    a continuation saved by an earlier version refuses to resume.
  - **`nodus_gate --opcodes` now models the process it enforces.** It used to
    treat any provisional opcode as a finding. Now stable plus provisional must
    equal the dispatch table, each provisional opcode must be marked so in
    `BYTECODE_REFERENCE.md`, and stated stable and provisional counts are
    checked.

- **`str_span(s, start, chars)` and `str_span_until(s, start, chars)`: where a
  run of characters ends.**
  - `str_span` returns the index after the run of characters in `chars` that
    starts at `start`.
  - `str_span_until` returns the index of the first character in `chars` from
    `start`, or the length if there is none.

  Each returns an index for `substring`, so a scanner takes a token in two calls
  instead of a call per character. `start` follows `substring`'s rule: an int or
  a whole-number float, anything out of range is an index error, and it may
  equal the length. They are also `std:strings.span` and
  `std:strings.span_until`. `register_function` refuses both names, as for every
  builtin; no first-party companion uses either.

  The self-hosted lexer uses them. It went from 73.1 to 47.4 instructions per
  character, 35% fewer, with every file still matching the Python lexer.

- **`substring(s, start, end)`: part of a string in one call.** It returns the
  characters from `start` up to, not including, `end`, which defaults to the
  length. Until now a string could only be taken apart one character at a time,
  with `s[i]`.
  - Bounds follow `s[i]`. Each is an int or a whole-number float. A negative
    bound, `start` after `end`, or `end` past the length is an index error, not
    clamped.
  - It is also available as `std:strings.substring`, and as `str_substring`
    for that wrapper's use.
  - A program that defines its own `substring` keeps its own: a user definition
    takes precedence over a builtin of the same name.
  - **Embedders:** `register_function("substring", ...)` and
    `register_function("str_substring", ...)` are now refused, as for every
    builtin, because the override guard is a security boundary. No first-party
    companion registers either name.

  The self-hosted lexer (`examples/selfhost/`) now cuts each token out with it.
  That saved only about 5%, 76.6 to 73.1 instructions per character, less than
  was predicted: the lexer's cost is the per-character scanning loop, not
  building the text.

### Fixes

- **#964: the bytecode optimizer runs again, and `--no-opt` turns it off.**
  From v1.0 until now nothing called it: v1.0 removed the deprecated
  `compile_source()`, which was its only caller. `nodus run --no-opt` and
  `NodusRuntime.run_source(optimize=...)` were accepted and ignored, and the
  docs that said the optimizer ran were wrong. It runs on every module the
  module loader compiles. A debugged run is not optimized, so breakpoints bind
  as before.

  The optimizer had drifted while nothing ran it. Reconnected as it was, it
  would have changed what programs do, so it was repaired first:
  - **Constant folding runs the VM's own handler for each operation.** It
    folded `5i / 2i` to 2.5 (the VM says 2) and `1i == true` to true (false),
    and turned `true + 1i`, a type error, into 2. An expression the VM would
    reject is now left to fail at run time, with its location.
  - **Compaction dropped every function's `local_slots`, `param_types` and
    `return_type`.** Losing the slot map breaks frame setup. `FunctionInfo` is
    now rebuilt with `dataclasses.replace`, so a field added later is carried
    too.
  - **`SETUP_TRY`'s `finally` address was not remapped**, and a `finally` block
    reached only through it was removed as unreachable.
  - **Removing a `PUSH_CONST; POP` pair that a jump targeted** crashed the
    remap. Such a jump now lands on the next instruction kept.
  - **`-0.0` was merged with `0.0`** when constants were shared.

  New: an assignment statement no longer reads back the value it just stored.
  Over every tracked `.nd` file, the self-hosted frontend runs 3.2% fewer
  instructions lexing and 1.8% fewer parsing.

  **Bytecode cache:** entries now record whether they are optimized, and only
  optimized compiles are stored. Existing entries recompile once.

  **Durable coroutines:** a continuation saved by an earlier version fingerprints
  the unoptimized program, so it refuses to resume, as for any compiler change.
  A resume rebuilds the program with the resuming VM's setting, so resume with
  the same `optimize` the run used.

- **#954: `nodus fmt` formats every file it is given.** It used to format the
  first, silently ignore the rest, and exit 0. `--check` likewise checked only
  the first. Now every path is handled, each failure is reported, a failure does
  not stop the files after it, and the exit status is 1 if any file failed or
  is unformatted. Following the format gate's advice
  (`Run: python nodus.py fmt <paths>`) or `nodus fmt src/*.nd` used to fix one
  file. It now fixes all of them.

- **#957: `let` is lexical.** A name means the outer binding until the `let`
  that shadows it, and a function bound by `let` can call itself. Each of these
  used to give `nil`, silently:
  - `fn f(x) { let x = x + 1i }` read the new, empty `x` and failed with
    `Cannot add nil and int`. It now reads the parameter.
  - A read before a block's own `let` of the same name saw `nil`. It now sees
    the outer value.
  - `let fact = fn(n) { ... fact(n - 1i) }` inside a function called `nil`. It
    now recurses.
  - `let [a, b] = [b, a]` now swaps.

  Two local closures that call each other still can't. The second isn't declared
  when the first is compiled, just as in Rust. That now fails with
  `Undefined function` instead of calling `nil`. Use top-level `fn` declarations
  for mutual recursion.

  Three compiler decisions combined to cause this:
  - every `let` in a block was declared before the block's first statement;
  - a `let` declared its name before compiling its initializer;
  - a local's slot was reset after a closure in the initializer had captured it.

  The rule is now written down in `docs/language/LANGUAGE_SPEC.md`, under
  Variables and Assignment. A program that relied on any of these reads seeing
  `nil` will now see a value, or the loud error above.

- **#949: a parameter keeps its argument when a later local reuses its name.**
  This covers a `let` in a nested block, a `for` variable or a `catch` variable
  with the parameter's name. Before, the parameter read `nil` from the start of
  the function, silently.
  - The compiler kept one slot per local *name*, and a later local overwrote
    the parameter's entry. Arguments are bound through that map by name, so the
    argument landed in the later local's slot. A parameter's name now always
    means the parameter.
  - **Closure capture had the same defect.** A closure capturing `x` in a
    function that also declares an `x` inside a block captured whichever `x`
    was declared last, so `let x = 1i; if (...) { let x = 2i }; fn() { x }`
    returned 2. Capture now uses the slot the compiler resolved.
  - The check that lists what a durable checkpoint would have to save also
    walked the map by name, and skipped a slot whose name had been taken over.
    It now walks every slot.

  `fn f(x) { let x = x + 1i }`, a read before a block's own `let`, and a local
  closure that calls itself had a different cause, how a local `let` was
  compiled. They are fixed by the #957 entry above.

- **#952: a `return` no longer leaves values on the caller's stack.** Before,
  the caller then silently read wrong operands. Two constructs left values
  behind:
  - a `for ... in` loop, which keeps its iterator on the stack;
  - a `match` used as an operand, whose operand is pending while an arm runs.

  So `[p, find(xs), q]`, where `find` returned from inside a loop, gave
  `[<Iterator>, 2, "q"]`. A call used as a statement changed no visible value,
  but each one left an iterator on the stack. Inside a coroutine, the shifted
  stack could also produce an unrelated error, such as `Value is not iterable`
  reported against another module's source. Present in 5.16.0 and earlier.

  Each call frame now records where the caller's part of the stack ends, and
  every return cuts back to it. Durable-coroutine continuations carry the new
  field. One written before it restores with the old behaviour.

  **A second defect, fixed by the same change.** A return held back by
  `finally` was completed by a separate copy of the return logic. That copy
  never restored a cross-module frame's module context. Inside a coroutine,
  where a module function runs on the caller's VM, a module function that
  returned through `finally` left the caller running the module's bytecode.
  Both returns now go through one method.

- **Code in an imported module now runs within the caller's step limit and
  deadline.** That includes every stdlib module. Each call to a module function
  runs on a child VM. That child inherited the caller's authority and host
  wiring, but not its bounds, so it had no `max_steps`, no deadline, no memory
  ceiling and the default frame cap. Its instructions were never counted either.
  - Measured, with `NodusRuntime(max_steps=1000, timeout_ms=100)`:
    `std:strings.repeat("a", 200000i)` ran for 2.6 s, and
    `get_execution_stats()` reported 13 instructions. It now stops at step 1,001.
  - `nodus run`'s 200 ms deadline did not stop such a loop either. It does now.
  - **A program that relied on that can now stop early, on either bound.** Under
    `nodus run`, raise them with `--time-limit N` (seconds; the default is
    200 ms) and `--step-limit N` (instructions; the default is 10,000,000). A
    long stdlib call counts toward both now: `s.repeat("a", 800000i)` runs about
    10.4 million instructions, and stops with `Execution step limit exceeded`
    unless the step limit is raised. Embedded, raise `max_steps` and
    `timeout_ms`.
  - A tool handler run on a child VM, and an expression evaluated in the debug
    console, had the same gap.

  The bounds were added to one of these child VMs in #873, the one for a
  workflow resume. Every site now calls one helper, `derive_child_vm`, which
  carries authority, wiring and bounds together. Each site charges the child's
  steps back to the caller when the call returns, including when it raises.

  **This can stop a program that used to finish.** Time and steps spent inside
  stdlib and imported functions now count against `max_steps`, `timeout_ms` and
  `nodus run`'s deadline, as they always should have. If a program now stops
  with `Execution step limit exceeded` or `Execution timed out`, raise the limit
  (`--time-limit` on the CLI, `max_steps` / `timeout_ms` on `NodusRuntime`). Its
  work was always this large; until now it wasn't measured.

- **#950: `nodus fmt` formats `else if` chains.** It crashed on every one, with
  `AttributeError: 'If' object has no attribute 'stmts'`. That included
  `nodus fmt --check` and the pre-commit hook, so a file containing `else if`
  could not be formatted or committed through the hook. The parser stores the
  second `if` itself as the else branch, and the formatter handled only a block
  there. Nothing caught it because no tracked `.nd` file used `else if`, and the
  round-trip corpus had no case for it. It has three now.

- **#937: the default-store warning gives the real reason to leave the JSON
  store.** It said `LocalWorkflowStore` is "not crash-safe", and the runbook said
  a kill mid-write can corrupt run state. Neither is true. Every record is
  written atomically (temp file, `fsync`, rename), so a process killed mid-write
  leaves the old record or the new one, and at most an orphaned `.tmp` the store
  ignores. Measured: 30 kills timed to land during a rewrite, 30 records that
  load.

  What the JSON store lacks is a claim another process can see. `claim_run` is
  guarded by a `threading.Lock`, so a sweep and a restarted program, or two
  workers, can both resume one run. That is why `durable_spawn` refuses it, and
  it is what the warning, the runbook (§6.1) and the 6.0 plan now say. The advice
  is unchanged: SQLite for anything more than one process touches, and the
  default still becomes SQLite at 6.0.0.

  The store's own docstring had been corrected during 5.16.0 and these had not.
  The 6.0 plan also still said durable coroutines must wait for the SQLite
  default; they shipped in 5.16.0 by refusing the JSON store. Pinned by
  `tests/test_default_store_backend.py`, which also asserts at the source that
  the temp file is the only file the store opens for writing.

- **#939: on Windows, two processes sharing a JSON workflow store no longer
  fail each other's reads and saves.** Opening a record while another process
  renames over it fails with `PermissionError: [Errno 13]`, and renaming over a
  record another process has open fails with `[WinError 5]`, for as long as
  the other side holds the file.
  - **Reads had no retry at all.** #376 gave the write one and left the read
    bare, so a `nodus workflow runs` or sweep in one process failed on about
    5–8% of reads against a program or server saving in another. With a reader
    polling every 10 ms, three 15-second runs: 113 of 1,374 reads denied
    before, 0 of 3,682 after.
  - **The write's retry was too short.** Five tries, about 0.2 s. A reader in a
    tight loop outlasted it, and `save_run` failed within seconds in every run,
    which loses that update. It is now a **2-second time budget**: about twice
    the slowest save measured surviving such a reader (1.1 s). Three 15-second
    runs against a tight-loop reader: the writer survived all three, where at
    0.2 s it died in every run.

  Reads and writes go through one helper, `_retry_sharing_violation`, so their
  policies cannot drift apart again. The budget is time, not a count of tries,
  because what a writer has to outlast is how long a reader holds the file.
  Past 2 s the error is still raised, and a missing record is not retried. The
  cost is that while a call waits, other threads in that process wait on the
  store's lock too. That happens only under contention, where the call
  previously failed.

  Nothing coordinates the two processes. That is still SQLite's job, and
  runbook §6.1 now says both. Pinned by `tests/test_store_sharing_violation.py`:
  the budget, checked with an injected clock, and a real two-process race on
  Windows in which neither side may fail. The race skips when it sees no
  contention. It caught the 0.2 s budget in 3 runs of 3.

- **#946: under PyPy, `std:json` parse errors keep their reason.** The
  translation into Nodus wording matched fragments of CPython's `json` messages,
  and PyPy words them differently, so under PyPy `{1: 2}` gave
  `invalid JSON at line 1 column 2` with no "expected property name". PyPy's two
  messages that say what was expected (`Key name must be string`,
  `No ':' found`) now map to the same reasons. Its messages that do not
  (`Unexpected ' '`, `Error when decoding null`) still give the location only,
  rather than a guessed reason. CPython is unchanged.

- **#948: the debug adapter announces a stop before it counts it.** `nodus dap`
  incremented its stop counter and woke waiters before it wrote the `stopped`
  event, so `launch` could answer ahead of the first stop, and anything waiting
  on `wait_for_stop` could read the output too early. That wait also returned
  False on any unrelated wake-up, such as a resume, before its timeout. Now the
  event is sent first, and the wait re-checks until its timeout. It surfaced as
  a once-in-four failure on the PyPy CI job.

### Performance

- **#987: a call into a module reuses an idle child VM instead of building a
  new one.** Every call to a module function, the standard library included,
  ran on a new VM, and building one costs about 1.4 ms: every builtin is
  registered again, paths are resolved and the dispatch table is rebuilt. A
  loop making 2,000 calls to `s.starts_with` took 1.76–2.11 s and now takes
  0.19–0.27 s, with the same instruction count. Idle VMs are kept per calling
  VM, module and construction arguments, so a VM built with
  different capabilities is never reused. Before each call one is reset to its
  state straight after construction, then given the caller's authority, host
  wiring and what is left of the run's bounds, as a new one is. The step budget
  stays cumulative across calls, and a module's globals persist as before. A VM
  is not reused while it is running (a call that re-enters the module gets
  another), after its call raised, or once it owns a coroutine. A follow-up
  made the reset cheaper: one full reset per call instead of two, an
  identity check in C that skips the attribute loop when nothing was rebound,
  and the builtins table restored rather than compared. A module call's cost
  over a local call fell from about 69 µs to about 52 µs.
- **Experimental, opt-in: hot functions compile to Python.** Turn it on with
  `nodus run --compile`, `NodusRuntime(compile_functions=True)` or
  `NODUS_COMPILE_FUNCTIONS=1`. When it applies:
  - a function with a loop compiles on its first call, any other after 32
    calls;
  - only functions that cannot suspend and use no `try` are compiled. Closures
    and functions that make them compile too. A function that calls a value
    (`f(x)`), a module's function or a record's method (`s.split(x, " ")`,
    `counter.inc()`) runs compiled only outside a coroutine, where nothing can
    suspend; a module or method call runs the interpreter's own handler. Across
    the repository's `.nd` files, 367 of 492 functions compile. Compiled
    functions may call synchronous capability-bearing builtins
    (`http_get`, `read_file`, `subprocess_run`...) through the same capability
    check as the interpreter. A call to a builtin that can suspend keeps a
    function interpreted. That set is `MAY_SUSPEND_BUILTINS`, and a test derives
    it from the source;
  - nothing compiles while a debugger, profiler or trace is attached;
  - imported modules compile too, whichever switch turned it on. A call into a
    module runs on a child VM, which used to get compilation only from the
    environment variable, so `compile_functions=True` and `--compile` compiled
    the entry file alone. And the function a module call enters now compiles
    as well as the ones it calls.

  **Measured:**
  - **The self-hosted frontend runs about 2.3× faster overall.** The parser
    over its own source takes 2.28–2.41 s interpreted and 1.00 s compiled.
  - **Calls are generated inline at the call site**: to a compiled user function
    through a frame maker per site, and to a builtin that carries no authority
    and cannot suspend straight to its function. A call-heavy benchmark
    (257,000 calls) went from 1.30 s to 0.75 s.
  - **A call through a value to a compiled closure is inline too**, with its
    frame still built by the interpreter's own `build_closure_frame`, so the
    arity check, the step-entry guard and the frame limit are unchanged. A
    map/filter/reduce benchmark (140,000 calls through closures) went from
    1.21–1.32 s to 0.99–1.07 s.
  - **Multiplication, unary minus, and integer `/` and `%` with a non-zero
    divisor are inline as well**; every other case of `/` and `%` still runs the
    interpreter's handler. An integer arithmetic loop went from 1.42–1.84 s to
    0.28–0.41 s compiled, against 2.84 s interpreted.

  A compiled function must behave exactly as interpreted code does. It keeps
  the same results, errors, stack traces, instruction counts, `max_steps` and
  deadline enforcement, capability checks and call events.
  - **Tested by comparison.** `tests/test_pycompile.py` runs each case both
    ways, and a new `compiled` CI job runs the whole suite with
    `NODUS_COMPILE_FUNCTIONS=always`.
  - **Docs:** the design and its measurements are in
    `docs/design/throughput/01-compile-to-python.md`.
  - **It stays opt-in for one release**, then becomes the default if the
    differential job has stayed green.

  Part of the work on #173.

- **A `let` or `for` variable no closure captures no longer resets its slot.**
  The compiler emits `RESET_LOCAL_IDX` before every `let` store and `for`
  variable store in a function. A reset gives a closure made in a loop a fresh
  variable each iteration, which only matters when a closure captures the slot.
  The compiler now records which slots each function's closures capture, and
  the optimizer removes the other resets. Under `--no-opt` they all remain.
  Over every tracked `.nd` file, the self-hosted frontend runs 3.7% fewer
  instructions lexing and 4.6% fewer parsing.
  `tests/test_uncaptured_resets.py` checks per-iteration capture with the
  optimizer on and off: in `for` and `while` loops, through a nested closure,
  and with a slot shared by sibling blocks. Part of the work on #173.

- **The VM runs the same instructions 13–17% faster on the self-hosted
  frontend.** No bytecode changed; the work is inside the opcode handlers:
  - The hottest handlers pop the operand stack directly instead of through
    `VM.pop()`. An empty stack still reports `Stack underflow` from the handler
    itself, through one method, `stack_underflow()`.
  - Local reads and stores test for a captured variable's cell with one exact
    type check instead of two `isinstance` calls.
  - Conditional jumps decide `true`, `false` and `nil` without `is_truthy`.
    `==` and `!=` compare two strings directly.
  - A builtin's arguments come off the stack in one slice. A return no longer
    builds a display name for an event nothing records.
  - The dispatch loop measures the code's length only when it changes chunks.

  Call-heavy code gains less, 2–9%: most of its cost is the dispatch loop
  itself. `tests/test_vm_hot_paths.py` checks each shortcut against the
  general code it skips. Part of the work on #173.

### Tooling

- **`nodus test-examples` gives each example 30 s of wall clock, not `nodus
  run`'s 200 ms.** The command checks that the shipped examples run; an import
  compiles inside the deadline, and on a loaded CI runner an example could cross
  200 ms and fail with nothing but exit 1. #971 widened the deadline in one test;
  `test_cli_compatibility` runs the command itself and failed the same way on PR
  #980. The limit is now `EXAMPLE_TIMEOUT_MS` in the command, for every caller.
- **CI times the self-hosted frontend under PyPy and CPython.** Both the
  `pypy` and the `test` job run `python -m tools.selfhost_check`. Each logs the
  instructions and seconds over every tracked `.nd` file, and fails if the
  self-hosted frontend disagrees with the Python one, which is now checked under
  PyPy too. The timings are read, not asserted. On 2026-11-21 PyPy was 2.1–2.3×
  faster on this workload of many short runs; it is about 16× on one long run.
  `docs/language/LANGUAGE_VISION.md` explains the difference. Part of the work
  on #173.

  The same change restored a slot of headroom under PyPy's 80-attribute limit
  for `VM` instances. #966 had added `optimize_bytecode` as an instance
  attribute, taking a runtime-built VM to 79, the last slot before the cliff
  that cost about 9× in #702. It is a class-level default now, and a
  runtime-built VM holds 78.

- **A Nodus lexer and parser written in Nodus, checked against the real ones.**
  `examples/selfhost/` ports `nodus.frontend.lexer` and `nodus.frontend.parser`
  in about 1,900 lines. `python -m tools.selfhost_check` runs them over every
  tracked `.nd` file, compares the tokens and AST with the Python frontend, and
  reports the VM instructions each phase took. They agree exactly on every file.
  `tests/fixtures/selfhost/constructs.nd` covers the constructs the corpus never
  uses: goals, `extern`, compensation, `each` and action expressions.
  - The cost is now about 1,710 instructions per source line: 36.9 per
    character to lex and 102 per token to parse. That is after the VM work and
    the fused instructions below. It is about 24× slower than the Python
    frontend.
  - Parsing was 263 per token as first written. Half of that was the parser's
    design, not the VM: `peek` stepped over comments on every call, and the
    expression ladder tested the current token once per operator. The parser
    now takes comments out of the token list once, reads each token's kind once
    per level, and parses binary operators in one precedence loop. The trees
    still agree on every file.
  - That puts compiling a self-hosted compiler at roughly 12–21M instructions,
    against an earlier estimate of 100–300M. The first measurement said 30–50M,
    partly because it miscounted the corpus's lines.

  Part of the work on #173; that issue stays open. Writing it found #949, #950,
  #952 and #954.

- **CI runs the test suite under PyPy.** A new `pypy` job runs `pytest` on
  `pypy3.11`. PyPy is 10–12× faster on long Nodus runs, and until now no CI
  job could see it break: the #702 attribute cliff cost ~9× under PyPy for
  three releases with every gate green. It also catches what CPython's
  reference counting hides, a file handle left to the GC (#516, #701).

  Its first run found five failures, none a runtime defect except #946.
  - **Three tests wrote a file without closing it.** CPython flushes such a
    write at once; PyPy flushes it when the GC gets to it, so the code under
    test read an empty file. Two were in the `--shapes` phase's tests, one in
    `test_rebuild_is_inert.py`. A fourth, in `test_store_clock.py`, passed by
    luck and is fixed too. The `--shapes` phase also left its own reads
    unclosed, which failed temp-directory cleanup under PyPy on Windows.
  - **Two tests assumed CPython's speed.** `test_two_execution_paths.py` relied
    on a 400,000-iteration loop overrunning the CLI's 200 ms budget, and PyPy
    finished it inside it. It now loops for 400 ms of wall clock, with the step
    limit off on both paths: warm PyPy executes about 8M instructions in those
    400 ms (CPython about 0.5M), so on a fast runner the 10M step limit fired
    first. `test_server.py`'s runaway-program test likewise saw the step limit
    before the deadline. It now accepts either sandbox limit; the deadline
    itself is pinned by `test_serve_execution_budget.py`.

  Part of the work on #173; that issue stays open.

- **#931: `nodus_gate --open-claims` reports a document calling a closed issue
  open.** "The gap is #395", "still open in #380" and "SCHED-002 (#95) open" are
  true the day they are written and false the day the issue closes, and nothing
  re-reads them. Three documents called #395 "the gap" for two and a half months
  after it closed, through four releases of reviews.

  The phase checks present-tense claims only ("tracked as #N", "#N stays open",
  "until #N is fixed") and leaves history alone ("Filed as #N", "#N has been open
  since…"). It reads issue states from a committed cache,
  `tools/issue_states.json`, written by the new `python -m
  tools.refresh_issue_states`, so CI makes no network call. It is advisory in
  `--all`. A release refreshes the cache and runs it `--strict` (new Gate 3e in
  `RELEASE_GATES.md`). Scope is current documents, and only `[Unreleased]` of
  this file. History in a current document is allowlisted per file and issue
  (`open-claim:<path>#<N>`).

  Its first run on `main` found nine claims. Seven were fixed by checking what
  each issue's fix actually did, which twice changed more than the word "open":
  - #380 closed on a speed-up, not the bound two notes said it still owed;
  - the #322 caveat in the workflows guide described a mechanism #322 removed.
    Re-tested, a nested `run_workflow` still runs again when its step is
    replayed, which is what the caveat now says.

  Two are history and allowlisted. Against the tree before #930, it reports
  all seven claims #931 listed by hand and eleven more. Pinned by
  `tests/test_open_claims_phase.py`.

## [5.16.0] - 2026-11-11

### Changed

- **#917: a rebuild that re-runs a top-level effect now says so, and 6.0.0 will
  refuse it.** Resuming a stored run rebuilds its program by re-running its top
  level (a workflow resume, `nodus workflow sweep`, a durable coroutine). Since
  #909 that skips `main()` and the scheduling builtins. Any other top-level call
  that reaches outside the program happened again on every resume, silently.
  Now each one raises a `StagedFlipWarning` naming the call and its line, and is
  recorded for `nodus check --staged` when `NODUS_STAGED_FLIP_REPORT` is set.
  The behaviour is unchanged until 6.0.0, when it is refused (staged flip
  `rebuild-effect`).
  - **What counts as an effect** is decided by capability: writes, network
    (GET included), subprocess, `env_set`/`env_unset`, agent, tool and syscall
    calls, and memory writes. Reads (`read_file`, `env_get`, memory reads) do
    not count.
  - **Host functions** count unless registered with
    `register_function(..., rebuild_safe=True)`.
  - **Override** for a run whose stored source predates the fix:
    `runtime.sweep(rebuild_effects="allow")` or `nodus workflow sweep
    --rebuild-effects allow`. `"refuse"` opts into the 6.0.0 behaviour early.

  Guide: `docs/migration/v6.0-staged-flips.md` §6.

  **`nodus check --staged` finds them from source too (#922).** It looks in any
  file that runs a workflow, a goal or a durable coroutine: at its top-level
  statements outside `main`, and in the same-file functions those call. It
  reports effectful builtins (by the runtime's own rule), stdlib wrappers
  (classified by reading the stdlib's source), and `extern`-declared host
  functions, each with its line. A run's report is merged into the same flip,
  which adds host functions called without an `extern`. Building it found that
  the runtime warning pointed into `std:fs`'s own source for a top-level
  `fs.write`. It now names the user's line, through the same `user_facing_loc`
  runtime errors use, and a test holds the static and runtime positions equal.

- **Durable coroutines: `durable_spawn(key, fn, args)`, and `checkpoint` inside
  a function.** `durable_spawn` runs `fn(args...)` as a coroutine backed by a run
  record in the workflow store. Each `checkpoint "label"` it reaches is written
  to the store before the coroutine goes on. If the process dies, calling
  `durable_spawn` again with the same key (typically by running the program
  again) resumes the run from its last checkpoint: the work before it does not
  run again. A finished key does nothing and returns the run id. The contract
  is **at-least-once between checkpoints**: work after the last checkpoint is
  re-run after a crash.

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

  Requirements and refusals:

  - **Needs a store whose claims are exclusive across processes**:
    `NODUS_WORKFLOW_STORE_BACKEND=sqlite` today; the default from 6.0.0.
  - **Checked at the `durable_spawn` call:** the entry must be a named top-level
    function with no captured variables, and the arguments must be plain data.
    They are copied, and the coroutine sees the stored copy.
  - **A checkpoint inside a `for` loop over a list works** (#911): the list
    and the loop's position are saved with it, and a resume continues with the
    next element. A `for` over a user-defined iterator (a record with
    `__next__`) keeps its position in its own code, so a checkpoint there raises
    a catchable error that says so. The continuation format is now
    `nodus-continuation/2`, and `/1` data is still read.
  - **The same key with different arguments** is refused: a key names one run.
  - **Cancelling one from outside** (#912): `nodus workflow cancel --key <key>`
    (or a run id; `runner.cancel_run(run_id_for(key))` from Python). The run
    becomes `cancelled`, and neither a re-run nor a sweep resumes it. A live
    holder notices at its next checkpoint or claim renewal and unwinds the way
    `cancel(task)` does: `finally` runs, `catch` cannot swallow it, and a
    `checkpoint` inside `finally` does nothing. Every durable write now goes
    through the store's new `update_claimed_run`, which checks the claim and the
    status and writes in one transaction, and `renew_claim` refuses a terminal
    run. Together they close a race in which a cancel, or a takeover, landing
    between a holder's read and its save was overwritten and the run came back
    `running`.
  - **A run held by a live process** is left alone, and the caller is told so on
    stderr, with how long the claim has left. A process that loses its claim
    to another stops its copy at once and never writes to the record again.

  **`checkpoint` changed where it is accepted.** Inside any function body it now
  compiles, because whether a function runs durably is decided at run time.
  Outside a step and outside a durable coroutine it fails at run time with a
  message naming `durable_spawn`. At module level it is still a parse error,
  with a new message. Inside a step it is unchanged. The word is still not
  reserved.

  **Deadlines survive the restart.** The scheduler's clock counts from process
  start, so a deadline held in a local (`runtime.time_ms()`, a `sleep_until`
  target, `std:loop`) would mean something else in the process that resumes
  it. Each checkpoint now records where the coroutine's clock stood, and the
  resumed coroutine's clock continues from there plus the wall time that
  passed. The offset is per coroutine: two runs checkpointed at different
  times keep their own timelines, and ordinary coroutines are unaffected. A
  host clock that went backwards is clamped, so time never runs backwards for
  the coroutine.

  **A long-lived host resumes them.** `nodus workflow sweep`, and the server's
  background sweeper, now resume unfinished durable coroutines (report bucket
  `resumed_coroutines`), under the same claim as `durable_spawn`. So a sweep
  and a restarted program can never both resume one run. The program is
  rebuilt from the source stored with the run, and its top-level
  `durable_spawn` is suppressed during that rebuild. Host functions must be
  re-supplied by the sweeping host, as for a rebuilt workflow. `nodus workflow
  resume <id>` on a durable coroutine now says where it is resumed instead of
  failing as if it were a broken workflow.

  **Errors point at the checkpoint.** A `checkpoint` that fails, inside or
  outside a durable coroutine, reports the line and column of the `checkpoint`
  word. Before this, one pointed at its label and the `for`-loop refusal carried
  no position at all. Both were found writing the guide.

  This is stages 4b–4d of durable coroutines (#180). Experimental. Guide:
  `docs/guide/durable-coroutines.md`. `OPERATOR_OR_EMBEDDER_RUNBOOK.md` §6.2,
  which said only a workflow survives a crash, is rewritten. Pinned by
  `tests/test_durable_spawn.py`, `tests/test_durable_clock.py` and
  `tests/test_durable_sweep.py`, each including a real process kill. Known
  limit: a rebuild re-runs a top-level host call or effectful builtin outside
  `main`. It is reported now and refused at 6.0.0 (see the rebuild-effect entry
  below).

- **`checkpoint "label"` where it can record nothing now fails with an error that
  names the rule.** It used to fail at run time with `Undefined variable:
  checkpoint`. That told you neither where `checkpoint` works nor what to do
  instead. At module level it is now a compile-time error, reported by `nodus
  check` too. Inside a function it compiles (see the durable-coroutines entry
  above: whether a function runs durably is decided at run time), and outside a
  step and outside a durable coroutine it fails at run time. Both messages point
  at `durable_spawn` and at running the work as a workflow step.

  This was stage 1 of #180.

  **`checkpoint` is still not a reserved word.** Only the identifier
  `checkpoint` followed immediately by a string literal, at the start of a
  statement, is treated as the statement. That shape can never mean anything
  else: it is a variable reference followed by a discarded string. `let checkpoint = ...`,
  `checkpoint("x")`, a record field or parameter named `checkpoint`, and the name
  and a string on separate lines all still work.

  One program that ran before is now refused: `let checkpoint = 1i; checkpoint
  "x"` on one line. It evaluated a variable and threw away a string, so nothing
  it did is lost. Pinned by `tests/test_checkpoint_outside_step.py`, which also
  checks that every allowed use of the name still runs.

- **A coroutine's continuation can be checked for durability, with reasons.**
  `nodus.runtime.durability.assess_coroutine(co)` reads a live coroutine and
  lists everything that would stop it being written down and resumed in another
  process, each with where it is: ``frame 0 (`holds`), local `ch`: a channel,
  whose other end does not survive the process``. Nothing is persisted and the
  coroutine is not changed. This was stage 2 of durable coroutines (#180); it
  is the reasoning a durable `checkpoint` refuses with, and it is provisional
  Python API, not yet a promise to embedders.

  It found something the design had wrong. **Inside a `for` body the operand
  stack is not empty**: the loop's iterator sits there for the whole body and
  keeps its position in host state. The design assumed an empty stack at every
  statement boundary, and its premises test never measured a loop. That is now
  corrected in `docs/design/v5/08-durable-coroutines.md` §3.2. Pinned by
  `tests/test_durability_predicate.py`.

- **A suspended coroutine can be written down as data and resumed elsewhere.**
  `nodus.runtime.continuation.capture_continuation(co)` turns a suspended
  coroutine into JSON-safe data, and `restore_continuation(vm, data)` rebuilds it
  against a VM running the same program, in this process or another. The rebuilt
  coroutine continues from where it stopped, and the work before that point does
  not run again. Shared and cyclic containers keep their shape. Capture refuses
  anything the durability check above reports, and restore refuses a different
  program rather than jumping into unrelated code. This was stage 3 of durable
  coroutines (#180); `durable_spawn` above is built on it. Provisional Python API; the
  data format is versioned and not yet a stable contract. Pinned by
  `tests/test_continuation_roundtrip.py`, including a round trip between two
  processes.

  **Only restore data your host wrote.** A continuation's saved positions are
  jump targets in the program. Restore refuses a different program, a function
  that has moved, and any frame naming a workflow step body (the #394 guard
  applies to rebuilt frames as it does to calls). It cannot tell a tampered
  position from a genuine one.

- **A workflow store now declares whether its claims are exclusive across
  processes.** `WorkflowStore.EXCLUSIVE_CLAIMS_ACROSS_PROCESSES` is True for
  `SQLiteWorkflowStore` and False for `LocalWorkflowStore`, whose claim is
  guarded by an in-process lock only. `require_exclusive_claims(store,
  feature=...)` refuses a store without the property and names the fix. Durable
  coroutines require it, so that a restarted program and a resuming host
  cannot both resume one run. A third-party store says False unless it opts
  in. Each built-in store's declaration is checked against an interleaved race
  in `tests/test_store_claim_exclusivity.py`. This was stage 4a of durable
  coroutines (#180).

  Both stores write each record atomically, so this is not a crash-safety
  distinction, despite how the JSON store has been described.

  Run kinds (`workflow`, `goal`, and `coroutine`) are now named once,
  in `nodus.orchestration.workflow_state`, and no other site may compare against
  a literal kind. The resume path used to treat any kind that is not `goal` as a
  workflow. A run of another kind is now refused by name, and the rehydrate sweep
  skips it rather than writing a rebuild error onto it.

### Fixes

- **#921: an error raised by a call points at the call.** A call is compiled after
  its arguments, and the position it was reported at was the last argument's:
  `len(     42i     )` said column 18, where `len` is at column 9. A frame's call
  site is the same position, so every "called from" line in a stack trace was off
  the same way. A no-argument call reported its `(` instead. Now each call points
  at the start of what is called: `len` in `len(...)`, `fs` in `fs.read(...)`,
  `xs` in `xs[0](...)`. A `print` statement points at `print`. **Columns in
  error messages and stack traces change** wherever an error was raised by a
  call, so anything that parses them will see new numbers. Lines are unchanged.
  The documented outputs that quoted the old columns were re-run and updated.

- **#920: `nodus workflow resume` / `replay` and `goal-resume` exit 1 when they
  fail.** These commands print the workflow runner's answer, and a run that does
  not exist, could not be rebuilt, or is not a workflow comes back as
  `{"ok": false, ...}`. The CLI exited by whether the command *executed*, so it
  printed the failure and returned 0, and a script or cron job checking the exit
  code was told it worked. The JSON is still printed either way. One helper now
  serves every command of that shape, including `workflow replay`, which the
  issue did not name.

- **#909: a rebuild no longer re-runs `main()` or restarts spawned work.** A
  workflow resume, a sweep, or a durable coroutine's resume rebuilds the program
  by re-running its stored source, only to re-bind definitions. Two more things
  are now skipped during that re-run:
  - the scheduling builtins (`spawn`, `spawn_after`, `run_loop`, `wait`).
    `spawn` returns the coroutine unscheduled, so the rest of the top level can
    still pass it around;
  - a top-level call to `main()`. The loader already did not auto-run `main`
    during a rebuild, but a program that called it itself ran its work again.
    It is skipped at run time, not compile time, so a durable coroutine's
    program fingerprint still matches.

  A top-level host-function call or effectful builtin outside `main` still runs
  again, because it may compute a value a definition needs. Put a program's work
  in `fn main()`. Refusing those calls instead is proposed in #917.

- **#908: an embedder can sweep on VMs configured like its own runtime.**
  `NodusRuntime.sweep(min_idle_ms=..., now_ms=...)` runs the workflow sweep
  (expired waits, due retries, released schedules, orphaned workflow runs,
  durable coroutines) on VMs from the new `NodusRuntime.new_vm()`. Each one is
  built the way `run_source` builds its VM, through one shared builder: the
  runtime's registered host functions, its confinement flags, capability policy
  and approval channel, agents, memory store and limits. Resumed programs'
  output is collected into the report's `stdout`/`stderr`.

  The documented alternative was a bare `VM([], {})`. That missed the host's
  functions, so resumed code failed with `Undefined function`. Worse, it is
  permissive by default, so a program an embedded runtime would refuse (reading
  the environment, a subprocess, the network) ran unconfined once it was
  resumed. Both are pinned by `tests/test_runtime_sweep_vm.py`, which keeps the
  bare-VM escape visible as a contrast. The unused `_install_host_functions` is
  gone.

- **#907: `nodus run` shows a program's output as it is written.** It used to
  collect stdout until the program ended (the buffer that enforces
  `--output-limit`). A long-running program showed no progress, a killed run lost
  everything it had printed, and stdout landed after stderr, so an error appeared
  before lines printed earlier. Output now streams through a writer that counts
  against the same limit (`RuntimeLimitExceeded` past it, with what fit already
  shown) and flushes at every newline, so the order also survives a pipe. Only
  `nodus run` streams. An embedded `NodusRuntime` and `nodus serve` still return
  stdout as a value, and `--dump-bytecode` keeps its disassembly first.

### Performance

- **#927: the VM's dispatch loop is ~1.6x faster on CPython for compiler-like
  code, ~2x on a tight loop.** Measured head to head against `main`, alternating,
  best of four, each run a fresh process:

  | workload | before | after | |
  |---|---:|---:|---:|
  | `examples/expr_compiler.nd`, 400 expressions | 719K instr/s | 1,135K instr/s | 1.58x |
  | hot arithmetic loop | 967K instr/s | 1,909K instr/s | 1.97x |

  PyPy is unchanged to slightly faster (1.04x and 1.22x). Before each
  instruction did any work, the loop asked whether a debugger, profiler or trace
  was attached, then called `record_instruction`, which checked the scheduler's
  slice, the deadline, `max_steps`, the memory bound and the batch event. Now:
  - a separate loop handles a debugger, profiler or trace;
  - otherwise the loop counts the instruction and runs the full check only when
    the next one could fire.
  
  Every check still fires on the same instruction it did before. A test runs one
  program through both loops and requires every check at the same count, and
  another compares the check-point arithmetic against a brute-force model.
  Moving any one check point a single instruction late turns a test red.

  Two smaller costs went too:
  - a call no longer computes its function's display name unless an event sink
    or the profiler reads it;
  - `pop` no longer tests the stack's length before popping.

  Found by profiling for LIMITS-001 (#173), whose native-loop direction this
  defers.

### Tooling

- **`tools/benchmark_runtime.py` measures the compiler workload too.** Besides the
  hot loop and startup, it now drives `examples/expr_compiler.nd` over 25 to 1,600
  expressions and checks the answer, so the throughput question LIMITS-001 (#173)
  asks can be re-derived with one command. A tight loop is a JIT's best case, and
  the two workloads had been confused on that issue more than once.

  Re-measured with it on 2026-11-11, the throughput figures in the README,
  `LANGUAGE_VISION.md`, `llms.txt`, `llms-full.txt` and the ecosystem readiness
  assessment were stale: CPython is on the order of 1M instr/sec (they said 200K
  or 400K), and PyPy is ~16x on the compiler workload, not ~4-5x -- that figure
  was taken during the PyPy-only regression fixed in #702. They now give the
  order of magnitude and point at the tool. The same passages listed closure
  mutation and module privacy as missing; both work (#671, `export { ... }`),
  and only string slicing remains.

## [5.15.1] - 2026-11-07

### Security

- **#891: run-state file paths are now built from a validated id.** `graph_id`,
  `snapshot_id` and a workflow `run_id` named a `<id>.json`/`.pkl` file under a
  run-state root with no validation, so a traversing id (`../x`) escaped the
  directory. `graph_id` reaches this from **guest `.nd` code** via
  `resume_workflow(id)` — reading or deleting a `.json` outside the state dir; the
  snapshot id arrives over the server's `/restore` and `DELETE /snapshot/{id}`.
  A single `safe_state_id` in `state_paths.py` now gates every run-state path
  builder, and read/delete entry points treat an invalid id as "not found", so a
  traversing id is indistinguishable from an unknown one. Filesystem, network and
  subprocess access were already denied; this was confined to `.json`/`.pkl` state.

### Fixes

- **#893: nodus-lang works on its declared Python 3.10 floor.** `project.py` did a
  bare `import tomllib` (stdlib only from 3.11) while its sibling `user_config.py`
  had the `tomli` fallback, and `tomli` was not even a dependency — so importing
  nodus failed on 3.10 by either path, though `requires-python` claims `>=3.10`.
  `project.py` now shares the guard, `tomli` is a dependency for `python_version <
  "3.11"`, and a `py310-floor` CI job imports and runs on 3.10 so the floor is
  tested. Surfaced by a downstream package's CI; nodus-lang's own tests 3.11 only.
- **The docs now agree on 36 companion packages.** `llms.txt` (which ships in the wheel), the getting-started guide and the roadmap said 35, while the ecosystem guide, `LIBRARY_ECOSYSTEM.md` and the onboarding guide said 32. The ecosystem guide also had no rows for `nodus-a2a-wire`, `nodus-container`, `nodus-extensions` or `nodus-workflow-ai`, and still called `nodus-flow` by its old name.
- **The docs now name `PyJWT` as `nodus-auth`'s JWT dependency.** The ecosystem guide, the package quick reference and `WHY_PYTHON_NOT_NODUS.md` still said `python-jose`, which `nodus-auth` dropped in 0.2.0.

### Tooling

- **Plain `pytest` now runs `tests/closed_issues/`.** Its `issue_*.py` files did not match pytest's default pattern, so each ran only when `nodus_gate --closed-issues` was asked about that issue's CHANGELOG section. Two had rotted unseen and are repaired: one no longer imported, and one rejected `nodus-workflow-ai`. The companion-count check also now reads all of `docs/` instead of a fixed list of files.

## [5.15.0] - 2026-09-25

### Changed

- **#875: `max_terminal_runs` deletes the runs it was always documented to
  delete.** It is described as the hard ceiling on a store's size — *"a host
  that keeps a store for years and wants a hard ceiling sets this"* — and it was
  not one. `_prune_terminal_runs` chose what to remove from the age-bounded
  listing, which drops terminal runs older than `terminal_max_age_days`, and
  terminal is exactly what it deletes. So the only records it could see were the
  ones it was least meant to remove. Measured: a ceiling of 2, six finished runs
  with four aged past the bound, left **6** files on disk and the four survivors
  were the four oldest — the exact inverse of the intent.

  **This deletes strictly more, so read it as a behaviour change and give it a
  "not additive" row at release.** It is opt-in — `max_terminal_runs` defaults
  to `None` and an unset cap still deletes nothing — so only a host that asked
  for a ceiling is affected, and it now gets the ceiling it asked for. A host
  relying on the accidental retention of old records should unset the cap.

  **Live runs are untouched, at any age.** That guarantee is the
  `status in TERMINAL_RUN_STATUSES` filter and does not depend on which listing
  feeds it; `waiting`, `running`, `pending` and `retry_scheduled` all survive
  being the oldest records in the store, which the regression test asserts with
  a control proving finished runs are pruned in the same call.

  Costs no extra I/O: since #869 the listing reads every file anyway, because a
  run's status is only knowable by loading it. What it adds is materialising the
  records the bound used to discard after paying for them — 53 ms to 65 ms at
  400 aged records — and pruning shrinks the directory, so it is self-limiting
  in a way the un-pruned case never was.

- **#873: a resume can no longer exceed the budget the host set on the caller.**
  `_resume_target_vm` builds a child VM when a resume needs a rebuild (#328), and
  that child was given no bounds at all. Measured with every bound set
  non-default, **five** were lost: `max_steps`, `deadline` and `max_memory_bytes`
  to `None`, and `max_frames` from a host's tighter cap back to the 10,000
  default. So a guest escaped every bound by parking and resuming:

  ```
  300 ms budget  -> 8 resumes, ~800 ms of work, PASSED
  5,000 steps    -> ~270,000 instructions,      PASSED
  ```

  **The caller's own deadline did not rescue it.** A `deadline` is absolute, so it
  looks as though time spent in the child is already charged — but it is only
  consulted every 100 instructions, and a program doing eight `resume_workflow`
  calls never executes 100 more, so it is never re-checked.

  Ceilings now copy across; `max_steps` is a counter, so the child gets the
  remainder and its usage is charged back to the caller when the resume returns.
  Without the charge-back every resume would be handed a fresh allowance and the
  split would be decorative. `task_step_budget` is deliberately not inherited —
  it is the scheduler's per-slice fairness allowance, not a host bound.

  **This is behaviour-changing, and needs a "not additive" row at release.** A
  resume costs roughly 99 ms and the `nodus run` default is 200 ms
  (`EXECUTION_TIMEOUT_MS`), so a script doing two or more resumes under the
  default now times out where it previously overran in silence.
  `nodus run --time-limit N` (seconds) is the fix, as it already is for anything
  else that needs more than 200 ms. A single resume still fits.

  `resume_workflow` and `resume_goal` dispatch through one helper now
  (`VM._dispatch_resume`) rather than four duplicated lines each — the
  charge-back would otherwise have been added to one of them.

### Fixes

- **#871: a rehydrated run sees its data in the order the live run built it.**
  The graph snapshot and both stores persisted state with `sort_keys=True`, so a
  map a program built as `{web, code, data}` came back `{code, data, web}` after
  a cross-process resume. Same content, different string — so anything derived
  from it differed across a restart: a draft, a hash, an `@exactly_once` key.
  That last one is how it was found, an idempotent publish re-firing on a
  rehydrated replay of an identical draft.

  JSON objects preserve order and `json.load` round-trips it, so nothing but the
  sort was destroying it. Step results and `state` cells both round-trip now, on
  both backends.

  **Canonical form is unchanged where an identity is computed.**
  `compute_action_id` and the bytecode cache key still hash sorted payloads, and
  must: there two equal maps built in different orders have to produce one
  answer. The distinction is *reported* vs *compared* — persisted state is read
  back and handed to a program, an identity is hashed — and the regression test
  asserts both directions, so removing the sort where it is load-bearing fails
  too.

  No canonical mode was added to `std:json`. It was the alternative fix, and with
  order round-tripping it is no longer needed for this: `@exactly_once` already
  canonicalises internally, so a key derived from a step result is stable across
  a restart without the caller doing anything.

- **#870: rejecting a draft and replaying it with feedback works again.**
  `resume_workflow(id, "before_draft", {"feedback": "..."})` on a waiting run
  replays from that checkpoint with the payload visible to
  `workflow_resume_payload()`, and parks at the wait again. Post-wait steps do
  **not** run, so a side-effecting `publish` cannot fire on a rejection.

  #482 (5.5.0) refused it, on the stated grounds that *"the rollback re-armed
  the wait and the payload was silently discarded"*. The payload was not
  discarded — measured on 4.0.8, where the spelling worked, it reached the
  replayed step. What it did not do was **satisfy the wait**, which is a
  different thing and is exactly what a reviewer rejecting a draft wants. The
  5.5.0 entry is annotated rather than rewritten, since it is what that release
  shipped.

  The capability was never actually removed, only its spelling: the refusal's
  condition includes `event_type is None`, so passing that **verification**
  argument to the Python runner has skipped it the whole time. Relying on an
  accident was the state of the art here, and the two-phase workaround people
  found instead is worse — two calls, and it runs every post-wait step.

  **`resume_workflow(id, "checkpoint")` with no payload is still refused**, and
  that refusal is what #482 earned: a rollback re-enters the waiting step, which
  waits again, so nothing changes behind a healthy-looking result. Its message
  now names both recipes rather than only the advancing one. A checkpoint the
  run has not reached, and a typo'd one, already failed with `Checkpoint not
  found` and still do.

- **#869: a run parked at `workflow_wait` no longer ages out of existence.**
  `LocalWorkflowStore` skipped any file whose mtime was older than
  `terminal_max_age_days` (default 30) *before opening it* — the only way to
  bound the scan, and one that cannot tell a finished run from one waiting on a
  human. A run parked longer than the bound stopped being findable by
  everything that could have rescued it, while `get_run(id)` returned it,
  `waiting`, the whole time: `nodus workflow runs` reported `waiting: 0`, the
  adoption sweep never saw it, `migrate-store` neither carried it nor reported
  it as skipped (`migrated=0 skipped=0 failed=0`), and the #174 warning that
  exists to say *"these runs will be stranded at 6.0.0"* went silent for
  precisely the store whose runs were about to be stranded.

  The bound now applies only to runs established as **terminal**, which means
  reading each file: measured with every record aged out, `list_runs()` goes
  from 1.0 ms to 53 ms at 300 runs and 34 ms to 2.2 s at 10,000 — about a 7%
  duty cycle against the 30 s sweep at ten thousand accumulated runs.
  `SQLiteWorkflowStore` has never filtered and has always paid the equivalent.

  **`migrate_workflow_store` now enumerates `list_all_runs()`**, new and
  concrete on `WorkflowStore` so no out-of-tree store breaks at construction
  (#185's lesson). A migration is the one operation that must be exhaustive, and
  it disagreed with the stranded-runs warning, which counts raw files — which is
  how a downstream store reached 549 warned / 114 migrated / 435 permanently
  stranded, with a warning that could never be cleared.

  `AUDIT_LIMITS.md` already claimed *"a workflow that `workflow_wait()`s for
  months will remain in waiting status indefinitely as long as the store is
  intact and the sweeper runs."* That is true now; nothing had been checking it.

- **#868: a VM derived from another now inherits the host state it works for,
  not just its authority.** A cross-process resume ran on a child VM with an
  empty `tool_registry`, so `tool.call` inside a resumed step returned an error
  **value** — `Tool 'x' is not registered` — which a step could return as its
  result. The run finished `ok` with every step `completed` and the host handler
  never called. Reported against 5.14.0 by a downstream project whose `publish`
  step reported `published: true` with no file written.

  The child was also getting a fresh `InMemoryEffectStore` in place of one
  injected with `set_effect_store()`, so `@exactly_once` lost its durability
  exactly where it exists to provide it: a resume in a new process.

  Measured with every value set non-default, that child lost **twelve**
  attributes, not the two reported. `HOST_STATE_ATTRIBUTES` and
  `inherit_host_state()` now name the set once, beside the
  `AUTHORITY_ATTRIBUTES` pair they mirror, and all four derivation sites use
  both. The sites had four different hand-written lists: the tool-handler child
  copied six of the module VM's seven (`session_id` was missing), the resume
  child copied two, and the DAP evaluate VM copied none — so the debug console
  reported a registered tool as unregistered.

  **`input_fn` moved into `AUTHORITY_ATTRIBUTES`**, because `allow_input=False`
  installs a refusing stub there and a derived VM was getting the real `input`
  back: a guest that could not read stdin in the program could read it from a
  resumed step.

  Run budgets (`max_steps`, `deadline`) are deliberately still not inherited —
  a partly-spent quantity is not a setting, and copying one needs its own
  decision. Filed (open) as #873.

- **#868: a module function's `agent_call` reached the process-global agent
  registry instead of its own runtime's.** Found by asking what else had this
  shape. `agent_registry` is read straight off the VM with no chain walk, so
  crossing a module boundary undid the per-runtime isolation #185 added —
  which `services/agent_runtime.py` describes as "a cross-tenant capability leak
  rather than merely shared state". Measured with two runtimes in one process
  and agents of the same name: the top-level call answered `TENANT`, the same
  call inside a module function answered `GLOBAL`.

## [5.14.0] - 2026-09-18

Eight release-claims probes were added for this cycle's surface — the `serve`
budget and its per-request bound, a breach returning rather than hanging,
`/workflow/run` executing once, the nested cross-module fan-out, the shared
trust store, `--time-limit` meaning seconds in both `workflow run` forms, and
the two prose checks every cycle carries. 129 probes, run per-PR by CI and
again against the built wheel at Gate 10b.

Every fix in this release was found by running something that had never been
run: the two example directories CI does not cover (`examples/orchestration`,
`examples/webhook_bridge`), and then the server paths those examples took.

### Changed

- **#857: `nodus serve --time-limit SECS`, and a per-request `timeout_ms`.**
  Every program submitted to a `RuntimeService` -- `/execute`, `/graph`,
  `/workflow/run`, `/workflow/plan`, `/goal/run`, `/goal/plan`, sessions or
  not -- ran at the CLI's 200 ms default, at eight runner call sites, and no
  flag, payload key or environment variable could raise it. Because the
  deadline is checked every 100 instructions and a blocking host call is not
  in the instruction stream, a workflow with one real HTTP call fit or timed
  out depending on how many instructions followed the call; the
  `examples/webhook_bridge` workflow timed out *after* posting to Slack and
  logged the delivery as failed.

  The server's setting is the ceiling; a request may ask for less with
  `timeout_ms` and never for more, and a malformed value is refused rather
  than ignored. The budget is computed once (`RuntimeService._budget`) and a
  source test holds every runner call to it. `nodus workflow run` and
  `nodus goal-run` gained `--time-limit` too; the hidden legacy
  `workflow-run --time-limit` took its value as **milliseconds**, so
  `--time-limit 30` was a 30 ms budget -- seconds now, like every other one.

### Fixes

- **#862: a step that exceeded the budget under `nodus serve` hung the request forever.**
  Found while testing #857 -- raising the budget would have turned every
  timeout into a hang. A service puts the task graph in worker mode, where
  each step runs on a thread through `dispatcher.submit`; the deadline's
  `RuntimeLimitExceeded` came out of that call *above* the `try/finally`
  that decrements `active_workers`, the thread died still counted, and the
  request thread waited on `worker_cond` indefinitely. `while (true)` in a
  step was a one-line denial of service against the server. The breach is
  carried back to the request thread and re-raised there, which is what the
  scheduler path already did: `ok: false`, `Execution timed out`, and the
  next request is answered.

- **#858: `/workflow/run`, `/goal/run`, `nodus workflow run` and `nodus goal run` ran a self-running program's flow twice.**

  Each executes the program and then runs the flow it defines. A program that
  also calls `run_workflow(w)` -- the form the guide teaches, and what
  `examples/webhook_bridge` submitted -- had every step run twice, and the
  response's `graph_id` named the second run. Two Slack posts per webhook.

  The VM records the last flow the program itself started
  (`VM.last_run_result`, set in one helper for `run_workflow`, `run_goal` and
  `goal … over …`), and both runners report that run instead of starting
  another. A definition-only program is run for exactly as before.
  `tests/test_workflow_run_single_execution.py` covers both entry points and
  all three flow kinds, plus the CLI; the contract is now stated in
  `docs/runtime/SERVER_MODE.md`, which used to say only "see `server.py`".

- **#855: the first HTTP call of every runtime paid ~0.5 s loading the CA bundle.**

  `httpx.Client()` builds a fresh `SSLContext` and loads the certifi bundle
  from disk each time it is constructed -- 380-995 ms measured on Windows --
  and there is one client per root VM. So every `NodusRuntime` paid it on its
  first request, every `nodus serve` request paid it (one VM per request;
  ~450 ms of a ~500 ms workflow-with-one-post), and in an async fan-out the N
  worker threads all waited on the client lock while one paid it, which read
  as the fan-out serialising. The trust store is built once per process now
  and handed to every client as `verify=`; the per-VM client and its
  connection pool are unchanged. Measured: a second runtime's two 300 ms
  requests went from 1045 ms to 618 ms. The *first* request in a process
  still pays the load once -- a cold first fan-out is 0.76-1.3 s for
  6 x 300 ms, down from 1.1-1.9 s -- which is why
  `examples/orchestration/fanout_walltime_test.nd` keeps its warm-up.

- **#856: a coroutine spawned by a module function reached through a foreign closure ran on the wrong VM and was silently dropped.**

  `_try_enter_foreign_closure` and `_foreign_closure_origin` restored a context captured on *another* VM wholesale, and that context carries the capturing VM's `builtins` table -- closures over that VM. From that frame on `coroutine()`, `spawn()` and `run_loop()` acted on the caller's VM: the coroutine was owned there, pinned to the caller's own caller's chunk, resumed straight into a `HALT`, and left `running` and never re-queued. No error; the inner `run_loop()` returned at once. Any cross-module fan-out whose worker fanned out again -- `examples/orchestration/judge_panel.nd`, which had never actually run -- lost every inner result.

  A foreign context is now adopted onto this VM's builtins at the point it is installed (`VM._adopt_foreign_ctx`); the program half stays the caller's. `tests/test_foreign_ctx_keeps_own_builtins.py` pins it with a three-file repro, both entry points.

  Filed (open) while getting here, not fixed by this entry: #855 (the first HTTP call's client-construction cost), #857 (`nodus serve`'s unraisable 200 ms budget) and #858 (`POST /workflow/run` running a self-running program's workflow twice).

## [5.13.0] - 2026-09-08

Six release-claims probes were added for this cycle's surface — `copy()`'s
three decisions, state-cell ownership, `fs.ensure_dir` refusing a file,
`nodus serve`'s filesystem default, and the two prose checks every cycle
carries. 121 probes, run per-PR by CI and again against the built wheel at
Gate 10b.

### Added

- **`copy(value)`: a deep copy of a list, map or record (#814).** Assignment
  binds a reference, so there was no way to hand a container somewhere and keep
  it from being changed underneath you. Two of the three kinds had an awkward
  workaround — `col.map` over a list, `keys()` and a loop over a map — and
  **records had none**, since `keys()` refuses a record and its fields cannot be
  enumerated. A global, like `len` and `keys`: no import, and it cannot collide,
  because guest code can shadow a builtin name.

  Three decisions, each recorded in `docs/design/v5/09-container-aliasing.md`:

  - **Deep, not shallow.** Shallow was the option already expressible, and it is
    the one that gives false confidence — a shallow copy of `{"inner": [1, 2]}`
    still shares `inner`, which is the case you were protecting against.
  - **Shared structure is preserved, not expanded**, via a memo on object
    identity. Not a refinement: all three container kinds can hold a reference to
    themselves (`list_push(a, a)`, `m["self"] = m`, `r.x = r`), so a memo-less
    deep copy hangs.
  - **A value holding a live handle is refused, and the error names where it
    is** — `copy(x) cannot copy the value at handler (function)`. Same line the
    language already draws for a `state` cell (#498); sharing the uncopyable leaf
    would return a copy in name only.

  Not in `std:collections`, which #814 suggested: records are not collections,
  and the record case is the one that motivates the surface.

### Fixes

- **#845: `fs.ensure_dir` reported success for every failure.** It was written
  in Nodus as `mkdir(path); return path` with the result discarded, so a failure
  came back as the path. With a *file* at the target it created nothing, and the
  next write into that path failed with *"parent directory does not exist"* — at
  a call site with no visible connection to the one that lied.

  **The repair that looks obvious is wrong**, and it is the reason this took a
  new builtin rather than a missing `let`. Propagating `mkdir`'s error breaks the
  function: `fs_mkdir` uses `exist_ok=False` and so fails on an *existing
  directory* too, which is precisely the case `ensure_dir` exists to absorb.
  Telling the two apart in Nodus would need an `is_dir` predicate `std:fs` does
  not have, and would ask the filesystem twice with a window in between.

  `fs.ensure_dir` now delegates to a builtin using `os.makedirs(exist_ok=True)`,
  which is that distinction made once by the OS: an existing directory succeeds,
  missing parents are created, and a file at the target is
  `io_error: path exists and is not a directory`. It still returns the path, so
  nothing that worked before changes. A wrong-typed argument throws `kind="type"`
  like every other `std:fs` entry point, and it is confined by `allowed_paths`
  and classified `FS_WRITE`.

- **A guard for the shape, not the instance.** `tests/test_fs_ensure_dir.py`
  also checks that **no** `stdlib/*.nd` function calls something that can return
  an err record and throws the result away. The set is derived, not listed: a
  Python builtin whose body reaches `vm.make_err` returns err records, and a
  stdlib `fn` whose body is `return <such a call>` returns them too — the
  delegation pattern nearly every stdlib function uses. 29 of the 227 registered
  builtins qualify; `ensure_dir` was the one place a result was dropped.

  Its limit is stated in the file rather than left to be discovered: the
  transitive step is one level deep, so a wrapper returning an error through a
  conditional is not recognised. It covers the shape that actually occurred.

- **#843: `nodus serve` confines the filesystem by default.** Code submitted to
  `POST /execute` could read and write anywhere the server process could —
  verified off disk against a running server, reading
  `/etc/hosts` and writing outside the project tree. `RuntimeService` defaulted
  `allowed_paths=None`, which the VM reads as "fall back to `fs_root`", while the
  service builds its VMs with `source_path=None` and therefore no `fs_root`.
  Both halves of the fallback absent means no restriction at all.

  It is the asymmetry #754 closed for subprocess, network and environment, with
  the filesystem left out. The reasoning is the same and is stated in that
  constructor: the CLI's permissiveness rests on the developer having authored
  the script, and that does not survive the trip to a socket.

  A default `nodus serve` is now jailed to its working directory.
  `--allow-paths` narrows or widens it; passing `allowed_paths=None`
  explicitly remains an opt-in escape hatch.

- **A second defect underneath it: `--allow-paths` denied the directory it
  named.** `_apply_runtime_policies` assigned `vm.allowed_paths` raw, skipping
  the `normcase(realpath(...))` normalisation `VM.__init__` applies — and
  `_ensure_path_allowed` compares candidates that way. On Windows a root stayed
  as the caller spelled it while every compared path was lowercased, so nothing
  matched and the jail refused **everything**, including files inside the
  allowed directory. `_new_vm` built the VM correctly and then overwrote it on
  the next line.

  Worse than the unconfined server in one respect: it is the documented
  mitigation, so an operator who took the documented step believed they were
  covered. `normcase` is identity on Linux, which is why CI never saw it.

  `VM.set_path_policy()` is now the only way to install a path policy after
  construction, and `__init__` uses it too.

- **The sentinel and its resolution moved to `runtime/capability.py`**, beside
  the Floor — both answer *where may guest code touch the filesystem*. There
  were already two readers of `NODUS_ALLOWED_PATHS`, in `NodusRuntime.__init__`
  and `cli.py`, disagreeing about an empty value; `RuntimeService` would have
  been a third. `capability.py` imports only stdlib, so `services/` can use it
  without the cycle `embedding.py` would create.

  `nodus run` is untouched. It is confined by *project root* through `fs_root`,
  a different mechanism on a different branch, and a test pins that it still
  refuses with the project-root message rather than the `allowed_paths` one, so
  a later change cannot quietly move the CLI onto the service's jail.

- **The wheel's own agent index pointed at 36 files that are not in it.**
  `llms.txt` ships inside the package and says "start here if you are an agent",
  and every one of its 36 relative links — `README.md`, `docs/guide/*`,
  `llms-full.txt` — resolved to nothing from `site-packages/nodus/`. They are
  absolute `blob/main` URLs now, which work from the wheel, on GitHub, and for a
  web crawler. A new **Runnable Code** section indexes `demos/` and `examples/`,
  which had 0 of 4 and 0 of 3 of their documents listed.

- **`nodus test-examples` could not work from an installed wheel, and said so
  while returning 0.** It resolved `<venv>/Lib/examples`, printed nine "Missing
  examples" lines and exited successfully. The examples the command runs now
  ship (`tools/sync_examples.py`, the same generated-copy arrangement `llms.txt`
  uses), and a missing example is a failure.

  That exit code hid a real gap in the repo, not just in installs:
  `examples/file_utils_demo.nd` was pruned on **2026-05-25** and stayed in the
  command's list. CI runs `nodus test-examples` as its "Example suite" step, so
  for **thirty tagged releases** that step announced a missing example on stderr
  and passed. The stale entry is gone and `tests/test_examples_shipped.py`
  fails if the manifest ever names a file that does not exist again.

- **#816: example code no longer spells an in-place push as a reassignment.**
  `list_push` mutates the list and returns the same one — documented, and
  contradicted by `xs = list_push(xs, v)`, which reads like a functional API
  returning a new list. A reader who learns lists that way has no reason to
  expect `let b = a` to alias, which is the rule right next door.

  **The sweep found five times what the issue named.** #816 cited two files; the
  idiom was in four, at twenty sites — both remaining release probes, and
  `packages/nodus-scheduler`, which is real Nodus read as a reference for how to
  write Nodus. `tests/test_list_push_idiom.py` is the guard, because nothing
  checked and that is why it spread. Chaining and
  `let xs = list_push([1, 2], 3)` are correct uses of the return value and are
  not flagged.

  `standard-library.md` now says what the return value is *for* — chaining —
  with an executed example showing that the returned list is the same list.

- **#822: a workflow `state` cell now owns its value, and every way of changing
  one is recorded.** `cell[i] = v` and `m["k"] = v` lowered to a *read* of the
  cell followed by an in-place mutation, so `TrackedState.__setitem__` was never
  called and the step that changed the cell was not recorded as writing it.
  Measured, two concurrent steps writing one cell:

  | spelling | before | now |
  |---|---|---|
  | `m = { "k": 1i }` | warns, names both steps | unchanged |
  | `n += 1i` | warns, folds correctly | unchanged |
  | `m["k"] = 1i` | **silent**, one write lost | warns, names both steps |
  | `cell[0] = 1i` | **silent**, one write lost | warns, names both steps |

  So #485's lost-update report, #547's staged 6.0.0 error and the `merge:`
  policies were all blind to the spelling people reach for when updating one
  element of a cell. A fold cell also lost its declaration refusal:
  `acc = [1i]` on a `merge: "append"` cell was refused, `acc[0] = 1i` was not.
  It is refused now, at compile time, naming `acc += ...` as the fix.

  Two related holes closed by the same ownership rule: a step could read a cell
  and mutate what it read, and a step could assign an outside container into a
  cell and then mutate that container — from the same step or a later one — with
  the cell changing underneath it.

  **#578's barrier inference was never affected** and is pinned by test so it is
  not "restored": `_record_container_write` already walked an index chain to its
  root at compile time. It was the runtime half that was missing.

  Cost, measured rather than estimated: a scalar cell is unchanged; growing a
  list cell in a loop is about +20%; the worst plausible shape — a 200-element
  cell written by index 200 times — is **+57%**, since the copy is O(cell size)
  per write. Reasoning and the rejected options are in
  `docs/design/v5/09-container-aliasing.md`.

- **#811: the release-claims probes run in CI, and the flags they pass are
  checked.** `tests/eval/release_claims_probe.py` is the Gate 10b harness and
  ran only at a release, so a probe could go stale and nobody learned until the
  next cut. That happened at 5.12.0: a probe passed `--allow-paths` to
  `nodus graph`, which has never declared it, and #791 turned that from harmless
  into an error. **The identical line was fixed in a *test* when #791 landed** —
  CI runs tests and did not run probes.

  The issue's cost objection was that the probes need a built wheel, a clean
  venv and a CWD outside the repo. Measured, that is **99 seconds**, and CI
  already builds a wheel and a venv for the distribution smoke test. A separate
  `probes` job runs them per-PR against the wheel with `--require-installed`,
  in parallel, so the 12-minute `test` job's critical path is unchanged. It does
  not replace Gate 10b, which still validates the artifact that will actually be
  uploaded; it removes the staleness window.

  `tests/test_release_probe_flags.py` is the static half and the cheaper one:
  every flag a probe passes must be one the command's table declares, resolving
  the subcommand — so `workflow migrate-store --dry-run` is fine and
  `workflow cleanup --dry-run` is not. It fails naming the command and the flag
  rather than with a probe's assertion error two layers down, and it is the same
  "a declaration must bind" relationship `DocumentedFlagsAreParsedTests` already
  checks for help text. Both invocation forms are covered, and the count of
  invocation sites is asserted so a third spelling cannot slip past unchecked.

### Tooling
- **`docs/language/FORMAT.md` was written for v1.0 and never reviewed.** Its
  style rules had not heard of `match`, `break`, `continue`, compound assignment
  or the orchestration blocks, and its hand-written node-coverage list named
  **45 of the 66** AST nodes — missing `Match`, `Break`, `Continue`,
  `CompoundAssign`, `Int`, `InterpolatedString` and the whole
  `GoalPursuit` / `Reached` / `budget` family.

  That list is gone rather than corrected. `tests/test_formatter_completeness.py`
  already walks the node set and fails on a type with no formatter case, so the
  document now points at the mechanism and explains the limit that matters:
  **node coverage is not field coverage.** `each_var` and `budget { limits }`
  were new *fields*, so every node still had a case while `fmt` silently rewrote
  `each page in discover` as `after discover` (#656, #657) —
  `test_formatter_round_trip.py` is what covers that.

  Two rules were added by running `fmt` rather than reading it: block bodies
  always expand, even single-statement ones, **except** a function expression,
  which stays inline; and `catch (e)` parses but normalises to `catch e`.

  All five `docs/language/` documents gained a `Last reviewed:` header, the
  convention #715 established — none had one. `STYLE_GUIDE.md` §12 was checked
  for overlap with `FORMAT.md` and correctly *points* at the formatter rather
  than restating its rules, which is why those two had not drifted.

- **The GitHub wiki is a tracked consumer now.** It is the one surface in this
  project with no pull request and no CI — a push goes straight live — so nothing
  could fail on it, and nothing did: it documented **v4.1.1 for twelve minors**,
  across the 5.0.0 major whose deny-by-default change breaks embedders, with 1 of
  its 26 pages mentioning 5.x at all.

  `nodus_gate --consumers` reports it like the VS Code extension and the GitHub
  Action, from a fingerprint recorded in `tools/consumers.json` and measured
  *here*. It reads no wiki checkout on purpose — that manifest's own comment says
  why: a gate needing a sibling clone skips on CI, and a check that skips where
  it matters is how a keyword shipped unhighlighted.

  It tracks `nodus_version`, so it goes stale on every version bump by
  construction. That is the intent rather than a nuisance: a wiki nobody has
  looked at since the last release is exactly the thing to be told about.

- **`docs/design/Ideas worth a look/` is retired; two conversation transcripts
  became design documents and one was rehomed.** The folder held raw chat
  transcript inside `docs/design/`, where every other file is a numbered decision
  record with a `Status:` line — one of them literally opened *"Thought for a few
  seconds."*

  Both were checked against 5.12.0 before being rewritten, and the checking
  changed what they say. The lightweight-IDL sketch proposed six stages from
  metadata to code generation; **the first three had substantially shipped**
  under other names (`SyscallSpec`, `HandlerContract`,
  `validate_input`/`validate_output`), and the sketch omitted `effects` and
  `capabilities_required`, which those already carry and any replacement would
  have to keep. What survives is the one unshipped question —
  `docs/design/v5/10-generated-interface-artifacts.md`, on whether a declaration
  should *generate* its docs, contract tests and schemas, since every consumer of
  a contract today is a reader and nothing generates anything.

  The three-project sketch became a `nodus-ingest` entry in
  `docs/projects/PROJECTS.md`, matching that page's existing shape. Its claims
  about specific third-party extraction libraries were deliberately not carried
  over — unverified here — while the Nodus-side workflow shape and the feature
  coverage that makes it a showcase were.

  `docs-as-contracts.md` was already a real design document and moved intact to
  `docs/design/v5/11-docs-as-contracts.md`, with its status re-checked: an
  unannotated handler still validates clean and reports `effects: ["pure"]` at
  5.12.0, so its one open constraint has been open for four more minors than the
  document recorded.

- **The top-level `plans/` directory is gone; its one document is corrected and
  filed.** `plans/nodus-workflow-framework.md` was a whole top-level directory
  holding a single file, written 2026-05-30 and never reviewed. It is
  `docs/design/workflow-framework/00-framework-plan.md` now, beside
  `docs/design/workflow-dsl/`.

  It had drifted in ways that made it actively misleading. Its primary code
  reference was `src/nodus_workflow`, a path the NAME-COL-001 rename removed
  **the day after the plan was written** — so for three months it pointed readers
  at a directory that does not exist. Nine of its links were machine-local
  absolute paths (`/abs/path/C:/dev/Coding%20Language/...`) that resolved for
  nobody, and which the new link checker does not catch because they are not
  `.md` targets.

  The roadmap itself is still live and was **not** rewritten — spot-checked
  rather than assumed: §1's offset cursor is still `_cursor_offset` /
  `_encode_cursor` in `runner.py`. A `Last reviewed:` header now records the two
  items that moved underneath it: #174 answered part of §2's SQLite question by
  making it the 6.0.0 default, and #380 made §4's scan about 4x cheaper without
  bounding it.

- **`docs/governance/` sorted from 63 documents into three, and markdown links
  are now checked.** An audit prompt is an instrument, not policy: the nine in
  there were reusable and language-agnostic, describing no Nodus rule. They are
  `docs/audits/` now. The dated records and superseded plans — four docset-sweep
  records carrying "do not update it to match the tree", five old version plans,
  two release notes, a closed reconciliation plan, three analyses pinned to a
  released version, and `INVARIANT_TEST_MAPPING.md` (superseded by
  `tools/invariant_coverage.json`) — are `docs/history/`. The three eval prompts
  joined the eval results they produce in `docs/evals/`. Governance keeps the 34
  documents that actually govern.

  **The paths inside the dated records were deliberately not rewritten.** A
  record is a statement about the tree on a given day, and rewriting it to the
  current layout would make it claim something that was never true. Markdown
  links were repointed so they resolve — a link is navigation, not a claim —
  while prose naming an old location was left alone. `docs/history/README.md`
  says so; `CHANGELOG.md` was left alone for the same reason.

  `tests/test_doc_links_resolve.py` is the check that was missing. The gate
  verifies documented symbols, runnable blocks and version claims, and nothing
  verified that a link went anywhere — so this move broke **eleven** links across
  six files, every one found by writing the check rather than by reading the
  diff.

- **#810: one list of nodus-lang dependents, and the gates read it.** Gate 10a
  (`check_dependent_suites`, run before every PyPI upload) and Stage 6's range
  check (`check_downstream_constraints`) each kept their own. They drifted — six
  names against seven — and the true set is **eight**.

  `nodus-workflow-ai` was missing from Gate 10a, which the issue reported. The
  sweep found a second: **`nodus-a2a-wire` was missing from both**, so a
  published first-party dependent had neither its suite run before an upload nor
  its range resolved after one, for every release since it shipped. Both suites
  pass — 28 and 188 — so nothing shipped broken; the coverage was absent, not the
  correctness.

  **The criterion is now `declares`, not `imports`.** That is the other half:
  `nodus-workflow-ai` imports nothing from nodus-lang — it *emits* Nodus source —
  so the old criterion excluded it correctly and still left a hole. A generator
  breaks when the syntax it emits stops parsing, or when a flag it passes is
  refused, which is #791's shape and shipped in 5.12.0.

  `tools/nodus_lang_dependents.json` is the list;
  `tests/test_dependent_registry.py` asserts on both gates' source that neither
  keeps a copy, since two lists that happen to agree today pass every behavioural
  check there is.

  Gate 10a also **sweeps beside the registered checkouts** now and exits 2 on a
  dependent nobody registered — the check that would have found
  `nodus-a2a-wire`, because reading a hand-maintained list never reveals the
  entry nobody added. Non-first-party checkouts are recorded under `ignored`
  with a stated reason each, and the run says how many roots it could actually
  read, so a sweep over absent directories is not mistaken for a clean one.


- **The three `.nd` eval probes run in the suite, not only at a release.**
  `tests/eval/quirk_probe.nd`, `language_exerciser.nd` and
  `framework_capabilities.nd` are the Tier 1 language smoke tests — closures,
  recursion, the numeric tower, strings, containers, records and methods, JSON
  round-trip, coroutines and channels, and every documented quirk. Nothing ran
  them except `/release-prep`, so a language regression they would catch stayed
  invisible until somebody cut a release.

  `tests/test_eval_probes.py` runs all three against dev source in about six
  seconds. This is the cheap half of #811's problem, in the same directory:
  those probes validate an *installed* package and need a wheel and a clean
  venv, while these validate the *language*, so dev source is the right target
  and no wheel is involved.

  The runner reads each probe's `// SUCCESS CONTRACT:` header rather than
  restating the sentinel, so the two cannot drift; a new `tests/eval/*.nd` that
  nothing runs fails the suite; and `HarnessFalsifiabilityTests` proves the
  runner reports a red probe as red — worth having explicitly, since #815
  (reported, open) is about probe sections that cannot fail in any arrangement
  of the language.

- **#814: container aliasing is documented.** Lists, maps and records are
  reference values — `let b = a` binds a second name, not a second container.
  True since forever, stated nowhere, and `ROADMAP.md` still carried *"Formalize
  value semantics for: records / maps / lists"* as an open item.

  `docs/guide/types-and-values.md` §6 now states the rule next to the equality
  section, with executed examples, the two places it bites (a container passed
  to a function; one reached through another), and what can be copied today.
  Measured rather than assumed: a shallow list copy is expressible via
  `col.map`, a shallow map copy via `keys()` and a loop, and **a record cannot
  be copied generically at all** — `keys()` refuses a record, so its fields
  cannot be enumerated.

  Binding and equality are kept apart deliberately, because #545 makes them look
  connected: maps and lists compare structurally *and* bind by reference, and
  records join them at 6.0.0 without becoming value types.

  `docs/design/v5/09-container-aliasing.md` records why the rule is documented
  rather than changed.

  The write-up turned up a defect, reported as issue 822 and still open: a
  workflow `state` cell holds a live reference, so a step can change a cell's
  recorded value without ever writing to it — by mutating the container it read
  back — and the write-conflict checks, which watch `cell = value`, do not see
  it. Two declared writers warn and name both steps; one declared writer plus
  one mutating reader is silent. The guide carries it as a known issue with the
  workaround.

- **#815: the eval probes' error quirks are tested instead of commented out, and
  two stale claims are corrected.** `quirk_probe.nd` asserted that `+=` is a
  parse error and that a closure cannot assign an outer `let`. Neither has been
  true since **4.0.1** and **5.8.0** (#671) — the claims survived because each
  real assertion was a commented `// TRAP:` line and the body asserted the
  workaround instead, so the probe printed `ALL QUIRKS CONFIRMED` either way.

  Both sections now assert current behaviour. The four quirks that genuinely are
  errors moved to `tests/test_documented_quirks.py`, which runs each and checks
  its **message** — they could never be asserted in the probe, since it is one
  process and any of them aborts it. The division is now: the probe asserts what
  works, the test asserts what errors, and neither restates the other.

  `language_exerciser.nd` carried the same stale claim in its header and used
  record-field accumulators to work around it in two places that were not
  closures at all; `framework_capabilities.nd` P9 was named "closure-encapsulated
  counter", implemented a record-field counter, and labelled it *"correct Nodus
  idiom"*. Both now do what they say.

  Verified by mutation: the probe's new sections go red on a wrong expectation,
  which is precisely what the commented form could not do.

- **Container semantics are pinned by tests rather than left to the object
  model.** Three areas that behaved correctly and had nothing asserting it, so
  an unrelated change to how containers are stored or passed would have been
  silent:

  `tests/test_container_aliasing.py` — assignment binds a reference, it does not
  copy, for lists, maps and records, at depth and across a call boundary. Also
  asserted from a coroutine and from a **workflow step body**, which is #691's
  lesson: a construct used inside a step body has to be tested inside one. This
  is characterization, not a ratified contract — #814 (reported, open) still
  asks whether to document the rule as-is and whether a copy surface is owed,
  and this file is what must change if that decision changes the semantics.

  `tests/test_index_and_dispatch_chains.py` — indexing through mixed
  map/list/record chains, and calling a function **directly** off an index
  (`ops["add"](4, 5)`). The two release probes disagreed about whether the
  direct form works: `language_exerciser.nd` extracts first and says to, while
  `framework_capabilities.nd` P1 calls straight off the index. It works; the
  suite now says so once.

  `tests/test_empty_and_growth_boundaries.py` — empty containers, the two string
  edges that read backwards (`str_split("", ",")` is length **one**;
  `str_contains("abc", "")` is `true`), the error text for indexing an empty
  list and for a missing map key, and each container kind grown to size. No
  timing is asserted anywhere.

- **`nodus_gate --opcodes` now checks every document that enumerates the
  instruction set, not one of four.** The phase exists because `MOD` and
  `RESET_LOCAL_IDX` were added to the VM dispatch table post-freeze without the
  extension process (#366) — and it was pointed only at `BYTECODE_REFERENCE.md`,
  so those same two opcodes were still absent from `BYTECODE.md`,
  `INSTRUCTION_SEMANTICS.md` and `ARCHITECTURE_ANALYSIS.md` three months after it
  started reporting green. All three are gated now (32 checks, was 29) and all
  three have been corrected.

  `INSTRUCTION_SEMANTICS.md` is the one worth reading: it was already passing an
  anchored count check on the sentence *"All 49 active opcodes are stable"* while
  specifying 47 of them. Verifying that a document states the right number is not
  verifying that it documents them. `BYTECODE.md` and `ARCHITECTURE_ANALYSIS.md`
  get a weaker mention sweep, because both group opcodes into code blocks and a
  structural parser would report formatting as a gap; being named at all is the
  property that actually failed.

  Each new check was confirmed to fail against a deliberately broken copy before
  being trusted.

- **`test_documented_defaults_agree.py` now covers `SECURITY_MATRIX.md`.** The
  test exists because the `allow_*` switches flipped to deny-by-default at v5.0.0
  and two documents went on saying `True`. It was pointed at
  `OPERATOR_OR_EMBEDDER_RUNBOOK.md` and `EMBEDDING.md` — both corrected at 5.3.0 —
  and not at the security matrix, where the reversal therefore survived until
  now. A guard covering two of the three places that answer one question is this
  repo's signature shape; the place it missed was the one where a reversed
  capability default matters most.

  Both directions were confirmed to fail before being trusted: a flipped default
  in the matrix names the discrepancy, and a dropped parameter trips `_locate`'s
  assertion rather than passing by matching nothing.

- **The doc gate scans `docs/security/`.** The static phase checks `std:` module
  and CLI references in prose, which is most of what a security matrix is made
  of, and the directory was outside the scan list. It found a nonexistent
  `std:x` on its first run.

- **`error-surfaces.md` corrected and its examples un-allowlisted.** Both code
  blocks in the policy were suppressed by `.nodusgate-allow`, so the one document
  defining the stdlib error contract had zero verified examples. The idiomatic
  one now runs as `nd-expect=output` with its output compared — confirmed by
  breaking the expected text and watching the gate fail — and the sandbox
  demonstration is labelled `nd-no-run`, which is the honest fence for a block
  that throws on purpose, rather than a block hash that goes stale silently.

  Three corrections, each measured:

  - **The embedding boundary does not raise.** The policy said host code
    *"calling `NodusRuntime.run()` continues to receive Python exceptions"*.
    There is no `run()` method, and `run_source()` returns a result dict for both
    runtime and syntax errors — it has since v2.1.0. A host checks `res["ok"]`;
    the old text sent them to `try`/`except`.
  - **"It does not throw" was too absolute, and sandbox is not "the one case".**
    A wrong-typed argument throws `kind="type"` in `std:fs` and `std:math`
    (`fs.read(5i)`, `math.sqrt("a")`), because argument validation runs before
    the I/O boundary Replace wraps. `std:json` is the exception and does return a
    record. Which class a failure is in decides whether you write
    `type(r) == "error"` or `try`/`catch`, so the document now separates them.
  - **The `std:fs` table listed 7 of 11 functions** while the namespace claimed
    full coverage. `read_bytes` returns `io_error` and belongs in it; the section
    also now says the function is `listdir`, not `list_dir`.

  `std:math` and `std:path` were checked the same way and their tables are
  correct: they are explicitly scoped to error-returning functions, and the 21
  math and 5 path functions they omit have no failure mode of their own.

- **`tests/test_doc_python_imports.py`: every `nodus` import in a documentation
  Python block must resolve.** `TESTING.md` told contributors to start a parser
  test with `from lexer import tokenize` / `from parser import Parser` /
  `from ast_nodes import Let, Num`. None of the three resolves, and `parser` is
  also a Python stdlib module removed in 3.10, so the failure reads as an
  environment problem rather than a wrong path. Nothing checked it: the doc gate
  runs `nodus` blocks, never Python ones, and `docs/tooling/` was outside its
  scan entirely.

  Three checks — the module resolves, the symbol exists, and no document imports
  an internal module by its **bare** name. The third derives its set of module
  basenames from `src/nodus/` rather than listing them, and flags a bare name
  only when it also fails to import, since `nodus` is both an internal basename
  and a real top-level package. The check was confirmed to name the exact defect
  when it was reintroduced.

  Scope is **the packages this repository ships**, read off `src/`. A
  `nodus_`-prefixed name is not enough: `nodus_sdk`, `nodus_retry` and the other
  companions are separate distributions, present in a developer venv and absent
  on a clean runner. Scoping by prefix passed locally and failed CI with six
  `ModuleNotFoundError`s — the optional-extra gap that has bitten this repo
  before with `nodus-retry` specifically.

- **The doc gate scans `docs/tooling/`.** It found an unrunnable block on its
  first pass — a `package:module` import example needing an installed package,
  now fenced `nd-no-run` rather than left to fail.

- **`tests/test_docs_are_indexed.py`: every document under `docs/` must be
  reachable from an index.** Twenty were named by none when this was first
  measured, including `docs/policy/error-surfaces.md` — unreachable from anywhere
  the day after it was rewritten — and all three of the migration guides that
  matter now.

  It checks **reachability, not tabulation**. Several sections deliberately point
  at a sub-index instead of restating its contents (`governance/` →
  `DOCSET_INDEX.md`, `audits/` → `AUDIT_INDEX.md`, `history/` → its own README),
  which is the better design where a directory is large or its membership moves,
  and a test demanding a table would push against it. An earlier version of the
  check reported `audits/` as "0 listed / 10 present" because it only looked at
  `docs/README.md`; the section was right and the measurement was wrong.
### Documentation


- **`docs/README.md` listed three of six migration guides**, and the three it
  omitted were the ones a reader needs now: `v5.0-deny-by-default.md` (the only
  breaking change in v5.0.0) and `v6.0-staged-flips.md` (everything that breaks
  at the next major), plus `v4.0-to-v4.1.md`. Its Quick Navigation still offered
  "Migrate from v3 → v4" as *the* migration entry, for a project on 5.12.0
  heading to 6.0.0.

  `docs/policy/` and `docs/architecture/` had no section at all, and
  `runtime/ARCHITECTURE_ANALYSIS.md` was missing from the runtime table. Quick
  Navigation also sent "Security reporting" to `SECURITY_MATRIX.md`, which is an
  enforcement-and-test map; vulnerability reporting is `SECURITY.md`, and both
  are now listed for what they are.

- **`v5.0-deny-by-default.md` said `nodus serve` was unaffected.** It listed
  "any other CLI command" among the things the v5.0.0 change does not touch,
  which stopped being true at v5.10.0 — submitted code is denied subprocess,
  network and environment access by default there. The page now says so, and
  notes that the filesystem is *not* yet covered on that path.

- **`DOCSET_INDEX.md` said "there is no active plan document"** while
  `V6_0_PLAN.md` exists and `history/README.md` already called it "the live one".
  Two indexes, one question, and the one that was wrong is the document that
  defines precedence. It now names the active plan and indexes the five process
  documents that were in the directory but in no index: `ROADMAP.md`,
  `EVOLUTION.md`, both release playbooks and `CAPABILITY_POLICY_DESIGN.md`.

- The four historical migration guides carry a `Last reviewed:` line saying what
  they are — records of a transition, not documents that move with the language.
  Their examples stay allowlisted for the reason already recorded in
  `.nodusgate-allow`: rewriting them to run would change the record of what those
  releases said.

- **`TESTING.md` corrected throughout.** Both Python examples were broken: the
  parser one by the three imports above, the compiler one by
  `assert code[0][0] == "PUSH_CONST"` — `code` is a dict, so that raises
  `KeyError: 0`. The instructions live at `code["instructions"]`, and index 0 is
  the module prologue `("JUMP", 1)`.

  The CI section described **two** jobs; there are three (`security`, `probes`,
  `test`) and the test job has fifteen steps, not the ten listed — the omitted
  ones include the **doc-vs-code gate**. Its `.nd` format-check recipe was a
  `find … | xargs` form with the exclusions restated by hand, which is both
  superseded by `python -m tools.check_nd_format` and the exact mistake the old
  pre-commit hook made when it restated CI's list and got it wrong.

  The formatter section listed 4 of 11 test modules and omitted the two that
  enforce coverage: the node-level completeness guard, and the round-trip
  property that exists because a node-level guard does not cover *fields* — the
  hole 5.6.0 shipped `each` and `budget { limits: … }` through.

  "Known Flaky Tests" listed one test, attributed its fix to a release years
  back, and recommended re-running in isolation. All three known flakes are
  fixed; the isolation advice is the one method guaranteed to tell you nothing,
  because none of them ever failed from repetition — only under load. The
  section now records how to reproduce the class instead.

- **`EDITOR_SUPPORT.md` said the grammar highlights "all 31" keywords.** There
  are 42. The page already said the list is not maintained by hand and points at
  `lexer.ALL_KEYWORDS`; it now declines to state a count at all, which is the
  same principle applied to the number.

- Every `docs/tooling/` document carries a `Last reviewed:` header. `DAP.md` and
  `DEBUGGER.md` are deliberate redirect stubs and were correct as they stood.

- **Filed (open): `fs.ensure_dir` reports success when it created nothing.** It
  calls `mkdir` and discards the result, returning the path unconditionally. With
  a file at the target path it returns the path, no directory is created, and the
  next write in fails with *"parent directory does not exist"* — while
  `fs.mkdir` on the same path correctly returns `io_error`. Tracked as
  [#845](https://github.com/Masterplanner25/Nodus/issues/845); the policy document
  carries it as a contract exception until then.

- **`SECURITY_MATRIX.md` rewritten against the running system.** It was stamped
  `Version: 4.1.1` and stated that subprocess and network were **allowed and
  unsandboxed in every context** — true through v4.2.0, and the opposite of the
  truth for embedded runtimes since v5.0.0 and for `nodus serve` since v5.10.0.
  Every row is now re-derived by running it. What the previous revision got
  wrong, beyond that reversal:

  - **"Default step limit: none" and "Default time limit: none"** in all three
    contexts. The CLI applies both — 10,000,000 steps and a 200 ms wall-clock
    budget — and `NodusRuntime` defaults `max_steps` to 10,000,000. Only
    `timeout_ms` is genuinely unbounded.
  - **"No memory limit — Open, not filed."** `max_memory_mb` exists and enforces;
    an unenforceable limit is refused at construction rather than accepted and
    ignored.
  - **"No URL-level network restriction exists."** `allowed_hosts` is that
    restriction, with `allowed_commands` as its subprocess counterpart.
  - **Six security test files it had never heard of** — 102 tests covering the
    whole v5 capability system, in exactly the areas it reported as untested.
  - No mention of the capability policy, the Floor, `writable_paths`, or
    environment access.

  It now also records the call-depth cap as behaviour rather than a field:
  `NodusRuntime().max_frames` is `None`, which reads as "no cap" and is not.

- **Filed (open): a gap this review found in `nodus serve`.** With no
  `--allow-paths`, the server applies no filesystem confinement at all —
  submitted code read a system file and wrote outside the project tree, both
  verified off disk against a running server. It is the same asymmetry the
  v5.10.0 server work addressed for subprocess, network and environment, and the
  filesystem was not part of it. Tracked as [#843](https://github.com/Masterplanner25/Nodus/issues/843); the matrix carries it as
  an open HIGH row rather than the resolved one the previous revision claimed.

- **The bytecode cache no longer documents a guarantee it stopped making.**
  `BYTECODE.md` §12 and `ARCHITECTURE.md` both said an entry is invalidated by
  source mtime and bytecode version. It is five fields, and the two they omitted
  are the two that were added because their absence was a real defect: the
  nodus-lang version (without it a compiler-level fix silently did not apply to
  already-cached modules, #411) and a SHA-256 of the source (without it two edits
  inside the platform's mtime resolution collapse to one key and the second run
  executes the first program, #704). Both documents described exactly the
  pre-#704 behaviour that was fixed. §12 also gave the on-disk container format
  byte as `0x02`; it is `0x01` and has never been bumped, and the "version
  history" beneath it tracks `BYTECODE_VERSION` instead — the two are now
  separated.

- **`WORKFLOWS.md` rewritten as a runtime document.** It had not been touched
  since the v1.0 release date and re-enumerated four vocabularies that live
  elsewhere; every one had drifted — 7 of the 10 entries in `STEP_OPTION_KEYS`,
  3 of the 12 `nodus workflow` subcommands, and none of the five workflow
  constructs added since v5.0.0. It now points at the guide and the spec for the
  language surface and keeps what is genuinely runtime-layer: the lowering
  pipeline, and the two files a run persists, with their real key lists read off
  a run rather than described.

- **`docs/README.md` described the two bytecode documents backwards**, billing
  the ungated overview as the "full specification with all 47 opcodes" and the
  1030-line gate-checked authority as a "quick opcode lookup table". A reader
  following the index went to the copy that was wrong.

- `RUNTIME.md` §15 now documents the scheduler's `TimeSource` seam (#182);
  `ARCHITECTURE_ANALYSIS.md` no longer claims 47 active opcodes in two places
  while a third line in the same file says 49. Every `docs/runtime/` document
  reviewed in this sweep carries a `Last reviewed:` header; the nine that were
  only swept for version claims and file citations deliberately do not.

## [5.12.0] - 2026-09-06

### Added

- **`docs/migration/v6.0-staged-flips.md`: how to migrate to 6.0.0.** All five
  staged flips, what each costs and how to fix it, with the examples executed by
  the doc gate rather than asserted.

  #174 gets the procedure rather than a paragraph, because it is the one that
  costs *state*: verified against a workflow genuinely parked at
  `workflow_wait`, `migrate-store --to sqlite` reports the waiting run, leaves
  the JSON store intact, and the run is still `waiting` and resumable
  afterwards. One detail only doing it turns up — `--dry-run` creates the target
  database file, empty.

- **`NODUS_STAGED_FLIP_REPORT`: collect what a run actually hits.**

  Set it to a path and every staged-flip site appends a JSON Lines record, so a
  whole test suite leaves an exposure list instead of stderr that scrolled past.
  `nodus check --staged` merges what it finds, and record equality (#545) — the
  one flip nothing static can reach — is then reported as **checked, by a run**
  rather than as unchecked.

  ```
  NODUS_STAGED_FLIP_REPORT=.nodus/staged.jsonl nodus test
  NODUS_STAGED_FLIP_REPORT=.nodus/staged.jsonl nodus check --staged
  ```

  Unset, it records nothing and costs nothing. It **records without emitting**:
  every warning still prints exactly as it did, byte for byte, including the two
  an embedder reads out of `result["stderr"]`.

- **`nodus check --staged`: what in this project breaks at the next major.**

  Every behaviour staged to change at 6.0.0 warns today, but four of the five
  only speak when the situation arises at runtime, on the path a particular run
  happens to take — so "I ran it and saw no warnings" was never an answer.
  This reports them from source, without executing anything.

  **Four of the five are answerable statically; the fifth is not, and the
  report says so.** Record equality (#545) depends on the runtime type of both
  `==` operands, so a clean run prints *"nothing found in the 4 flip(s)
  checked; 1 could not be checked from source"* — never "ready". Every flip
  appears with its status, including the one nothing looked at.

  The concurrent-write check (#547) is **more complete than the runtime
  warning**: which step writes which cell is known at lowering time, so it
  reports every pair that could race, where the warning reports the pair that
  did on one interleaving. On a three-step probe it found a pair the run did
  not, and it correctly excludes pairs that `after` already orders.

  Reports rather than gates — exit 0 either way. A project mid-migration should
  not have its build broken by the tool that exists to help it migrate.

### Changed


- **#797 / #609: the warnings about what breaks at 6.0.0 now reach the person
  who has to act on them.**

  Two of the five staged flips had a notice nobody saw, and they failed
  differently.

  **The default-store notice (#797) reached nobody on the CLI.** It was a
  Python `DeprecationWarning` raised outside `__main__`, which the default
  filters discard — measured, with runs in the store, `nodus run` printed
  nothing while the same command under `-W always` printed it in full. It is a
  `StagedFlipWarning` now (a `DeprecationWarning` subclass), which the CLI
  unsuppresses by name and prints as `warning: …`. Embedders are unaffected:
  existing `DeprecationWarning` filters still catch it, and it can still be
  turned into an error. The narrowing is intact — a project with no runs, or
  one that set `NODUS_WORKFLOW_STORE_BACKEND=local`, still hears nothing.

  **Unknown type names (#609) reached `nodus check` only.** At 6.0.0 the command
  that starts *failing* is `nodus run`, so the command that said nothing was the
  one whose behaviour changes. `nodus run` reports them now, for the entry file
  and for imported modules, naming the module each came from. `nodus check` is
  unchanged.

  This is the deprecation signal `COMPATIBILITY_MODEL.md` §5.1 requires, so for
  these two the clock starts here rather than at the release that staged them.

- **#794: four `nodus test` flags that did nothing are gone.**

  `--watch`, `--parallel`, `--seed` and `--coverage-per-test` were declared in
  the command table, printed by `nodus test --help`, and **read by no code at
  all**. `--watch` ran the suite once and exited — which looks exactly like a
  watcher that saw no changes. Each now gets #791's unknown-flag error naming
  what `test` does take.

  They came from `docs/design/v4/07-test-framework-api.md` and `08-*.md`, which
  are `Status: Locked` v4 specs: the flags were declared ahead of an
  implementation that never arrived. Both docs now say which parts did not
  ship, so the next reader does not re-declare them.

  Removing beats keeping the promise. `--parallel` in particular cannot simply
  be written: a Nodus test file can run a workflow, and the run store is
  process-wide and CWD-relative, which is the same hazard that makes two
  concurrent suites corrupt each other.

- **#794: `nodus test --help` no longer claims `test_*.nd` files are
  discovered.** They never were — such a file was invisible under a directory
  scan *and* when named on the command line, while the "no files found" message
  said `*_test.nd`, contradicting the help two lines above it. Discovery is
  `*_test.nd` only, and the help says so.

- **#791: an undeclared CLI flag is refused instead of silently dropped.**

  No `nodus` command rejected an unknown flag. The token became a *positional*
  and the command ran as though it had not been typed. The consequence that
  made this `severity:high`: `--dry-run` is a flag of `workflow migrate-store`,
  not of `workflow cleanup`, so

      nodus workflow cleanup --dry-run --force

  **deleted run state** while printing a body that reads exactly like a
  preview. There is no dry run of `cleanup`; `--help` now says so.

  The flag sets were already declared correctly in `nodus.cli.commands` --
  nothing consulted the declaration at dispatch. This is the rule
  `nodus.toml` has followed since #490: *a declaration the runtime accepts
  must bind, or be refused at the point of declaration.*

  One check, in two layers, both driven off that table: `main()` refuses before
  any command body runs -- which is what matters here, since `cleanup` deleted
  and *then* printed -- and `nodus.cli.flags.parse_flags` refuses again at each
  parse site. The central one exists because six commands take no flags and so
  never parsed at all (`status`, `repl`, `lsp`, `dap`, `stability`,
  `test-examples`), and `nodus test` dispatches out of `cli.py` entirely.

  Behaviour changes for anyone passing a flag that currently does nothing.
  That is the point: a typo'd `--time-limt 30` left the script on the 200 ms
  default (SCHED-001), and `--time-limit=30` was taken as the *filename*.
  Nodus does not accept `--flag=value`; the error now says so, and suggests a
  near-miss when there is one.

### Fixes

- **#807: `nodus run`/`check` on a directory that is not a project no longer
  prints a raw Python errno.** Pointing at `src/` instead of the project root
  handed back
  `[Errno 2] No such file or directory: '...nodus.toml'`. It now says what
  happened and, when the real root is a parent — which is the common shape,
  someone typing `nodus check src` from inside a project — names it. The other
  raise sites in that function are deliberately untouched: a malformed manifest
  and a missing entry point already carry messages written for a reader.

- **#174/#797: switching to SQLite no longer hides the runs you already have.**

  Reachable on 5.11.0, not only at the major: park a run at `workflow_wait`
  under the default local store, set `NODUS_WORKFLOW_STORE_BACKEND=sqlite`, and
  `nodus workflow runs` reports **0 runs and exits 0**. The parked run still
  exists and nothing says so — as far as every `nodus workflow` command is
  concerned it is gone.

  It now warns once, naming the stranded run ids and `migrate-store`, and goes
  quiet as soon as they are migrated — so keeping the JSON store as a backup,
  which the migration guide recommends, does not leave a permanent warning.

  **This is what the 6.0.0 flip becomes**: a refusal rather than a silent
  switch. The condition is the same either way — "SQLite is in effect and these
  runs are not in it" — so the flip needs no second implementation. It also
  changes the timeline argument: #174 needed a long deprecation clock because
  its failure was *silent*, and a silent failure needs notice in a way a loud
  one does not.


- **#791: a flag missing its value prints an error instead of a traceback.**
  `nodus run --time-limit` raised `ValueError` straight out of `main()`.

### Tooling

- **The doc gate scans `docs/migration/`.** They are the documents people follow
  *during an upgrade*, and nothing had ever run their examples — the
  highest-stakes docs were the unchecked ones. Adding the pattern turned up nine
  pre-existing illustrative fragments in the v2–v4 guides, allowlisted with a
  reason; new blocks in migration docs must run.
- **Three `collect_doc_files` tests were vacuous on CI.** They hardcoded
  `root = "C:/dev/Coding Language"`, which does not exist on a runner, so the
  function returned `[]` and `assertIsInstance([], list)`, `[] == sorted([])`
  and `len([]) >= len([])` all held. They derive the root from `__file__` now
  and would fail against an empty result.
- **The staged-flip register moved into the package**, as
  `nodus/support/staged_flips.json`. It is not only a gate manifest any more —
  `nodus check --staged` reads the same file to build its report, so the
  command cannot enumerate a different set of flips than the tree promises.
  Two copies, one to gate with and one to ship, would be the drift
  `nodus_gate --flips` exists to catch.
- **`nodus check` refuses trace flags by name.** It refused "everything
  valueless `check` declares", which would have made `--staged` refuse itself
  the moment it was declared.

- **`nodus_gate --flips`: every promise about the next major is registered.**

  A staged flip is a promise made to a user *now* about a release that has not
  happened — `"This becomes an error in 6.0.0."` is printed on stderr today by
  code that still allows the thing. `nodus/support/staged_flips.json` is the register and
  `docs/governance/V6_0_PLAN.md` holds the reasoning.

  It exists because the register was found **two short**: five promises live in
  `src/`, `COMPATIBILITY_MODEL.md` said three, `COMPATIBILITY.md` listed one, and
  a design doc said a fourth had been dropped. The two that went missing were the
  two whose issues had been *closed* — closing an issue does not retract a
  promise.

  Each site carries a `# v6-flip: <name>` marker, like a regression test's
  `# closes: #N`; attribution needs it, because two of these flips live in one
  file with nearly identical text. Four checks, all failing. The fourth — each
  entry declaring how many sites it owns — closes a hole found by *probing* the
  detector rather than reading it: a promise landing inside an existing marker's
  window was silently absorbed.

- **`nodus.testing.discovery.TEST_FILE_PATTERNS` names the rule once.** What
  counts as a test file was answered in three voices — the matcher, the error
  message, and the help — and one of them was wrong.
- **The command table now checks the direction that was missing.**
  `test_documented_flags_are_declared` catches a flag the help promises that the
  parser would swallow (#532); nothing caught a flag that parses cleanly and
  reaches no code. `test_every_declared_flag_is_read_by_something` does, as a
  whole-file union rather than per-branch attribution — per-branch reports
  false positives for `--host`/`--port` (read in a shared helper) and for
  `check`'s trace flags (declared deliberately so it can refuse them with a
  specific message). 78 of 82 declared flags were referenced; the 4 that were
  not were the defect.
- **`nodus test` parses its flags from the command table.** It carried a second
  copy of `parse_flags` with its flag names written out beside it -- in
  agreement with the table, with nothing keeping it that way, and the copy that
  silently accepted an undeclared flag. `tests/test_cli_command_table.py`'s
  source scan covers both modules now; aimed at one file it could not see the
  second voice in the other.

## [5.11.0] - 2026-09-06

### Added

- **#182: `sleep_until`, `spawn_after`, and `std:loop` — timers a Nodus program drives itself.**

  #779 gave the scheduler a replaceable `TimeSource`, which let a *host* drive
  time. This is the program-facing half, and it builds on that seam rather than
  changing it.

  - **`sleep_until(deadline_ms)`** waits to an instant instead of for a
    duration. The reason to have it is drift: a relative sleep adds whatever
    happened before it to every period. Measured on a virtual clock, five
    iterations of 30 ms of work — `sleep(30i); sleep(100i)` totals **650 ms**,
    the same loop written against fixed instants totals **500 ms**.
  - **`spawn_after(ms, fn)`** defers a spawn. `Scheduler.schedule_delay` has
    done this since retries needed it and simply had no surface.
  - **`std:loop`** — `now`, `deadline`, `at`, `run_after`, `every`, `until`,
    written **entirely in Nodus** over those builtins. Nothing in it calls into
    the host, which is the Bootstrap-axis claim #182 is actually about.

  The deadline is on the **scheduler's** clock, not Unix epoch time as #182
  proposed. `clock()` is epoch *seconds* and the scheduler's clock is monotonic
  *milliseconds since this process started*, so comparing across them is not
  approximate, it is meaningless (#778).

  There is deliberately no `loop.tick()`. #182 sketched one on the picture of
  the scheduler stepping Nodus timers forward; the seam inverts that, since the
  scheduler's *waiting* is the replaceable part.


### Changed

- **#182: the scheduler's clock is a seam that can actually be replaced.**

  `clock_fn` was injectable and the test harness overrode it — but the idle path
  called `time.sleep` directly, so time could be *read* from somewhere else and
  never *waited* on somewhere else. That half-seam was not merely incomplete: a
  virtual clock plus `run_loop()` **hangs**, because the idle path waits for a
  `now` that never moves.

  `scheduler.time_source` supplies both operations. On a virtual clock waiting
  *is* advancing, so a coroutine sleeping 800 ms under `run_loop()` goes from
  **926 ms** to **44 ms** and the run stops depending on how fast the box is.

  `HostTimeSource` is the default and byte-for-byte the previous behaviour.
  `clock_fn` still works and still redirects reads; a bare callable says nothing
  about waiting, so waiting stays on the host and a frozen `clock_fn` still
  spins — preserved deliberately, so a caller that only meant to change where
  time is read is not silently given virtual waiting.

  It also unifies the two installers: `test.advance_clock` was replacing the
  clock with a *frozen* lambda while `testing/runner.py` installed a *live* read
  of the same state, and the frozen form silently replaced the live one the
  first time a case advanced the clock.

  **Two clocks remain, stated rather than emergent.** Event timestamps,
  `created_time` and `last_resume` still read the host clock — they answer *when
  did this really happen*, which a simulated clock would falsify. None of the
  three is compared against anything. The task-timeout comparison was the one
  member of that group that *was*, and it shipped recorded as **#778**, fixed
  below.

  This is the seam #182 asks for and not the whole issue: a Nodus program
  driving its own timer additionally wants `sleep_until` and a `std:loop`
  driver, both of which build on this.

- **#173: every CLI command was paying for a web server. Startup is ~700 ms faster.**

  `nodus.cli.cli` imported `nodus.services.server` at module scope for the four
  commands that need it (`serve`, `snapshot`, `snapshots`, `restore`). That
  module imports FastAPI, uvicorn and pydantic, so `nodus run`, `nodus fmt`,
  `nodus check` and `nodus --version` all paid for it too. The imports are lazy
  now, inside those four commands.

  Measured alternating before/after in one window, best of three each, so
  machine drift shows as noise rather than signal:

  | | before | after | |
  |---|---|---|---|
  | `import nodus.cli.cli` | 1435 ms | 652 ms | 2.20x |
  | `nodus --version` | 1592 ms | 640 ms | 2.49x |
  | `nodus run hello.nd` | 1711 ms | 1011 ms | 1.69x |

  This is also the standing blocker on #173's PyPy path: PyPy's *interpreter*
  starts faster than CPython's (104 ms vs 184 ms), and what makes it
  unadoptable is importing Nodus's own module tree -- run-once code the JIT
  never warms, against `nodus run`'s 200 ms default deadline.

  `tests/test_cli_import_cost.py` asserts on `sys.modules` in a subprocess,
  because a behavioural test cannot see this -- the CLI worked either way, only
  slower -- and by the time any other test runs, something has usually imported
  FastAPI already.

  **The throughput ceiling itself is unchanged, and its recorded figure was
  stale.** Measured with the VM's own instruction counter rather than an
  estimate per loop iteration: **650-850K instr/s**, at 17 instructions per
  iteration, against the ~200K the issue records. `tools/benchmark_runtime.py`
  reports both figures so neither has to be transcribed again.

- **#578: a `state` cell can declare its own join — `with { barrier: true }`.**

  Every step that reads the cell waits for every step that writes it, inferred.
  `step d after b, c` says the same thing on the step side and gets stale: add a
  fourth contributor and every reader needs editing, miss one and the failure is
  a value that depends on scheduling.

  Composes with `merge:`. #722 refuses a reader that would see a partial fold;
  a barrier gives it the edges instead. Both are the same question — *which
  steps must finish before this reader runs* — so they share one computation and
  differ only in the response, rather than being two implementations of it.

  **The edges are ordering, not data.** `deps` is also a step's parameter list —
  `step d after b, c` binds `b` and `c` as locals, and the runtime requires one
  parameter per dep — so inferred edges travel separately as `order_after`. Put
  in `deps`, they changed the signature of every barrier reader and rejected
  bodies that were correct. The key is emitted only when a step actually has an
  inferred edge, so a workflow with no barrier lowers to the same bytecode it
  always did.

  **Writers must write unconditionally**, which is what #578 decided. A write
  inside an `if`, a loop or a `match` arm, or a step carrying a `when` guard, is
  refused at declaration — a barrier's readers wait for every declared writer,
  so a writer that may not write leaves them waiting for something that never
  comes. "Unconditional" is #500's definition verbatim: a direct statement of an
  unguarded step body. The conservative option was chosen over a may-write
  analysis that guesses and over a deadlock.

  **Two cells cannot wait on each other.** Mutually-inferred edges close a cycle,
  and that is refused at compile time naming both steps, rather than surfacing at
  run time as `Dependency cycle detected` over a join nobody wrote. A cycle the
  author *did* write is still the runtime's to report.

  Inference does not touch the AST. Writing edges onto `step.deps` made lowering
  non-idempotent: a second lowering saw them already present, inferred nothing,
  and so ran no cycle check — the edges survived and the error did not. The CLI
  lowers twice, so that defect was invisible until the bytecode cache was
  cleared.

### Fixes

- **#785 and #786: one misplaced line, wearing two faces.**

  #785 was a closure owned by a *sibling* module being unresolvable — `outer`
  owns it, `inner` is asked to call it, and neither imports the other. #786 was
  a root-level `let` being invisible to a closure called after the entry frame
  had popped, leaving the odd asymmetry that such a closure could call a
  root-level `fn` but not read a root-level `let`.

  Both were `reset_program` recording the base program **before** assigning the
  new namespaces, so the base carried one program's code with the *previous*
  one's globals. Recorded after them, the root's namespace is the root's — which
  binds every module it imports, so seeding `_module_owning`'s reachability walk
  from it makes a sibling module findable, and root-level bindings resolve.

  The seed had been tried when #783 shipped and reverted as useless, on a
  measurement showing the root's `module_globals` was empty. The measurement was
  right; the conclusion was not. An empty collection is evidence about the
  collection, not about the idea.

  It also makes an earlier choice falsifiable: `base_ctx` records the namespace
  dicts rather than reading them live, which #783 documented as a distinction no
  test could see. It can now — a value written before the closure runs is
  visible to it, where a copy would not be.

- **#783: a closure the root program owns could not be resolved from inside a module.**

  A module that wraps a caller's closure and spawns the wrapper failed with
  `Stack underflow` when called from inside a coroutine — and worked from
  `main`, which is what made it look like a scheduling problem. The fourth
  direction in the #691/#696 family.

  A `Closure` is an address plus upvalues, and the address means nothing without
  the chunk it was compiled against. The VM could name that chunk for a
  `_ClosureProxy`, a live cross-module frame, a detached caller VM, and any
  **module** it could reach — but not for **its own program**, the one chunk
  that is not a module. The wrapper runs after its module frame has popped, so
  all four sources were empty and the call executed at the right address against
  the wrong chunk.

  `VM.base_ctx()` is the counterpart to `module_ctx()` and answers it, consulted
  last in `_foreign_closure_origin`. Ownership is identity on the `functions`
  table, the same test the other sources use, so a base that is momentarily
  stale — the loader drives `reset_program` once per module on one shared VM —
  can only fail to help, never mis-resolve.

  Also fixed by the same change: the caller's closure arriving nested in a list,
  a map, or a second closure layer; crossing two module boundaries; and
  suspending inside the wrapped closure.

  Two neighbouring gaps were filed alongside this and pinned by test as known
  broken — #785 and #786. Both are fixed below, and those pins are what said so.

  The one attribute this needed put `VM` on the PyPy instance-attribute cliff,
  and `tests/test_vm_attribute_budget.py` caught it (#702). `_caller_vm` moved
  to a class-level default to make room — a *root* VM never writes it, only a
  detached child does, so the VM the dispatch loop runs now carries one fewer
  instance attribute than before this change.


- **#182: a program could not read the clock its own sleeps run on.**

  `runtime.time_ms()` called `runtime_time_ms()` directly, so under an injected
  `VirtualTimeSource` a coroutine that slept 800 ms and measured it got **0.0**
  — the scheduler advanced virtual time and the program's own reading did not.
  That is #778 one level up, in the language surface, and #182's own seam is
  what made it reachable.

  It now reads `time_source`, by the criterion #778 settled: the split that
  holds between the two clocks is **reported vs. compared**, and this value
  exists to be *subtracted*. `created_time`, `last_resume` and event timestamps
  stay on the host clock because they are only ever read out.

  **Unchanged on the default source** — `HostTimeSource.now_ms()` *is*
  `runtime_time_ms()`.

  `docs/guide/standard-library.md` described `time_ms()` as "Milliseconds since
  epoch (same as `clock()`)", which was wrong in both halves: it is monotonic
  milliseconds since process start, and `clock()` is epoch **seconds**.


- **#778: a task's timeout is measured on the clock its own sleeps advance.**

  `Scheduler` gained a `TimeSource` seam in #182, and a task's sleeps move that
  clock — but the task-timeout comparison read `runtime_time_ms()` directly, as
  did both of the places that stamped `task_started_at`. The three agreed with
  each other and disagreed with the task: they measured *real* elapsed time
  while the step spent *virtual* time, so a step that virtually slept 5000 ms
  against a `timeout_ms: 100` had spent about a millisecond by the only
  reckoning the timeout could see, and completed. A fourth site,
  `_effective_timeout_ms`, computed a host agent handler's remaining budget the
  same way.

  All four now go through `Scheduler.mark_task_started` and
  `Scheduler.task_elapsed_ms`, which read `self.time_source` — so the stamp and
  the comparison cannot come from different clocks, rather than four callers
  agreeing that they will not. Moving only some of them is worse than moving
  none: a virtual `now` minus a host start never fires, and a host `now` minus a
  virtual start fires immediately.

  **No behaviour change on the default source.** `HostTimeSource.now_ms()` *is*
  `runtime_time_ms()`, so `nodus run`, `NodusRuntime` and every host-clock
  embedding are byte-for-byte as before. What changes is that a host installing
  a `VirtualTimeSource` now gets step timeouts that respect it.


### Tooling

- **#761: run enumeration is the host's job, permanently — decided, not deferred.**

  There is deliberately no `runtime_workflows()`. A guest program can introspect
  **itself** completely (`current_workflow_id`, `workflow_state`,
  `workflow_checkpoints`, `runtime_tasks`); what it cannot see is its siblings,
  and that is the decision rather than a gap.

  The `NO_AUTHORITY_BUILTINS["discovery, not invocation"]` rationale — *"naming
  what exists is not reaching it"* — was written about a catalogue the host
  registered deliberately. A store of run records is not that, and three
  measured facts decided it: every run record carries `workflow_source_code`, so
  a listing discloses other programs' whole source; the store root is
  CWD-relative and process-global, so a run the guest did not create is the
  ordinary case; and `list_runs()` is an uncached linear scan (531 ms for 1055
  records) over a store that grows without bound (#380), so the cost would be
  the guest's to choose.

  `nodus workflow runs`, `GET /workflow/runs` and `list_runs_filtered()` remain
  the supported ways, and a program that needs the list should be handed it via
  `initial_globals`. Pinned by `RunEnumerationIsHostOnlyTests` so a later reader
  has to argue with a decision rather than fill an apparent gap — with two
  controls, since an assertion that nothing lists runs is also satisfied by a
  tree that has lost the ability entirely.

  If a real use case ever appears, the shape to build is a family-scoped
  listing; the linkage exists already as `parent_graph_id` / `parent_workflow`
  in the **graph** store, not in the run record — they are two stores (#476).

- **#728: a flaky test whose budget was 20 ms.**

  `test_task_reassignment_after_worker_failure` set `_worker_heartbeat_timeout_ms`
  to 20 ms, and that timeout had to cover a thread starting, compiling and
  reaching `submit()` — which expires workers first. `wait_for_job` marks the
  worker seen, cancelling the 250 ms startup grace that would otherwise have
  covered it.

  The death the test simulates is the *backdating*, not the timeout, so the
  timeout is large now and the backdate far past it. Falsified rather than
  re-run: with the VM thread 200 ms late, 20 ms fails with the exact reported
  symptom and 2 s survives a full second.

- **#770: two tests left a server and a sweeper running for the rest of the suite.**

  `test_cli_serve_command_starts` ran `nodus serve` in a daemon thread, slept
  50 ms, asserted the thread was alive, and returned. Measured over a full run:
  that server and the `RuntimeService` sweeper underneath it were still alive
  **3245 tests later**. A second service, in `test_two_execution_paths`, leaked
  its sweeper for 334.

  Sweepers at that one call site accounted for **1034 of 1080** off-main-thread
  VM constructions in a full run, live during 77 distinct unrelated tests and
  writing to the shared repo-root `.nodus/` store throughout. That is a measured
  mechanism for part of what `CLAUDE.md` calls the "flaky machine" — and it is
  what made #769 possible, since `_built_vm` captured one of those VMs.

  The serve test also depended on the environment without saying so: `serve()`
  uses uvicorn when FastAPI is installed and the stdlib server otherwise, so
  which one it exercised moved with an optional extra — and `uvicorn.run()`
  returns no handle, which is why the leak could not be cleaned up in place.
  The branch is pinned now, the server answers a real `/health` request rather
  than being slept at, and a second test covers the uvicorn half with
  `uvicorn.run` stubbed.

  Found by instrumenting `Thread.start` across the suite and asking which
  threads outlived it, rather than by reading call sites for a matching
  `close()`.

- **#769: a test read a real value off the wrong VM.**

  `_built_vm` in `tests/test_two_execution_paths.py` patched `VM.__init__` for
  the whole process and returned the first VM *any* thread built in the window.
  Background threads in this suite build **confined** VMs — a `RuntimeService`
  sweeper on a 500 ms timer, an abandoned agent handler (#424), a retry sweeper
  — so the symptom was `allow_subprocess` reading `False` on the deliberately
  permissive CLI path, which is exactly the regression the test exists to catch.

  It failed that way on CI while the same commit passed on the push run of the
  same workflow. Not the load-sensitivity class `CLAUDE.md` describes, and
  re-running would not have diagnosed it.

  Fixed by capturing only VMs built on the calling thread — 40 of 40 attempts
  returned the foreign VM before, 0 of 40 after, same harness and same load.
  `TheServiceIsAThirdPositionTests` now closes its service in `tearDownClass`
  as well: #632's lesson in a second place, since a sweeper left running is a
  source of foreign VMs for every test after it.

- **#756: the two maps of the agentic surface now have to agree, or say why not.**

  `BUILTIN_CAPABILITIES` and `DOMAIN_BUILTIN_GROUPS` both partition builtins by
  surface, for different questions — what authority a call carries, and what the
  runtime is composed of. #756 was filed because they disagreed about the agent
  surface. That disagreement turned out to be a recorded decision, but nothing
  related the two structures, so a *harmful* disagreement would have looked
  identical: a builtin governed by `agent.call` that `extensions=["..."]` does not
  withhold stays reachable in a runtime whose host believed it had removed the
  agent surface.

  `DOMAIN_SURFACE_DIVERGENCES` records every place the two name different sets,
  with a reason each, and `TheTwoSurfaceMapsAgreeTests` fails on an unrecorded
  difference in **either** direction — plus on a recorded one that no longer
  differs, which reads as a decision and covers nothing.

  Deriving one map from the other, which the issue offers as the alternative, is
  not available: their memberships legitimately differ in three places, so a
  derivation would have to discard a real distinction to produce agreement.

  Each surface's covered capabilities are derived from its own members rather
  than from its single `capability` label. Reading the label alone put every
  `memory.read` builtin outside every surface — a hole the first version of the
  check had, found by its own staleness test.

  No behaviour change. The two divergences a host can observe are now documented
  in `docs/guide/embedding-nodus.md`: `extensions=[]` leaves the `memory_*`
  general-purpose store and the guest-side tool registry (`tool_invoke`,
  `tool_register`) reachable, both deliberately, and both still governed by a
  `capability_policy`.

## [5.10.0] - 2026-09-05

### Changed

- **#718: `spawn()` accepts a zero-argument function, not only a coroutine.**

  `spawn(fn() { ... })` wraps and spawns, and returns the handle. Launching a task
  used to cost two statements, and passing the function — the thing every reader
  tries first — was a runtime type error documented as a language quirk. It also
  brings `spawn` into line with `async.parallel`, which has always accepted either
  form.

  Strictly additive: `spawn(fn)` was a hard error before, so no program can depend
  on the old behaviour, and `spawn(c)` is untouched.

  **The wrapping delegates to `coroutine()`'s own builtin rather than constructing
  a `Coroutine` in `spawn`.** That path carries the zero-arity check and the
  ASYNC-MOD-003 / #691 `_foreign_closure_origin` pinning; a second construction
  site would be one question answered in two voices and would drift the moment
  either was amended — and the resulting failure (a cross-module coroutine resumed
  against the wrong chunk) is #691's symptom class, which is not traceable back to
  a duplicated constructor. `tests/test_spawn_accepts_function.py` asserts on the
  source for that reason; behaviour cannot see the difference until one copy moves.

  Checked, not reasoned: the new path is **not** a fifth door into a workflow step
  body (#394). Creating a coroutine is not a door — the guard is at first resume —
  and both spellings are refused with identical wording, which is what the test
  pins.

  This is the part of **#336** worth having. That issue proposed a `spawn { ... }`
  keyword for the same footgun and was closed as not planned: the block form has to
  be an expression to keep returning the handle, which puts it in the one grammar
  position that is broken (#717), and it would have had to reproduce the wrapping
  logic in the compiler.

- **#754 (`severity:high`): `nodus serve` confines the code it is sent.**

  **Behaviour-changing, but not a breaking change under this project's policy.**
  `docs/release.md` lists *"security patches that restrict previously-permitted
  behavior — these are fixes, not breaks"* among the non-breaking examples, which
  is exactly what this is. It still needs reading before upgrading a server, so
  it leads this section and appears in `CLAUDE.md`'s "what is not additive"
  table.

  Submitted source — `POST /execute`, and also `/graph`, `/workflow/run`,
  `/goal/run` — can no longer run subprocesses, open sockets or read the process
  environment unless the operator grants it:

  ```bash
  nodus serve --auth-token "$TOKEN" --allow-network --allowed-hosts hooks.slack.com
  ```

  New flags: `--allow-subprocess`, `--allow-network`, `--allow-env`,
  `--allowed-commands`, `--allowed-hosts`. Each also reads a
  `NODUS_SERVER_ALLOW_*` / `NODUS_SERVER_ALLOWED_*` environment variable, for a
  server started by a supervisor that owns the command line.

  **This is the one change here that can break a working setup.** A server whose
  workflows make outbound calls needs `--allow-network` added. The only such
  consumer found in this repo or across the fourteen companion repos is
  `examples/webhook_bridge`, which posts to Slack; its README and module docstring
  now show the grant. No existing test needed changing.

  `serve` ran submitted code through `tooling/runner.py` — the CLI's path — so it
  inherited `allow_subprocess`, `allow_network` and `allow_env` all `True`, with
  no capability policy and **no flag able to change any of it**. The identical
  source through `NodusRuntime` was refused, because #405 made all three deny by
  default.

  The CLI's permissiveness is a decision with a stated reason: what
  deny-by-default protects is work you did not fully author, and a developer
  running a script they just wrote is not that. That reasoning does not survive
  the trip to a network endpoint. `serve` was permissive because it happens to
  call the same runner, not because anyone decided it should be — it shares the
  CLI's *machinery* and the embedded runtime's *threat model*, and it had
  inherited the wrong half. `nodus run` is unchanged, and
  `tests/test_two_execution_paths.py` now pins all three positions so neither a
  regression to a permissive `serve` nor a "unification" that confines the CLI can
  land quietly.

  **Finding the doors mattered more than writing the fix.** The confinement is
  applied in one place, `RuntimeService._apply_runtime_policies`, and
  `tests/test_server_policy_chokepoint.py` asserts on the source that every
  code-running route reaches it. Two things that test had to learn:

  - **Per execution path, not per method.** Its first version asked whether a
    method *mentioned* the guard, and stayed green when the guard was deleted from
    one of `execute`'s two branches. A method with a guarded branch and an
    unguarded one is the same defect inside a single function.
  - Sharpened that way it immediately found a real one: **`graph`'s non-session
    branch called `run_source(...)` with the path settings passed by hand** — a
    second implementation of "how is a VM for this service confined", and one that
    structurally could never learn a capability flag, since `run_source` builds
    its own VM and takes no such argument. It now uses `_new_vm()` and
    `run_graph_code`, which is what its own *session* branch already did.

  `_new_vm()` applies the policies itself, so the service cannot hand out an
  unconfined VM — "every route remembers to call the guard" is a convention, and a
  convention is what this shape eats.

  Two things this does **not** change. A `capability_policy` still cannot be set
  on `serve`; the flags are all-or-nothing per category, and per-call decisions
  remain embedded-only. And bearer auth is still optional on a loopback bind —
  less exposed than it sounds, since the default bind is `127.0.0.1` and a
  non-local bind already *refuses to start* without a token, but a tokenless
  loopback server is reachable by every local process and only warns.

- **The `nodus serve --help` port default was wrong.** It said `7477`; the default
  is `7331` (`SERVER_PORT`). Found while adding the flags above.

### Added

- **#176: a wait whose deadline resumes instead of failing — self-scheduling.**

  ```nd
  step park { return workflow_wait("later", {deadline_ms: 3600000i, on_timeout: "resume"}) }
  step work after park { return "ran an hour later, in whichever process swept" }
  ```

  `workflow_wait` has always meant *"park until this event arrives, and
  dead-letter if it does not"*, which makes a deadline a patience limit.
  `on_timeout: "resume"` reads it the other way — as a **schedule**. The run
  parks, the process exits, and a later `nodus workflow sweep` releases the wait
  and carries the workflow on from where it stopped. That closes #176's *"all
  automation that spans process boundaries requires host code"*.

  **A scheduled run is just a run that parked**, which is the point: rehydration,
  resume, the store and the sweep all work unchanged, and nothing new executes
  anything. The explicit sweep is still the only thing that starts work, so the
  security boundary stays where it was put — a run record carries the program's
  whole source (#499), and a runtime that rehydrated on startup would execute
  whatever the working directory's store happened to hold.

  `"fail"` remains the default and every wait written before this behaves exactly
  as it did. An unknown policy is refused where it is written, because a typo
  silently meaning `"fail"` would turn a schedule into a dead-letter and surface
  hours later as work that never ran.

  The sweep report gains `released_schedules`, separate from `expired_waits`:
  those are opposite outcomes, and one number for both tells an operator nothing.
  A released schedule is **resumed in the same sweep** — adopting it and stopping
  left the run `running` with its steps `pending` and nothing to move them, which
  reads as success and is not. Program output from a resumed workflow is captured
  into the report rather than printed around it, since the JSON is this command's
  contract with the cron calling it.

  **The wait record is rebuilt field by field in four places** between the builtin
  and the store, and `on_timeout` was silently dropped at the third on the first
  pass — the run parked, the report looked right, and the policy was not there.
  `schema` was lost the same way when it was added (#472); the code comment left
  behind from that is what found this one.

- **#176: `nodus workflow sweep` drives one sweep without a server.**

  ```
  nodus workflow sweep [--min-idle-ms N]
  ```

  `WorkflowFrameworkRunner.sweep()` has always expired due waits, resumed due
  retries and adopted orphaned runs — and the only thing that called it was
  `nodus serve`'s background loop. So the issue's *"all automation that spans
  process boundaries requires host code"* was true for a narrow reason: the
  mechanism existed and had no door onto it. An external cron pointed at this
  command is the missing half, and the run's own deadline decides what is due, so
  the cron's period bounds latency rather than correctness.

  **Rehydration stays explicit, and that is a security decision.** The issue asks
  for a `rehydrate_runs()` call in the default runner's constructor. Since #499 a
  run record carries the whole program source and `.nodus/` is CWD-relative, so
  that would mean entering a directory someone else prepared compiles and runs
  their program, at import time, with nobody having asked — turning
  `SECURITY_POSTURE.md §6b`'s confidentiality note into an execution boundary.
  Requiring an operator to type the command is the guard, and a test pins the
  constructor against acquiring one later.

  The split was already half-drawn: the constructor starts a daemon that expires
  wait-timeouts (safe — expiring a deadline executes nothing) and deliberately
  does not rehydrate, its own comment saying that needs a host-supplied
  `vm_factory`. This adds the door for the other half.

  **Known limitation, filed as #725:** a wait's deadline is stored against a
  per-process monotonic origin, so a deadline written by one process means
  something different in another. A cron-driven sweep is subject to it. That is
  the reason #176 stays open rather than closing here.

- **#174: `nodus workflow migrate-store` copies run records between backends.**

  ```
  nodus workflow migrate-store --to sqlite [--from local] [--dry-run] [--overwrite]
  ```

  This is what had to exist before the default store can move from `local` to
  `sqlite`. **Runs recorded in the JSON store are invisible to a SQLite one**, so
  flipping the default without a migration would silently make every in-flight
  `waiting` run unresumable at the moment of upgrade — a run nothing will ever
  resume, and nothing reporting it. The issue expected the breakage to be "the JSON
  file location moves"; it is not, it is that the records do not follow.
  `nodus workflow migrate-state` does not cover this: it migrates graph
  *snapshots*, not stores.

  **Timestamps are preserved, which is the constraint the design turns on.**
  `save_run` stamps `updated_at` to now — right for a run that just moved, wrong
  for one being copied — and `updated_at` is not decoration: it backs
  `workflow runs --updated-after/--updated-before` and orders
  `_prune_terminal_runs`, which deletes oldest-first. A migration built on
  `save_run` passes every other test and quietly destroys both. `restore_run` is
  the separate verb, sharing one `_write_run` with `save_run` so the two cannot
  drift.

  `restore_run` is **concrete on `WorkflowStore`, not abstract**: a new abstract
  method breaks any out-of-tree subclass at construction, which is exactly how
  5.0.3 broke `nodus_sdk` (#185). The default is lossy but working; both in-tree
  stores override it faithfully.

  The source is never modified — the old store may hold the only copy of a run
  someone is waiting on. Re-running skips what already arrived, so an interrupted
  migration is finished by repeating it. One unreadable record is reported and the
  rest still move; a migration that stops at the first failure leaves two partial
  stores and no record of which. The report counts **waiting** runs separately,
  because that is the population a backend switch strands.

- **`nodus-scheduler`: cron and interval schedules, as pure functions — written in Nodus.**

  A Tier 2 proposal (issue 88) for cron/interval/calendar scheduling. Spec at
  `docs/ecosystem/NODUS_SCHEDULER.md`, implementation at
  `packages/nodus-scheduler/` with 26 tests. **Not published, so the number is
  here in prose rather than on the bullet.**

  It is much smaller than the issue asked for, because #176 already shipped the
  hard half: `on_timeout: "resume"` makes a deadline a schedule, `nodus workflow
  sweep` fires it, and a resumed step arming its successor recurs indefinitely.
  So the daemon is an ordinary system cron calling the sweep, and what was left
  is arithmetic — *given a schedule, when does it next fire?* Nothing in the
  library parks a run, holds state, or executes anything.

  That answer is why the issue was held rather than built: had it been written
  before #176, it would have baked in whichever runtime design the implementer
  assumed, and the two candidate shapes were different packages.

  **Written in Nodus rather than Python, which departs from
  `WHY_PYTHON_NOT_NODUS.md`** and is argued in the spec. The gap that document
  names — "no substring/slice builtin" — does not bind, checked by parsing
  `*/15 2 * * 1-5` field by field with `strings.split` and `math.parse_int`. The
  real argument is the consumer: every other pure-logic candidate it lists is
  called by a Python host, while this one's only caller is a `.nd` step body
  computing a `deadline_ms`, so a Python version would have to be bridged back
  into Nodus to be used at all. That is the document's own Rule of Three.

  Two behaviours are pinned by mutation rather than assertion alone, because both
  produce a schedule that still looks like it works: the day fields are a
  **union** (`0 0 13 * 5` is "the 13th, and every Friday", not "Friday the
  13th" — flipping it moves the case to 2026-11-13, which is one), and cron's
  day-of-week numbering differs from `std:time`'s by one (removing the conversion
  turns four cases red, each off by exactly a day).

- **`nodus-container` spec and scaffold — and the capability question, settled.**

  A Tier 2 proposal (issue #85) for container execution (Docker, Podman) from a
  workflow. Spec at `docs/ecosystem/NODUS_CONTAINER.md`, scaffold at
  `packages/nodus-container/` with 17 tests. **Not published, and the issue stays
  open** — which is why the number is here in prose rather than on the bullet:
  `--closed-issues` reads entry lines only, and it was right to demand a closing
  test for a claim this change does not make.

  **The first commit was a decision, not code: no new capability.** The instinct
  is that container execution deserves its own entry in `ALL_CAPABILITIES` —
  `docker run -v /:/host` is materially more authority than an ordinary
  subprocess. It would be **unenforceable**: anything holding `subprocess` can
  already run `docker` directly, so a control beside it is bypassed by the
  permission the caller already has. That is the pattern #473 and #478 were filed
  for, and the same reason `max_memory_mb` is refused where it cannot be metered
  rather than accepted and ignored.

  **The enforceable boundary already exists** — `allowed_commands`, verified
  against 5.9.0: it gates the binary, and setting any allowlist also refuses
  `subprocess.shell`, so `sh -c "docker …"` cannot step around it.

  Verified against **Docker 29.2.1** rather than asserted: the generated argv runs
  (exit 0, expected stdout), and the read-only mount default is enforced by the
  engine — a container's write to a default mount fails with a read-only
  filesystem, while `read_only=False` **overwrites the host file**. That second
  result is the `allowed_paths` escape the docs warn about, demonstrated rather
  than described.

  `build_argv` is pure and `run` takes an injected runner, so nothing in the
  package imports a subprocess module — which is what lets it declare no
  capability of its own, and what lets a `CapabilityPolicy` inspect the argv a
  call *would* make instead of pattern-matching a shell string. A test pins that
  no execution import creeps in, because the security argument stops being true
  if one does.

- **#87: `std:runtime.capabilities()` — what this program may do, before it tries.**

  ```nd
  import "std:runtime" as rt
  if (rt.capabilities()["network"] == "allow") { ... }
  ```

  Every capability in the runtime's vocabulary, each `"allow"`, `"deny"` or
  `"ask"`. The surface existed only in Python — `ALL_CAPABILITIES` and
  `BUILTIN_CAPABILITIES` — so a Nodus program could not ask whether it may reach
  the network except by attempting it and catching the refusal.

  **Both mechanisms that can refuse a call are consulted**, because either alone
  would be a lie: the registration-time gates (`allow_network=False` replaces
  those builtins with refusing stubs before a policy is ever asked) and the floor
  plus the policy. The gate is detected from a marker the stub carries rather than
  by re-deriving the flags, so the report cannot disagree with what was installed.

  **The report and the enforcement share one function.** `VM.capability_decision`
  was split out of `check_capability`, and both go through it — asking *"may I?"*
  and *"do it or refuse"* are one question, and two implementations would drift
  into a program being told it may do something the runtime then refuses.

  `"ask"` is reported as `"ask"`, not collapsed to `"deny"`: the approval channel
  is the host's to supply and may be there by the time the call happens. It means
  *decided per call* — a policy sees arguments, and a question asked without them
  cannot know.

  Ungated, in the existing "introspection of the running program" group: asking
  what authority you hold grants none, and a capability report that itself
  required a capability would be unusable by the program that most needs it.

  **`runtime.workflows()`, the issue's other remaining item, is deliberately not
  included.** The workflow store and `.nodus/graphs/` are process-global and
  CWD-relative, so a builtin listing every run would hand a guest every other
  tenant's records — #584 exactly. `_GRAPH_REGISTRY` and `_GRAPH_VMS` still have
  no per-runtime knob, so that is a scoping decision rather than a missing
  function. The issue stays open for it.

- **#160: `max_memory_mb` — an embedder can bound how much a run grows the process.**

  ```python
  NodusRuntime(max_memory_mb=256)
  ```

  `max_steps` bounds instructions and `timeout_ms` bounds wall clock; neither
  stopped a script growing a list until the host got a `MemoryError`. Off by
  default like the other two, because how much memory a run may have is host
  policy.

  **Three of the issue's four proposed approaches were measured and rejected**,
  and the numbers are the reason this reads RSS from the OS instead:

  | approach | measured |
  |---|---|
  | `tracemalloc` | **64x slowdown** (0.026s → 1.681s on a 300k loop), 11.9 µs/read |
  | `sys.getallocatedblocks()` | 0.8 µs, but counts **blocks not bytes**, and absent on PyPy |
  | RSS via the OS | **4.4 µs**, real megabytes, Windows and POSIX |

  Polled every 256 instructions — about 0.6% overhead against Nodus's ~2.75 µs per
  instruction (#173). It started at 2000 and was lowered because a string doubling
  in a loop reached a `MemoryError` *between* two checks.

  **Growth, not absolute RSS.** An embedded runtime shares a process with its
  host, and an absolute bound would make a 100 MB limit fire immediately inside a
  2 GB host. The baseline is read at the start of each run, and the VM carries a
  single absolute *ceiling* rather than a limit plus a baseline plus a counter --
  because `tests/test_vm_attribute_budget.py` caught the first version at **81
  instance attributes against PyPy'''s 80-attribute map limit**, which cost ~9x
  throughput the last time it was crossed (#702). Four attributes became one.

  **Refused at construction where the platform cannot be metered**, rather than
  accepted and silently unenforced — a security control an operator believes they
  have is worse than none, which is what #473 and #478 were both filed for.

  **It bounds a footprint, not an allocation count.** RSS is a process measure:
  a 25 MB allocation can be satisfied from pages the process already holds and
  move the reading not at all -- or down, if something else frees concurrently.
  A test asserting otherwise passed locally and failed on CI with `179421184 not
  greater than 180469760`, which is the meter behaving correctly and the
  assumption being wrong.

  Stated plainly in `SECURITY_POSTURE.md §5` rather than left implied: polling
  bounds growth *over time*, not a **single** allocation. One enormous list is
  served before the next check. OS-level limits (`ulimit -v`, cgroups, a container
  cap) remain the answer for hard memory safety, not something this replaces.

- **#167: a host can choose which domain surfaces a runtime carries.**

  ```python
  NodusRuntime(extensions=["workflow"])   # orchestration, and nothing else
  NodusRuntime(extensions=[])             # a general-purpose scripting engine
  NodusRuntime()                          # unchanged: everything
  ```

  Every VM registered the whole agentic surface unconditionally — 33 builtins
  across workflows/goals/graphs, tools, agents, syscalls and memory actions —
  whether or not the host wanted any of it. An embedder using Nodus to evaluate
  user-supplied expressions carried all of it, with no way to omit it short of a
  fork.

  **`None` means all**, so no runtime that exists today loses a surface. That
  default is the opposite of `GATED_BUILTINS`' and deliberately so: denying a
  capability protects against a *program*, and defaults closed; omitting a domain
  narrows what the runtime is *for*, and is the host's composition decision. A
  runtime that silently lost `run_workflow` on upgrade would be a far worse
  failure than one carrying a surface nobody calls.

  Three details, each of which could have gone the other way:

  - **Withheld builtins are refusing stubs, not absent names.** The stub names
    the grant that would restore it (`pass extensions=["workflow"]`) where an
    absent name says `Undefined function` and sends the reader hunting a typo.
    It also keeps the name occupied — `register_function` refusing to shadow a
    builtin is a security boundary (#443), and it only holds for names that exist.
  - **An unknown extension name is refused at construction**, listing the known
    ones. Accepting it would be the silently-ignored third state #490 refused for
    `nodus.toml`, and in the direction that withholds the surface the typo meant
    to grant.
  - **`extensions` is consumed in the constructor, not stored on the VM.** PyPy
    maps have a hard 80-instance-attribute cliff; #488 crossed it and cost ~9x for
    three releases (#702). The count is unchanged at 78.

  `DomainBuiltinGroup` is deliberately not a `GatedBuiltinGroup` — one answers
  *which builtins does capability flag X withhold*, a security question answered
  by a boolean; the other answers *which builtins make up domain surface Y*, a
  composition question answered by a list. They share the `grant` property, so
  one `block_group` and one denial-message builder serve both, and
  `tests/test_domain_extensions.py` asserts the two name sets stay disjoint: an
  overlap would be two mechanisms racing to withhold one name.

  `emit` is deliberately in no group — observability a lean runtime still wants.
  `__action_emit` is in `workflow`, because it is the lowering of an `action`
  statement, which only exists inside a flow.

  **Writing down a surface's full membership immediately falsified another copy
  of it.** `nodus_gate --shapes` reported the new group as a species-B instance
  against `BUILTIN_CAPABILITIES` the first time it ran, and the difference was
  real: a capability policy denying `agent.call` refuses `agent_call` and permits
  `agent_describe`, which returns the host's agent names, descriptions and
  parameter schemas. The same holds for `tool_available` / `tool_describe` and
  `syscall_list`. Reported as issue 756. Notable because the detector has usually
  fired *after* two copies drifted; here it fired the day the second copy was
  written.

  **That finding was right about the behaviour and wrong about its cause**, and
  the correction is below under Fixes: the difference is a recorded decision
  (#473), not drift. The manifest entry is `intentional` now, not tracked debt.
- **#181: an external event can be delivered by event type, without a run id.**

  ```
  nodus workflow deliver order.paid --correlation-key cust-42 --payload '{"amount": 4200}'
  ```

  Also `POST /workflow/deliver`, and `WorkflowFrameworkRunner.deliver_event()`
  for a Python host. A webhook receiver has an event type; every delivery path
  required a `graph_id` it had no way to obtain. A wait has always recorded its
  `event_type` durably, and `resume_workflow` has always been willing to
  *verify* one — but nothing could answer **which run is waiting for this
  event**, so a host had to `list_runs()` and reach into `record.wait`, which is
  not a published surface.

  **Only the lookup is new.** #181 framed the gap as three host steps: receive
  the webhook, look up the waiting run, resume it. The first is irreducibly the
  host's. The third is the host's *by decision* — #176 settled that a run record
  carries the program's whole source (#499), so a runtime that re-entered runs
  on its own would compile and execute whatever the working directory's store
  happened to hold. `deliver_event` is an explicit call for exactly the reason
  `sweep` is, and the issue's proposed `wait_event()` — a Nodus-native call that
  subscribes and resumes itself — is deliberately *not* what was built, because
  it would make the guest the subscriber.

  Everything per-run is `resume_workflow`'s, unchanged: it re-verifies the event
  type and correlation key, validates the wait's declared payload schema (#472),
  and claims through `claim_waiting_run_for_resume` — so two dispatchers racing
  one event was already handled, and none of it is re-implemented.

  Two decisions that could have gone the other way:

  - **Ambiguity is refused, not resolved.** More than one run waiting and no
    `--correlation-key` to name one fails, listing the candidates; `--all` opts
    into fan-out. Returning an arbitrary one of N is #584's exact failure mode —
    the copy that could not answer correctly returned something *plausible*, and
    the defect hid for as long as the substitute looked reasonable. The CLI
    exits **2** here and **1** on a delivery that failed, so a cron can retry the
    second and knows not to retry the first.
  - **Matching nothing is an outcome, not an error.** A dispatcher does not
    control ordering: the event can beat the run into the store, or arrive after
    it finished. Failing the call would make a correct caller look broken.

  `WorkflowStore.list_runs_waiting_for` is **concrete on the ABC**, joining
  `restore_run` and `delete_run`. A new *abstract* method breaks every
  out-of-tree store at construction, which is precisely how 5.0.3 broke
  `nodus_sdk` (#185) — and the warning is written in that file, three methods
  above where this one was first added as abstract. The default scans
  `list_runs()`, so any store gains the capability without changing; a backend
  that can push the filter into its query engine may override it. Neither
  in-tree store does yet, and the scan cost is #380's, shared with
  `list_rehydratable_runs` and `list_due_retry_runs`.

  The route is registered on **both** server tables — the FastAPI app and the
  stdlib fallback — and a test now pins that every `/workflow/` POST route is in
  both. One surface behind two tables is the recurring shape with the bypass
  selected by whether an optional dependency happens to be installed.

- **`nodus-container` published to PyPI — 0.1.0** (issue 85).

  ```
  pip install nodus-container
  ```

  An adapter over `std:subprocess`, not a container runtime: `build_argv` is pure
  and `run` takes an injected runner, so the package imports neither a subprocess
  module nor the runtime. That is what lets a `CapabilityPolicy` inspect the argv
  a call *would* make rather than pattern-matching a shell string, and it is why
  the package declares no capability of its own — a `container` capability would
  be unenforceable, since anything holding `subprocess` can already run `docker`.

  **The first companion published without a repository of its own.** It ships
  from `packages/nodus-container/`; `nodus-store-sql` was promoted out to a
  standalone repo before publishing and this was not, so `[project.urls]` points
  at the monorepo subdirectory rather than naming a repository that does not
  exist. Registered in `tools/check_publish_drift.py` in this commit — a
  published first-party package nobody registers there is invisible to Stage 6,
  which is how one sat outside the sweep under two names — and deliberately *not*
  in `check_downstream_constraints.py`, whose lists are for companions declaring
  a `nodus-lang` dependency. This one declares none.

  Verified by installing **from PyPI**, not by reading the JSON API, which serves
  stale data after an upload. The wheel was also tested in a clean venv from a
  neutral CWD with the resolved path confirmed to be `site-packages` — the check
  that exists because validating against the source tree shipped 5.0.3 and
  recurred twice.

- **`nodus-scheduler` stays in-tree, deliberately** (issue 88, closed).

  It is written **in Nodus** — a `nodus.toml` with `entry = "src/scheduler.nd"`,
  not a `pyproject.toml` — and there is no channel for that.
  `ECOSYSTEM_BOUNDARY.md` says Tiers 2 and 3 ship on PyPI and not through a Nodus
  registry, and the registry it once promised was never built (#713). Publishing
  would mean wrapping a Nodus package in a Python one purely to have a
  distribution channel.

  Its stated blocker — *"a scheduling daemon or in-process scheduler (design
  open)"* — was answered by **#176**, which put the firing in the runtime, so the
  library reduces to arithmetic. `packages/nodus-scheduler/` stays as the worked
  example: 26 tests, full 5-field cron parsing, all pure functions answering
  *"given this schedule, when does it next fire?"*.

- **The three Tier-2 library proposals re-triaged** (issues 85, 87, 88), and the
  ecosystem package count re-derived.

  Runtime introspection shipped **into the core**, not as the Tier-2 library #87
  proposed: three of its four scope items are answered by `runtime_capabilities()`,
  `runtime_tasks()` and `memory_keys()`/`memory_get()`. The one genuinely absent
  item is now **#761**, re-scoped as the disclosure decision it actually is — run
  records carry program source (#499), so a guest enumerating runs would see runs
  it did not create.

  All three Tier-2 library issues described the tree inaccurately in the same way,
  and `docs/ecosystem/README.md` — which CLAUDE.md names as the authority for what
  exists in the ecosystem — already carried an accurate status line for every one
  of them. Reading it first would have answered the whole triage.

  Count re-derived by probing every `nodus-*` name in that file rather than
  incrementing: **37 companions, 38 PyPI projects**. Four listed names
  deliberately do not resolve, and CLAUDE.md now says which, so a later
  re-derivation does not "fix" them.

- **#174: the SQLite default is staged for 6.0.0, and the blocker that deferred
  it is gone.**

  An unconfigured local store that already holds runs now emits a one-shot
  `DeprecationWarning`. The default workflow store becomes `SQLiteWorkflowStore`
  at 6.0.0, and runs recorded in the JSON store are **invisible** to a SQLite one
  — an in-flight `waiting` run would become unresumable rather than move — so the
  warning names the migration and the release:

  ```bash
  nodus workflow migrate-store --to sqlite --dry-run
  nodus workflow migrate-store --to sqlite
  ```

  **No default changed.** This is the "warn now, change at the major" treatment
  #545, #547 and #609 already get.

  **What actually unblocked it.** Three places said *"there is no backend
  migration today (`nodus workflow migrate-state` migrates graph snapshots, not
  stores)"* — the runner comment, the test docstring, and the runbook, which went
  further and advised draining before switching. All were true when written and
  all were stale: `nodus workflow migrate-store` ships. One question answered in
  three places, written together and rotted together, and the runbook's copy had
  become active misdirection. Verified rather than assumed: a run parked
  `waiting` in the local store arrives in SQLite still `waiting` with its
  `wait.event_type` intact, the source keeps its copy, and `--dry-run` reports
  the plan without writing.

  **The warning is deliberately narrow, and the quiet cases are the design.** It
  requires all three of: the backend was *not* chosen, it resolved to local, and
  the store already holds runs. A script that has never run a workflow hears
  nothing — the local store is right for it. Setting
  `NODUS_WORKFLOW_STORE_BACKEND=local` is a host answering the question and
  silences it. A warning everyone sees is one everyone filters, so the tests pin
  the silences as carefully as the sound.

  Also checked, because a default flip needs the backends to be equivalent:
  `SQLiteWorkflowStore` has no `terminal_max_age_days` or `max_terminal_runs`.
  Neither is a loss — the first bounds the local store's *scan cost* and carries
  an edge where a non-terminal run untouched for 30 days drops out of sweeper
  queries, which SQLite simply does not have; the second is off by default.

### Fixes

- **#756: a capability policy governs invocation and not discovery — now stated
  where a host will read it, and pinned.**

  `DenyList("agent.call")` stops `agent_call`. It does not stop
  `agent_available()` or `agent_describe(name)`, and a guest refused every call
  can still read the host-authored description and parameter schema of each
  registered agent and tool, plus which capability every syscall requires.

  **No behaviour changed, deliberately.** This is a decision, made in #473 with
  its reasoning attached — *"Naming what exists is not reaching it. A denied
  `tool_call` is still denied after `tool_list` names the tool, and hiding the
  catalogue while leaving the call ungoverned would be the wrong half."* It also
  buys something real: a guest can ask what exists and degrade gracefully rather
  than failing.

  What was missing is that the decision lived only in a Python comment. A host
  configuring a `DenyList` had no statement of what it does and does not cover.
  It is now in `SECURITY_POSTURE.md` §5, the embedding guide, and `DenyList`'s
  own docstring, each naming the distinction the #473 rationale is careful about
  and the one it does not make: the argument is about **authority**, and
  `agent_describe` returning prose the host wrote is a question about
  **disclosure**.

  **The answer for a host who needs the catalogue hidden already exists**, and it
  is not a policy: `extensions=` (#167) withholds the builtin rather than
  refusing the call, so there is nothing behind the name to describe. Verified
  both ways rather than asserted.

  `tests/test_discovery_disclosure.py` pins the boundary in both directions —
  invocation refused, discovery open, `extensions=` closing it — so gating a
  discovery verb later becomes a decision rather than a tidy-up.

  **The issue itself was wrong and is worth recording as such.** It claimed the
  behaviour was undecided and undocumented. It was neither: `NO_AUTHORITY_BUILTINS`
  classifies every ungoverned builtin *with a reason*, and
  `tests/test_capability_coverage.py` has required that classification to be
  total since #473 — so a new builtin already fails the suite until somebody
  decides which side it is on. The issue was filed after searching
  `BUILTIN_CAPABILITIES`, finding these names absent, and reading absence as
  "nobody classified it". An empty result from searching one of two structures is
  not evidence about the other.

- **The embedding documents said the capability switches default to permissive.**

  They deny by default since v5.0.0 (issue 405). The runbook's *prose* was corrected
  at 5.3.0 — and the **configuration table three lines above it** went on saying
  `True` for the seven releases after that, as did the whole parameter list in
  `EMBEDDING.md`. Six rows across two documents, each telling an embedder to opt
  *out* of a capability they must in fact opt *into*: wrong in the direction that
  costs a reader a guarantee they believe they have.

  One question — *what is this parameter's default* — answered in three places, one
  of them updated. The 5.3.0 fix was real, correct, and covered one of three copies,
  which is the shape this codebase keeps finding (see the recurring-shape section of
  `CLAUDE.md`). Found while adding a row for `extensions`, not by a reader.

  `tests/test_documented_defaults_agree.py` is the part that generalises: it reads
  the defaults off `NodusRuntime.__init__` and compares them to what each document
  states, so the next flip cannot leave a copy behind. It fails against the
  pre-fix documents on all six rows.

  **It found two more on its first run.** `share_process_state` and
  `persist_workflow_source` were undocumented in *both* files — the tenant-isolation
  switch (a shared memory store is a channel between tenants, since a guest can
  write it) and the switch deciding whether a run persists a verbatim copy of the
  guest's whole module source to `.nodus/graphs/`. Both are now documented in both.
  `TECH_DEBT.md` had recorded the same gap as closed with *"Both now list all
  parameters"*; that claim was true when written and had rotted, which is why the
  scan asserts it matched something rather than passing quietly on an absent
  parameter.

- **#192: the two execution paths are documented completely, and pinned.**

  `NodusRuntime` is the documented embedding entry point, but
  `tooling/runner.py` builds `VM` instances directly — seven constructions, zero
  references to `NodusRuntime` — and the CLI, the HTTP service and the
  `nodus_execute` tool all take that second path.

  Part of the divergence is **decided**: deny-by-default protects work you did
  not fully author, and a developer running their own script is not that.
  `SECURITY_POSTURE.md` §3 already published the sandbox-flag and deadline rows.
  Two more were missing, and both are now measured and recorded:

  - **`capability_policy`, `approval_channel` and `agent_timeout_ms` are never
    wired** on the runner path, and there is no CLI surface to set them. Not a
    decision — an absence.
  - **The filesystem is confined by a different *mechanism*.** The CLI sets
    `fs_root` to the project root; `NodusRuntime` sets `allowed_paths` to the
    cwd. They coincide only while those are the same directory. Run from a
    subdirectory, the same program reading the same file is allowed on one path
    and refused on the other — demonstrated rather than described.

  `tests/test_two_execution_paths.py` pins the whole table. A new difference
  fails it, **and so does one that disappears**, so unification is deliberate
  rather than accidental.

  Filed separately as issue 754: `nodus serve` runs *submitted* code on the
  permissive path, so `POST /execute` can shell out, open sockets and read the
  environment, with no flag to stop it. The CLI's justification does not carry to
  a network endpoint — `serve` inherits the permissive path because it calls the
  same `run_source`, not because anyone decided it should. Verified by running
  submitted source that wrote a file via `cmd`.

- **#751: one answer to "which VM is the root of this call".**

  `_root_vm(vm)` — the walk up the `_caller_vm` chain — was implemented four
  times, privately, in four builtin modules: `http_module`, `subprocess_module`,
  `test_module` and `tool_module`. Byte-identical, and `test_module`'s copy said
  so in its own docstring (*"Same pattern as tool_module._root_vm"*). It is one
  shared helper now, `nodus.vm.vm_chain.root_vm`.

  **This is the `_caller_vm` chain, which is why four copies mattered more than
  tidiness.** #691 and #696 were both *"which chunk was this closure compiled
  against"*, and what they left is that `_is_foreign_closure` *implied*
  `_caller_vm is not None` while two callers leaned on the implication rather
  than stating it — so one route into the code was invisible to everyone,
  including the people who wrote the guards. Widening what the walk must handle
  meant four edits, and the one you miss is silent.

  The explanation moved with it. `tool_module`'s docstring was the only record of
  *why* the traversal exists — stdlib builtins close over a per-call child VM, so
  mutating it discards the write — and left behind, the helper reads as
  defensive `getattr` noise that the next reader deletes or rewrites.

  The helper imports nothing on purpose: `nodus.vm.vm` imports `nodus.builtins`
  at module level, so a builtin cannot import the VM back without a cycle —
  `tool_module` already reaches for `VM` inside a function body for that reason.

  Found only because #736 fixed the detector that should have reported it: the
  size threshold was a whole-group veto, and `subprocess_module`'s copy is the
  same walk *without* a docstring — seven statements against eight — so that one
  short copy suppressed the finding for all four. Its manifest entry is deleted
  rather than kept, which is the lifecycle the gate's stale-entry report exists
  to prompt.

- **#736: `--shapes` species A filters sites, not whole groups.**

  `MIN_BODY_STATEMENTS` keeps trivial functions out — below it a shared name is a
  coincidence rather than a shared decision. It was applied as a **whole-group
  veto**, so one small sibling suppressed every genuine implementation beside it.
  A trivial body is not evidence of a duplicated question; a trivial body next to
  two substantial ones is not evidence of its absence.

  It hid three groups, and the sharpest is the reason this matters:
  **`_root_vm(vm)` is implemented four times**, privately, in four builtin
  modules — the walk up the `_caller_vm` chain to the root VM, byte-identical,
  with `test_module`'s docstring saying so outright. Three carry a docstring and
  come to exactly eight statements; `subprocess_module`'s is the same walk
  *without* one, so it counts seven. **That single short copy vetoed all four**,
  and the phase reported `0 new` throughout. Filed as issue 751 — it is the
  `_caller_vm` chain #691 and #696 turned on, where two callers have already been
  bitten leaning on an unstated implication about it.

  Also uncovered: `run()` byte-identical across the DAP and LSP servers, joining
  `_read_message` in the cluster already recorded there; and `_worker()`, whose
  cross-file grouping is coincidence but whose two same-file bodies in
  `http_module` are genuine near-duplicates the detector structurally cannot
  report on its own. All three are classified in `tools/shape_manifest.json`,
  each `tracked` — none silenced.

  The veto's cost scaled with the number of small same-named functions in the
  tree, so the detector was quietly weakening as the codebase grew, while
  reporting `0 new`. That is the reading #480 and the `--consumers` keyword miss
  both turned on: a check that goes *quiet* is worse than one that fails.

- **#734: `workflow cleanup` retires a run that never started.**

  `pending` is in neither `REHYDRATABLE_RUN_STATUSES` nor
  `TERMINAL_RUN_STATUSES`, so such a record was adopted by nothing and retired by
  nothing. A process that died between `create_run` and the flip to `running`
  left one behind permanently, and `LocalWorkflowStore.list_runs()` is linear in
  the directory (#380), so leaked records keep costing.

  **The fix direction filed on the issue does not work**, which is the part worth
  keeping. It proposed adding `pending` to `TERMINAL_RUN_STATUSES`. Two things
  defeat that, and neither is visible without checking:

  - `workflow cleanup` iterates **graph snapshots**, not run records — and a run
    that never started has no graph. It would still never be reached.
  - `cancel_run` refuses anything terminal with *"already finished"*, which a run
    that never started plainly has not. The obvious fix trades a leak for a lie.

  The two sets answer *"may this be resumed"* and *"is this finished"*. Whether
  cleanup may retire something is a third question, and it is answered
  separately: a record-driven pass retires `pending` records that have no graph
  and are past retention. Both premises are pinned by test, since the whole
  design rests on them.

  Deliberately narrow. `running` and `waiting` records without a graph are the
  same leak by another route and are left alone: rehydration *attempts* those and
  records why it failed (#399), so they are visible — these were not visible at
  all.

- **#746: a comment on a `{` line belongs to the brace it opened.**

  It shares a line with the last token consumed — the `{` — so the parser's line
  rule classified it as a *trailing* comment and handed it to whatever statement
  was parsed next. `fn f() { // about f` came back as a note under `return 1i`.

  Probing every brace rather than the one in the report found three things the
  report did not have. It applies to **every** opening brace, not just a
  function's. A workflow's own header comment **sank two levels**, into the step
  body, where it stacked against the step's — two comments about different
  constructs, adjacent, describing neither. And an **empty body let the comment
  escape the construct entirely**: `fn f() { // only a comment }` rendered it
  after the function.

  Claimed per *brace*, because one statement can open several — `if`/`else` and
  `try`/`catch`/`finally` each have their own, and four constructs open one
  without going through `block()` at all (`workflow`, `goal`, `goal … over …`,
  `match`), each of which had to claim separately.

  **Both classifications are claimed, and that is what makes it stable.** As
  written, the comment shares the brace's line and is *trailing*; once rendered
  it sits on its own line at the top of the body, where the same rule makes it
  *leading*. Claiming only the first printed a file that reparsed into a
  different one — #739's failure — so the second pass now reproduces the first.

  **It renders at the top of the body rather than back on the brace line**, and
  that is a deliberate trade rather than an oversight. Putting it back would mean
  every branch building a header string appending it — nine, plus the arms of
  `if`/`else` and `try`/`catch`/`finally` — and a branch that forgot would drop
  the comment silently. One place that cannot be forgotten beats fifteen that
  can, and the comment still reads as being about that body.

- **#741: one answer to "which `.nd` files get format-checked", and the hook is
  tracked.**

  Three things answered that question and no two agreed. CI globbed the tree with
  `find`, excluding `./.venv/` and nothing else shaped like it — so run anywhere
  but CI it swept every other virtualenv, 301 files instead of 61. The
  pre-commit hook restated CI's list in its own words, omitted **all four** of
  its exclusions, and claimed in its own header to be running *"the same command
  as CI"*; it blocked commits on `tests/fixtures/fmt/`, where an `_input.nd` is
  unformatted on purpose. And `tools/list_fmt_targets.py` held a third list,
  excluded no virtualenv at all, and was dead code — nothing had called it since
  the initial commit. It is deleted.

  `tools/check_nd_format.py` is the single answer; CI, the hook and the
  documented command all call it. The list comes from **git**, not the
  filesystem, so every gitignored path drops out without being enumerated and a
  tenth virtualenv cannot quietly rejoin the sweep.

  **It does not reimplement "is this file formatted".** That belongs to
  `nodus fmt --check`, so `_format_file` is imported and used directly — a second
  implementation of the question a gate is gating would be the same defect one
  layer down. A test asserts the delegation, because behaviour cannot distinguish
  a gate that shares the check from one that currently agrees with it.

  **The hook is tracked now**, which is the half that was not about exclusions:
  it existed only as an untracked `.git/hooks/pre-commit`, so a correction helped
  exactly one checkout and the next clone installed whatever copy it had. It
  lives at `tools/hooks/pre-commit`, decides nothing itself, and `.gitattributes`
  pins it to LF — `core.autocrlf` is on here, and a shebang ending in a carriage
  return fails with "bad interpreter", which would be worse than no hook.

  Incidentally 85x faster: one process instead of one per file, about 4s for the
  61 tracked files against 5m41s for the `xargs -I {}` form.

- **#743: `nodus fmt --keep-trailing` applies to every statement, not just the
  simple ones.**

  The flag is documented as *"Preserve trailing comments in their original
  positions"*. It honoured that for `let a = 1 // note` and silently ignored it
  for every **block-bodied** statement — `fn`, `workflow`, `goal`, `if`, `while`,
  `for`, `try`, `match` — demoting the comment onto its own line anyway.

  One question, *how is a trailing comment rendered?*, answered in thirty-four
  places. `_format_stmt` has that many return points: nineteen called
  `attach_trailing`, which reads the mode; fifteen called `trailing_lines`
  directly, which does not; two rendered nothing at all. The fifteen were the
  block-bodied ones, each written by copying a neighbour.

  **Hoisted rather than converted.** `format_stmt` renders the trailing comment
  once, for every branch, and `_format_stmt` no longer binds `trailing` at all —
  a branch cannot get this wrong if it cannot reach the comment. Converting
  fifteen call sites would have left the thirty-fifth branch free to be written
  like the fifteen.

  **The blocker recorded on the issue did not exist**, which is why this was a
  fix rather than a design. It claimed a comment on a function's *header* line
  parses as the `FnDef`'s trailing comment, making it indistinguishable from one
  on the closing brace. Checked instead of assumed: a header comment never
  reaches the block statement — it is bound to the body's first statement, which
  is its own defect (issue 746, filed) and is what makes this one unambiguous. A
  block statement's trailing comment can only have come from its closing brace.

  Also fixes a dangling comment escaping a workflow. A comment above a flow
  body's closing brace had nothing to attach to — `steps` and `states` are typed
  lists, so a `Comment` node cannot be appended the way `block()` does it — so
  the next *top-level* statement's claim took it, and `nodus fmt` wrote a file
  `nodus fmt --check` then rejected. That is #739's symptom in the one statement
  loop #739's fix did not reach, found by probing each construct rather than by
  reading the code, which is now the third time that has been the difference.

- **#742: `nodus fmt` indents a closure body for where the closure sits.**

  A multi-line closure body came out one level from the left margin and its
  closing brace at column 0, wherever the closure actually was — and worse with
  depth, since a three-level nest put every inner body at the same column:

  ```nd
  fn f() {
      let g = fn() {
      let a = 1i          <- should be 8 spaces
      return a
  }                       <- should be 4
      return g
  }
  ```

  `format_expr(expr, parent_prec)` is never told how deep it is, so the `FnExpr`
  branch had nothing to indent against and hardcoded one level. Threading an
  indent through some fifty recursive call sites so that two of them could read
  it is a poor trade; the shift happens once instead, on the way out of
  `format_stmt`, which is the first place that knows. It composes with nesting
  rather than counting levels — each statement fixes up whatever multi-line text
  it was handed, relative to its own indent.

  **Splitting those lines apart matters as much as the shift.** A statement
  whose rendering spanned lines used to arrive as *one* entry with newlines
  inside it, so anything measuring `len(lines)` read a four-line closure as a
  one-liner — including the single-line collapse in the `FnExpr` branch, which
  would then inline it.

  The same change fixed the inline `match` fallback, whose comment had recorded
  the identical symptom as a separate limitation ("closing brace lands at column
  0, same limitation as inline fn expressions"). It was the same limitation:
  neither construct ever needed to know its own depth.

  Five tracked `.nd` files were reformatted by this, `std:async` among them —
  the AST round-trip test and the async suite both pin that nothing changed
  meaning. **#737 is why it was worth fixing now**: before it, a comment inside a
  short closure body was hoisted out, the body collapsed onto one line, and the
  multi-line branch was rarely reached. Once comments stayed put, the bad
  indentation started appearing in ordinary code.

  `tests/test_formatter_completeness.py` went red on this and was right to: it
  read the dispatch out of `format_stmt` by name, and the fix moved the chain
  into `_format_stmt`. It scans the module now, so where the dispatch lives is no
  longer part of what it asserts.

- **#739: `nodus fmt` has a fixed point — it no longer writes files `fmt --check`
  rejects.**

  A same-line trailing comment is demoted onto its own line, and read back a
  comment on its own line is a **leading** comment of whatever follows. The
  blank-line policy then put the blank on the other side of it, so the second
  pass produced a different file and the third another. `fmt` writes in place and
  `fmt --check` compares a file to its own formatting, so this meant the
  formatter emitting output it then refused — with the pre-commit hook and CI
  both refusing along with it, and nothing to converge on.

  ```
  $ nodus fmt idem.nd && nodus fmt --check idem.nd
  File not formatted: idem.nd
  ```

  A demoted comment is now emitted **where the re-parse will put it**, after the
  blank line, which makes the output a fixed point by construction rather than by
  adjustment: the second pass formats the same shape the first pass printed. The
  comment's association with its original line is still lost — that is what
  `--keep-trailing` is for — but the formatter no longer disagrees with itself
  about where it went.

  **The split is decided by reading the rendered lines, not by the mode**, and
  that is load-bearing. `keep_trailing_comments` looks like it decides whether a
  comment was demoted and does not: sixteen branches of `format_stmt` — every
  block-bodied statement — call `trailing_lines` directly instead of
  `attach_trailing`, so they demote in *both* modes. Keying off the flag
  reproduced this bug inside the mode that was supposed to be immune. That
  inconsistency is user-visible in its own right (`--keep-trailing` silently does
  nothing for a `fn`) and is reported as issue 743, not fixed here: routing those
  through `attach_trailing` would move a comment written on a function's *header*
  line down onto its closing brace, and the parser keeps only the text, so the
  two cases cannot be told apart after parsing.

  **A fixture suite could not have caught this.** `test_formatter_fixtures.py`
  does assert idempotence, but every fixture input is already a fixed point, so
  the second assertion re-checks a file with nothing left to move — the property
  held there because it could not fail there. `test_formatter_idempotence.py`
  drives off deliberately unformatted sources instead. With that in place the
  `fmt_import_export_comments` pair could finally go back to sharing one
  hand-written input, which is what the pair was for.

- **#737: `nodus fmt` keeps a comment where it was written.**

  It used to move **every** comment inside **any** block to above the enclosing
  top-level statement, stacking them in source order. Position and nesting depth
  made no difference, so four comments about four different lines became one
  block above the function, explaining none of them. `.nd` files structurally
  could not carry an explanation next to the code it explained — and since CI
  runs `fmt --check`, declining to format was not an option.

  Every `.nd` file in the tree showed it: scanning all 61 tracked ones for a
  comment inside a block found **zero**. Not a house style, the formatter.

  (That count read 300 when this was written. The sweep was globbing the working
  tree, which here holds nine virtualenvs full of installed stdlib copies — 240
  files of an older release standing next to 61 of this repo's own source. The
  conclusion is unchanged, since none of either had an inner comment; the number
  was inflated in the flattering direction, which is the direction to distrust.
  The corpus test drives off `git ls-files` now.)

  The formatter was never the problem. It has always emitted `_comments` at the
  right indent and handled a `Comment` node inside a block; the **parser** never
  gave it the chance. One question — *which statement was this comment written
  above?* — was answered in `parse()` and nowhere else, so a comment written in a
  body stayed queued until the enclosing top-level statement finished and was
  bound to that.

  **The fix is where the claim is made, not that one is made.** Draining in
  `block()` too moved the comments the other way: by the time a body is entered,
  the comment above the function and the comment above the body's first statement
  are both on one queue, and whichever loop drains first takes both. Claiming at
  the moment a statement *starts* separates them, because only one of them exists
  yet. One level down is where that matters — a comment above a nested `if` and
  one inside it are both queued when the block is entered.

  **Three loops parse a sequence of statements, not two.** A workflow body is not
  a `block()` — it is a bespoke loop over `step` and `state` — so it needed its
  own claim, and the omission was the same defect one level in: the comment above
  a `step` was taken by the step body's first statement. Found by trying the
  shape rather than by reading the parser, which is the argument for exercising
  each construct that has its own statement loop instead of assuming `block()`
  covers everything.

  **And a fourth place claims for the opposite reason.** A `goal … over …` body
  holds no statements at all — `until` and `budget` are fields — so a comment
  inside it has nothing to attach to and no position to be rendered at. It still
  has to be *claimed*: unclaimed, it was taken by the next top-level statement,
  or flushed to the **end of the file** when there was none. That is strictly
  worse than the hoisting being fixed here — a comment above the goal is coarse,
  a comment at the end of the file has left its subject — and it was a regression
  this change introduced, caught by trying the shape afterwards. It now lands
  directly above the goal, which is where it went before.

  A test names all four and says which of the two kinds each is, so a fifth has
  to classify itself rather than be counted.

  Three formatter fixtures had inputs generated from the buggy output, so they
  were hoisted fixed points and could not detect the change. Rewritten by hand
  from intent. The one fixture written by hand originally,
  `fmt_import_export_comments_keep`, is the one that went red on the fix — which
  is the argument against ever regenerating an expectation from current output.

  Known issue, filed separately and **not** introduced here: with
  `keep_trailing_comments` off, `fmt` demotes a same-line trailing comment onto
  its own line, where it re-parses as a *leading* comment of the next statement.
  So `fmt` can write a file that `fmt --check` immediately rejects. Verified
  identical before this change.

- **#733: a due schedule is no longer released by anything that cannot resume it.**

  `on_timeout: "resume"` (#176) makes a deadline a schedule. Settling one clears
  the wait record and marks the run `running` — which destroys the only handle
  anything has on it: `expire_wait_timeouts` looks for *waiting* runs, and
  adoption only registers a graph. So a caller that released a schedule and could
  not then resume it left the run `running`, steps `pending`, work never done,
  and **unrecoverable by any later sweep** — reporting success the whole time.

  Four callers released; two resumed. The two that did not were the worst
  possible pair. `_auto_sweep_loop` runs every 30 seconds in any process holding
  the default runner, discards what it settles, and can resume nothing — so a
  scheduled task was dropped by the mere passage of time in `nodus serve`, the
  deployment #176 was built for. `_rehydrate_run_claimed` is orphan adoption,
  which a bare `rehydrate_runs()` and every run armed *during* a sweep goes
  through; that is why a self-perpetuating schedule fired exactly once.

  The fix is a **default, not a check**: `release_schedules` defaults to
  `False`, so a caller that has not thought about it leaves the wait in place and
  the next sweep settles it. That trades a sweep of latency for the work itself,
  which is the only direction worth failing in — and a caller added later gets a
  late schedule rather than a lost one. `sweep()` and `resume_workflow` opt in,
  and a test names them, because a stranded run reports success and behaviour
  cannot tell a permitted caller from a lucky one until something is gone.

  Recurring schedules work as a result: a resumed step arming its own successor
  now fires once per sweep indefinitely, where it previously fired once.

  The false half was written down. `_expire_wait_timeout_on_record` said clearing
  the wait "is the whole mechanism" because "the next sweep adopts it and carries
  on" — the exact claim #729 disproved at the one site it was looking at, leaving
  the sentence in place for three other callers to lean on.

- **The run-status partition guard could not fail, and fixing it found a leak.**

  `pending` is in neither partition, so a run left there is adopted by nothing
  and retired by nothing, and leaks — filed as issue 734, still open, so the
  number is here in prose rather than on the bullet. Found by repairing the guard
  that was supposed to prevent exactly this: `models.py` cited
  `tests/test_run_status_vocabulary.py`, which does not exist, and the test that
  does exist asserted `status in set(RUN_STATUSES)` while iterating
  `RUN_STATUSES` — true by construction. So "a ninth status fails the suite until
  it is classified" was false in three ways at once, each propping up the next.
  The partition test now checks coverage and records `pending` as a known
  exception, so a *tenth* status cannot hide behind it.

- **#725: a persisted deadline now means the same thing in every process.**

  Workflow timestamps were stamped with `runtime_time_ms()` — milliseconds since
  *this* process started. Written to a store and compared by a different process,
  the two readings had different origins, so a deadline meant whatever the
  sweeping process's uptime made it:

  ```
  Process A, alive 2s:  1ms deadline -> expires_at = 4548.0
  Process B, fresh:     now = 516.0  -> not due
  ```

  A one-millisecond deadline, set two seconds ago, was not due. It failed both
  ways — a short deadline outlived a fresh sweeper, a long one expired instantly
  under an old one. Every test registered and expired inside one process, where
  both readings share an origin and the arithmetic is correct, which is why it
  survived.

  `store_time_ms()` (wall clock) now backs everything persisted or compared across
  a process; `runtime_time_ms()` keeps in-process timing, and the two sit next to
  each other in `runtime_stats.py` because they are interchangeable at a glance
  and only one is right in any given place. **17 call sites** moved, and a test
  fails if the workflow package reaches for the process clock again.

  **A legacy timestamp resolves by what it measures, and the safe direction is not
  the same for both.** Pre-fix records carry unconvertible values — nothing
  recorded when the writing process started. A *deadline* (a wait's
  `registered_at`, a retry's `next_attempt_at`) resolves to **not due**: firing
  early kills work nobody asked to stop. A *liveness* marker (a claim's TTL, a
  run's idle age) resolves to **stale**: the process that wrote it is gone by
  definition, so honouring it would strand the run. Both directions are pinned by
  test.

  Not converted, deliberately: a task's `started_at` / `finished_at`. Those are
  in-process telemetry, and `CLAUDE.md` already records that they cannot order two
  events anyway — the clock ticks at ~15.6 ms here.

  Found while building `nodus workflow sweep` (#176), which is exactly the
  cross-process comparison this broke. `schedule_at()` was blocked on it.

- **#722: reading a `merge:` cell without joining every contributor is refused.**

  A step that read a folded cell while a contributor was still pending saw a
  **partial fold**, silently — and which one depended on scheduling. The same
  program printed `1` with a slow producer and `3` with a fast one. A wrong answer
  that changes with the machine is worse than a wrong answer, because a test can
  pass on the box that wrote it.

  `merge:` (#485) fixed *lost* writes; the final value was always right. What was
  open is that a reader could observe an intermediate one with no signal.

  Refused at compile time, so `nodus check` catches it — matching what the same
  rewriter already does to a plain `=` on a folded cell. There is no ordering that
  makes a partial fold the intended value, so allowing it preserved nothing.
  Nothing in the tree, the docs or the doc gate relied on it, so this needed no
  staging.

  **Transitive**: `after mid` where `mid after a, b` is accepted, because the
  contributors are finished before the reader starts — requiring a direct edge
  would refuse correct programs. Two node kinds are deliberately not contributors:
  a **`compensates`** step is excluded from the forward graph by declaration
  (#577), so counting it would make every read of a cell it touches unsatisfiable;
  and an **`each`-mapped** step needs no special case, since `each x in src`
  implies `after src` and a dependent joins the whole fan-out.

  The writer and reader sets come from the walk `_StateRewriter` already performs
  to rewrite state references — a second analysis pass would have been two
  implementations of "what does this step body do with state cells".

  **The rule was undocumented**, which is the other half of the defect: the guide
  covered `+=` vs `=` and same-step visibility but never said a downstream reader
  must join every contributor, and every fold example happened to do so. Now
  stated, in `docs/guide/workflows-and-tasks.md`.

- **#675: `nodus run` warns when spawned work never ran, as embedders already did.**

  A program that spawns a coroutine and never calls `run_loop()` silently does
  nothing. The scheduler has always *counted* that — but the sentence was built
  inside `runtime/embedding.py`, so only `NodusRuntime` callers saw it. The CLI
  constructs a `VM` directly and never builds a `NodusRuntime`, so `nodus run`
  printed nothing and exited `0`.

  Same runtime, two doors, two answers — the recurring shape in its **diagnostic**
  variant, which is the worse one to leave: the entire point of the check is to
  tell a human something they cannot otherwise see, so a door that skips it is not
  degraded, it is silent.

  **This repo's deliberate CLI-vs-`NodusRuntime` asymmetry does not cover this.**
  Deny-by-default splits the two because it is a decision about authority over
  work you did not fully author, and a developer running a script they just wrote
  is not that. "The work you spawned never ran" is worth the same through both
  doors.

  `Scheduler.unrun_task_warning()` is now the one place that decides; each door
  only delivers it, which is a real difference (one accumulates stderr into a
  `Result`, the other prints it) rather than a second answer. A test asserts the
  two doors produce the **same sentence**, not merely that each is non-empty —
  two independent wordings would drift on the next edit, which is how this
  started.

- **#717: `match` can be used as an identifier, as a contextual keyword should be.**

  `match` is listed in `lexer.EXPRESSION_KEYWORDS` — contextual, meaning the word
  stays available as a name. It was the only one of the fourteen contextual
  keywords that was not: `let match = 7i` bound fine and **every read was a syntax
  error** (`print(match)`, `match + 1i`, `"\(match)"`, `[match]`, `match = 9i`).
  Present since `match` shipped in v4.1.0 (#308).

  The expression-atom dispatch fired on the name alone. It now takes one token of
  lookahead against a deny-list of tokens that can only *follow* a value.

  **The direction of that list is what makes the change safe.** Before it, an `ID`
  named `match` in expression position always took `parse_match`, so every program
  the lookahead diverts is one that raised — turning those into a variable read can
  only convert an error into a working program, and cannot change the meaning of
  any match expression that parses today. An allow-list would have the opposite
  failure mode: one omission silently breaks a shipped construct.

  Residual ambiguity is pinned by test rather than papered over: `match - 1i`,
  `match(f)` and `match[0]` still parse as match expressions, because `-`, `(` and
  `[` can each begin a scrutinee. Separating those needs unbounded lookahead, and
  reserving the word would break the contract this fixes.

### Tooling

- **#685: `nodus_gate --shapes` detects a vocabulary before it drifts, not after.**

  Species B required one enumeration to be a strict *subset* of another, so it
  reported a vocabulary that had **already diverged** and was silent on one about
  to. That is the wrong half: the pre-drift state is the cheaper one to fix and
  the only one where the fix is free. Both #518 (`_StateRewriter` without `+=`)
  and #487 (three of four sites not knowing `goal … over …`) were found by a human
  *after* the divergence shipped.

  New species **B=**: two module-level named constants with equal string members
  and related names. Three discriminators, because equality alone would report
  every `{"true", "false"}` pair in `src/` and get the phase switched off — module
  scope (a name bound there declares that something *is* the set; an inline
  literal is usually an argument), a normalised name-stem match, and a size floor.
  Each is pinned by a test that was verified to fail when that discriminator is
  removed.

  **An alias is never collected.** `_B = A` has a `Name` value, not a literal — and
  an alias is the *fix* for this shape, so a detector that still fired afterwards
  would teach people to silence it in the manifest instead.

  Advisory like the rest of the phase; `tools/shape_manifest.json` takes a
  deliberate pair, and its comment now says an `intentional` verdict on a `B=:`
  key has to explain why two sets are genuinely two questions — not that they
  currently match.

- **The tool registry's effect vocabulary is `HandlerContract`'s, not its own.**

  `--shapes` found this on B='s first run: `_VALID_EFFECTS` in
  `builtins/tool_module.py` and `VALID_EFFECTS` in `nodus_lang_schema/contracts.py`
  enumerated the same six effects independently. `HandlerContract` describes itself
  as the unified contract for every handler surface, so a private copy in the tool
  registry meant adding an effect took two edits — and missing one would let
  `tool.register()` accept an effect the contract rejects, or the reverse.
  Behaviour is unchanged; the validation message is byte-identical.

  Worth recording rather than just fixing: the comment *directly above* that
  constant documents #479 making exactly this fix to the **type** vocabulary in
  the same file, and leaving its neighbour alone. That is the argument for
  detecting the pre-drift state in one line.

- **#717: the two tests for "a contextual keyword is still usable as an identifier"
  are now one.**

  `tests/test_keyword_coverage.py` had two, and they disagreed. The narrow one
  covered `GOAL_KEYWORDS` (5 words) and did bind-then-read; the wide one covered all
  14 and only *bound*, never reading the variable back. So the wider test was the
  weaker one — and it was the wider one whose name stated the property, which is how
  `match` passed it for four minor releases while being unreadable.

  One question, one test, covering every contextual keyword and asserting on the
  read. Verified red on the unfixed parser before landing, along with a boundary
  test that goes red if the deny-list is widened.

## [5.9.0] - 2026-08-31

### Added

- **#170: `fs.read_bytes` / `fs.write_bytes` — binary file I/O.**

  `std:fs` could only read and write UTF-8 text: `write_file` opens with
  `encoding='utf-8'` and there was no binary mode, so a Nodus program could not
  write a compiled artifact. The Runtime Readiness audit recorded that as a
  Stage 3 bootstrap gap — to write a Nodus compiler in Nodus, the compiler has to
  be able to write bytecode files.

  **A byte sequence is a list of integers 0–255, not a new value type.** The issue
  listed a `Bytes` type as "consider" and it is deliberately not taken: a real
  byte type needs indexing, slicing, concatenation, equality, a literal syntax and
  JSON serialisation before it is usable, and a list of ints already has all six.
  If `Bytes` arrives later it can be a representation change behind the same two
  builtins.

  `write_bytes` validates every element before opening the file, so a refused
  write leaves no partial file. Out-of-range values raise a `value` error naming
  the index; non-integers — including `true`, which is an `int` in Python and is
  not a byte here — raise a `type` error.

  Both go through **both** filesystem mechanisms, which is the part that needed
  care: `_ensure_path_allowed` (the `allowed_paths` jail and the Floor) *and*
  `BUILTIN_CAPABILITIES` (what a `CapabilityPolicy` can see). #467 was a builtin
  wired to the first and not the second — "the map, not the chokepoint" — and it
  was invisible to a policy while looking confined.

### Fixes

- **#704: the bytecode cache now notices a content change the mtime does not.**

  `cache_key` is `sha256(abspath + mtime_ns)` and the stored payload records
  `mtime_ns`. Neither depends on what the file *contains*, so **any edit landing
  inside the platform's mtime resolution was invisible**: the key matched,
  validation passed, and a stale program ran.

  The window is not hypothetical and not PyPy-only. Five rapid rewrites, each with
  different content, on Windows:

  | | distinct cache keys |
  |---|---|
  | CPython 3.11 | **2 of 5** |
  | PyPy 7.3.23 | **2 of 5** |

  CPython's `st_mtime_ns` here is roughly millisecond-grained, so the window is
  small but real — write a file and re-run within it and you get the previous
  program. PyPy on Windows reports whole seconds, so the window is a full second
  and the collision is near-certain, which is how this surfaced: a
  resume-validation test wrote a workflow, ran it, rewrote the file with an extra
  step, and resumed. The rebuild was handed the **original** program from cache,
  so the topology guard compared the old shape against itself, found nothing
  wrong, and resumed a run whose workflow had changed.

  The cache entry now carries a SHA-256 of the source bytes and validation
  compares it. An entry written before this has no hash and is treated as a miss,
  so it recompiles once. Measured cost on a warm-cache run importing 12 modules:
  none above this machine's noise — the cache exists to skip parse and compile,
  which dominate reading a few KB.

  **This is the fourth time the cache has been a sibling path** — #521 (which
  program `run_source` runs), #400 (does inspection execute), #394 (a mark that
  survived compilation but not serialization). Those were about *what* was cached;
  this one was the key itself.


- **#696: a closure *returned* from a module now runs against its own chunk too.**

  The mirror of #691, and it needed a different answer. #691 fixed closures going
  *into* a module; every context source that fix uses records something a call is
  still inside of — a `_ClosureProxy` wrapped for an argument, a live cross-module
  frame, a caller VM. By the time a **returned** closure is called, the frame has
  been popped and there is no caller VM, so all three are empty and the closure
  ran at its own address in whatever chunk happened to be loaded.

  Same five-way symptom spread as #691, for the same reason — the symptom is
  whatever sits at that address. Measured one repro each: `Method calls are only
  supported on records`, `run_workflow(workflow) expects a workflow`, `Cannot add
  int and string`, `Stack underflow`, `'NoneType' object is not subscriptable`,
  and a stateful factory closure that **printed nothing at all**.

  This did not need a workflow or a coroutine: `let f = m.plain_maker()` in
  `fn main()` was enough, which makes a factory function — an ordinary thing for
  a module to export — unusable.

  The fix resolves rather than marks. Marking a closure on the way out would mean
  a hook at each exit *and* a walk of returned lists, maps and records — the case
  #339 found the entry side had missed. Instead `VM._foreign_closure_origin` asks
  which of the modules this VM can **reach** owns the closure's `FunctionInfo`: a
  module holds its `functions` table for its whole life, so the answer survives
  every frame being gone. Reachability rather than a process-wide registry, which
  would be the module-scope state shape behind #185 and #390.

  `VM.module_ctx` is now the single definition of a module's execution context,
  used both by `_try_enter_module_call` on the way in and by the resolution
  above, so the two cannot drift.

- **#691: a callback handed to an imported module's function now runs against
  its own chunk, wherever the call is made from.**

  A `Closure` is an address plus its upvalues, and the address indexes the chunk
  it was compiled from. A module function reached from `fn main()` runs in a
  detached VM, which wrapped closure arguments in a `_ClosureProxy` on the way in
  and dispatched them back correctly. A module function reached from inside a
  scheduler-managed coroutine takes the #105 fast path instead — the module's
  code is swapped into the *running* VM — and nothing there was wrapped or
  checked, so the callback's address was executed against the module's
  instructions. **A workflow step body is always a coroutine**, which is why the
  construct worked at top level and failed inside a step.

  Five symptoms came out of one construct, depending only on what happened to sit
  at that address:

  | Symptom | Shape |
  |---|---|
  | step truncates, `failed: []`, `steps: {}`, run reports success | module defines one function |
  | `Stack underflow` | module defines two |
  | `Cannot call non-function: nil` | callback is a named top-level `fn` |
  | `Iterator is not supported` | callback reached through the iterator protocol |
  | callback silently never runs | callback wrapped in a `coroutine()` |

  `retry.until` (#466) is the feature this blocked: a `std:retry` function whose
  documented home is a step body.

  `VM._foreign_closure_origin` answers "which context does this closure need, if
  not the one loaded" once, and both sites that jump to a closure's address —
  `call_closure` and `run_closure` — consult it. `builtin_coroutine_create` and
  `builtin_spawn` had their own version of the question and now ask the same one;
  theirs assumed a detached VM was the only way to be running foreign code, which
  is precisely the assumption that hid this. Origin is resolved by asking which
  saved context *owns* the closure's `FunctionInfo`, not by taking the nearest
  boundary — nearest is wrong as soon as a closure is passed through two modules.

  Not a regression: v5.7.1 and every earlier release behave identically.

### Performance

- **#702: ~9.6x recovered on PyPy, by moving five constants off the instance.**

  PyPy stores an instance's attributes in a compact map and its JIT specialises
  reads against it — up to **80 attributes**. Past that it falls back to dict
  storage and every attribute read in the dispatch loop deoptimises. Measured on
  a generated class with one attribute read in a loop: **79 attrs → 786M
  reads/sec, 80 attrs → 71.5M**. CPython is flat across the same range.

  `VM.__init__` sat at 79. #488 — a goal-budget feature touching nothing in the
  dispatch loop — made it 80, and cost ~9x of PyPy throughput. It shipped in
  v5.6.0 and survived three releases with every gate green, because the cliff is
  structurally invisible to CPython benchmarking.

  **The commit was incidental**: adding a single *unrelated* attribute to
  `__init__` at #488's parent reproduces the drop exactly. Any 80th attribute
  does it.

  Five constants with no constructor parameter behind them (`_resume_origin`,
  `budget_meters`, `trace_errors`, `last_graph_plan`, `trace_count`) are now
  class-level defaults. Reads resolve through the class; an instance entry
  appears only when something writes one. No call site changes.

  On `main` under PyPy, same probe: **1.87M → 17.93M instructions/sec**. CPython
  is unchanged at 0.62M either way.

### Tooling

- **A test now counts the `VM`'s instance attributes (#702).**

  `tests/test_vm_attribute_budget.py` fails if a bare VM or a `NodusRuntime`-built
  VM reaches the cliff, with the measurement and the three ways out in its
  docstring. This is the only thing that can see the problem: CPython — every
  benchmark, gate and CI job this project runs — is flat across the boundary, so
  the next crossing would otherwise surface releases later, as this one did.

  It also pins the mechanism the headroom depends on: that the five hoisted names
  still read correctly, are absent from the instance dict, and that writing one
  creates an ordinary per-instance attribute rather than leaking across VMs.


- **Two guards over the filesystem builtin surface, both driven off the named set
  rather than a list written in the test (#170).**

  - Every builtin classified `fs.read` or `fs.write` is asserted to refuse a path
    outside `allowed_paths`. Deliberately behavioural: a source scan for
    `_ensure_path_allowed` is unsound in both directions here — `hash_*_file`
    reach it through a local helper and would read as uncovered, while the
    subprocess builtins call it for `cwd` and redirects and would read as
    filesystem builtins when their capability is `subprocess`.
  - Every such builtin is asserted to actually reach a `CapabilityPolicy`. That is
    the half #467 was, and the sweep above would have passed while it was live.

- **`BUILTIN_NAMES` is now checked against the live registry, in both directions.**

  `builtins/__init__.py` documents three steps for adding a builtin and only the
  first two have any runtime effect, so step 3 is the one that gets forgotten —
  **this change forgot it.** A builtin missing from `BUILTIN_NAMES` is not merely
  undocumented: that set is what every capability totality check is measured
  against, so the builtin is *exempt from classification* and one with real
  authority can be added with nothing noticing. #616 recorded that after the fact;
  it is enforced now.

- **#412 phase 4: all 49 opcodes now carry a semantic spec, and the gate
  requires one.**

  Phase 2 specified the ten control-flow opcodes #412's scope note names. The
  other 39 were left deliberately — `ADD` and `POP` are not where the bugs were.
  Two things about that reasoning did not hold up. Of the **sixteen** opcodes
  phase 1's census found executing fewer than 100 times across the whole suite,
  only three had a spec; `JUMP_IF_TRUE`, `NOT`, `STORE_UPVALUE` and `TO_BOOL`
  execute **twice** each. And phase 2's rate of finding the reference wrong did
  not depend on complexity — what drives it is a short entry describing a
  multi-branch handler, which is exactly the shape of the simple ones.

  `tests/test_opcode_semantics_core.py` specifies the remaining 39 in the shape
  #412 asks for: construct a known VM state, execute one instruction, assert the
  resulting state. **Verified by mutation** — 52 deliberate defects applied to
  `vm.py` one at a time, all 52 killed. Two survived the first pass and both were
  real gaps in the specs rather than in the VM.

  `nodus_gate --opcodes` runs **29** checks rather than 28. The spec requirement
  is now the whole dispatch table rather than the `exceptions` category, spec
  modules are discovered by glob so a third is covered by construction, and a
  new check requires every dispatched opcode to declare a `- Category:` in §3.

  **Twenty-four corrections to `BYTECODE_REFERENCE.md §3`**, each one a test that
  went red against what the document said. The consequential ones:

  - **`DIV` and `MOD` have three branches each**, and "host float division
    behavior" described none of them: int/int is *floor* division, `bool` is
    excluded from the int path (so `4 / true` is `4.0`), and each has two
    distinct zero errors rather than a host `ZeroDivisionError`.
  - **`EQ`/`NE` are not "Python value equality semantics".** `1 == 1.0` is true
    by explicit coercion and `1 == true` is **false** — the opposite of Python.
    Records compare by identity (#545).
  - **`STORE_FIELD` creates a missing record field rather than erroring**, which
    the entry got backwards; only a *module* receiver requires the name to exist.
    It also pushes the assigned value back, so its net effect is -1, not -2.
  - **`RETURN` has three exits**, of which one was documented: deferred by a
    pending `finally` with no frame popped, coroutine completion returning
    `("return", value)` and pushing nothing, and the ordinary path.
  - **`LOAD_FIELD` accepts a module receiver**, not only a record — the same
    omission phase 2 corrected in `CALL_METHOD`, in the sibling opcode.
  - **`ADD`/`SUB`/`MUL`/`NEG` and the four ordering comparisons convert the host
    `TypeError`** into a Nodus `type` error; the entries pointed at host
    behaviour for errors that never surface.
  - `HALT` does not advance `ip`; `CALL` has five resolution paths including the
    #411 compiler prefix; `BUILD_MAP` refuses a `bool` key; conditional jumps pop
    whether or not they jump; an empty record is truthy while an empty map is not.


- **`CLAUDE.md` trimmed from 1,889 to 1,619 lines; per-repo companion detail moved
  to `docs/ecosystem/COMPANION_REPOS.md`.**

  Eleven per-companion sections were scattered across three regions of the file,
  interleaved with unrelated material, and the key-file table repeated all their
  paths a fourth time. They are one document now, reached by a pointer and a
  fourteen-row index. Every gotcha is preserved — the two `C:\codev` directories,
  the egg-info pitfall, the VS Code PAT scope, the `nodus-flow` rename rule.

  Two sections had said the same thing twice. The SemVer section carried a
  narrative per release duplicating `CHANGELOG.md`, told 5.7.0's supersession
  twice, and printed the *"X is current" vs "as of X"* paragraph verbatim in two
  places (146 → 85 lines). "Published ecosystem" repeated per-package detail that
  now lives in the new file (116 → 94).

  **Two version claims were retired rather than re-registered.** They guarded
  CLAUDE.md quoting `version.py`'s and `pyproject.toml`'s literal contents back at
  the reader — a third copy of a fact with two authorities, while the gate's own
  `version files agree` check compares those authorities directly. The
  restatement was removed instead. A claim is worth having when prose asserts
  something a reader acts on, not to guard a transcription that need not exist.

  Facts re-measured rather than carried forward: 3,132 tests collected, 138 gate
  symbols, 268 runtime blocks, `.venv` still at 5.0.0 against `src/` at 5.8.0.

- **`nodus-workflow-ai` is published, and the registers that should have seen it
  now do.**

  It moves from `UNPUBLISHED_COMPANIONS` into `COMPANIONS` in
  `check_downstream_constraints.py`, per the rule that the move happens in the
  publishing commit, and it is added to `check_publish_drift.py` so it is swept
  from now on. It was the first companion registered with a floor naming a
  version that did not exist yet; `nodus-lang` 5.8.0 made that floor satisfiable.

- **The PyPI project count was re-derived and was two short, because the list it
  is derived from was incomplete.**

  CLAUDE.md says to re-derive the count by probing every first-party name in
  `docs/ecosystem/README.md` rather than adjusting it by arithmetic. That only
  works if the list is complete, and it was missing `nodus-a2a-wire` (published
  2026-08-26) and `nodus-workflow-ai` — so the procedure returned 35 where the
  answer is 37. Both now have rows, and the file says out loud that it is the
  source for that count, since a package published without a row here is
  invisible both to the count and to anyone reading the file for what exists.

  Prose updated in five files: 36 standalone companions, 37 PyPI projects.

## [5.8.0] - 2026-08-30

### Added

- **#466: `retry.until` — retry on a predicate, not on failure.**

  ```nodus
  let r = retry.until(
      fn(previous) { return edit(source, previous) },
      fn(result) { return result["ok"] },
      {"max_attempts": 3i}
  )
  ```

  `retry.call` re-attempts when a call **errors**. A call that returns
  successfully but returns something *wrong* — a malformed edit, a
  schema-invalid payload, a plan that fails its own check — was not a retry
  trigger, and that shape existed only at the workflow altitude
  (`goal … over … { until … }`), so a bounded validated retry around one call
  meant standing up a workflow.

  **The failing result reaches the next attempt.** Give the function one
  parameter and it receives the previous result, `nil` on the first. Without
  that carrier the retry is a blind re-roll, which is the thing the pattern
  exists to avoid. A zero-argument function still works.

  Returns `{value, satisfied, attempts}` — exhaustion is a reported outcome, not
  an error. `{max_attempts, deadline_ms}` mean what `budget { max_iterations,
  deadline_ms }` means for a goal, so the two altitudes read alike, and **a bound
  always applies**: declare neither and an implicit cap of 10,000 is imposed,
  because a predicate that never holds is an unbounded loop. `budget` grew the
  same guarantee in #488.

- **#465: a documented plan-then-act handoff**, in
  `docs/guide/workflows-and-tasks.md` §9 with a runnable
  `examples/plan_then_act.nd`.

  One actor produces a plan, a second consumes it — the shape every user was
  re-deriving. **Deliberately a documented workflow rather than a
  `handoff(planner, editor, request)` stdlib function**, which was the open
  question on the issue: the value being claimed is that a handoff becomes
  inspectable state on disk and resumable through `resume_workflow` instead of
  in-process glue, and that property comes from *being a workflow*. A wrapper
  would hide it, and would fix the shape at two actors and one hop.

  It composes with `goal … over …` so the handoff re-runs until the edit
  validates, which is the second half of what the issue asked — and is only
  possible because it stayed a declaration.


- **#395: a workflow run can be cancelled — `nodus workflow cancel <graph_id>`,
  and `cancel_run(run_id)` for an embedder.**

  The run is marked `cancelled`, an **eighth run status**: terminal, and
  deliberately *not* rehydratable, since a cancelled run that comes back on the
  next sweep has un-cancelled itself. The status it was cancelled from is kept in
  the record, so "what was it doing when it was stopped" has one place to look.

  **In-process this is immediate; across processes it is cooperative.** A CLI
  cannot reach into the scheduler of whichever process owns a running run, so it
  marks the store and that process observes it at the next step boundary — a
  cancel is *eventually* effective, bounded by the duration of the step currently
  running. The command says so rather than implying otherwise.

  Cancelling a finished or unknown run reports what it found instead of raising,
  matching `cancel(task)`: the caller usually cannot know the target's state.

  **The run-status vocabulary is now named once.** It was named three times —
  `REHYDRATABLE_RUN_STATUSES` in `store.py` and `_REHYDRATABLE_STATUSES` in
  `runner.py` were independent definitions of one equal set, with the members
  listed again as `_KNOWN_RUN_STATUSES`. Adding a status is exactly when that
  costs something. `models.py` owns it; the others import it.

  **Cancelling a run does both halves**: it stops dispatching new steps *and*
  unwinds the ones already in flight, through the same `cancel` verb, so a step
  holding a lock still runs its `finally`. Stopping dispatch alone would let a
  step blocked on a slow agent call run to completion, which is exactly what
  someone cancelling a run is trying to stop.

  The graph asks via a predicate the runner **injects** rather than imports --
  `task_graph` importing the workflow runner at module scope would reinstate the
  circular import #103 fixed. A bare `run_graph` gets no predicate and is
  unaffected: a run no store knows about cannot be cancelled through one.

- **#395 / #157: `cancel(t)` and `wait(t)` — a task can be stopped, and its
  outcome can be asked for.**

  `spawn(c)` now returns the coroutine it was given instead of `nil`. That return
  was the whole mechanical cause of #157: the value channel a program needs
  already existed on the coroutine (`last_result`) and was simply unreachable, so
  libraries reached for a channel to work around a discarded handle.

  The handle is the coroutine, not a new record type. A record would be a
  *value*, so a `state` field on it would freeze at spawn time.

  ```nodus
  let t = spawn(coroutine(fn() { return 77i }))
  let v = wait(t)        // drive until it settles, return its value
  cancel(t)              // stop it, running its `finally` blocks
  ```

  **`wait` has two contexts.** Inside a coroutine it suspends, like `recv`. At
  top level it drives the scheduler until the task settles — a *bounded* drive,
  not an isolated one: it still runs other coroutines, because a task can depend
  on its siblings, but it returns when the task settles rather than when the
  whole queue empties. That is what lets a library hand back a handle instead of
  calling `run_loop()` and running its caller's unrelated work to completion.

  **A waited failure is raised into the waiter, and reported once** — not also to
  stderr and `run_loop()`'s error list. An *unwaited* failure is byte-identical
  to before. This is not a new error-propagation path: `resume(c)` has always
  raised a task's failure into the resumer, and having `wait` collect instead
  would be one question answered in two voices.

  **`cancel` reuses #502's unwind unchanged** — pending `finally` blocks run,
  `catch` blocks are refused so a task cannot swallow its own cancellation, and
  the whole thing is bounded by the same step budget. It returns whether it
  actually stopped something; cancelling a finished or never-spawned task is a
  no-op, not an error, because the caller usually cannot know.

  Every reason a coroutine can be parked is now named in one place
  (`BLOCKED_REASONS`), with a test that reads `src/` and fails when a literal
  appears outside the set. That is not cosmetic: cancelling a *parked* task means
  unparking it, and an unpark that handles five of six reasons is a cancel that
  hangs on the sixth.

  **The verb is `wait`, not `join` as the design record first said.** `join`
  collides with `std:strings.join` and `std:path.join`, and a builtin silently
  shadows an explicitly imported name — filed separately as issue 680, since it
  makes *any* new builtin a potential breaking change.

### Changed

- **#680: a named import of a builtin name is refused instead of silently
  ignored.**

  ```nodus
  import { sleep } from "./mod.nd"
  sleep(1i, 2i)
  ```

  `_op_call` resolves builtins **before** locals and globals, so the binding that
  import created was never reached. The program then failed somewhere else
  entirely — `sleep expected 1 args, got 2`, naming neither the import nor the
  shadowing. **Adding any builtin was therefore a silent breaking change** for
  programs importing a matching name; it was found when a `join` builtin
  collided with `std:strings.join`.

  **Refused rather than reordered, deliberately.** `register_function` refuses to
  override a builtin so a host can rely on a builtin name meaning the builtin —
  a security boundary, since a guest that could redefine a guarded name would
  walk past the guard. Letting an import take the name is the same hole through
  a second door.

  This cannot break a working program: the import already did nothing. The
  message names the collision and the namespace form that does work
  (`import "std:async" as async` → `async.sleep(...)`), which matters because
  **thirteen stdlib functions share a builtin name** and every one of them is
  reached that way. `nodus check` reports it too, so it is visible before
  running.


- **`resume(c)` raises a coroutine's failure into the resumer — documented at
  last, and it decides a design question.**

  It has always done this, catchably, including for a failure after a `yield`,
  with the full err record (`kind = "thrown"`, `origin = "user"`). It was
  documented nowhere — not `LANGUAGE_SPEC.md`, not
  `FAILURE_AND_DEGRADATION_MODEL.md`, not the guide.

  Long enough that the task-handle decision was nearly taken on the belief that
  no such path existed: `06-task-handle.md` §D6 stated `join` raising would be
  *"the first error-propagation path in Nodus"*. It would not be. §D6 is
  corrected — the outcome stands, the argument changes from a fresh commitment to
  consistency with `resume`, which is the stronger reason. `resume(c)` and
  `join(c)` ask one question — drive this task, give me its outcome — and one
  raising while the other collected would be that question answered in two
  voices.

  `FAILURE_AND_DEGRADATION_MODEL.md` §9.1a now puts the three answers in one
  place: `resume` raises, `spawn` + `run_loop` collects, `run_workflow` returns
  the failure in its result map. The distinction is not arbitrary — `resume` is a
  call, so its failure returns to the caller; `spawn` is a hand-off, and there is
  nobody to return to.


- **#671: a function assigning to a module-top-level `let` now updates it. It used
  to silently write a frame-local.**

  A behaviour change, and named as one rather than filed under fixes: a program
  that relied on the old silence will now see its globals actually mutate. That
  is the point — nothing can have depended on a write disappearing — but it is a
  change in what running code does.

  ```nodus
  let g = 7i
  fn setit() { g = 99i }
  setit()
  // g was 7. It is 99.
  ```

  There was no error and no warning. When the right-hand side also read the
  variable, the fresh uninitialised local surfaced as `Cannot add nil and int` —
  a type error naming arithmetic rather than scoping, which is why it was
  diagnosed as everything except what it was.

  **Two sites answered "where does this name live" and disagreed**, and neither
  fix alone is sufficient — which is why the bug looked unfixable from either
  end. `SymbolTable._resolve_upvalue_in` returned `None` whenever there was no
  enclosing *function* scope, so a module-level `let` was invisible from a
  top-level function and `Assign` allocated a frame slot instead. And
  `VM.store_name` wrote into the current frame whenever one existed, while
  `load_name` walked on to `module_globals` — so reads were correct throughout,
  which is how this survived every behavioural test ever written.

  The rule is named once now (`VM.binding_namespace`) and both paths consult it.
  `tests/test_name_resolution_agreement.py` pins the behaviour, the negative
  shadowing cases (a `catch` variable, a parameter, a loop variable and a
  function-local `let` must all still shadow a same-named global), and the
  source-level property — each site verified to turn the suite red on its own.

  Unaffected, and worth stating because DESIGN-006 (#156) claimed otherwise for
  years: **function-scoped upvalue mutation always worked**. Escaping closures,
  two closures sharing one captured variable, nesting, `+=`, and mutation from a
  spawned coroutine are all covered as controls. The map-with-quoted-keys
  workaround is no longer needed for module scope either.

- **The agent skill's first "non-negotiable rule" was wrong, and sent readers to an
  unnecessary workaround.**

  `skills/nodus.skill` — the file `nodus docs` points users at — said *"`let` in
  closures is read-only — use a map"*. Upvalue mutation works: an escaping counter
  closure, two closures sharing one captured variable, two-level nesting, `+=`, and
  mutation from inside a spawned coroutine were all verified working against 5.7.1.

  What is actually broken is one scope narrower: a `let` at **module top level**
  assigned from inside any function or closure silently writes a frame-local and
  leaves the top-level value unchanged. Newly filed as issue 671, with both root-cause
  sites. The map-with-quoted-keys pattern is still correct for module-scope shared
  state, and unnecessary for anything declared inside a function.

  Corrected in `skills/nodus.skill` (five places), `skills/nodus/references/idioms.md`,
  `skills/project-AGENTS.md`, `skills/project-CLAUDE.md` and `CLAUDE.md`. The old
  DESIGN-006 issue, whose reproduction was the still-broken top-level case but whose
  title generalised it, is closed as superseded.

- **The concurrency docs now state the worker-pool model plainly, and one of them
  was describing behaviour the runtime does not have.**

  `FAILURE_AND_DEGRADATION_MODEL.md §9.1` said an unhandled exception in a
  spawned coroutine "is recorded on the coroutine object" and that "the spawning
  code receives the error when it resumes or waits on the coroutine". Neither is
  true, and the second implies a parent/child await relationship that does not
  exist — `spawn` returns `nil`, so there is no handle to wait on, and resuming a
  `finished` coroutine is itself a runtime error.

  What actually happens, measured: the trace goes to stderr, the error goes to
  the scheduler's list, `coroutine_status()` reports plain `finished`,
  **`run_loop()`'s return value is the only way a program can observe it**, and
  the run still exits `0`. A script that ignores that return value cannot tell a
  clean run from one where every spawned coroutine died. The spec had never
  documented the return value at all.

  A new `§9.0` states the model normatively — a spawned coroutine outlives its
  scope, a failure does not stop its siblings, and there is nothing to wait on or
  cancel — and points at the workflow DSL, which is where "first failure stops
  the rest" actually lives (`allow_failure`, `step … each`). `LANGUAGE_SPEC.md`
  and `standard-library.md` carry the same statement, the latter with a runnable
  example. A new `§9.4` documents the timeout unwind as the one cancellation
  path, with the un-preemptable-host-handler caveat.

  This is the documentation half of issue 395, whose design record is
  `docs/design/v5/04-cancellation.md`; the runtime is unchanged.

- **`LANGUAGE_SPEC.md` no longer calls `std:async`'s `worker_pool` and `pipeline`
  non-functional.** They were, through v4.1.1, and were fixed on 2026-08-15 —
  three releases before this correction. `standard-library.md` had it in the past
  tense, so the two documents contradicted each other and the spec was the wrong
  one. Both were verified working by running them.

### Fixes

- **#679: a runtime-built graph can name its steps, and its per-step results
  stop being silently dropped.**

  ```nodus
  let a = task(fn() { return 1i }, {"name": "fetch",   "deps": []})
  let b = task(fn() { return 2i }, {"name": "analyze", "deps": [a]})
  run_graph(graph([a, b]))["steps"]     // {"fetch": 1, "analyze": 2}
  ```

  Before, `steps` came back **empty** for any generated graph — the results were
  computed and then discarded — and every step was `task_N`, so a planner's
  output was a second-class graph next to a declared `workflow`.

  **Two halves, and fixing one would have looked complete.** `TaskNode.step_name`
  already existed and `task()` could not reach it; separately, the result map is
  keyed off graph metadata only the workflow-DSL lowering populated. Adding the
  option without filling that metadata would have given named steps and an empty
  `steps` map, so the regression tests assert both.

  `plan_graph` now shows names too, through the same relabelling `plan_workflow`
  already used — the same DAG read differently depending on how it was built.

  Two decisions worth knowing: an **unnamed** task gets no entry rather than a
  synthetic `task_N` key (a name is either meaningful or absent, and `task_N` is
  an unstable VM-counter id), and two tasks in one graph sharing a name is
  **refused at construction**, since one result would silently overwrite the
  other. Unnamed graphs behave exactly as before.


- **#664: an undefined name the program declared `extern` now says so.**

  `nodus run` cannot register host functions, so a declared extern reaches its
  call site undefined and the message was the pre-#489 one:
  `Undefined function: notify`. A user who had just written `extern notify(...)`
  was told nothing connecting the two. It now names the declaration and says
  what registers it, at both undefined-name sites — the call and the value
  position.

  The CLI still does not pre-flight the way `NodusRuntime` does, and that is the
  decision rather than the defect: pre-flighting would refuse every
  extern-declaring program from the CLI, which is the workflow the feature
  exists for. `nodus check` still passes such a file. Both are documented in
  `OPERATOR_OR_EMBEDDER_RUNBOOK.md` now, which is what #664 asked for.

  The declared names travel in the module's cached metadata, not derived from
  the AST at the error site — a cached module has no AST, so the hint would
  otherwise appear on a script's first run and vanish on every run after.

### Tooling

- **The 5.4.0 stale-prose probe cried wolf on a true sentence, and its
  self-check could not have caught it.**

  The pattern was written out **twice** — once in the probe, once in the
  self-check that exists to hold the probe honest — so the self-check validated
  a *copy*. Tightening either one would have left the other unchanged and green.
  One constant now, read by both.

  What it fired on: `| 5.4.0 | `nodus graph` no longer executes the file it
  inspects (#400) |`, a correct historical row in CLAUDE.md's "what stopped
  working" table, added after 5.7.1's Gate 10b had already run clean. A regex
  steps straight over the negation — the same blindness that makes GitHub close
  an issue on "Filed, not fixed: #N". Fixed with a negation guard rather than an
  exemption for that file, since the table gains a row every release, and both
  the stale and the true forms are now pinned in the self-check.

- **#412 phase 3: stack discipline — does the runtime agree with what the
  compiler assumed?**

  Statically, over every stdlib module: every jump target lands inside the code,
  none survived unpatched, every function body opens with `FRAME_SIZE`, and no
  slot or frame operand is negative. That last is the case the runtime does not
  catch — a read past the end raises `IndexError`, but a **negative index
  silently wraps** to the far end of the frame and returns another variable's
  value.

  Frame sizing is checked **at run time**, and the reason is a finding rather
  than a convenience. Attributing each slot access to the nearest preceding
  `FRAME_SIZE` does not work: a nested closure's body is emitted inside its
  parent's code at a higher address, so instructions after the closure get
  credited to it — twelve false violations in `async.nd` alone. A compiled
  function has no recorded end, so there is no sound span to attribute against.
  At run time the frame doing the access is the frame that was sized.

  Both halves are shown to detect something: the static checkers run against
  synthetic broken input, and the runtime check was verified by under-sizing
  every frame by one slot, which turns all three corpus tests red.

  Phases 1–3 of #412 are complete.


- **#179: `nodus_gate --invariants` — the invariant-to-test ledger is checked
  rather than asserted.**

  `EXECUTION_INVARIANTS.md` documents 29 runtime invariants. Which test checked
  which was recorded **in prose, in two different places** — sometimes inline
  under the invariant, sometimes in §8's coverage bullets — and maintained by
  hand. So a renamed test left the document pointing at a file that no longer
  existed, and a new invariant could arrive with nothing covering it, with no CI
  signal for either. The same failure mode the opcode inventory had before #366.

  `tools/invariant_coverage.json` is the ledger, one entry per invariant. Four
  things fail the gate: an invariant documented with no entry, an entry naming an
  invariant the document no longer has, a named test file that does not exist,
  and an entry with no tests and no stated reason. Citation drift — the document
  naming a test the ledger has not learned — is advisory.

  **The phase cannot verify that an invariant holds**; the tests do that. It
  verifies the mapping, which is the only part a gate can own.

  Two things the ledger made visible. **Six of the twenty-nine invariants name a
  covering test** — §8 opened by claiming *"Most of these invariants have direct
  test coverage"*, which the document that made the claim did not support. And
  the remaining 23 are recorded as `unrecorded` rather than `uncovered`: the
  behaviour may well be tested, but nothing ties a test to the invariant, which
  is the gap the issue is about. Inventing a mapping would have been worse than
  recording the gap.


- **#412 phase 2: the ten control-flow and frame opcodes have a semantic spec,
  and `nodus_gate --opcodes` checks that they still do.**

  The gate verified the opcode *inventory* and `test_bytecode_golden.py` verifies
  *emission*; between them nothing verified that an opcode does what it is
  documented to do, which is why the gate was green through all three of the v5
  cycle's exception-unwind bugs. `tests/test_opcode_semantics.py` builds a VM
  state by hand, executes one instruction, and asserts the result — the pre-state
  is constructed rather than arrived at, because a program that happens to reach
  an opcode passes as long as the *program's* output is right.

  Verified by mutation: fourteen deliberate defects applied to `vm.py`, all
  fourteen killed, none survived.

  Four handler/reference disagreements found and corrected in
  `BYTECODE_REFERENCE.md §3` — `FINALLY_END` documented one of its three exits,
  `CALL_METHOD` omitted that a module is a valid receiver, `THROW`'s `err.*`
  fields describe the record a `catch` receives rather than the exception it
  raises, and `CALL_VALUE` transfers control rather than pushing a result.

  The gate's new check is coverage, not semantics: every opcode in the
  reference's `exceptions` category must be specified, and every specified
  opcode must still be dispatched. The category is read from the document, so a
  fifth unwind opcode is covered by construction.


- **#655: `test_workflow_store_isolation` no longer counts an in-flight atomic
  write as a leaked run record.**

  It failed intermittently on CI naming a `g_….json.<hex>.tmp` — the temp half
  of a write-then-rename, which exists only *during* a write — and reported it
  as "the run wrote into the repo despite the override". The run under test had
  written exactly where it was told; something else in the process was mid-write
  while the directory was snapshotted. The snapshot ignores `*.tmp` now, so the
  message is true when it fires, and the test stops the default runner's sweep
  daemon first, so a thread bound to a repo-root runner from an earlier test is
  not writing there at all.

- **The claim-discovery sweep now recognises the bare phrase "X is current".**
  Its marker list had `current version` and `current stable` but not `is current`
  -- which is the exact phrasing CLAUDE.md names as the one that goes stale
  ("*'X is current' goes stale, 'as of X' does not*"). Adding it immediately
  found two unregistered lines, one of them pre-existing.

- **A version claim that names a *path* is now checked for that path existing.**
  Claim entries in `tools/version_claims.json` may declare `points_at`, and
  `nodus_gate --versions` fails when the document a claim sends a reader to is
  not there.

  Found at the 5.7.1 cut. The eval-record claim went red for naming the previous
  cycle, and the obvious one-line fix -- edit the version in the string -- would
  have passed the gate while pointing at a `CREATOR_VALIDATION.md` that had
  never been written: 5.7.1's directory held two of its three release documents.
  The number agreed; the file did not exist.

  The effect is that a release cannot satisfy the gate without writing its
  Gate 10 record, which CLAUDE.md required in prose and nothing enforced.

## [5.7.1] - 2026-08-29

### Fixes

- **#662: a step body's dependencies were unbound in the analyzer, so reading one
  was a false `Undefined variable` — and in 5.7.0 `nodus check` rejected it.**

  `after a` binds `a` to a's return value, `each p in d` binds `p` to the item,
  and `compensates a` binds the compensated step's result. All three run
  correctly; the analyzer pushed a scope for the step body and bound none of
  them.

  Two consequences. The **pre-existing** one is false `Undefined variable`
  squiggles in any editor using `nodus lsp` — confirmed against published
  **5.6.0**, so it long predates the release that surfaced it. The **5.7.0**
  one is that #489 wired `nodus check` to this analyzer for files declaring an
  `extern`, turning that false positive into a rejection of correct programs:
  a file with any `extern` could not read *any* step dependency by name.

  Found by Stage 5 of the 5.7.0 release — installing the published wheel in a
  fresh venv and running it as a new user would, on a program using both new
  features together. **Neither feature is broken alone**; nothing covered the
  pair, because the compensation tests declared no `extern` and the extern tests
  used no compensation.

  The fix binds the step's `deps` in the analyzer's step scope, substituting
  `each_var` for `each_source` as the lowering does. Two properties are pinned
  against binding too much: a genuine typo is still reported, and `each p in d`
  binds `p` and not `d`.

  **5.7.0 is superseded.** It is on PyPI and immutable; its GitHub release was
  deliberately never created, so that one superseded artifact stands rather than
  two published records disagreeing. Both are cut at 5.7.1.

## [5.7.0] - 2026-08-29

### Added

- **#577: `compensates` — a declared undo path for work that already succeeded.**

  ```
  workflow saga {
      step reserve { return "res-1" }
      step charge after reserve { return "ch-1" }
      step ship after charge { throw "carrier down" }

      step release compensates reserve { cancel(reserve) }
      step refund  compensates charge  { refund_card(charge) }
  }
  ```

  When the run ends failed, each completed step's handler runs in **reverse
  completion order** and reports under a new `compensation` key — a list in
  execution order, since the ordering is the semantics.

  The declaration is on the **handler**, not the forward step, so it reads
  locally as what it is and the pair is named once. The compensated step's value
  binds by the rule `after` already uses, so `refund` reads `charge` to get
  `"ch-1"`. A handler is **excluded from the forward graph** — it never appears
  in `steps`, `statuses` or `failed`, which keeps `TASK_STATUSES` closed.

  **Reverse completion order comes from a recorded counter, not the clock.**
  `TaskNode` gains `completion_seq`, assigned where completion is already
  serialized. `finished_at` is `time.monotonic()`, which ticks at ~15.6 ms — a
  strict causal chain stamps `265, 265, 281, 297, 297`, two ties in a sequence
  with no ambiguity, and sorting by it would refund before uncharging.

  Sub-behaviours, each pinned: a **tolerated** failure does not unwind
  (`allow_failure` completes the run); a **failing handler** is recorded and does
  not cascade or change the verdict; a **compensated run is terminal** and a
  resume is refused naming that, because a resume re-executes (#494) and would
  re-run steps against a remote already refunded.

  Refused at declaration: `after`, `each` or `when` on a handler, and a step
  compensating itself.

  **`nodus-vscode` needs republishing** — `compensates` is a new keyword, as is
  `extern` (#489). One republish covers both.

- **#472: `workflow_wait` can declare the shape of the payload a resume must
  deliver.**

  ```
  step approve {
      return workflow_wait("approval", {schema: {approved: "bool", note: "string"}})
  }
  ```

  A resume whose payload does not match is refused **at the resume call**, the
  way a mismatched `event_type` already was — so the failure lands on the caller
  that sent the wrong thing rather than inside the step that trusted it:

  ```
  {"ok": false, "error": "Wait payload does not match the declared schema:
   argument 'approved' must be a boolean. 'approval' declares {approved, note}."}
  ```

  **Argument 2 now type-dispatches**: a **string** is `correlation_key`, exactly
  as before; a **map** is an options map carrying `correlation_key`, `payload`,
  `deadline_ms` and `schema`. All four positions were already named, so there was
  no free slot — and this caps positional growth rather than adding a fifth
  argument to a signature that was one option away from unwritable. Mixing the
  two forms is refused.

  **An unspecified schema accepts anything**, so every wait written before this
  is untouched. The schema is normalised and checked at the **wait site**: an
  unknown option or an unrecognised type name fails there, not when someone
  eventually tries to resume. It uses the same validator as `std:tool` and
  `register_function` (#493), so all three typed boundaries word a failure
  identically.

- **#489: `extern` — a program can declare the host functions it requires.**

  ```
  extern delegate(who: string, task: string) -> string

  fn main() {
      print(delegate("researcher", "find it"))
  }
  ```

  Two things followed from having no such declaration, and both are closed.
  `nodus check` could not catch a typo in any program using host functions,
  because it could not tell one from a name the host would supply — the same
  `OK` for the correct program and the broken one. And a host could not verify a
  program before running it; you found out when the call failed, partway through
  a run that had already had effects.

  Now: a file that declares **any** `extern` gets strict name resolution, so an
  undeclared unknown name is reported as the typo it is. And `NodusRuntime`
  refuses **before executing anything** when a program declares a host function
  the runtime has not registered, naming it.

  **Strictness is per file, so nothing already written changes.** A program with
  no `extern` behaves exactly as before — an unknown free name still passes,
  because rejecting it would reject every embedded program. That permissiveness
  stays pinned by test as decided behaviour.

  `extern` is **contextual**, so it remains usable as an identifier. An unknown
  type name in a declaration is an **error** rather than #609's staged warning:
  the surface is new, so nothing can already depend on a misspelling being
  ignored. The declaration is also indexed by the LSP, so hover,
  go-to-definition and completion now work for names the host supplies.

  **`nodus-vscode` needs republishing** — `extern` is a new keyword, and
  `nodus_gate --consumers` reports the extension stale until it ships a grammar
  that highlights it. The grammar change is made; the publish is not.

- **#493: `register_function` takes a schema, so a host function has a real
  contract.** A tool declared in Nodus had its arguments and return shape
  checked; a function registered from the host had **arity and nothing else** —
  the weaker contract on the more dangerous surface, since a host function runs
  Python outside the VM and the sandbox. The reported case succeeded with a
  plausible-looking result: `write_file(42, {"not": "a string"})` returned
  `"wrote 42 (1 bytes)"`, because `len()` of the map is 1.

  ```python
  runtime.register_function(
      "host_write", write_file, arity=2,
      schema={"path": "string", "contents": "string"},
      returns_schema={"bytes": "int"},
      requires="fs.write",
  )
  ```

  The schema is an **ordered** map of parameter name to Nodus type, applied
  positionally — a host function takes positional arguments, where a `std:tool`
  handler receives one args map. It must name exactly `arity` parameters, and a
  variadic registration with a schema is refused rather than partly covered: a
  positional contract that covered only some arguments would be worse than none.
  A misspelled type fails at registration rather than on the first call, the way
  `requires=` already does.

  **Additive** — a registration without a schema behaves exactly as before.

  Enforced at `_invoke_host_function`, the same chokepoint `requires=` uses, and
  it **raises** rather than returning an err record: a tool reports through an
  envelope its Nodus caller is holding, whereas the defect here is precisely that
  a bad value proceeded. A schema is a type contract, not a sandbox — it
  constrains what reaches the function, not what the function then does.

### Changed

- **#642: a pass that ended `failed` no longer satisfies a goal's `until`.**
  `until` is evaluated against the checkpoints a pass recorded, and a checkpoint
  recorded *before* a `throw` still counted — so a goal stopped and reported
  `goal_satisfied: true` on a run that ended `failed`.

  That was an artefact rather than a policy. The goal loop **already retries a
  failed pass**: a workflow that throws on pass 1 and succeeds on pass 2 reports
  satisfied at iteration 2. So a goal stopped only because the `checkpoint`
  happened to sit before the `throw` — swap those two lines and the identical
  workflow keeps iterating. Termination that depends on statement order inside a
  failing step is not a contract anyone chose.

  **This is a behaviour change.** A goal that stopped satisfied on a failing pass
  now keeps iterating and, if every pass fails, ends with the existing
  `budget_exhausted` err record (`goal 'reach' exhausted its budget (after 3
  iteration(s)) without satisfying its condition`) rather than a success-shaped
  result map. That is consistent with the invariant already stated at that
  branch: a goal that ran out of budget has not met its objective and must never
  return a success-shaped result.

  A **tolerated** failure (`allow_failure`) is unaffected and needs no special
  case — it means the run *completes*, so `failed` is empty and such a pass can
  still satisfy.

  Retrying a failed pass is unchanged, and is pinned: *"a failed pass does not
  satisfy"* is **not** *"a failed pass ends the goal"*, and the obvious
  implementation of the second passes the bug cases while breaking the first.

- **#174: the default workflow runner honours `NODUS_WORKFLOW_STORE_BACKEND`.**
  `get_default_workflow_runner()` hardcoded `LocalWorkflowStore` — the JSON store
  that is explicitly not crash-safe — so an embedder calling `run_workflow()`
  could only get a durable store by calling `configure_default_workflow_runner()`
  at startup. Meanwhile `nodus serve` had honoured
  `NODUS_WORKFLOW_STORE_BACKEND` and `NODUS_WORKFLOW_STORE_PATH` all along: one
  question, two answers, and the half every embedder reaches was the one that
  could not be configured.

  Both halves read the same two variables now, through one pair of readers.
  Setting `NODUS_WORKFLOW_STORE_BACKEND=sqlite` gives a WAL-backed, crash-safe
  store with no code change. An unknown backend name is **refused** rather than
  falling back, so a misspelling cannot quietly cost the durability that was
  asked for.

  **The default is unchanged and stays `local` in 5.x.** Flipping it is a 6.0.0
  change, and not merely because the file location moves: runs already recorded
  in the JSON store are invisible to a SQLite one, so an in-flight `waiting` run
  would silently become unresumable. `nodus workflow migrate-state` migrates
  graph *snapshots*, not store backends, so the flip needs a migration that does
  not exist yet. The same caution applies to switching by hand — switch when
  nothing is in flight, or drain first.

### Tooling

- **An opcode execution census, and one opcode nothing runs.** Phase 1 of the
  opcode semantic audit (issue 412, which stays open for phases 2–3).
  `nodus_gate --opcodes` verifies the *inventory*; nothing measured whether any
  opcode is ever executed. `tools/opcode_census.py` wraps every dispatch entry,
  runs the suite, and reports executions per opcode — executions, not
  appearances in compiled code, because an opcode that is emitted and never
  reached is the case worth finding.

  Baseline: **49 declared, 48 executed, 895,076 executions** across a green
  2,898-test suite. Sixteen opcodes run fewer than 100 times, and `POP_TRY` (18)
  and `FINALLY_END` (60) are the ones to look at first — those two plus
  `SETUP_TRY` are the exception-unwind path where #361, #370 and #371 all lived.

  **`BUILD_MODULE` is executed zero times, and is not emitted either.** Its one
  emit site is the compiler's `ModuleAlias` case, and `ModuleAlias` is built only
  by `tooling/loader.py`, which `runtime/module_loader.py` superseded. Checked
  rather than inferred: an aliased `std:` import, an aliased local-file import,
  `run_source` and `run_file` all execute it zero times, and it does not appear
  in the disassembly of an aliased import at all. `BYTECODE_REFERENCE.md` said
  "Emitted by compiler: yes" and now records the measurement. The opcode stays —
  the set is frozen and removing one is a bytecode-format change.

  Phases 2 and 3 (per-opcode semantic specs, stack-discipline verification) are
  untouched; the census is the risk register they start from.

- **#536: the shell-completion scripts are executed, not just inspected.** Of
  the four shells `nodus completion` emits, only bash was exercised in the
  suite. PowerShell had been checked **by hand** during #534 and written down
  nowhere, so it did not survive that session; zsh and fish had structural and
  quoting assertions only, which cannot tell whether a script loads. A `compdef`
  arity error or a bad `__fish_*` predicate would have shipped green.

  Now: PowerShell is parsed with the parser API and driven through
  `TabExpansion2` (the entry point a Tab press uses); fish is loaded and driven
  through `complete -C`; zsh is syntax-checked and loaded under a real
  `compinit`, proving it defines `_nodus`. CI installs zsh and fish so those
  classes actually run — each is guarded on its shell being present, so without
  the install they would skip in silence, which is the failure mode #536 is
  about. The structural assertions are kept: they are what runs on a machine
  with no shells, and they cover all four at once.

  One gap remains, deliberately: **zsh is not driven through a real completion.**
  It has no non-interactive entry point comparable to `complete -C`, and doing it
  properly needs a `zpty` harness. The coverage table in the test module says so
  rather than implying four equally verified shells.

- **The coverage job stopped skipping the scheduler-fairness tests.** They were
  deselected because they were flaky; #631 fixed that, so the deselection was
  hiding the tests it was added for.

- **#631: the scheduler-fairness tests measured the machine, not fairness.**
  Both tests in `tests/test_scheduler_fairness.py` ran under the default 200 ms
  `EXECUTION_TIMEOUT_MS`, which is wall clock and counts time a coroutine did not
  consume — so a `while (i < 8000)` loop under CPU contention was killed
  (`{'kind': 'sandbox', 'message': 'Execution timed out'}`) before the ordering
  assertion was ever reached. Measured in one load window: **3 of 5 runs red
  before, 5 of 5 green after.**

  The harness now sets its own generous deadline, in a single helper so a test
  added later cannot forget it, and it reports a deadline kill as itself rather
  than as a confusing ordering failure. The deadline is raised rather than the
  loop shortened: fewer iterations would make the interleaving these tests exist
  to observe less likely to happen at all.

  Test-only. **`EXECUTION_TIMEOUT_MS` is unchanged** — it is a deliberate
  production default, and `nodus run --time-limit` is what raises it.

### Fixes

- **#656: `nodus fmt` rewrote a mapped step's `each` clause as `after`, silently
  changing what the program does.** `each` shipped in 5.6.0 (#480); the formatter
  was never taught it, and the parser adds `each_source` to `deps` so the
  dependency cannot disagree with the `in` clause — so a mapped step printed as
  `after SRC` with the loop variable dropped. The result still parsed and still
  ran:

  ```
  original    ok=True   {"discover": [1, 2], "render": [10, 20]}
  after fmt   ok=True   {"discover": [1, 2]}
  ```

  Both report success; the mapped step simply disappears from the results. CI
  runs `fmt --check` over every `.nd` file, so any committed workflow using
  `each` was one format away from this.

- **#657: `nodus fmt` crashed on a single-dimension goal budget, and silently
  dropped `limits`.** #488 made `max_iterations` and `deadline_ms` individually
  optional and added `limits`; the formatter still printed both unconditionally
  and never read `limits`. `budget { max_iterations: 3i }` raised
  `Unknown expr node: None`, and a goal bounded by host meters was reformatted
  into one without that bound — the silent half, and the reason this is not
  merely a crash fix.

- **The formatter is now checked field by field, not node by node.**
  `test_formatter_completeness.py` fails when a node *type* has no formatter
  case, which is why both bugs above were invisible: `WorkflowStep` and
  `GoalPursuit` were "handled", and the new *fields* were not. The new
  round-trip property test parses a corpus, formats it, re-parses, and compares
  the ASTs structurally — so a field the formatter does not render fails the
  suite instead of corrupting a file. It found #657 on its first run.

- **#629: `source_drift` was blind to a resume driven from a different file.**
  The check compared the recorded source against the file at the *recorded
  path*, so it only ever noticed an edit to the file that created the run. A
  resume driven from another file that has its own copy of the flow replayed the
  recorded source, stale, and reported `source_drift: false` — no warning, no
  key on the result. The signal depended on which file the caller happened to be
  sitting in rather than on anything about the run.

  Both referents are checked now, and the second one is compared **at the flow,
  not the file**. That distinction is load-bearing: a resume driver necessarily
  differs from the recorded program somewhere, because it holds the
  `resume_workflow(...)` call the original did not — so a file-level comparison
  would warn every time someone copied the workflow verbatim into their driver,
  while the message claims specifically that the flow differs. Both
  declarations are rendered through the formatter, so the claim is true.

  The `workflow_source_drift` event gains a `referent` field
  (`"recorded_path"` or `"resuming_module"`), so a consumer can tell "the file
  was edited" from "you are resuming with a different program". What executes is
  unchanged — replaying the recorded source is deliberate (#470) and only the
  warning's blind spot was at issue.

### Docs

- **#494: the resume determinism boundary is stated, and one invariant that got
  it wrong is corrected.** A resume re-executes; nothing records what the
  original execution observed, so any fresh read — the clock, randomness, the
  environment, a file, an HTTP response — may come back different. Checkpointed
  `state` is restored faithfully and is the whole of what holds. Measured:

  ```
  fresh now      = 1788019818831
  state started_at = 1788019818831
  fresh now      = 1788019818896     <- replay
  state started_at = 1788019818831
  ```

  The step's **return value is the replay's reading**, so a caller reading
  `steps[...]` after a resume gets the second one.

  New `I-WFLOW-07` states the boundary; the guide's *Checkpoints* section gives
  the supported answer (write it into `state` before the checkpoint) with a run
  example. There is deliberately no replay-safe clock and no divergence
  detection — both remain open on #494, which records the position rather than a
  mechanism.

  **`I-WFLOW-06` was wrong and is corrected.** It claimed completed steps are
  never re-executed across a resume, naming *both* `resume_workflow(id)` and
  `resume_workflow(id, "label")`. True of the plain form only. A label is a
  re-entry point (#486), so its step runs again from the top **and every step
  downstream of it runs again too**, whatever their saved status — measured on
  three completed steps with the checkpoint in the middle. The labelled form is
  the one a debugging loop reaches for, so the invariant was misleading exactly
  where it mattered.

- **The production checklist had the capability defaults backwards.** The
  Operator / Embedder Runbook §6 told operators to set `allow_subprocess=False`,
  `allow_network=False` and `allow_env=False`, each annotated *"(default is
  `True`)"*. All three have defaulted to **`False`** since v5.0.0, so the advice
  described the pre-5.0.0 runtime and implied a bare `NodusRuntime()` could shell
  out, open sockets and read the process environment. It cannot. The item now
  reads as a confirmation that nothing has granted them, and notes that the CLI is
  deliberately unaffected.

- **The runbook now says which unit of concurrent work survives a crash.** A bare
  `spawn()` coroutine lives in process memory only: an unclean exit loses it with
  no record it ever ran, while a workflow step's state is persisted as it goes and
  `rehydrate_runs()` replays it. The distinction was invisible in the API and is
  now §6.2, with the recovery call and its dependence on a durable store (§6.1).
  Closes the near-term half of #180; the coroutine checkpoint API it also asks for
  is untouched.

- **The runbook now states that `register_function()` runs host code unsandboxed.**
  A registered callable executes in the host process with everything that process
  can reach; the confinement flags bound the guest script, not the host function.
  New §6.3 records that this is deliberate — it is the seam where a host lends the
  guest one of its capabilities — names the two consequences (register only what
  you authored; a registered function *is* a capability grant), and points at
  `nodus-extension` for genuinely untrusted plugin code, which loads it in a
  subprocess. Answers #169.

## [5.6.0] - 2026-08-28

### Added

- **#480: a workflow step can map over a list.**

  ```nd
  step render each page in discover { return "rendered \(page)" }
  step index after render { return "indexed \(len(render)) pages" }
  ```

  The body runs once per item, concurrently, and `render` stays **one step**:
  `steps`, `statuses` and `failed` each name it once however many items it ran
  over, and its result is the list of item results in the producer's order.
  `index` joins the whole fan-out and receives that list as one argument.

  `in` is itself the dependency, so `after discover` is neither needed nor able
  to disagree with it. The graph does not grow: `plan_workflow` still shows one
  node, and only the **cardinality** is discovered at run time, which is what
  lets a resume rebuild the run.

  Three outcomes at the edges, deliberately distinct. An **empty** list is
  `skipped` with a result of `[]` (it ran; the answer was no items), so a join
  opts in with `on: [..., "skipped"]` like any other skipped step. A producer
  that returned **no list at all** *fails* and leaves no result, naming the
  producer. Over **1024** instances the run fails before anything runs, charged
  to the producer rather than reported against the scheduler afterwards.

  Closes **#468** as subsumed: dynamic fan-out was the thing it asked for.

  Two things the design doc (D5) anticipated that were removed rather than
  built, because testing showed neither could happen. There is **no
  cardinality-drift refusal on resume** — drift needs the producer to re-run
  *and* the mapped node to re-expand, and those are mutually exclusive. And
  there is **no second copy of the cardinality**, because a completed
  producer's result is already durable and the fan-out re-derives from it.

- **#479: a workflow step can declare its output type.**

  ```nd
  step fetch with { returns: "map" } { return {"rows": 42i} }
  ```

  Checked by `nodus check` the way a function's return type is — by setting the
  analyzer's `current_return` for the walk of the step body, so every `return`
  inside it goes through the same comparison. The body was already walked (#401);
  it simply had nothing to check its own returns against.

  Optional and static-only: a step without it is checked exactly as before, and
  nothing is enforced at run time. **An unknown type name is an error here, not a
  warning** — unlike a function annotation (#609 warns until 6.0.0), the option is
  new, so nothing can be relying on a misspelling being ignored, and a `returns:`
  that silently meant "any type at all" would be the declared-but-inert field this
  issue is about.

  **It describes the step, not the edge** — the sub-decision D2 deferred, settled
  by running it. A step declaring `returns: "int"` that is then *skipped* still
  binds `nil` in its dependent; that is the edge's behaviour and `on: ["skipped"]`
  is how a dependent opts into it. So `returns:` does not imply nullable, and
  declaring it on a step that may be skipped is not an error.

  This half needed #609: a bare type name that silently meant `any` when
  misspelled would have made the whole field inert.



- **#488: a goal can be bounded by what it spends.** `budget` gains `limits`, a
  map of **host-registered meters**, and `max_iterations`/`deadline_ms` become
  optional — at least one bound is still required.

  ```nd
  goal reach over tune {
      until reached("good_enough")
      budget { max_iterations: 5, limits: { tokens: 100000 } }
  }
  ```

  ```python
  runtime.register_meter("tokens", lambda: session.total_tokens)
  ```

  **Nodus does not know what a token is and deliberately never will.** There is
  no model invocation anywhere in the core, and that absence is load-bearing — it
  is what forces every semantic decision across a typed boundary to a host
  handler. So a `max_cost_usd` that Nodus enforced by counting tokens was never
  available, and a *named* cost dimension would bake in a unit it cannot define.
  The host counts; the goal declares a ceiling; the runtime compares two numbers.

  **The outer vocabulary stays closed and parse-checkable**, which is the property
  this surface already had and the issue explicitly praises — an unknown budget
  key is still refused at parse time with an accurate message. Only the
  *contents* of `limits` are open, and they are resolved against the host.

  **A declared meter with no accountant is an error**, refused before the first
  iteration so nothing is spent — the rule `CapabilityDecision` already applies
  to `ask` with no approval channel. A reader that raises counts as a breach: a
  host whose accountant is broken has lost the ability to bound the loop.

  Also new: an **implicit cap of 10,000 iterations** when no iteration or
  deadline bound is declared. Making both optional meant `limits` could be the
  only bound, and a meter is only a bound while it *moves* — a stuck counter
  would loop forever, which is exactly what `budget` exists to prevent. Found by
  mutation testing, which hung. It is reported distinctly, naming what to check.



- **#481: workflows and goals take parameters.**

  ```nd
  workflow build(mode) {
      step compile { return "compiling in \(mode)" }
  }

  run_workflow(build, {mode: "lite"})
  ```

  Each parameter is in scope in every step body. Both `{mode: "x"}` (a record)
  and `{"mode": "x"}` (a map) bind; a record is normalised before it reaches run
  metadata, since a `Record` is not JSON serializable.

  **Bound at the call, not by calling the flow value.** The issue sketches
  `run_workflow(build("lite"))`; the flow value is an ordinary map whose shape
  #394 has just finished pinning, so that would be new syntax on it. D4 in
  `docs/design/workflow-dsl/00-cluster-decisions.md` has the reasoning.

  **The argument is part of the run, which is the point.** It is persisted into
  run metadata beside `workflow_topology`, and a resume reads it back rather than
  re-binding it. The module-global workaround this replaces had three problems,
  and the third is why the feature exists: `state x = mode` was captured and
  restored while a bare `mode` read inside a step was re-derived on rebuild — so
  the *spelling* silently decided whether the value survived a resume, and
  nothing in the language marked which was which.

  Refused where it is written rather than left to a step reading `nil`: a missing
  argument, an unknown one, arguments to a flow that declares none, a parameter
  colliding with a step or state-cell name, a duplicate parameter, and an empty
  `()`. `plan_workflow` needs no arguments — it reports shape, not values.

  **A `goal … over …` cannot bind them** and says so, naming both the goal and
  the workflow. That form has no slot for arguments; left to the binder it
  reported "pass them to `run_workflow(tune, {…})`", naming a call the author did
  not write.

  New builtin `workflow_arg`, emitted by the lowering as a prelude `let` per
  declared parameter. Reached only through `builtin_call` (#411), so binding the
  name in guest code cannot intercept a step's own parameter reads.

- **#491: `NodusRuntime.register_agent` / `unregister_agent`.** The agent registry
  was reachable only through `nodus.services.agent_runtime.register_agent`, which
  defaults to the **process-global** registry — so an embedder who scoped a
  runtime with `agent_registry={}` and registered the obvious way got a handler
  that runtime could neither see nor call:

  ```
  scoped runtime sees : []
  calling it          : false | [{"type": "AgentError", "message": "No handler
                                  registered for agent 'picker'", ...}]
  ```

  Registered, and invisible. The methods route to whichever registry *that*
  runtime uses, so registration and scoping cannot disagree. This is a
  correctness fix, not only the ergonomic one the issue asked for — an embedder
  reaching for `register_agent` beside `register_function` got an
  `AttributeError`, but an embedder who found the module-level function got
  something worse.

### Changed

- **#479: the compiler no longer discards a declared signature.**
  `FunctionInfo` carries `param_types` and `return_type`, populated from the AST
  at its single construction site. Static-only, exactly as before — nothing here
  is enforced at run time. It is the prerequisite #479 names for both its halves,
  and what `returns:` will need.

  Also corrected: the issue suggests deriving in the frontend *"since
  `tool.register` is lowered from source anyway"*. It is not lowered —
  `stdlib/tool.nd` defines `fn register(meta) { return tool_register(meta) }`, an
  ordinary call to a builtin — so no frontend pass knows a registration is
  happening, and the signature has to survive compilation instead.

- **#479: the tool schema's type vocabulary stops being a third enumeration.**
  `_NODUS_TO_JSON_TYPE` was a private list of seven names beside `TYPE_NAMES` and
  the parser, and it had already drifted: `record` and `function` were missing, so
  neither could be named in a tool schema. `record` maps to `object`; `function`
  is named and refused with a reason (a callable does not cross a tool boundary)
  rather than reported as unknown. Pinned against `TYPE_NAMES` by test.



- **`state_contribute` and `__workflow_checkpoint` are now in `BUILTIN_NAMES`,
  and that does not make them newly reachable.** A test asserted
  `state_contribute` was absent from the set on the reading that absence made it
  non-public. It did not: the name resolved from a guest program the whole time,
  because the VM dispatches from its own table and `BUILTIN_NAMES` is not
  consulted for resolution. What kept a program from contributing to a cell with
  no policy was — and still is — the runtime guard `state contribution outside a
  workflow step`.

  Its neighbour asserted only that *some* error came back, so it passed on that
  runtime guard's message rather than on non-resolution, and would have kept
  passing if resolution had broken. Both are corrected to assert what they
  actually mean.



- **#474: the positioning clause is "for building agentic hosts".** Ledger
  decision **D1**, open since Audit 01, is decided and applied:

  > An orchestration DSL and embedded runtime for **building agentic hosts**.

  It replaces *"for hosting agentic systems"* in `pyproject.toml` — which is the
  **PyPI summary** and so is permanent at each tag — and in `llms.txt`,
  `llms-full.txt` and `README.md`. The claim it makes is the one the audit series
  converged on and six corpora support: the model loop belongs to the host, and
  the absence of a model in the core is what makes that boundary unblurrable.
  Nodus is what you build the host out of.

  **A partial sweep had already run, and that is the part worth recording.**
  Three of the four files said *"hosting agentic systems"*; `llms-full.txt` still
  said *"building agentic systems"* — the one file `nodus_gate` did not scan
  until #483. `tests/closed_issues/issue_474.py` now pins all four (plus the
  packaged `src/nodus/llms.txt`) to one string, and was confirmed red against the
  exact state the repo was found in.

- **The companion-package count was wrong in seven places.** *"32-package
  companion ecosystem"* against a verified live count of **35** — in `README.md`,
  `llms.txt` (×4), `llms-full.txt`, `getting-started.md` and `CLAUDE.md`. Same
  class as the version strings this project already refuses to carry in prose: a
  hand-maintained number nothing checked. The test now at least requires the
  prose to agree with itself.

- **`llms-full.txt` dated v5.5.0 to 2026-08-25.** It published on the 26th.


- **#609: an unrecognised type name is reported instead of silently meaning
  `any`.** `fn b(name: strng)` used to check clean — one transposed letter
  disabled checking on that parameter permanently, with no diagnostic at any
  altitude. It is a **warning** now, in `nodus check` and inline in the editor,
  and becomes an **error at 6.0.0** alongside #545 and #547. The exit code does
  not change until then.

  ```
  $ nodus check typo.nd
  typo.nd:2:12: warning: Unknown type name 'strng' — did you mean 'string'? ...
  typo.nd: OK (1 warning(s))
  ```

  Two consequences of the same hole are fixed with it. **`map` is now a type
  name**: it was absent while looking nameable, so `fn g(y: map) -> map` checked
  clean and meant `any` — and `map` is what `run_workflow`, `plan_workflow` and
  most step bodies return. **`record` and `nil` are now spellable**: both are
  keywords, so they never reached the lookup, and `record` sat in the table as an
  entry no program could use. `map` and `record` are interchangeable to the
  checker, because the analyzer infers `record` for both literal forms and a
  checker that told them apart would reject correct code.

  The validation lives in `parser.parse_type_name` — the one place that sees an
  annotation's name *and* its token — and `nodus check` and the editor
  diagnostics both read the list it produces rather than each deciding what a
  type name is. That is deliberate: those two walkers are the pair that drifted
  in #401 and #597, and `tests/closed_issues/issue_609.py` asserts they agree
  rather than checking each alone.

### Fixes

- **#480 follow-up: `each` is a named contextual keyword, and the keyword list
  is checked in both directions.** `each` shipped as a bare string literal in
  `parser.py`, so `lexer.ALL_KEYWORDS` never learned about it — which is the
  exact defect #357 fixed, reintroduced. Editor grammars, docs and
  `nodus_gate --consumers` all read that list, so the VS Code extension would
  have rendered `each` as a plain identifier and the consumer gate could not
  have noticed, because the fingerprint it compares never moved.

  Every check in `tests/test_keyword_coverage.py` ran **list → parser** (each
  word the list names must parse). Nothing ran **parser → list**, so a word the
  parser recognised but the list did not name was invisible. That direction now
  exists, and it reads `parser.py`'s source, because a behavioural test cannot
  tell a word matched from a named set from the same word matched from a
  literal.

  It immediately found two more: **`checkpoint` and `state`** were also absent
  from the list. The VS Code grammar happened to name them by hand, which is
  precisely the coupling the list exists to remove.

- **#632: `RuntimeService.close()` waits for its sweeper instead of only asking
  it to stop.** It set the stop event and notified the condition, then returned
  — so it could return while `_worker_sweeper_loop` was still inside `sweep()`,
  touching the workflow store. Any caller that then removed the store's
  directory raced a live thread: on Windows `PermissionError: [WinError 32] ...
  workflow_framework.sqlite3`, on Linux `sqlite3.OperationalError: no such
  table: workflow_runs` followed by `OSError: [Errno 39] Directory not empty`.
  Only Linux's symptom was ever seen in CI, which is why this was triaged for
  months as a temporary-directory race.

  This is the **second** sweeper. #591 fixed the same symptom by stopping the
  default runner's `nodus-workflow-sweep` daemon and left this one running, so
  the bug outlived its own fix — two threads, one question.

  Affects embedders, not just tests: a service pointed at a scratch directory
  could not reliably release it. A sweeper that overruns the join is reported
  as a `RuntimeWarning` rather than raised, because `close()` runs from
  `server_close()` inside `finally` blocks.

- **#480: a mapped step is one step in every aggregation that names steps.**
  `steps`, `statuses`, `failed` and `tolerated` all key by step name, and each
  learned separately that an instance is not a step, getting it wrong
  differently each time. One failing item named its step **twice** in `failed`;
  whichever instance was iterated last stood in for the step in `statuses`,
  reporting `completed` for a step that had failed. Asked once now, at
  `TaskNode.is_mapped_instance`, with a source assertion so a fifth aggregation
  cannot quietly answer it again.

- **#479: `tool.register` refuses a handler it could never invoke.** A tool
  handler is called with **exactly one argument** — the args record
  (`run_closure(handler, [args])`). A handler declaring any other number can
  never run, and registration accepted it anyway; the failure surfaced at *call*
  time as a bare `Stack underflow` naming the handler, with nothing connecting it
  to the registration.

  ```
  tool.register: tool 'app.t' handler declares 2 parameters ('name', 'times'), but
  a handler is called with exactly one argument: the args record. Take one
  parameter and read the fields from it, e.g. `fn handler(args) { ... args.name ... }`.
  ```

  **This is not the schema derivation #479 asks for, and building it is what
  showed why.** The `schema` names the keys of that one args record; a signature
  cannot carry them, so deriving a schema from handler *parameters* would encode
  a calling convention this registry does not have. The issue's own example
  registered fine on `main` and then died on invoke — characterised and filed as
  **#624**. What the signature genuinely says here is arity, and that was the
  field going unchecked. The issue's premise holds exactly; the field is
  different.


- **#616: a capability policy could be bypassed by writing the async form, and
  seven builtins could be shadowed by a host.** `BUILTIN_NAMES` is a
  hand-maintained set; the VM's dispatch table is what actually runs. They had
  drifted by seven names, and two guards consult the stale one.

  **The security half.** `agent_call` is governed by the `agent.call` capability;
  `agent_call_async` was one of the seven, so it carried no capability at all:

  ```
  agent_call("picker", {})        -> Blocked: agent.call is not granted to this runtime
  agent_call_async("picker", {})  -> {"choice": "rebase"}          <- same agent, same policy
  ```

  A `DenyList("agent.call")` refused one spelling and permitted the other. It is
  governed by the same capability now.

  **The shadowing half.** `register_function`'s "cannot override a builtin"
  check reads `BUILTIN_NAMES`, so `register_function("chr", …)` was accepted and
  `chr(65i)` returned `"HIJACKED"`. That guard is a security boundary: a host
  installing a fail-loud guard under a guest-reachable name has to know the
  guard is the only thing there. All seven are refused now.

  The seven: `agent_call_async`, `chr`, `ord`, `effect_get_result`,
  `state_contribute`, `collection_validate_reduce_fn`, `__workflow_checkpoint`.

  **Why the existing coverage did not catch it.** `test_capability_coverage.py`
  already requires `BUILTIN_CAPABILITIES | NO_AUTHORITY_BUILTINS ==
  BUILTIN_NAMES`, precisely so a new builtin fails the suite until someone
  decides which side it is on — but that totality was measured against the
  *stale* set, so it was true of the wrong thing.
  `tests/closed_issues/issue_616.py` anchors it to the dispatch table, read out
  of a constructed `VM` the way `nodus_gate --opcodes` reads the instruction set.


- **`llms-full.txt`'s workflow example had never parsed.** `step validate after []`
  is `Expected identifier, got '['`. It went unnoticed because the doc gate's file
  list included `llms.txt` and not `llms-full.txt` — so the file 5.5.0 shipped
  inside the wheel for agents to read was the one nothing checked. Fixed, and
  `llms-full.txt` is now scanned by `nodus_gate --static`/`--runtime`; its other
  three blocks were already clean.

### Tooling

- **#612: two store tests patched the process-global `os.replace`, so a
  concurrent rename anywhere failed them — or was failed by them.**
  `LocalWorkflowStore._replace_with_retry` takes an injectable `replace=` now
  (defaulting to `os.replace`, resolved late, so no real caller changes) and the
  tests inject instead of patching.

  The counting test asserted 3 and saw **7** on CI: its own logic accounts for at
  most 3, so four renames came from elsewhere in the process — the graph-state
  writer and the bytecode cache both call `os.replace`. Reproduced
  deterministically with a background renamer: the old form counts **9**, the new
  form counts **3**.

  The sibling was the more dangerous of the two. It made the global raise
  `PermissionError` for the whole retry window — roughly 200 ms of `time.sleep` —
  so any concurrent rename in the process failed outright while it ran.

  A third assertion comes with them, on the mechanism rather than the count: a
  count-based test passes whether the fake was injected or installed globally, so
  it cannot tell the two apart, which is how the original survived.



- **`nodus_gate` scans `llms-full.txt`.** One list decides which documents are
  checked; it had two AI-discoverability files in it and covered one.

### Docs

- **The companion count was still wrong in `README.md`, in a second place.** The
  sweep that fixed seven occurrences of *"32-package"* missed the paragraph at
  `README.md:213` and the summary in
  `docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md`, both of which still read
  32 standalone / 33 projects against a verified live count of **35 / 36**.
  Caught by a Gate 10b probe written before the tag, which matters because
  `pyproject.toml` sets `readme = "README.md"`: whatever that file says at tag
  time is the PyPI project page forever.

- **#624: the `std:tool` guide taught the wrong handler shape.** Its registration
  example — the thing people copy — was

  ```
  handler: fn(query) { return http_get("...?q=" + query) }
  ```

  alongside a `schema` declaring `query`. That reads unmistakably as *"the
  parameter is the schema key"*. It is not: a handler is called with **one
  argument, the whole args record**, so the example produced
  `?q=record {"query": "..."}`.

  That is why anyone wrote a multi-parameter handler in the first place — and
  those crash on invoke with a bare `Stack underflow` (refused at registration
  since #479).

  The example is corrected, **self-contained, and gate-checked now**: its
  allowlist entry stopped matching when the block changed, so a future edit
  reintroducing the wrong shape fails `nodus_gate --runtime` rather than sitting
  there. Verified by breaking it deliberately and watching the gate catch it.

  The guide also states the contract explicitly, including the case that cannot
  be refused: a *single* misnamed parameter — `fn(query)` — is a legal handler
  that happens to receive the record under a misleading name, which is why the
  correct spelling is `fn(args)`.

  **Argument spreading was considered and rejected.** Supporting
  `fn(query, limit)` by spreading the record would make the one-parameter case
  ambiguous — is `fn(args)` the whole record, or the value of a key named `args`?
  Backwards compatibility forces the first, leaving the semantics
  arity-dependent: one rule for one parameter, another for two. One clear rule is
  worth more.



- **#491: `docs/guide/agent-host-boundary.md` — the host boundary was
  undocumented.** `agent_call` is the point where a program hands a *semantic*
  decision to the host, and it appeared **zero** times in `docs/guide/`,
  `llms.txt` and `llms-full.txt`. Every hit in `docs/` was in an eval record or a
  governance document — writing *about* the project, not *for* a user.

  The new guide covers all five surfaces (`agent_call`, `agent_call_async`,
  `agent_available`, `agent_describe`, `action agent … with { … }`), registering
  a handler, agents vs tools, the workflow shape, and handler bounding. Two
  things it documents that the shape actively invites getting wrong:

  - **The nine-key envelope.** `agent_call` does not return the handler's value;
    it is under `result`. Four of the other keys (`filename`, `stdout`,
    `stderr`, `diagnostics`) describe the *calling script*, not the agent.
  - **Failure is soft.** An unregistered agent or a raising handler yields
    `ok: false` and the run *continues*, so an unchecked call looks like it
    worked. Inside a step, the unchecked read then fails the step — which
    presents as a step missing from `steps` while the run's `error` stays `nil`.

  `llms.txt` and `llms-full.txt` both carry it now; the latter gets the envelope
  and the soft-failure rule inline, since an agent reading it and concluding
  Nodus had no agent boundary was reading it correctly.

- **The guide index gained an entry.** `getting-started.md`'s "AI-native and
  agentic patterns" section had exactly one file in it.



- **`docs/guide/types-and-values.md` said `nodus check` was syntax-only. It is
  not.** The page asserted twice — in §1 and §9 — that *"`nodus check` does not
  catch type errors — it only validates syntax"*, while `nodus check` has been
  reporting `Type error at f.nd:6:17: expected string but got int` for annotated
  code at both the definition and the call site. New **§9.1** documents what is
  actually checked, the full list of type names, that annotations are
  static-only and optional, and the unknown-name warning. Every example run and
  pasted verbatim.



- **An `after` edge carries the dependency's value, and the guide never said so.**
  Inside a step body each name declared with `after` is bound to that step's
  return value, and a step that did not declare the dependency cannot read it —
  correct scoping, working since the DSL shipped, documented nowhere in
  `docs/guide/`, `llms.txt` or `llms-full.txt`. A reader concludes they must route
  all data through `state`. New §3.1 in `docs/guide/workflows-and-tasks.md`, with
  the skipped-dependency case: a `skipped` producer binds `nil`, indistinguishable
  from a step that returned `nil`, and only `r["statuses"]` tells them apart.

- **`docs/design/workflow-dsl/00-cluster-decisions.md`** — decisions for the eight
  open workflow-DSL design questions (#468, #472, #479, #480, #481, #488, #577,
  #578), taken together because three of them stop being independent when read
  side by side. Records one prerequisite defect found while verifying them: an
  unrecognised type name silently means `any`.

### Ecosystem

- **#477: the A2A wire adapter is published as `nodus-a2a-wire` 0.1.0.** It had been
  complete since 2026-05-29 and unpublishable, because it declared the distribution
  name `nodus-a2a` — taken by the coordinator. Nothing in `nodus-lang` changes.

  **Renaming the distribution was not enough, and that is the part the issue did not
  have.** The published `nodus-a2a` coordinator ships a Python module *also* called
  `nodus_a2a`, so both distributions wrote one directory into site-packages.
  Measured before the fix: installing the wire adapter on top of the coordinator
  left `AgentCoordinator`, `AgentRegistry` and `DeadLetterService` **gone**, with
  pip reporting success both times. The module is `nodus_a2a_wire` now and the two
  coexist. This is NAME-COL-001 again — the distribution name is what a user types,
  the module name is what Python resolves, and fixing one does not fix the other.

  **`nodus-lang` was in its `dependencies` and never imported**, which is a larger
  correction than the `<5.0.0` cap the issue names. `grep -rnE
  "^\s*(from|import)\s+nodus" src/` is empty; the one import in its tests sits in
  a `try/except ImportError` that skips. Per the dependency-audit rule that is not
  a dependency — a host constructs `A2AHttpServer` and wires it to their own
  `NodusRuntime.tool_registry`. It is a `dev` extra now, uncapped. The suite is
  188/188 against nodus-lang 5.5.0, so the cap protected nothing.

- **`nodus-a2a-wire` is tracked by `tools/check_publish_drift.py`**, which now covers
  11 companions, all matching what they published.


- **The package picture is re-verified against the live index, and four claims were
  wrong.** Prompted by a simple question — are we sure what our packages actually
  are? Every first-party name was probed against PyPI rather than read out of a doc.

  - **`CLAUDE.md` named the wrong directory for the A2A wire adapter.** It called
    `C:\codev
odus-a2a-wire` "the local worktree" of the wire repo. That directory's
    remote is `nodus-a2a` and its HEAD is **detached**; the worktree that actually
    corresponds to `github.com/Masterplanner25/nodus-a2a-wire` is
    `C:\codev2a-wire-pub`. Following the old text would push wire-adapter commits at
    the coordinator repo. Both are CrewAI-showcase artifacts, which nothing recorded.
  - **The wire adapter is 188 tests, not the 180 claimed.**
  - **The companion count was stale by two** — "32 live on PyPI (33 counting
    nodus-lang)" against a verified **34 + nodus-lang = 35**, and it was already wrong
    before `nodus-flow` was published. Replaced with a dated figure and the method to
    re-derive it, since a hand-maintained count is the same failure mode as the version
    strings the section below already refuses to carry.
  - **`docs/ecosystem/README.md` hardcoded two consumer versions** that
    `tools/consumers.json` is supposed to own, and had `nodus-mcp-server` a patch
    behind. The consumer rows now point at the manifest; the one stale version is
    corrected. The other seven hardcoded versions in that table were checked and are
    accurate.

- **`nodus-flow` is now tracked by `tools/check_publish_drift.py`.** It never was under
  either name, so a published first-party package sat outside the sweep that asks
  whether a companion has drifted from what it published. 10/10 match.


- **#483: the standalone `nodus-workflow` package is renamed `nodus-flow`.** It
  was never the engine behind the `workflow` keyword — that ships inside
  `nodus-lang` as `nodus_lang_workflow` and is not separately installable — but
  the name read as though it were, and that misreading is on the record: Audit 03
  F1 attributed the standalone package's architecture to the language core,
  concluded the project had *"forked its own thesis"*, and made resolving it its
  top recommendation. It stood in `EXTERNAL_AUDIT_LEDGER.md` as a confirmed
  finding for months.

  Nothing in `nodus-lang` changes; this is a reference update plus a policy.
  `COMPANION_LIBRARY_CONTRACT.md` **§8b** now states the rule that prevents the
  third instance: a first-party distribution may not take the name of a language
  construct it does not implement. The old PyPI name is kept as a deprecation
  alias so `import nodus_workflow` keeps working, and so nobody else takes it.

  Two corrections landed with it. The ledger and #483 both attributed the phrase
  *"…for Nodus AI systems"* to the package's published **summary**; it is not
  there — it is in the README, which is the long description. That distinction is
  the argument for renaming rather than rewording, since the metadata a reader
  would have to open was never what misled anyone. And the `nodus-name-col-consolidation`
  skill planned to publish the in-tree engine *as* `nodus-workflow`, which §8b now
  forbids; it is marked superseded.

### Known

- **The wiki still names a v4-line release as its stable one** — four minors and
  a major behind what ships — and repeats the 32-package count, in `Home.md` and
  `Roadmap.md`. It carries no positioning clause, so it needed nothing for D1.
  Left for a wiki-wide version sweep: a partial update there would be worse than
  none.

## [5.5.0] - 2026-08-26

### Added

- **#605: `nodus docs` — where the guide, the index and the agent skills live.**
  Nothing in an installed `nodus-lang` led anywhere: the wheel shipped Python and
  `stdlib/*.nd` only, no CLI command mentioned the documentation, and PyPI
  **strips the README's relative links entirely** — fetched the live page and
  `llms.txt`, `nodus.skill` and `project-CLAUDE.md` rendered as plain text with
  no href. An agent inside a venv had no next step, which is exactly how this was
  reported. `llms.txt` now ships as package data, and `nodus docs` (`--json` for
  a machine) prints it plus the guide, embedding page and skills. The URLs are
  pinned to the **running version**, not `main`: an agent on 5.2.0 reading main's
  guide is how the shipped skill came to teach a default removed two releases
  earlier.

### Fixes

- **#605: the shipped Claude/Codex skill described v4.1.1, and part of it was
  wrong.** `skills/nodus.skill` declared `version: "4.1.1"` through nine
  releases. It taught that `NodusRuntime()` defaults to `timeout_ms=200` and that
  you must always pass `timeout_ms=None` — measured, it is `None`; that trap was
  removed in #97, so the skill prescribed a workaround for a fixed bug. And it
  said **nothing** about `allow_subprocess`/`allow_network`/`allow_env`, which
  are `False` since v5.0.0, so an agent following it wrote embedding code that
  silently could not shell out and got no explanation. CLAUDE.md names that risk
  exactly: *advice written against the old default is backwards.*

  The v4 body is unchanged and still correct — 5.x added surface rather than
  breaking syntax — so this refreshes the version metadata, replaces the
  embedding section, and adds a "what is new since v4" section covering
  deny-by-default, `goal … over …`, join `on:`/`upstream_failed`,
  `allow_failure`, folded state cells, catch-less `try`/`finally`, channel
  backpressure, `nodus graph` no longer executing, and the `run_source` filename
  change. Every code sample in it was **run**; the folded-state one was wrong
  twice before it was right (`state x: int` does not parse, and a folded cell is
  written with `+=`, not `=`).

  `skills/project-CLAUDE.md` and `skills/project-AGENTS.md` said "Nodus v4
  (`nodus-lang 4.1.1`)" too — a template users copy into their own projects as a
  standing instruction file, so a stale one propagates.

  All four version claims are now registered in `tools/version_claims.json`, so
  `nodus_gate --versions` fails on them rather than a reader noticing nine
  releases later.

- **#605: every link in `README.md` is absolute.** All 23 were relative, and PyPI
  reaches more installers than GitHub does. `readme = "README.md"` plus release
  immutability makes a relative link permanent for that version.




- **#602: editor diagnostics stop reporting correct code as an error, and start
  reporting six kinds of typo they were accepting.** `_SemanticAnalyzer` had no
  case for `DestructureLet`, so `let [alpha, beta] = …` followed by
  `print(alpha)` reported **`Undefined variable: alpha`** — a false error on
  every line reading a destructured name. That is #401's own failure mode
  recurring for a different binding form: that issue fixed "the diagnostics
  engine never bound *any* block-scoped `let`, so every function local was a
  false Undefined variable". Same engine, same symptom, a form nobody
  re-checked. A false positive is worse than a missing warning, because it
  teaches people to ignore the panel and the true ones then cost nothing to
  ignore too.

  The completeness check added alongside turned three missing cases into seven.
  `ActionStmt`, `GoalPursuit`, `CompoundAssign`, `FieldAssign`,
  `InterpolatedString` and `Match` were all unwalked, so a typo in any of them
  was silently accepted — including `print("v=\(typo)")`, probably the most
  common place a name appears in a Nodus program.

  Every new case is paired with a negative control, since a walker that reports
  everything is as useless as one that reports nothing.

- **Pattern-name collection is one implementation instead of four.** The
  compiler had `Compiler.collect_pattern_names`, the workflow lowering had
  `_collect_pattern_names`, `lsp/server.py` grew `_pattern_names` in #597, and
  the analyzer above needed the same thing — which would have made a fifth copy,
  for the very bug a missing case caused. It now lives in `ast_nodes` as
  `pattern_names` and everything delegates. Worth noting why three survived:
  `nodus_gate --shapes` keys its duplicate detection on name *and* signature, so
  `collect_pattern_names` and `_collect_pattern_names` never collided. A renamed
  copy is invisible to it.

- **#598: the editor and the runtime resolve an import the same way.**
  `resolve_import_path` existed twice — 159 lines in `runtime/module_loader.py`
  and 55 in `tooling/loader.py`, 38% similar — and `nodus lsp` and
  `tooling/diagnostics.py` import from the second. The short copy had **no
  entry-point lookup**, which is how a pip-installed companion ships its `.nd`
  files, so `import "nodus-mcp"` resolved when run and read as `Import not found`
  in the editor. A false error on correct code is worse than a missing one: it
  teaches people to ignore the panel, after which the true errors are worth
  nothing either.

  Four functions around it — `import_error`, `ensure_project_root`,
  `resolve_with_extensions`, `try_resolve_with_extensions` — were **byte-identical**
  copies, so this was never a difference of purpose. Nor was there a structural
  reason for it: `tooling/loader.py` already imported `ModuleLoader` from the
  module it was forking. All five are gone; the two the editor needs are
  re-exported and declared in `__all__`, the rest removed outright.

  `tests/test_import_resolution_is_shared.py` keeps it gone two ways — by
  identity, and by behaviour over a corpus of import forms, because "they are the
  same object" stops being true the moment someone adds a wrapper. The
  entry-point case skips rather than passing when no companion is installed, since
  "not found on both sides" would agree while proving nothing.

- **#597: the editor sees inside a step body.** `_DocumentIndexer` builds the
  definitions, references and scopes behind hover, go-to-definition and
  completions, and it had no case for `WorkflowDef` or `GoalDef` — so everything
  inside a step was invisible to it, in exactly the place orchestration logic and
  generated code live. The flow's *name* was indexed, which is why this read as
  "the editor half-works" rather than as an outage. #401 found two walkers
  skipping step bodies and fixed both; this was the third, in the same file as
  one of them, and it survived four more releases.

  Three further gaps in the same walker, found by the completeness test below
  rather than by reading it: `let [a, b] = …` bound **nothing**, so destructured
  names had no hover or go-to-definition anywhere; `action agent … with { … }` —
  the commonest statement in a step body — resolved no names in its payload; and
  `goal X over Y` never recorded the name it declares. Walking step bodies
  without the action case would have indexed the `let`s and skipped the actions,
  which every behaviour test would still have passed.

  The durable half is `tests/test_lsp_step_bodies.py`, which drives off the AST
  node list the way `tests/test_formatter_completeness.py` does for the
  formatter: every node is either handled or named in an exemption list with a
  reason, so a new statement node fails a test that names it instead of being
  discovered by a user whose editor goes quiet. It checks **both** walkers,
  because `action …` parses as an expression wrapped in `ExprStmt` — a
  `_walk_stmt` case for it is dead code, which is what the first version of this
  fix added.

- **#596: a step's `timeout_ms` bounds an `action agent` handler, which it did
  not.** #398 made `action agent` dispatch its handler off the scheduler thread
  so independent steps overlap. #424 then bounded agent handlers by reading the
  step budget from `vm.scheduler.current_task` — which the scheduler sets
  immediately before a coroutine resume and clears in the matching `finally`, so
  it is readable only *on that thread, inside that resume*. The worker runs after
  the coroutine suspends, so it read `None`, added no candidate, and the call ran
  unbounded. The two landed in the same cycle and nothing connected them.

  It looked like it worked because of a race: the worker thread often called
  `_effective_timeout_ms` before the scheduler cleared `current_task`. On a
  developer machine the worker usually won; on CI under coverage it did not, and
  the run took the handler's full block every time — which is how this was found,
  by instrumenting a failing CI run rather than by reading the code.

  The budget is now read where it is knowable — on the scheduler thread, past the
  guard that guarantees the coroutine is current — and passed to the worker.
  `_effective_timeout_ms` is still the only place that decides; only the moment it
  is evaluated moved. `call_agent` gained an explicit `timeout_ms`, with a
  sentinel so a captured `None` still means unbounded rather than "not supplied".

  So `I-424` now holds for `action agent`, not only for a synchronous
  `agent_call`. The regression tests assert on **thread identity** rather than
  elapsed time, deliberately: which thread reads the budget is deterministic,
  whether it wins the race is not, and a timing assertion would pass on one
  machine while the bound stayed broken on another.

- **#585: both halves of a run's state relocate together, and the capability floor
  follows them.** A durable run is one thing split across `.nodus/graphs/` (graph
  state and checkpoint) and `.nodus/workflow_framework/` (the run record). #476
  gave the two halves a shared *lifecycle*; their *location* stayed asymmetric —
  `NODUS_WORKFLOW_STORE_ROOT` moved the records and the graph root was a hardcoded
  module constant with no override at all. So "give this process its own store"
  was not expressible, and every tenant in a process shared one CWD-relative graph
  directory. `NODUS_RUN_STATE_ROOT` now moves both. There is deliberately **no**
  graphs-only variable: a second knob would re-enable the half-relocated state
  this fixes. `NODUS_WORKFLOW_STORE_ROOT` keeps working and keeps moving the
  records alone.

  **The security half.** `DEFAULT_FLOOR` forbids a Nodus program from writing into
  the runtime's own state, and decided that by matching a literal `.nodus` path
  segment — so the *supported* way to relocate the store also moved it outside the
  floor. Demonstrated rather than inferred: with `NODUS_WORKFLOW_STORE_ROOT` set,
  a guest's `fs.write("../relocated/pwned.txt", "x")` landed in the live run store
  while the identical write to the default location was denied. The floor now also
  asks whether a path is inside a root the runtime is *currently* using, so
  relocated state is covered — and a new state directory that does not go through
  `nodus/runtime/state_paths.py` is not. This hole predates the issue and applied
  to the existing variable, so it is fixed here rather than filed.

  **The doc gate is deliberately not switched over yet.** It redirects the run
  records only, so a `--runtime` run still leaves ~67 graph-state files in the
  working tree. Pointing it at the new variable is a two-line change that works,
  and it reproducibly turns
  `test_agent_handler_timeout.py::test_a_step_timeout_bounds_a_blocking_handler`
  red on CI — 6/6 with it, 0/9 without across five bisect branches. That test is
  #11 of ~2766, so nothing after it can be the cause, and the failure is binary
  rather than marginal: the run takes the handler's full 3 s instead of the
  step's 300 ms, meaning the bound does not fire at all. Deferred with its
  evidence rather than merged with a known trigger; filed as #596.

  `.nodus/{cache,modules,deps.json}` are project-scoped, resolved against
  `find_project_root()`, and deliberately not moved by this variable.

- **#584: a graph response names the graph *this request* produced, or none.**
  `_graph_metadata` fell back to `latest_graph_state()` when it could not resolve
  a graph id, and that helper read the process-global `.nodus/graphs/`, sorted the
  filenames, and returned the last — but a graph id is `uuid4().hex[:8]`, so
  sorting them lexicographically orders them by nothing. A request that declared
  **no graph at all** was therefore answered with another request's graph id,
  status and full task map, step return values included; on a server handling more
  than one caller that is a cross-request leak, not a wrong label. Resolution now
  reads only state belonging to the request — the id supplied, the plan this VM
  built, the events this VM emitted — and reports `graph_id: null` with an empty
  task map when there is none. Sorting that directory by time would **not** have
  fixed it: it picks a different stranger, and the regression test rejects that
  version too.

  Two things this turned up. `latest_graph_state()` was also the only thing
  resolving a `run_workflow`'s graph in `services/api.py` — `last_graph_plan` is
  set by `plan_workflow`, not `run_workflow` — so it had been standing in for
  request-scoped resolution, correct only while the directory held exactly one
  graph; removing it alone closed the leak by breaking the feature. And the two
  copies of `_graph_metadata` in `services/api.py` and `services/server.py` had
  drifted, the server scanning the VM's own graph events and the api not, which is
  why only one of them needed a global fallback. There is one implementation now,
  in `services/graph_metadata.py`, and `latest_graph_state()` is gone.

- **#394: a workflow step body runs only when the graph runner starts it.**
  `step B after A` was the strongest ordering claim the runtime made and it held
  only for execution routed through `run_workflow`/`run_goal`: a lowered flow is
  an ordinary map, its `steps` an ordinary list, and each step's `fn` an ordinary
  callable, so `build["steps"][1]["fn"](nil)` ran `test` with `lint` never having
  run. `I-WFLOW-04` described `ready_tasks()` while the document's preamble
  defines an invariant as a guarantee made *to scripts* — so ordering was a very
  good default wearing the word "invariant". A step's compiled `FunctionInfo` now
  carries `step_owner`, set by the lowering and reachable from no surface syntax;
  the runner grants authorization for one specific entry, once `ready_tasks()` has
  already cleared the step; and the four sites that can enter a caller-supplied
  closure all consult one guard. Calling a step any other way raises
  `Workflow step 'flow.step' cannot be called directly`. The flow value's shape is
  unchanged — `keys(build)` and `build["steps"]` still read — so nothing breaks
  but the bypass. Authorization is deliberately a capability the runner grants
  rather than a property of the calling path: gating on "is a workflow context
  active" would admit a step calling a *sibling's* `fn`, and gating on
  `run_closure` vs `call_closure` would admit anything a guest can hand a closure
  to, `run_closure` having two dozen callers. `tests/test_step_entry_guard.py`
  asserts on the source as well as the behaviour, enumerating every frame built
  over a caller-supplied closure so a fifth door fails the suite.

  The mark also had to survive the **bytecode cache**, and did not at first:
  `FunctionInfo` is serialized into the cached module, `step_owner` was not among
  the fields written, and so the bypass came back on the *second* run of any
  script — refused cold, allowed warm. Found by running it twice rather than by
  reading it, the same way #521's cache write was. `step_owner` is now carried
  across all three `FunctionInfo` rebuilds outside the compiler (the cache
  round-trip and the optimizer's two address remappers), each pinned by a test.

### Tooling

- **`nodus_gate --shapes`: the recurring bug shape, reported the day it is
  introduced.** This codebase's most common defect is a correct check that only
  one of several paths goes through — twenty-one instances across v5.0.0–5.4.0,
  every one found by a human asking "what else has this shape?" *after* a bug
  report. The new phase asks first. It scans `src/` for the three species that
  leave a syntactic trace: one question implemented under the same name and
  signature in two modules, one vocabulary enumerated twice with a member
  missing, and module-scope state every participant in a process shares. The two
  species that do not — a cache acting as a sibling path, and a bound placed on
  the wrong substrate — are named in the phase docstring so their absence is
  deliberate rather than an oversight.

  `tools/shape_manifest.json` records all 43 shapes currently in the tree, each
  as `intentional` (with why they are not one question) or `tracked` (with the
  issue). The baseline is the point: what gets reported is what is **new**. It
  also records how many implementations each duplicated function had, because the
  key is name+signature and a *third* copy would otherwise match the existing
  entry silently — a hole found by probing the detector with a deliberate
  duplicate and watching it report nothing.

  Advisory, like `--consumers`: it prints and exits 0, and `--strict` fails. A
  manifest that cannot be read is always a failure, since a check must not pass
  by being unable to run.

  The first run produced **#597** (the LSP indexer never enters step bodies, so
  hover and go-to-definition are blind there — #401 fixed two walkers of three)
  and **#598** (two import resolvers, and the editor's has no entry-point lookup,
  so importing a pip-installed companion is a false "Import not found" in the
  editor while it runs fine). It also re-found the
  `GATED_BUILTINS`/`BUILTIN_CAPABILITIES` pair, which is known-intentional and
  already pinned by test — the check that the detector finds real pairs.

- **#591: the HTTP server tests stop every thread they start before removing the
  directory those threads write into.** Four teardowns ended with
  `thread.join(timeout=1.0)` whose result was discarded, and each is followed by
  a `TemporaryDirectory` removal holding the SQLite store — so on CI, a docs-only
  commit produced `sqlite3.OperationalError: no such table: workflow_runs` and
  `OSError: [Errno 39] Directory not empty`, with the identical parallel job
  green. **The join was not the culprit**, which the issue got wrong: measured,
  the server thread is reliably dead after `shutdown()` (which already blocks
  until `serve_forever` returns), while `nodus-workflow-sweep` — the default
  runner's auto-sweep daemon, started by any workflow run and bound to the
  working directory — was still running. That is the thread the cleanup raced.
  Teardown now calls `reset_default_workflow_runner()`, and also fails plainly if
  a server thread outlives its join rather than letting it become an `OSError` in
  whichever test the GC reaches next. `ignore_cleanup_errors=True` is removed from
  the one class that had it, since the threads it was hiding now stop.

- **#452 follow-up: `test_task_yield`'s stderr filter reads warning *blocks*, not
  lines.** The #452 fix dropped stderr lines containing `Warning`, which is two of
  the three lines `warnings` prints — the header and the tracemalloc hint. The
  middle one is the offending *source line*, indented and containing no such word,
  so it survived and failed the test with
  `['  self._waiters = _deque()'] != []`. Caught on a docs-only commit, red on one
  CI job and green on the identical one beside it. An indented continuation now
  goes with the header above it; unindented stderr still fails the assertion,
  including immediately after a warning block.

## [5.4.0] - 2026-08-25

### Added

- **#402: bounded channels exert backpressure — `send` on a full channel
  blocks instead of raising.** `waiting_senders` was declared and never
  wired, so a bounded channel was an assertion about queue depth rather than
  a flow-control primitive. A send in a coroutine now parks on the channel
  and a `recv` that frees a slot wakes it, mirroring the blocking-receive
  path; the deadlock detector accounts for parked senders (`… blocked on
  send() with no possible receiver`), with the recv wording unchanged;
  `close()` flushes parked senders' values into the still-drainable queue
  and wakes them. Outside a coroutine there is nothing to suspend, so a
  full-channel `send` at top level still raises — now with the same
  wrap-in-`spawn` guidance `recv` gives. Unbounded channels are unchanged.

- **#415: `try { } finally { }` needs no `catch`.** The grammar demanded a
  catch, so the canonical cleanup-without-handling form — release the lock,
  let the error propagate — had to be spelled `catch e { throw e }`, forcing
  every cleanup site onto the catch-re-throws path (the exact path #361 had
  to fix). The parser now accepts a catch-less try when `finally` is present,
  and the compiler lowers it to the rethrowing form, so the VM's handler
  machinery is untouched and the documented finally semantics apply
  unchanged. The formatter renders the form as written; a bare `try` with
  neither clause is refused (`try needs a 'catch', a 'finally', or both`).
  Seven consumers read the catch fields; each is exercised by the regression
  suite so the None-carrying node cannot break one silently.

- **#475: `allow_failure` — a step the run tolerates failing.**
  `step flaky with { allow_failure: true } { … }` declares that this step
  failing (after its retries) is not the run's failure — the last
  inexpressible piece of #475's failure semantics, after 5.1.0 made failure
  poison descendants rather than the graph and 5.2.0 gave joins
  `upstream_failed` plus `on: [...]`. History and verdict stay separate: the
  step's status still says `failed`, dependents are poisoned or satisfied
  exactly as for any failure, and only the run's verdict changes — it
  completes, `failed` stays `[]`, and the step is listed under a new
  `tolerated` result key (present only when non-empty). Retries run first;
  tolerance applies to the exhausted step. A resume of a run whose failure
  was tolerated stays completed rather than resurrecting as failed. Guide
  §4.2 documents it; the naming follows GitLab CI's `allow_failure` /
  Argo's `continueOn`.

- **#498: a persist failure names the workflow, the cell or step, and the
  remedy — and `durable: false` now actually protects a live value.** The
  serializability requirement on workflow state and step returns surfaced as
  json's own error (`Object of type Closure is not JSON serializable`),
  attributed to the `run_workflow` call site, naming neither the cell nor
  the step. The persist path now walks the snapshot for the culprit:
  `workflow 'nocp' could not be persisted: state cell 'ch' holds a Channel …
  declare with { durable: false } …`, with step returns named by step and
  records pointed at maps. Found by this change's own control test: 5.2.0's
  `durable: false` filtered only the top-level `workflow_state` — the
  metadata's copy of the state and the checkpoint snapshots still carried
  the non-durable cell, so the declaration did not actually keep a live
  value out of the persist. Every copy applies the same rule now.
  Assignment-time rejection and a wider persist format remain explicitly
  deferred, recorded on the issue with the seam they would attach to.

### Changed

- **#545: record equality is decided — structural at 6.0.0 — and a comparison
  the flip will change now warns.** `record {x: 1i} == record {x: 1i}` is
  `false` today: records compare by identity, unlike every other value. At
  6.0.0, record `==` compares `kind` and `fields` recursively with the same
  equality lists and maps already use; `datetime` keeps comparing by instant
  (zone ignored) and `duration` by length, function-valued fields compare by
  identity, and the `merge: "union"` refusal of record elements is lifted.
  Until then, two distinct records that field-by-field comparison calls equal
  print a one-time warning naming the change — joining #547 and #492 in the
  6.0.0 staging cohort. The 6.0.0 semantics ship now as
  `nodus.vm.types.structural_eq`, consulted only to detect the divergence.
  Decision record: `docs/design/v6/00-record-equality.md`.

### Fixes

- **#401: static analysis enters workflow step bodies.** Two walkers skipped
  them: the type analyzer bound a flow's name and returned, so `nodus check`
  never type-checked a step body (a call to a typed function with the wrong
  argument was caught in a function body and passed in a step, where
  orchestration logic and generated code actually live); and the workspace
  diagnostics engine (`nodus lsp`) had no case for flow declarations, so step
  bodies got no undefined-variable, unused-variable or unreachable-code
  diagnostics at all. Both walk them now — state cells resolve, and are never
  reported unused (whether a cell is read is the runtime's business, not a
  lint). Found on the way in and fixed with it: the diagnostics engine never
  bound *any* block-scoped `let`, so every function local was a false
  `Undefined variable` error in editor diagnostics. What `nodus check`
  guarantees is now written down in `nodus check --help`, including the
  deliberate half that stays open: a call to a name defined nowhere still
  passes, because a host-registered function is indistinguishable from a typo
  until a program can declare its host surface (#489).

- **#416: a closure over a top-level loop body's variable gets a diagnosis
  instead of a lie.** Upvalue capture reads an enclosing *function* frame,
  and a block at module root — a top-level `while`/`for`/`if` body — has no
  frame, so a closure written there has nothing to capture from. The compile
  error was `Undefined variable: snap` with `snap` declared on the line
  above — accurate about resolution, actively misleading about the fix. It
  now says: `Cannot capture 'snap': it is declared inside a top-level loop
  or block body, which a closure cannot capture from. Move the loop into a
  function, or declare 'snap' at module top level.` A genuine typo still
  reports `Undefined variable`. Making top-level blocks actually capturable
  (the issue's deeper option) is a compiler/VM design change recorded on the
  issue, not taken here; the working shape's per-iteration binding semantics
  are pinned by test either way.

- **#457: a reused `ModuleLoader` refuses different source under one module
  name, instead of silently returning the first snippet's bytecode.** The
  loader memoises by module id, and `"<memory>"` is the default — so a REPL,
  notebook kernel, or test helper compiling several snippets through one
  loader got the first one back for all of them, and the symptom surfaced
  somewhere else entirely. Same name + different source now raises
  (`… was already compiled from different source by this loader … Use a fresh
  ModuleLoader per snippet, or give each snippet its own module_name`); same
  name + same source still returns the memo, and load-from-path is exempt
  (the file is the source by construction). All three memo-consult sites —
  `_build_metadata`, `_parse_module`, `_load_module` — route through one
  guard, per the sibling-path rule.

- **#500: a goal whose workflow only checkpoints on success is refused at
  compile time, with the remedy.** A `goal … over …` iterates by resuming
  from the last checkpoint its workflow reached *this pass* — so the natural
  formulation, checkpoint only when the condition is met, recorded nothing on
  every other pass and halted the goal after one iteration with its budget
  untouched, while `nodus check` passed it. The compiler now refuses a
  pursuit whose workflow has only conditional checkpoints (nested in `if`/
  loops, or in a `when`-guarded step):
  `goal 'reach' cannot iterate: every checkpoint in 'tune' is conditional …
  Add a checkpoint at statement level in a step body -- a waypoint that runs
  on every pass.` The check is conservative — it refuses only the shape that
  provably cannot iterate unless satisfied on the first pass; the runtime
  error remains the backstop and now names the remedy too. The guide's §7.1
  marks the waypoint in its examples as load-bearing rather than decorative.
  Option (4) from the issue — re-running from the start when no checkpoint
  was reached — is a semantics change and was not taken.

- **#499: source persistence is disclosed, bounded, and controllable.** Every
  workflow run persists the whole module source, verbatim, into
  `.nodus/graphs/` — it is the cross-process rebuild handle, so it cannot be
  removed, but it was undocumented, unpruned by default, and mandatory. Now:
  the workflow guide and `SECURITY_POSTURE.md` §6b say it happens (including
  the deliberate asymmetry with the Floor's no-guest-writes rule);
  `nodus workflow cleanup` has a finite default retention — terminal runs
  older than 30 days (`NODUS_WORKFLOW_RETENTION_SECONDS` overrides, `=0`
  disables; nothing prunes automatically, cleanup still only runs when
  invoked); and an embedder running code it did not author can opt out with
  `NodusRuntime(persist_workflow_source=False)` — a `run_file` run then
  resumes from the file as it is on disk (the unpinned-rebuild warning names
  the opt-out rather than claiming the run "predates source recording"), and
  a `run_source` run is not resumable across processes. Found while staging
  the default: cleanup's age test compared wall-clock now against the
  process-monotonic `updated_at`, so any configured retention removed every
  terminal run regardless of age — latent while retention was opt-in and
  unset; age now comes from the state file's mtime.

- **#501: a nested run knows where it came from, and cleanup follows the
  link.** A `run_graph`/`run_workflow` call inside a workflow step creates a
  separate run whose record was an orphan: metadata `{}`, no reference in
  either direction, and one more per resume (a resume re-enters the step, so
  the nested call runs again — #486's rule, now documented for this case in
  the guide's checkpoint section). The child's metadata now records
  `parent_graph_id`/`parent_step`/`parent_task_id`/`parent_workflow` from its
  first persist; the parent accumulates `child_graph_ids`, carried across
  resume rebuilds so the list is cumulative; `workflow list` surfaces the
  parent link; and `workflow cleanup` cascades — a child whose parent was
  removed goes with it, and its children in turn. Making the nested run part
  of the parent graph remains #480, a design question this does not answer.

- **#476: the two halves of a run now share a lifecycle.** A durable run is
  split across `.nodus/graphs/` (graph state + checkpoint) and the workflow
  store (run record), and nothing kept them in step: `nodus workflow cleanup`
  removed graph state and left records accumulating forever; the store's
  opt-in `max_terminal_runs` cap deleted records and left graph state
  orphaned; and a resume whose record was gone — while the state sat on disk —
  reported `not found`. Now cleanup removes the run record with the graph
  state (unless the record says the run is still live and `--force` was not
  given), reporting them as `run_records_removed`; the record cap prunes the
  graph state and checkpoint with the record; stores gained `delete_run`
  (concrete no-op default on the `WorkflowStore` ABC, so host store
  implementations keep working); and a missing-record resume says the real
  thing — the two halves were cleaned independently — with
  `category: "run_record_missing"`, the same honesty shape as #399 and #425
  on this path. CLAUDE.md's "`rm -rf .nodus/workflow_framework/runs` is safe"
  note is corrected: it makes any live waiting run unresumable.

- **#400: `nodus graph` no longer executes the file it is asked to inspect.**
  An inspection command ran its target: `nodus graph <file>` executed the whole
  module — side effects included — to obtain the plan, and `nodus graph show`
  (5.2.0) inherited the path while exiting 0, so the execution was invisible
  behind a successful diagram. Both now plan by loading **only the flow
  declarations**: the module is parsed in full (a syntax error anywhere still
  fails), then every other top-level statement — imports included — is dropped
  before compilation, and the plan is produced by the same
  `plan_workflow`/`plan_goal` machinery the executing path uses, so the two
  projections cannot disagree about what the graph is. A filtered load never
  touches the bytecode cache (the #521 shape, guarded at the shared
  `_source_is_the_file` question). The old behaviour is `--execute`, needed
  only for graphs constructed at runtime (`task()`/`run_graph`, or a
  dynamically chosen flow) — a file with no flow declaration is refused with
  a message naming the flag rather than silently executed.

- **#558: `nodus graph show` plans a workflow whose `plan_workflow` call lives
  inside `main()`.** Fixed by the #400 change: the declaration alone is enough,
  so where (or whether) the file calls `plan_workflow` no longer matters to
  inspection.

- **#482: a checkpoint resume of a genuinely waiting run is refused with the
  real reason, instead of silently re-waiting.**
  `resume_workflow(id, "checkpoint")` on a waiting run re-entered the waiting
  step, which hit its `workflow_wait` again — the run went straight back to
  `waiting` behind a healthy-looking result (`ok` not false, nothing in
  `failed`, a duplicate checkpoint entry as the only trace). With a payload
  alongside the checkpoint it was worse: the rollback re-armed the wait and
  the payload was silently discarded. Both combinations now return
  `{ok: false, category: "waiting_run_checkpoint_resume"}` naming the event
  the run is waiting on and the call that advances it
  (`resume_workflow(graph_id, {...})`), before any re-execution — the waiting
  step's pre-wait effects no longer fire on the refused attempt. "Genuinely
  waiting" means the persisted graph state agrees: a record marked waiting
  administratively over a graph that ran past the wait (a stale registration)
  still resumes and clears the mark.

  > **Corrected by #870.** "The payload was silently discarded" is wrong, and
  > the error message repeated it. The payload *did* reach
  > `workflow_resume_payload()` in the replayed step; what it did not do was
  > **satisfy the wait**. On that false premise the refusal also covered
  > `checkpoint + payload`, which is reject-and-revise and works — so this
  > entry describes removing a no-op and in fact removed a working pattern too.
  > Left as written, with this note, because it is what 5.5.0 shipped.

- **#486: resuming from a mid-step checkpoint no longer double-counts folded
  state, and the re-entry rule is documented.** A resume re-enters the step
  that recorded the checkpoint from the top — that is the decided semantics,
  now stated loudly in the guide (effects before the checkpoint repeat; split
  the step to skip completed work). What was wrong: the checkpoint snapshot
  deliberately includes the step's pending fold contributions (5.2.0, so the
  value is observable at the checkpoint), and that same snapshot was also the
  rollback base — so a resume restored the contribution and then re-made it.
  `counter += 1i; checkpoint "mid"` gave 1, 2, 3 across resumes, silently. The
  engine checkpoint now records `resume_state` — the committed base without
  the checkpointing step's pending fold — and rollback prefers it, so
  re-entry re-derives the same total every time. Plain-cell semantics are
  unchanged, and checkpoints persisted before this fix keep the old behaviour
  rather than becoming unresumable. Positional resume (re-entering *at* the
  checkpoint) remains undone by decision, not oversight — recorded on the
  issue.

- **#470: a resume refuses a run whose step structure has changed, instead of
  manufacturing a false diagnosis.** Nothing recorded what a run's graph looked
  like, so a rebuild whose shape had drifted — a pre-#469 run rebuilt from an
  edited file, a hand-edited state file, a lowering change across versions —
  applied the persisted per-task state to the wrong shape and failed with
  `Dependency cycle detected: z -> z` in source that has no cycle. Every run now
  records `workflow_topology` (step names + `after` edges) in its metadata, and
  `_rebuild_workflow_graph` compares on rebuild, refusing a mismatch with the
  real cause: `planned against a different version of workflow 'w': its step
  structure has changed since the run started (steps added: z)`. Structure only,
  deliberately — a body or `when` edit does not refuse. Legacy runs without the
  recorded topology are checked on step names alone (from `step_to_task`); an
  edge-only rewire on such a run remains undetectable, a stated limit.

- **#497: both halves of the resume-source fork now say which rule is in
  effect.** The pinned half (all runs since #469) already warned on drift; the
  warning now also lands where a program can react to it — `source_drift: true`
  on the resume result map, present only when the file has changed. The legacy
  half — a pre-#469 run rebuilt from the file *as it is now* — was completely
  silent about being the opposite rule; it now warns on stderr
  (`resume: run '<id>' predates source recording …`) and emits a
  `workflow_rebuild_unpinned` event. With #469's pinning, this closes #497: one
  rule for every new run, and both surviving paths announce themselves.

### Tooling

- **#334: the three recurring timing flakes are hardened against load.** The
  resume-API test (`KeyError: 'steps'`, the suite's most frequent flake —
  ~50% of coverage jobs across consecutive docs-only PRs) now polls for a
  settled result instead of reading once; retrying converges in both race
  modes, since resuming a completed run returns its full result. The
  `*_overlaps` ratio tests re-measure their serial baseline **under the same
  load** when the first comparison fails — the baseline was taken once at
  class setup, and a load spike between then and the test skewed the ratio
  (a genuinely serial fan-out still fails against any baseline). The
  ieee754 subprocess tests get 60s timeouts — 10s was 5× headroom against an
  idle box, not the instrumented, loaded one, which is what the headroom
  rule means. Fittingly, the overlap flake fired one last time on the #415
  PR's coverage job while this fix sat in the working tree.

- **#452: `test_task_yield` no longer fails on other tests' garbage.** Two
  tests in `test_task_graph.py` asserted `err.strip() == ""` — but stderr is
  process-wide, so a `ResourceWarning` emitted by the collector for file
  objects an *earlier* test leaked failed them at random (same commit green
  one CI run, red the next). They now assert on their own stderr with
  interpreter warning chatter filtered; anything else still fails. The
  issue's second half — the genuinely unclosed handles the warnings point at
  — is not hunted here and is recorded on the issue.

- **#562: the closed-issues gate binds a marker only when it is a comment.**
  The scanner matched `# closes: #N`-shaped text anywhere in a file and took
  the first occurrence, so a docstring *mentioning* the marker convention
  bound the issue to whatever `def` followed the docstring — `-k` then
  selected nothing and a passing regression suite reported as failed (the
  second false verdict from whole-file matching; the first was the `setUp`
  binding). The scan is tokenizer-backed now: only COMMENT tokens carry
  markers, prose and string literals are inert, and a file that does not
  tokenize falls back to the old behaviour rather than silently finding no
  test. The gate's own suite gains the docstring-trap case this shipped
  with.

## [5.3.0] - 2026-08-25


### Added

- **#471 / #537: a conditional edge now says so, in the plan and the diagram.**
  Two different things make a workflow edge conditional, and the plan object
  recorded neither — so `plan_workflow` rendered a guarded edge identically to an
  unguarded one, and `nodus graph show` drew both as plain arrows.

  ```
  edges:             [["build", "notify"], ["build", "verify"], ["build", "done"]]
  conditional_edges: [["build", "verify"]]          # step ... when reached("flaky")
  edge_conditions:   {"build->notify": ["failed"]}  # with { on: ["failed"] }
  ```

  Both are **additional keys**; `edges` and `levels` are untouched, so anything
  reading a plan keeps working. `nodus graph show` labels a filtered edge
  (`build -->|failed| notify`) and dashes a guarded one (`build -.-> verify`).
  A plain solid arrow means the default, `on: ["completed"]` — labelling every
  edge `completed` would be noise, so absence carries meaning, which
  `TASK_GRAPHS.md` now states rather than leaving to inference.

  `levels` is documented as a **superset** once guards exist: it is the
  topological partition, not a prediction of what will run.

- **#467: `writable_paths` — read-only context, editable files.** `allowed_paths`
  was a single flat list: a path was reachable for everything or for nothing.
  `_ensure_path_allowed(path, op_name)` took the operation's name and used it
  **only to phrase the error message**, never to decide, so "this tree is
  readable context, that subtree is editable" — the two-tier model every coding
  agent wants — could not be expressed.

  ```python
  NodusRuntime(
      allowed_paths=["/repo"],          # readable
      writable_paths=["/repo/src"],     # subset that may be written
  )
  ```

  CLI: `nodus run app.nd --allow-paths /repo --writable-paths /repo/src`.

  **Additive.** `writable_paths=None` means "everything readable", which is every
  release through 5.2.0, so a runtime that never asks for the split is unchanged.
  `[]` is a statement rather than an omission: it refuses every write and leaves
  reads alone. Both checks always run, so a writable path grants nothing
  `allowed_paths` does not already allow — and declaring one outside the read
  jail is refused at construction instead of silently ignored.

  **No environment variable, deliberately.** `NODUS_ALLOWED_PATHS` widens a
  *default* jail when the caller passed nothing; there is nothing to widen here,
  so a variable could only narrow, and write confinement that moves with ambient
  state produces a program that works locally and is refused in production with
  no difference in the code.

  **It does not cover subprocess children.** A subprocess's `cwd` and its
  stdout/stderr redirect targets are path-checked and obey both lists, but what
  the spawned program itself writes is the OS's business. With
  `allow_subprocess=True`, `writable_paths` scopes the runtime's writes only.

### Changed

- **#492: an unhonoured `worker:` declaration warns instead of running
  silently.** `step … with { worker: "hardened-sandbox" }` names *where* a step
  runs. With a dispatcher registered, an unsatisfiable name already failed —
  `WorkerPool.submit` waits for a worker advertising the capability and raises
  `No workers registered with capability: X`. Without one, the step fell through
  to in-process execution and reported success, so `worker: "gpu"` and
  `worker: "hardened-sandbox"` behaved exactly like no declaration at all.

  The check existed; only one of the two paths reached it. Since the thing being
  declared is an isolation intent, running it silently in-process is the worst
  available answer. It now warns, names both remedies, and announces the flag
  day: **this becomes an error in 6.0.0**, staged the way the concurrent-write
  conflict was in 5.2.0.

- **#492: `NodusRuntime(worker_dispatcher=…)`.** `vm.worker_dispatcher` was set
  only by `services/server.py`, so an embedded runtime could not honour a worker
  declaration at all — the declaration had no reachable meaning outside a
  server. Any object with a compatible `.submit` works.

- **#490: `nodus.toml` refuses what it does not read, and `entry` is real.** The
  manifest loader accepted any table and any key, read four of them, and threw
  the rest away without a word. Two of the three real `nodus.toml` files on
  record were, in consequence, entirely fictional — declaring `[project]`,
  `[runtime]`, `[workflows]` and an `entry`, none of which Nodus had ever read.

  A manifest is the worst place for a declaration to be accepted-and-ignored,
  because unlike a bad flag it produces no error and unlike bad code it produces
  no wrong answer. It just looks like configuration that worked. Loading one now
  fails with the unknown tables and keys named, plus a suggestion when one is
  close: `[project]` is told about `[package]`.

  The other half is what those manifests were reaching for. `entry` in
  `[package]` now selects the file `nodus run` starts from, relative to the
  project root; omitting it keeps the `src/main.nd` convention. It must resolve
  inside the project root — a manifest is data, and an `entry` pointing out of
  its own tree is refused at both the API and the CLI.

  Also fixed in passing: `nodus add` and `nodus remove` rewrite the manifest from
  parsed values, and did not carry `registry_url` across — so adding a dependency
  silently deleted a project's registry URL. Both keys now survive the rewrite.

### Fixes

- **#471: a step guard error blamed goal `until`.** `step b after a when (a < 5i)`
  was refused with ``goal `until` supports reached("label")…`` — naming a
  construct that appears nowhere in the program. Both clauses share a grammar and
  a parser, and the error named the parser's original caller. Each clause now
  names itself, and the step case points at the idiom that does work: record a
  checkpoint conditionally in the upstream step and guard on it.

  The guard grammar is **unchanged**. `reached()` takes a string literal so the
  complete set of checkpoints is known at parse time, which is what lets
  `nodus check` reject a typo'd label instead of leaving a step that silently
  never runs.

- **#478: `SyscallSpec.capability` is enforced.** Every syscall declared one,
  `syscall_list()` published it to any host that asked, and `call_syscall` never
  read the field — a policy denying `memory.write` watched
  `sys.v1.memory.put` succeed while the registry advertised
  `"capability": "memory.write"` on the way past.

  A syscall now reaches the policy **twice**, and the two are different intents:
  the `syscall` builtin carries the blanket `syscall` capability (#473), and the
  spec's own field is consulted before dispatch. So "no syscalls at all" and "no
  memory writes, whether spelled `memory_put` or `sys.v1.memory.put`" are both
  expressible. A refusal raises with `kind == "sandbox"` rather than returning an
  error envelope, which would make a capability refusal indistinguishable from a
  handler that failed.

  `register_syscall` also refuses a spec whose capability is missing or outside
  `ALL_CAPABILITIES`. Accepting a name the policy layer cannot express, then
  skipping it at dispatch, would be the same defect one layer along.

- **#473: a `CapabilityPolicy` that denied everything denied nothing.** The
  policy was consulted only for the four sandbox capability groups. Every effect
  surface that was not filesystem/subprocess/network/env — `tool_call`,
  `syscall`, `agent_call`, and the whole memory store — was invisible to it, and
  the vocabulary was closed, so there was no name to add them under:
  `DenyList("tool.invoke")` raised `unknown capability`.

  The chokepoint was never the problem. `VM.call_builtin` consulted
  `BUILTIN_CAPABILITIES` faithfully; the map never grew past the flags. Five
  capabilities are added — `tool.invoke`, `syscall`, `agent.call`, `memory.read`,
  `memory.write` — and the builtins behind them now reach the policy, with their
  arguments, so a policy can decide on *which* tool rather than merely whether.

  `action tool "x"` and `action agent "a"` are governed too. They lower to
  `__action_tool` / `__action_agent` without passing through `tool_call`, and a
  host can shadow neither, so gating one spelling would have left the DSL form
  uninterposable.

  **Additive**: a runtime with no policy behaves exactly as before.
  `ALL_CAPABILITIES` grows from five names to ten — it is closed, not fixed, so
  validate against the frozenset rather than a copy.

- **`FS_READ` was declared and attached to nothing.** It sat in
  `ALL_CAPABILITIES` from 5.0.0 with no builtin carrying it, so reads were
  invisible to a policy for the same reason the surfaces above were.
  `read_file`, `list_dir`, `path_exists` and the `hash_*_file` family now carry
  it. This is half of what issue #467 reports; the other half — a declarative
  read-only/writable split for `allowed_paths` — is unchanged, and that issue
  stays open for it.

- **Every builtin is now classified.** `NO_AUTHORITY_BUILTINS` names the 227
  builtins that carry no authority, grouped by why, and a test requires
  `BUILTIN_CAPABILITIES | NO_AUTHORITY_BUILTIN_NAMES == BUILTIN_NAMES`. A new
  builtin fails the suite until somebody decides which side it is on, so "is
  this governed?" stops depending on whether anyone remembered.

### Docs

- **The embedder runbook said the `allow_*` switches "default to permissive".**
  They have denied by default since 5.0.0. The paragraph was backwards for three
  releases in the document an embedder reads to configure confinement.

## [5.2.0] - 2026-08-23

### Fixes

- **#532: `nodus publish` silently ignored `--project-root` and published the
  CWD.** The flag has always been documented in `publish --help`, but was absent
  from the command's parse set, so `_parse_flags` swallowed both it and its value
  as positionals and the branch fell back to `os.getcwd()`. No error, no warning
  — the wrong directory went to the registry. Found while inventorying flags for
  the command table, which is the fix that generalises: a test now cross-checks
  every flag each command's help documents against the flags it actually parses.

- **#533: `nodus graph --help` and `nodus workflow --help` printed the generic
  stub.** Both commands carry a full hand-written help block — nine subcommands
  and ten examples in `workflow`'s case — inside their dispatch branch, where the
  central #353 `--help` guard made it unreachable. Same shape as the bug #353
  fixed, one layer along: centralising the guard without moving what it shadowed.
  Both blocks now live beside the command table, where the guard reads them, and
  the dead branches are gone. Bare `nodus workflow` still prints its help.

### Added

- **#485: folded state cells — `merge: "sum"`, `"append"` and `"union"`.** Two
  concurrent branches that read a cell, do something slow, and write it back
  silently lost one of the writes. Declaring a fold closes it:

  ```nd
  state counter = 0i with { merge: "sum" }
  state log = [] with { merge: "append" }
  ```

  **`+=` contributes; `=` is refused.** `counter += 1i` means *contribute one*,
  folded at the join — it never reads the cell, which is what removes the
  read-modify-write window. `counter = 5i` on a folded cell is a **compile-time
  error** caught by `nodus check`: a plain assignment names a *final* value, and
  two final values cannot be combined without double-counting. There is no
  reading of `counter = seen + 1i` that means "add one", so the form is rejected
  rather than reinterpreted. This is Option A from the issue, decided there.

  The policy is read from the `with { ... }` literal at compile time, so
  `merge:` must be a literal policy name — it decides what a write *means*, and
  that cannot be computed. A wrong contribution (a list to `sum`, a number to
  `append`) fails the step naming both.

  Two behaviours worth knowing. A contribution is not visible to a plain read of
  the same cell in the same step — it lands at the join, not at the statement. And
  a `checkpoint` *does* see pending contributions, because a resume from that
  label would otherwise contribute a second time.

  Folded cells no longer draw the concurrent-writer warning: two branches
  contributing is the feature, not the defect, since neither read the cell.

  **`union` also ships**, and its blocker turned out to be answerable from what
  the language already does. Sameness is ordinary Nodus `==`, which is structural
  for numbers, strings, booleans, `nil`, lists and maps at any depth. It is *not*
  structural for records -- `Record.__eq__` is `self is other`, with `datetime`
  and `duration` carved out -- so a list of records would deduplicate nothing and
  `union` would silently behave as `append`. Record elements are therefore
  **refused** in a union contribution, with a message naming the workaround and
  the underlying question (#545, filed).

  Deduplication keeps the first occurrence, which is what makes it
  batching-invariant: `dedup(dedup(a) + b) == dedup(a + b)`. It borrows
  `VM._nodus_eq` rather than Python `==` or a `set`, because Nodus equality
  coerces int/float and refuses bool/int (`1 == 1.0` is true, `true == 1` is
  false), and lists and maps are not hashable. Re-implementing those rules beside
  the originals is the duplication that drifts.

  The fold set stays closed rather than taking a user function: `sum` and
  `append` are batching-invariant (`fold(fold(s, xs), ys) == fold(s, xs + ys)`),
  so a resume that regroups writes produces the same total by construction rather
  than by the author's contract. Pinned by test.

  **Not everything on #485.** An undeclared cell still defaults to last-write-wins
  with a warning; making `once` the default is step 4 and would break workflows
  whose branches legitimately agree. The barrier policy is untouched.


- **`nodus graph show <file> [--format mermaid|dot] [--output FILE]`.** Renders a
  planned task graph as a diagram instead of JSON. The plan object was already
  there — `plan_workflow` / `plan_graph` have always returned nodes, edges and
  parallel levels — so this adds no information, only a projection other tools
  read. DOT emits each parallel level as a `rank=same` group, so the steps the
  scheduler actually runs concurrently line up visually.

  **Known issue — #537.** An edge means "B depends on A". A step's `on: [...]`
  dependency-outcome filter is deliberately **not** drawn, because the plan does
  not record it and an unconditional arrow for a conditional edge is a lie the
  diagram tells convincingly. A step that runs *only when its dependency failed*
  therefore renders identically to one that runs on success. The fix is to carry
  the condition in the plan, not to guess at it in the renderer.

- **`nodus doctor`** — reports what the environment actually resolves to: the
  package path and version that `import nodus` loads, whether that is a checkout
  or an installed distribution, whether the two disagree, the interpreter,
  optional extras that change runtime behaviour by their presence (`nodus-retry`),
  the project manifest, and the accumulated workflow-store size (#380). `--json`
  for scripting; exits 1 only on an error-level finding.

  The version-gap check is the point: a `.venv` install shadowing a newer `src/`
  checkout produces behaviour that contradicts the code you are reading, and
  nothing in normal output says which tree ran. Note it derives the package
  directory from a *submodule*, not `nodus.__file__` — the repo-root `nodus.py`
  shim occupies that name when the CWD is the checkout root.

  **Known issue — #535.** It cannot diagnose that gap until it ships: against an
  installed package the command does not exist, which is the environment the gap
  appears in. `CLAUDE.md`'s existing `--version` re-check advice stays correct
  until a release carries `doctor`.

  **Doctor never writes.** It does not create `.nodus/`, touch the cache, or
  migrate anything; a diagnostic that mutates what it diagnoses is worse than
  none, and this is the command reached for when an install is already broken.
  Pinned by `test_doctor_does_not_write`.

- **`nodus completion <bash|zsh|fish|powershell>`** — completion scripts
  generated from the command table, so a command or flag added there is
  completable without updating a second list. Hidden legacy aliases are not
  offered. The script is written as **bytes**: a text-mode stdout on Windows
  rewrites `\n` as `\r\n`, and bash rejects the result outright with
  `syntax error near unexpected token $'{\r'`.

  **Known issue — #536.** Verification is uneven: `bash` is syntax-checked and
  functionally exercised in the suite; `powershell` was verified by hand and has
  no test; `zsh` and `fish` get structural and quoting assertions only, because
  neither shell is installed on the development or CI machines. Since the only
  execution class is guarded on `bash`, a machine without it verifies nothing
  executable.

### Changed

- **#485 step 4: the concurrent-write warning fires only when an update was
  actually lost.** It used to warn whenever two unordered steps wrote one cell,
  which included the case where both wrote the same constant and nothing was
  lost. That noise is what teaches people to ignore the warning that matters.

  It now warns when either:

  - the writers **disagreed** — different values, one was overwritten; or
  - a writer **read the cell before writing it** — a read-modify-write, which
    loses an update whatever the values are.

  **The second signal is the load-bearing one, and value comparison alone is
  wrong without it.** Two branches doing `counter = seen + 1i` from the same base
  both write `1`: the values agree *precisely because* an update was lost. That
  is this issue's own reproduction, and it falsified the first implementation —
  the read-before-write check exists because of it.

  Not breaking: nothing that ran now fails, and a class of false positives
  stopped. **The remaining warning becomes an error in 6.0.0**, which the message
  says, along with both fixes — a fold to combine the writes, or `merge: "any"`
  for deliberate last-write-wins. Recorded in
  `docs/governance/COMPATIBILITY.md`.

  **The default stays `any`, deliberately.** #485 proposed defaulting to `once`.
  `workflow`/`step` are *Mostly Stable*, where "breakage is avoided but not
  guaranteed" — turning working programs into errors is not the minor refinement
  that tier permits, and it needs the major cycle plus the deprecation signal
  this change starts. Making the warning precise first is also what makes the
  error defensible later: it can now only fire on a genuine lost update.


- **Workflow state writes are recorded per step.** Key, value
  and order, closed when the step ends — step 2 of the write-merge work in #485,
  which this does **not** close. Nothing acts on the record yet — the
  write still lands exactly when it always did — and step 3 turns it into a fold
  at the join, under the emission model decided on the issue (`+=` contributes,
  `=` is refused for a folded cell).

  `TrackedState` already knew *who* wrote each key, which is enough to warn and
  not enough to merge; it now also keeps *what* they wrote, for the duration of
  the step, via `begin_step` / `end_step`. The close is called from all four
  paths a task can stop running by — success on either execution path, failure,
  and suspension at a `workflow_wait` — and each is covered separately, because a
  record left open would make a step's writes invisible to the merge that will
  read it: the same silent loss #485 is about, reintroduced by its own fix.

  **This deviates from the plan on the issue, on evidence.** The scoping comment
  proposed a per-task overlay that steps read *through* — a snapshot at step
  start, applied at step end. Implemented, it turned a correct program into a
  wrong one:

  ```
  step a { counter = counter + 1i }
  step b { counter = counter + 1i }
  ```

  With no suspension the cooperative scheduler runs these one after the other, so
  `b` reads what `a` wrote and the answer is 2. Snapshotting at step start makes
  both read 0 and the answer 1 — introducing the very lost update the issue is
  about, in the one case that did not have it. And the fold does not need it:
  under `merge: "sum"`, `counter += 1i` contributes `1` from the expression, not
  from reading the cell. Read isolation is a separable property with its own
  cost and is left to its own decision rather than smuggled in here.

  Same reason a checkpoint still sees the running step's own writes:
  `x = x + 1i; checkpoint "l"` has always recorded the incremented value, and a
  resume from that label must not run the increment twice.

  **#485 is not fixed by this** and the tests say so — the lost update is still
  lost and still warned. This is the machinery the fix needs.


- **The CLI command surface is data.** `main()` declared each command's flags
  inline in its own dispatch branch — 47 `_parse_flags(...)` call sites, ten of
  them repeating `{"--path", "--project-root"}` as a bare literal at the call.
  That is the recurring shape this codebase keeps hitting: a correct declaration
  on one path, with siblings free to drift. It had already drifted (#532).

  The set is named once now, in `src/nodus/cli/commands.py`, and the global help,
  per-command help, flag parsing, the `--help` guard registry, and shell
  completion are all projections of it. `cli.py` drops from 2,486 to 1,991
  lines and no longer imports `re` — the old `_command_summary()` recovered each
  command's usage by regex-scraping the rendered help text, which the table makes
  unnecessary.

  Byte-compared against the previous output: every pre-existing help row is
  unchanged. `tests/test_cli_command_table.py` asserts on the **source** of
  `cli.py` that no branch re-declares a flag literal, because a behaviour-only
  test passes on whichever branch is already correct.

### Performance

- **#522: the VM no longer retains an event per function call and return.**
  The event bus appended to an unbounded list whether or not anything would read
  it, and the VM emits one event per call, per return, and per 100 instructions.
  On a compiler workload (`examples/expr_compiler.nd`, 400 expressions, 1.96M
  instructions) that was **206,382 retained objects for a run that printed one
  line** — 58% of everything it allocated — with no consumer on the default path.

  Measured on the same machine, before and after:

  | | before | after |
  |---|---:|---:|
  | throughput | 227,401 instr/sec | **477,417 instr/sec** (2.10×) |
  | events retained | 206,382 | **0** |
  | live memory | 80.2 MB | **0.4 MB** |
  | attributed to `runtime_events.py` | 46.4 MB (58%) | **0.0 MB** |

  Two changes. Retention is a bounded `deque` — 50,000 by default,
  `NODUS_EVENT_HISTORY` to change it, `0` to keep none while still feeding sinks.
  And `vm_call` / `vm_return` / `vm_instruction_batch` are emitted only when
  something can observe them: a sink is attached — which is what
  `--trace-events`, `--trace-json`, `--trace-file` and the DAP debugger do — or a
  host asks via `record_vm_events` / `NODUS_TRACE_VM_EVENTS=1`.

  The speedup exceeds the 1.5× the issue predicted because the guard sits
  *before* the `RuntimeEvent` is constructed. `emit_event` used to build the
  object and its `data` dict and then decide whether to keep it, so a suppressed
  event still cost an allocation. A test pins that it is never built.

  **The aggregate is unaffected.** `function_calls`, `returns` and
  `instructions_executed` are counters maintained independently of the bus and
  are what `get_execution_stats()` reports; suppression changes what is kept,
  never what happened. A test compares a default run against one recording
  everything and asserts the counts are identical.

  `RuntimeEventBus.wants(event_type)` is the single place the decision lives. The
  VM had three emit sites each deciding for itself — the shape `CLAUDE.md` warns
  about — and they consult it now rather than re-implementing it, pinned by a
  source assertion because a behaviour-only test passes as long as one of the
  three is right.

  Note for anyone reading `runtime_events()` from a Nodus program or the HTTP
  endpoint: the VM bookkeeping types are absent by default, and the window is
  bounded. Neither was ever in the documented event contract —
  `RUNTIME_EVENTS.md` does not list them among the types it describes.

### Tooling

- **#528: the dependent-suite gate now says what to look at when it goes red.**
  `tools/check_dependent_suites.py` is Gate 10 step 0 — the check between a build
  and PyPI, added because 5.0.3 shipped a broken `nodus-sdk`. It printed a count
  and "do not publish", and nothing else. That instruction could neither be acted
  on nor dismissed without leaving the tool and re-running the companion by hand:
  the manual step the gate was written to replace, and a path whose natural end is
  re-running until green.

  A red run now prints each failing pytest node id (`FAILED` and `ERROR` alike,
  so a collection failure names the file that would not import), marks which of
  them match a recorded flake in `tools/dependent_flakes.json`, and writes full
  output *including tracebacks* to `.dependent-suites/<companion>.log`. Triage no
  longer requires a re-run. The suites now run with `--tb=short -rfE` rather than
  `--tb=no`; `-r` is passed explicitly because a companion's own pytest config
  could otherwise decide whether the summary this parses exists at all.

  **A recorded flake never turns a red run green.** It changes the exit code from
  1 to 3 and changes the advice — *re-run these serially before deciding* — and
  that is all. Exit 3 is not a pass. Letting a listed test through would rebuild
  "re-run until green" one level up, which is the failure this process exists to
  prevent, so the manifest is a triage aid and is documented as one. Every entry
  requires a stated reason, checked by test.

  New exit code **3**; 0, 1 and 2 keep their meanings. `--retry-failed` re-runs
  only the failed tests and reports both results — opt-in rather than automatic,
  and unable to change the verdict.

- **`nodus_gate --versions` — prose that quotes the version files is now checked.**
  A version string in prose has gone stale in three consecutive release cycles.
  CLAUDE.md named the failure in writing — *"No gate checks version strings"* —
  and it kept happening, because the response each time was a longer list of
  places to check by hand.

  Three checks. `version.py` vs `pyproject.toml`. Every claim declared in
  `tools/version_claims.json` against what it must equal. And a **discovery
  sweep** for claim-shaped lines nobody registered, so a new one cannot hide.
  The first two fail the gate; the sweep is advisory.

  Claims are declared rather than grepped because *"X is current"* goes stale and
  *"as of X"* does not — README's release history names 5.0.4, 5.0.3, 5.0.1 and
  5.0.0 and is correct forever — and no pattern over version tokens can tell the
  two apart. The sweep exists so declaring them stays honest: on its first run it
  found a **fourth** nodus-lang claim in `ECOSYSTEM_READINESS_ASSESSMENT.md`,
  where CLAUDE.md's hand-maintained list said three.

  It reads `version.py` as **text and never imports `nodus`**. Importing would
  resolve through `sys.path`, so an installed `nodus-lang` shadowing the checkout
  would have the gate compare docs against the wrong version — silently, and in
  the direction that hides a real mismatch. Pinned by an AST-level test.

  Included in `--all`. **Re-run it after the version bump**: at Gate 1 it compares
  prose against the version it already matches and passes by construction, which
  is the same shape as the `--closed-issues` trap already documented.

- **First catch, fixed in the same PR.**
  `ECOSYSTEM_READINESS_ASSESSMENT.md` pointed at `docs/evals/v4.0.2/CREATOR_VALIDATION.md`
  as "most recent Gate 10 results" — six releases behind, with
  `docs/evals/v5.1.0/` present. Nothing updated it when a release wrote a new
  record. That claim type (`latest_eval_version`) is now checked against the
  newest `docs/evals/vX.Y.Z` directory, ordered numerically so v5.1.0 sorts above
  v5.0.10.

## [5.1.0] - 2026-08-20

### Fixes

- **#521: `run_source` runs the source it is given.** If `filename` named an
  existing file, `run_source` read that file and **discarded the `source`
  argument**, returning `ok=True` with the other program's output. Which program
  ran depended on the process CWD and on what happened to be sitting in it.

  `filename` is a label — it is what error messages interpolate, and
  `embedding-nodus.md` says so under a heading called "Passing a filename",
  illustrated with `filename="myscript.nd"`. So a host following the guide was
  told the safe thing and given the unsafe example. The docstring's *"the module
  loader reads it directly (allowing relative imports)"* was the only warning, and
  it does not read as *your source is ignored*.

  A real path still resolves relative imports against its directory — that is the
  half worth keeping, and deleting the branch outright would have broken it. It no
  longer selects the program. `run_file` is unchanged and is still how you run a
  file; it already read the file itself and forwarded the text, so the loader's
  re-read was thrown away and its docstring's claim to be
  `run_source(open(path).read(), filename=path)` was true only by accident.

  **Two paths, as usual.** The bytecode cache is keyed on path + mtime, which
  identifies *the file* — so a warm entry for `x.nd` would still be served to a
  caller passing different source under that name, and fixing only the branch in
  `embedding.py` leaves that live. Both cache-consult sites now route through one
  predicate that asks whether the source *is* the file's content. Deciding by
  comparison rather than by a flag each call site sets is deliberate: the CLI
  legitimately passes a file's own text and must keep its cache, so the question
  is not "did the caller supply source" but "is it the same source".

  Guarding the read alone was not enough either — that was caught mid-fix by a
  probe rather than by reasoning. Compiling a differing source under the file's
  name **wrote** an entry under the file's key, so the next `run_file` got the
  caller's program. The write is gated on the same predicate.

  Present since **v0.4.0** (`c245d31`), so every published release. No first-party
  companion passes `filename=` to `run_source`, so nothing we ship was affected.

- **#518: `counter += 1i` now reaches workflow state.** Compound assignment to a
  `state` cell inside a step body did not lower at all. A `state` cell is not a
  real variable — the lowering rewrites reads and writes of it into operations on
  a hidden map — and the rewriter knew `=`, `x[i] =` and `x.f =` but had never
  heard of `+=`. So the write passed through untouched, resolved as a local that
  was never declared, and read `nil`:

  ```
  Type error at w.nd:3:25: Cannot add nil and int
  ```

  Accumulating into workflow state is the archetypal use of `+=`, and the error
  blamed arithmetic rather than the rewrite that never happened. `nodus check`
  reported `OK`. The workaround — write `counter = counter + 1i` — worked, which
  is what kept this quiet: the two forms are documented as equivalent and are,
  everywhere except here.

  Three of four again, so the fix is the #487 fix: **`ASSIGNMENT_FORMS` in
  `ast_nodes`** names the set. These genuinely need different rewrites, so unlike
  `FLOW_DECLARATIONS` there is no shared answer to give — what the tuple buys is
  the failure. `tests/test_state_compound_assign.py` demands a worked sample per
  member, so a fifth form fails the suite until somebody has decided what it means
  for a `state` cell.

  The source assertion walks *identifiers*, not `Var` nodes, deliberately:
  `CompoundAssign` carries its target as a bare `str` with no `Var` anywhere, so a
  Var-only walk would have passed on the unfixed tree. Verified against it — only
  the `CompoundAssign` subtest goes red, so the walk discriminates rather than
  failing everything.

- **#516: the SQLite workflow store closes its cursors instead of relying on
  refcounting.** `conn.execute(...)` returns a cursor; left unreferenced, CPython
  frees it at once and finalises the statement. A runtime without refcounting
  keeps it alive until the next GC, so the statement is still open at commit:

  ```
  sqlite3.OperationalError: cannot commit transaction - SQL statements in progress
  ```

  The store was depending on *when CPython happens to free an object* for
  correctness — a latent defect there too, not a foreign-runtime quirk. All twelve
  query sites now route through three helpers that own the cursor from creation,
  so it closes on every exit including a statement that raises. A test asserts no
  call site bypasses them, because on CPython an unclosed cursor is invisible.

  Found by running the suite on PyPy while measuring throughput for #173: nine
  tests failed there, every one from this single cause. They pass now.

- **#487: `goal … over …` can now be used from inside a function.** `workflow` and
  the plain `goal` form both bound the name they declare; the stopping-condition
  form did not, so calling it from inside a function — the normal place to call it
  from — failed with `Undefined variable`, and the v5 flagship construct only
  worked at top level.

  The compiler's own hoisting pass had the case all along. **Three other places
  that register a declared name did not** — `runtime/module_loader.py`,
  `tooling/loader.py` and `tooling/analyzer.py` — which is why the name was
  "defined somewhere" and simultaneously absent from the module's defs, and
  `ensure_name_access` refused it.

  That is the recurring shape in `CLAUDE.md`: a correct mechanism with sibling
  paths that bypass it.

  Adding the missing case to each site fixed the instance and left the class — four
  places enumerating node types independently drift again the next time a form is
  added. They now share one answer: **`FLOW_DECLARATIONS` and `declared_flow_name`
  in `ast_nodes`**, with each site keeping its own action (define a symbol, add to a
  defs set, bind a type) and none of them enumerating.

  The tests drive off that tuple rather than grepping the files, so a form added to
  it fails until every site handles it. One of them exercises the tooling collector
  directly, because the end-to-end tests do not reach it: while consolidating, an
  unimported name sat in `tooling/loader.py` and every behavioural test still
  passed. Only `ruff` caught it, and a linter is not evidence that a path works.

- **#502: a timed-out step now runs its `finally` blocks before it is dropped.**
  `EXECUTION_INVARIANTS.md` **I-VM-06** states that `finally` blocks always
  execute. The scheduler discarded a timed-out coroutine where it stood, so they
  did not — a step holding a lock, an open transaction or a spawned subprocess
  lost its release in exactly the circumstances cleanup exists for.

  `timeout_ms` is the sharp case: it is a documented step option whose whole
  purpose is to bound a step that might hang, so a user who bounds a hanging step
  *and* wraps its resource in `try/finally` had done everything the documentation
  asks and still leaked.

  The coroutine is now resumed once more with a cancellation in flight, unwinds
  through its pending `finally` blocks, and then delivers the timeout exactly as
  before. Bounded by the same step budget as any other resume, so a `finally`
  that loops cannot turn a timeout into a hang.

  **A `catch` cannot swallow the deadline.** While cancelling, `handle_exception`
  refuses to enter a catch handler: `finally` runs, `catch` does not. Unwinding
  with an ordinary error would have let a step absorb its own timeout and carry
  on past the bound it was given.

  A step with no pending handlers takes the original path untouched — no extra
  resume, no behaviour change for the common case.

  The other trigger, a sibling step failing, was fixed earlier in this cycle by
  draining the run rather than tearing down the scheduler.

- **#469: a workflow started through `NodusRuntime` can now be resumed in another
  process.** `vm.source_code` is what `_rebuild_workflow_graph` recompiles to resume
  a run, and only `tooling/runner.py` and `dap/server.py` set it. Every embedded run
  therefore recorded `workflow_source_code: None`, so one `resume_workflow` call meant
  three different things depending on how the run had started:

  | entry point | resume replayed |
  |---|---|
  | `nodus run`, `nodus dap` | the source stored with the run — edits ignored |
  | `NodusRuntime.run_file` | whatever was on disk at resume time — edits picked up |
  | `NodusRuntime.run_source` | nothing; the run could not be resumed at all |

  All three are pinned now: **a resume replays the source the run was planned
  against.** Re-executing against the program the run was planned for is what makes
  checkpoint-restore mean anything, and it is the only reading compatible with a
  determinism boundary (#494).

  Same-process resume always worked — it succeeds off the in-memory graph registry
  and never reaches the rebuild — which is why this went unnoticed.

  `source_code` is now a `VM` constructor parameter beside `source_path` rather than
  an attribute assignable only afterwards. That is the actual fix for the class of
  bug: an entry point could pass `source_path`, look complete, and record no source.

  **Behaviour change for embedders:** `NodusRuntime.run_file` no longer picks up
  edits made between a run and its resume.

### Added

- **A `state` cell can declare how it merges and whether it is durable — D6.**

  ```nd
  state attempts = 0i  with { merge: "once" }
  state client   = nil with { durable: false }
  ```

  Same `with { ... }` form steps take, so no new syntax and the policy stays
  inspectable data. Two axes, **not three**: an earlier framing had typing here as
  well, but #479 is about untyped *step outputs* and hand-written tool schemas and
  never mentions state — the `: type` slot stays free for a separate decision.

  **`merge`** — what happens when two steps the graph does not order write the
  same cell:

  | value | meaning |
  |---|---|
  | *(undeclared)* | last write wins, and a warning names both steps |
  | `"any"` | last write wins, warning silenced |
  | `"once"` | a second concurrent writer is an error |

  Declaring `"any"` changes no behaviour — it says *I know these branches agree*,
  and silencing the warning by stating that is the point. An undeclared cell keeps
  warning, since that warning is the only thing between a lost update and silence.

  **Folding is not available**, deliberately. `sum` / `append` / `union` need a
  branch to contribute a value the runtime applies at the join rather than
  assigning into a shared slot — a change to what a state write *is* (#485).
  `merge: "sum"` is refused where it is written, with that reason, rather than
  quietly behaving as last-write-wins. When it lands it should stay a closed set:
  a fold must be batching-invariant or a resume that regroups writes produces a
  different total, silently.

  **`durable: false`** keeps a cell out of the checkpoint (#498). A cell holding a
  live handle has no meaning after a resume, and every cell was previously
  persisted — so a value `json` could not encode killed the run at the first
  checkpoint. A non-durable cell is **absent** from restored state rather than
  restored as `nil`, because a `nil` would look like a value the workflow had set.

  No new opcodes; `BYTECODE_VERSION` is still 4.

- **Concurrent writes to one state key are now reported instead of silently losing
  one.** Two fan-out branches that read a `state` key, yield, and write it back
  lose one of the writes: the run reports `ok`, nothing appears in `failed`, and
  the value is wrong (#485).

  ```
  warning: steps a and b both wrote state 'counter' while running concurrently;
  only b's write survives. If they each read it first, one update was lost.
  ```

  Also emitted as a `workflow_state_write_conflict` event.

  **This reports; it does not repair.** Repairing means changing what a state
  write *is* — a branch contributing a value the runtime applies at the join,
  rather than assigning into a slot another branch is halfway through reading.
  That is a state-model change, and it wants deciding alongside the type (#479)
  and durability (#498) axes that attach to the same declaration. Turning a
  silent wrong answer into a loud one is the half that is cheap now.

  **The test is structural, not temporal.** A first attempt compared the recorded
  start/finish timings and flagged a plain sequential `a → b → c` writing one key:
  instant steps share a millisecond timestamp, so every interval overlaps every
  other. Wall-clock cannot separate "sequential and fast" from "concurrent";
  dependency order can, exactly.

  **It warns before the bug happens.** Two independent steps that happen to be
  serialised — because neither yielded — are still reported. That is deliberate:
  the cooperative scheduler serialises a step body with no suspension, so the
  obvious test passes and teaches you concurrent state writes are safe. They are
  safe until a step does something real, and the warning has to arrive before the
  step grows its first `sleep` or agent call.

  A warning rather than an error, because two branches writing one key can be
  deliberate when the author knows they agree — and there is currently no way to
  say so. Once a declaration exists, the default can tighten.

- **A step can carry a guard — `step ship after review when reached("approved")`.**
  Workflow edges were unconditional, so data-dependent branching was expressible
  only *inside* a step body, where the graph cannot see it: `plan_workflow` reported
  the same levels regardless of what the run would do (#471).

  The guard takes the **same restricted predicate grammar** as a goal's `until` —
  `reached("label")` composed with `&&`, `||`, `!` and parentheses — and for the
  reason already recorded in the parser: a general expression would be compiled
  code, invisible to `plan_workflow`, and would make the checkpoint check
  best-effort. Restricted, the predicate stays *data*, so a guard naming a
  checkpoint its workflow never records is a **compile error**:

  ```
  step 'deploy' waits on checkpoint "aproved", which 'deployment' never records.
  It records "approved".
  ```

  A step whose guard does not hold is **`skipped`**, and the skip **cascades**:
  a step whose dependency was skipped is skipped too, since `after` reads as
  *needs*. `on: ["completed", "skipped"]` runs it anyway.

  That default is Airflow's rather than Argo's, and it is a deliberate departure
  from what the issue's earlier analysis suggested. Argo treats a skipped upstream
  as *satisfying* the dependency because it has no way for the downstream task to
  say otherwise; Nodus now does, so the safe default plus an explicit escape is
  available and the surprising default is not needed.

  `when` is contextual, so it stays usable as an identifier. No new opcodes;
  `BYTECODE_VERSION` is still 4.

  **`plan_workflow` becomes a superset once any step carries a guard** — every step
  that could run, not every step that will. It remains exact about structure, and
  every step still reaches a reported status.

- **A step can declare which dependency outcomes satisfy its join — `with { on: [...] }`.**
  `step b after a` has always meant *and a produced a value*. That is a join policy,
  and it was the only one, so the cleanup step every pipeline needs — run this when
  the deploy fails — could not be expressed in the graph at all (#475).

  ```nd
  step rollback after deploy with { on: ["completed", "failed"] } { ... }
  ```

  Valid outcomes are `completed` and `failed`: the two a dependency can reach while
  the run is going. `upstream_failed` and `cancelled` are conclusions drawn once the
  run winds down, so a step waiting on one could never become ready — accepting them
  would ship a knob that silently never fires. An outcome outside the vocabulary is
  refused where it is declared rather than quietly never matching.

  The default is `["completed"]`, so existing workflows are unchanged.

  Three consequences worth knowing:

  - **A step whose condition is not met reports `omitted`, not failed.** That is
    distinct from `upstream_failed` — a decision excluded me, versus something above
    me broke — and keeping them apart is the point of declaring a policy at all. It
    also means such a step no longer turns the run into a "Missing task dependencies"
    error, which is what a step left pending used to do.
  - **Fail-fast exempts a step that opted in.** A failure otherwise stops the run
    scheduling new work, which would make `on: ["failed"]` unreachable in exactly the
    situation it exists for.
  - **A failed dependency passes `nil`**, since it produced no value. The step is not
    told *why*; that belongs with the partial-success envelope (#468).

  No new syntax, no new keywords, and no opcode change — `with { ... }` and the
  option-key validation already existed, and the policy is data, following the
  precedent set by a goal's `until` predicate. `BYTECODE_VERSION` is still 4.

  This answers the second half of #475. The first half — whether an independent
  branch should run at all after a sibling fails — is still open, and is now visible
  in the result as `cancelled` rather than silent.

- **A resume says so when the file has changed since the run started.** Pinning is
  the right rule but a trap when it is silent — the natural debugging loop is *the
  workflow failed, so edit the step and resume*, and the edit appears to do nothing.
  A resume whose stored source differs from the file now writes a warning to stderr
  and emits a `workflow_source_drift` event:

  ```
  resume: 'w' is replaying the source stored when the run started; wf.nd has changed
  since and those edits are not in this run. Start a new run to pick them up.
  ```

  Reported rather than refused: a resume that stops working because someone touched
  the file would be worse than one that explains itself.


- **Every task in a run now reports a status — `statuses` and `task_statuses`.**
  A failing run produced four distinguishable outcomes and named one of them:
  `failed` listed the step that threw, and anything that never got a turn was simply
  absent from the result. The two new keys mirror how `steps` and `tasks` are keyed
  (by step name and by task id):

  | status | meaning |
  |---|---|
  | `completed` | produced a value |
  | `failed` | threw, retries exhausted |
  | `upstream_failed` | a transitive dependency failed |
  | `skipped` | its guard was not satisfied |
  | `omitted` | a step it depended on was skipped |
  | `cancelled` | never started — the run had already failed |
  | `abandoned` | still running when the run ended |

  The vocabulary is limited to distinctions the runtime can actually draw. When this
  entry was first written that was five values, and it said `skipped` and `omitted`
  waited on a conditional-edge design — then step guards landed in this same release
  and made both drawable, so they ship here too. `omitted` is the transitive closure
  of `skipped`, the way `upstream_failed` is of `failed`.

  `cancelled` is the open half of #475 made visible: whether an independent branch
  should run anyway is a design question, and it is easier to answer when the result
  says which steps it applies to. `abandoned` should be unreachable on the failure
  path after the change above — if it appears, something dropped a coroutine without
  unwinding it.

  Additive only: existing keys are unchanged and callers checking `failed` are
  unaffected.

### Changed

- **A failed step no longer tears down the scheduler: the run drains, then reports.**
  A terminal step failure told the scheduler to break its loop, which dropped every
  other coroutine where it stood. A healthy independent branch that was mid-execution
  was abandoned — its remaining statements never ran and its `finally` never
  executed, so a step holding a lock or an open transaction lost its release in
  exactly the circumstances cleanup exists for. That contradicted runtime invariant
  I-VM-06 (`finally` blocks always execute); see #502, whose other trigger — a step's
  own `timeout_ms` — is unchanged and still open.

  The failure now stops the run from *advancing* without stopping it *finishing*:
  no new work is scheduled, and whatever is already in flight runs to completion
  before the run reports. This is Argo's `failFast: true`, which is stricter than
  #475 asks for and looser than what shipped.

  Nothing was added to hold work back — `spawn_task` has always refused to schedule
  once a failure is recorded. Only the loop teardown was wrong.

  Two visible consequences: a failing run takes as long as its slowest in-flight
  step rather than returning immediately, and `steps` now includes work that
  finished after the failure.

### Tooling

- **`nodus_gate --consumers`: which non-PyPI consumers a release has left behind.**
  Stage 6's downstream sweep detects drift by hashing published sdists and wheels,
  so anything not on PyPI is invisible to it — and two things are: `nodus-vscode`
  (a Marketplace VSIX) and `nodus-run-action` (a GitHub Action). Both have shipped
  stale with nothing to notice. Documented as Gate 3c.

  Each consumer records in `tools/consumers.json` the fingerprint of whatever it
  must stay in step with, measured in *this* repo when it was last published. When
  the live value moves, the consumer needs republishing:

  ```
    [--] nodus-vscode (0.1.2) — NEEDS REPUBLISH
         keywords moved: 8670d9baf85b0313 -> 602761bf77ebb21e
    [--] nodus-run-action (v1.0.0) — NEEDS REPUBLISH
         nodus_version moved: 4.0.5 -> 5.0.4
  ```

  It reads **no sibling checkout and makes no network call**, which is the whole
  design. Gate 3b's keyword-highlighting check does read the `nodus-vscode`
  grammar, and therefore skips on CI where the checkout is absent — which is
  exactly how the `when` keyword shipped unhighlighted. A check that cannot run
  where merges are gated is not a check.

  **Advisory**: it prints and exits 0, so a stale consumer does not block an
  unrelated merge; `--strict` makes it fail. A manifest that cannot be read is
  always a failure, and a `tracks` value the phase cannot measure is an error
  rather than a silent skip.

  Both consumers were flagged on the gate's first run, and both have since been
  republished — **nodus-vscode 0.1.3** (highlights `when`) and
  **nodus-run-action v1.0.1** (README pins 5.0.4, `v1` moved). The manifest
  records those, so the gate now reports 2/2 in step.

## [5.0.4] - 2026-08-17

### Fixes

- **5.0.3 broke `nodus-sdk` at construction.** `NodusRuntime.__init__` assigned
  `self.memory_store` (#185), and `nodus_sdk.NodusSDKRuntime` subclasses it with
  `memory_store` as a **read-only property** returning its own vector store — a
  different concept from Nodus script memory. Every construction raised:

  ```
  AttributeError: property 'memory_store' of 'NodusSDKRuntime' object has no setter
  ```

  nodus-sdk went from 99 passed to **29 failed, 10 errors**. The store is now held
  privately as `_memory_store`, leaving the public name free; nodus-sdk is back to
  99 passed with no change needed on its side, so the fix reaches users through a
  nodus-lang release rather than requiring every companion to move.

  Two things worth keeping from it: a base class adding a public attribute can
  break a subclass that made the same name a property, and taking a name already
  used downstream for a different concept is how you get there.

### Tooling

- **`tools/check_dependent_suites.py`, and Gate 10 now runs it before the upload.**
  Gate 10 validates nodus-lang against itself and passed 5.0.3 cleanly — 32
  adversarial probes, all green. Nothing in it executes a *dependent*. Stage 6
  does, and caught this, but Stage 6 is post-publish and PyPI is immutable, so the
  break was found one release too late.

  Running the six dependent suites is now step 0 of Gate 10. A missing checkout
  exits 2 rather than passing: an unrun suite covers nothing.


## [5.0.3] - 2026-08-17

### Fixes

- **#185: two `NodusRuntime` instances in one process shared guest-writable memory.**
  `GLOBAL_MEMORY_STORE` was bound at import and shared by every runtime, so in a
  multi-tenant host — the nodus-sdk FastAPI bridge, say — one request's script
  could read another's. Verified before the fix:

  ```python
  rt_a.run_source('memory_put("secret", "password123")')
  rt_b.run_source('print(memory_get("secret"))')      # -> password123
  ```

  Each runtime now gets its own store. Sharing is still available, deliberately:
  pass `memory_store=` to hand two runtimes the same one, or
  `share_process_state=True` to restore the previous behaviour in one word. A bare
  `VM` and the CLI keep the process-global store — single-tenant by construction,
  so changing them would be churn without a threat model.

  **Agents are deliberately *not* isolated**, though the issue groups them with
  memory as "similar process-level scope". They are not the same: a guest script
  *writes* memory (`memory_put` is a builtin), but cannot register an agent at all
  — the only agent builtins are `agent_call`, `agent_available` and
  `agent_describe`, and registration is host-only from Python. So a shared agent
  registry holds what the *host* put there, and isolating it by default would break
  the ordinary `register_agent(...)` then `run_source(...)` flow — it broke 11
  existing tests when tried — to prevent a leak guests have no way to cause. Hosts
  that do want per-tenant agent sets pass `agent_registry=`.

- **#390: workflow state was process-global with no owner.** Every workflow builtin
  resolved the runner through `get_default_workflow_runner()`, so the VM had no
  handle on which runner it belonged to, and any two participants in a process — a
  service, an embedded runtime, a test — shared one store, one graph registry and
  one sweeper thread with no way to tell whose run was whose.

  Four separate bugs in #376 traced back to this, and each was fixed with a
  *timing* defence (`min_idle_ms`, claim-before-rehydrate) against a *structural*
  problem. Ownership makes the class unreachable rather than individually
  patchable: a sweeper that can only see its own runner's runs cannot adopt
  someone else's.

  A VM now resolves its runner from context (`VM.resolve_workflow_runner()`), and
  `RuntimeService` threads its own runner into every VM it builds — previously
  eight separate `VM(...)` constructions, now one factory, so a ninth call site
  cannot forget. `NodusRuntime(workflow_runner=…)` injects one for embedded use.

  The fallback is kept: a VM with no runner uses the process-global one, so a bare
  embedded runtime and the CLI behave exactly as before and no embedding API
  breaks. Tests assert on the *source* as well as the behaviour — a sixth builtin
  reaching for the global directly fails the suite, which a behaviour test would
  not catch while the other five stayed routed.


- **#424: a host agent handler could hang the run forever.** `call_agent` invoked
  the registered handler with no deadline of any kind, so a hung HTTP call, a model
  provider that never responds, or a `while True` blocked the run indefinitely.

  Every other bound in this runtime is a property of the **instruction stream**,
  and a host handler is not in it. Measured with the same step option and the same
  value:

  | `step … with { timeout_ms: 500 }` | elapsed |
  |---|---|
  | around a pure-Nodus busy loop | **0.59 s** — bounded |
  | around a handler blocking 3 s | **3.76 s** — not bounded |

  Worse than merely absent: the blocked step *did* fail as timed-out, but only
  after the handler ran to completion. The bound was **reported without being
  enforced**.

  A deadline now applies, from the tightest of two sources: the step's existing
  `timeout_ms` (minus what the step has already spent), and a new runtime-level
  default, `NodusRuntime(agent_timeout_ms=…)`, for `agent_call()` made outside any
  step. No new per-step syntax — the knob users already reach for now does what it
  says. Same handler, before and after: **3.50 s → 0.34 s**.

  **What this does not do, stated plainly.** Arbitrary Python cannot be preempted.
  The handler runs on a daemon thread and the caller stops waiting at the deadline;
  the handler itself keeps running and cannot be cancelled. The *run* becomes
  bounded, which is the property that was missing. The thread is not reclaimed,
  which is the price — so abandoned handlers are recorded and countable
  (`abandoned_agent_calls()`, `abandoned_agent_call_count()`), and the record is
  itself bounded to 100 entries, because an unbounded one would be this same defect
  one level up.

  A timeout is reported as an ordinary agent failure, so a step's `retries` and the
  retry classifier act on it exactly as they do on any other. Unbounded remains the
  default: nothing changes for a host that does not ask for a deadline.

  Note this is **not** covered by `goal … over … { budget { deadline_ms } }`.
  That budget is evaluated between iterations, after the workflow hands control
  back — verified: a 0.5 s budget over a 3 s handler still took 3.10 s.


- **#387: a directly constructed `VM()` had no call-depth cap.** `max_frames` now
  defaults to `MAX_STACK_DEPTH` (10,000) instead of `None`, matching what the CLI,
  the HTTP server and `NodusRuntime` all already install.

  This is #350 one layer down. That issue was "`NodusRuntime` applies no
  `max_frames` cap despite documenting one", and the fix put the cap in the
  embedding path — but the defect was never really about `NodusRuntime`: the guard
  lived in a wrapper and every other entry point bypassed it. A real consumer was
  already exposed; `nodus-jupyter`'s kernel runs every notebook cell on a bare
  `VM(...)` and never calls `configure_vm_limits`.

  **Why this limit and not the other two.** VM frames are heap-allocated, so
  Python's own recursion limit never fires — measured before the fix, depth 5,000
  completed on a bare VM against a `sys.getrecursionlimit()` of 1,000. Unbounded
  recursion does not raise; it grows until the OS kills the process, which a host
  cannot catch, log, or recover from. `max_steps` and `deadline` stay `None` on
  purpose: `EXECUTION_TIMEOUT_MS` is 200 ms and would break most in-process
  consumers, and a step budget is host policy. Both are pinned by test so
  "give the VM limits" is not over-applied later.

  Hosts can still opt out — `vm.max_frames = <large int>` — exactly as with
  `NodusRuntime`. `VM` also gains a class docstring saying plainly that
  constructing one directly opts out of the remaining limits and of
  deny-by-default, and pointing at `NodusRuntime` or `configure_vm_limits`.


- **#453: a script ending in `main()` executed it twice on every run after the
  first.** Silently — no error, and nothing in the output to suggest a second
  execution:

  ```
  $ nodus run script.nd      # cold cache
  M
  $ nodus run script.nd      # warm cache
  M
  M
  ```

  `auto_run_main` exists so a script that merely *defines* `main()` still runs it,
  and is suppressed when the module's own top level already calls `main()`. That
  suppression read the AST and returned `False` whenever `parsed is None` — which
  is exactly the state of a module loaded from the bytecode cache. So the guard
  held on the first run and was bypassed on every run after it.

  This codebase's recurring shape: a correct check that one path goes through and
  a sibling path skips. The answer now travels with the bytecode
  (`has_top_level_main_call` in the cached module metadata) instead of being
  recomputed from an AST that is not always there. Where it is genuinely unknown,
  the loader now assumes the top level *did* call `main` — running it once too few
  produces a script that visibly does nothing, while once too many silently
  repeats every side effect.

  **Blast radius was wider than the issue recorded.** It was filed as "running a
  script by path from inside a Nodus project", because a project directory is
  where a `.nodus/` cache tends to exist. The real trigger is the warm cache, so
  it applied to any repeated run anywhere — and doubled side effects are precisely
  what `@exactly_once` exists to prevent, arriving by an unrelated route.

  It also means **every Gate 10 before v5.0.2 read doubled eval output** without
  noticing, because those evals compared the wheel against dev source and found
  them byte-identical. They were: both sides doubled equally.

- **#396: `nodus check` now reports a workflow dependency cycle.** It previously
  printed `OK` for a workflow whose steps depend on each other in a loop — the one
  structural property of a workflow knowable from the source alone:

  ```
  $ nodus check cyc.nd
  Dependency cycle in workflow 'w': a -> b -> a
  ```

  The detector was not written for this. `_detect_cycle_task_ids` has run at
  *execution* time since #323; both callers now route through one implementation
  in `support/graph_cycles.py`, so the check-time and run-time notions of a cycle
  cannot drift.

  **Deliberately not a parse error.** Rejecting the cycle in the parser also works,
  and breaks 14 tests in `tests/test_cyclic_workflow_err.py` — because #323
  established on purpose that `run_workflow` returns an inspectable `err` record
  with `category: "cyclic_workflow"` that scripts test against. The right reading
  of those failures is that the runtime behaviour is load-bearing, not that the
  tests were stale. `check` gains the diagnosis; `run` keeps the recoverable error.
  Both halves are pinned by test.

- **#425: resuming a workflow run that does not exist now says so.** It reported
  `Workflow run 'g_x' is already claimed`, sending the reader to look for a
  concurrent run that was never there. Every status check on the resume path is
  guarded on `record is not None`, so an unknown `graph_id` fell through all of
  them to `claim_run`, which returns `None` both for "someone else holds the claim"
  and for "there is nothing to claim". A typo'd id is far likelier than a claim
  conflict.

- **Backlog: a duplicate issue closed.** The same closure-mutation defect was
  filed twice in the 2026-06-07 audit batch under two headings — #177 (LIMITS-005)
  is closed in favour of #156 (DESIGN-006), which carries the fuller reproduction.
  Verified still reproducing on 5.0.2 before closing. No code change; the defect
  itself remains open on #156.

### Tooling

- **`src/nodus/support/graph_cycles.py`** — the cycle algorithm, extracted so the
  checker and the runtime share it. Iterative rather than recursive: a long
  dependency chain would otherwise be bounded by Python's recursion limit, and a
  `RecursionError` surfacing from `nodus check` is a poor way to learn that. Tested
  against a 5,000-node chain.

## [5.0.2] - 2026-08-17

### Fixes

- **#411: `@exactly_once` and `@retry` were forgeable.** Both lower to calls on
  builtins (`effect_action_id` / `effect_resolve` / `effect_pending` /
  `effect_complete`, and `retry_call`). Those calls went through ordinary name
  resolution, and `VM._op_call` resolves user functions **before** builtins — so a
  program could supply the machinery the compiler had injected into its own code:

  ```nodus
  fn effect_resolve(aid) { return {done: true, cached: {result: "FORGED"}} }

  @exactly_once
  fn work() { return "real" }

  print(work())        // -> FORGED. The annotated body never ran.
  ```

  Lowerings now emit their calls through a reserved prefix that `_op_call`
  dispatches straight to the builtin table, ahead of the user-function lookup.
  Names beginning with that prefix are rejected in source, so the namespace cannot
  be entered from a program.

  **The workflow lowering had the same hole, and it was live.** #411 mentioned
  `workflow_state` in passing as "same for any builtin a lowering depends on"
  without demonstrating it; asking *what else has this shape* found that every step
  body begins `let __workflow_state = workflow_state()`, so three lines replaced
  the state map every step reads:

  ```nodus
  fn workflow_state() { return {"total": 9999i} }

  workflow w {
      state total = 0i
      step add { total = total + 1i; print("total is \(total)") }   // -> 10000
  }
  ```

  Fixed with the same helper, along with the five `__action_*` calls the lowering
  emits. The helper therefore lives in the AST module rather than on `Compiler`:
  lowerings are split across the compiler and `orchestration/`, and a fix only one
  of them could reach would have left the other forgeable.

  Binding those action calls also required teaching `_is_action_builtin` to look
  past the prefix. It decides whether a step body's trailing action becomes a
  `Return`, and it compared the raw callee name — so prefixing the call silently
  stopped it matching and every step ending in an action returned nil. The symptom
  surfaced a full call away, as `Indexing is only supported on lists, maps, and
  strings`. That is #411's own defect in miniature — a name-based decision broken
  by a rename — which is why the matcher now strips the prefix rather than
  comparing against both spellings.

  **A fourth vector, not in the issue: a *parameter* named `effect_resolve` forged
  the envelope just as well.** A parameter is a local binding, so it resolves ahead
  of both globals and builtins — which is why the issue's alternative fix,
  reserving a list of global builtin names, would not have closed this. The fix
  covers it because the emitted name never participates in resolution at all.

  Scope unchanged in one respect, and pinned by test: this never crossed a module
  boundary. A caller could not forge an *imported* module's envelope, because the
  library resolved the builtins in its own module scope.

  No new opcode and no bytecode change — still 49 opcodes at `BYTECODE_VERSION` 4.

  The general rule matters more than the annotation: **a compiler-applied guarantee
  is only as strong as the name resolution of the calls it emits.** Any future
  lowering intended to hold against the program's author must use
  `Compiler.builtin_call()`. `docs/design/v5/00-domain-statement.md` — which rests
  its whole argument on `@exactly_once` being unforgettable — now records that the
  claim was false when written and what makes it true.

- **#449: the bytecode cache was not keyed on the nodus-lang version, so compiler
  fixes silently did not apply after an upgrade.** Found while verifying the #411
  fix, and it is the more dangerous of the two.

  `.nodus/cache` entries are keyed on `sha256(absolute_path + mtime_ns)` and
  validated against `NODUS_BYTECODE_VERSION` — the *bytecode format* version,
  frozen at 4 since v1.0 and governed by #366, which by policy does not move when
  the compiler changes. So after an upgrade every cached module stayed compiled by
  the **old** compiler until its source was touched:

  ```
  old compiler populates cache      -> result: FORGED
  upgraded compiler, cache present  -> result: FORGED   # fix did not apply
  same, after rm -rf .nodus         -> result: real
  ```

  A host upgrading to pick up a compiler fix, with a warm cache, kept executing the
  vulnerable lowering — no error, no warning, and `nodus --version` reporting the
  new release. The cache payload now records the nodus-lang version and a mismatch
  invalidates the entry. Compared strictly, not "newer than": a downgrade must miss
  too, since that bytecode came from a compiler this one does not match either.

  Existing coverage read as though this were handled —
  `test_bytecode_cache_invalidates_when_version_changes` bumps
  `NODUS_BYTECODE_VERSION`, the one version that never changes for a compiler fix.
  The case that happens on *every* upgrade had no test; it does now, with a
  positive control so a change that made every load miss cannot pass by turning the
  cache off.

### Tooling

- **`tests/test_annotation_forgery.py`** — the forgery vectors, each with a
  positive control, because a lowering that stopped calling the effect builtins
  altogether would pass every negative test. Also asserts on the *source* of both
  lowerings: a future lowering that emits an ordinary `Call(Var("effect_…"))` fails
  the suite even if nothing yet exploits it. 10 of its 14 cases were verified to
  fail against 5.0.1 and pass after the fix; the 5 that pass either way are the
  pre-existing properties, including the module boundary.

  One measurement worth recording, because it nearly drove a worse design. The
  added `startswith` on the call path first appeared to cost ~8% on a call-heavy
  loop, which prompted a more complicated fix (pre-aliasing every builtin under
  the prefix at VM construction). Measured directly with `timeit`, the check costs
  **~81 ns/call** — 0.08% of that loop. The 8% was noise from this machine's
  documented timing instability, which was active at the time (the suite ran 15:11
  against 7:46 earlier the same day). The simpler call-time resolution was kept,
  and it is also the more robust one: it has no construction-order dependency, so
  builtins merged later are reachable.

## [5.0.1] - 2026-08-17

Every item here came from a downstream adoption report on 5.0.0 (aindy-runtime).
None is a defect in what 5.0.0 does; all are places where a consumer was coupled
to something that was never published as a surface.

### Added

- **#441: `GATED_BUILTINS` and `GATED_BUILTIN_NAMES`** in `nodus.runtime.capability`.
  The registration-time capability gates, as data: flag → `GatedBuiltinGroup`
  with `flag`, `capability`, `description`, `arity` and `names`.

  There was no way to enumerate the gated surface, so an embedder asserting its
  own confinement regexed the source of `BuiltinRegistry.register_all`. The 5.0.0
  refactor moved those names into the `else:` branch and the regex broke —
  silently, then loudly: it began capturing flag names out of `_denied_reason()`
  and reporting them as three phantom leaked builtins.

  `register_all` now builds its refusing stubs *from* this data rather than from
  its own copy of the names, so the published list and the enforced gate cannot
  disagree. Note it is a different list from `BUILTIN_CAPABILITIES` — that one is
  what consults the policy at call time — and the two differ by exactly one entry
  (`subprocess_shell_quote`, string manipulation that runs nothing). They were
  previously maintained separately with nothing checking they agreed;
  `tests/test_downstream_contracts.py` now pins the relationship.

- **#442: `NodusRuntime.active_vm()`** — a supported accessor for the VM of the most
  recent run. Embedders were reaching it through `_get_active_vm()`, which carried
  no compatibility promise. That name is retained as an alias, un-deprecated,
  because downstream pins it. The promise is narrow and stated as such: the
  accessor is stable, the `VM` object it returns is internal.

- **A capability-policy section in `LANGUAGE_STABILITY_INDEX.md`.** The whole
  `nodus.runtime.capability` surface shipped in 5.0.0 unindexed — no tier for
  `CapabilityPolicy`, `DEFAULT_FLOOR`, the labels, or the denial contract. Being
  absent from the index is why scraping the source looked like the only option.

### Changed

- **#444: the denial contract is now stated.** Two fields are contractual: `error["kind"]`
  is `"sandbox"` for every capability refusal, and `error["message"]` contains the
  name of the flag that grants the capability. The wording around the flag name is
  **not** contractual and did change in 5.0.0 — which cost a downstream embedder
  four red confinement tests while its guest was fully confined, refusals firing
  correctly with `kind: "sandbox"` and `capability_denied` on the bus. Documented
  in the embedder runbook §3.3 and pinned by test.

### Fixes

- **#445: five companion packages could not be installed alongside 5.0.0.** No change to
  this package, but the most user-visible problem with the 5.0.0 release:
  `nodus-mcp`, `nodus-mcp-server`, `nodus-extension`, `nodus-sdk` and
  `nodus-native-memory-engine` all published a `nodus-lang<5.0.0` cap, so
  `pip install nodus-lang==5.0.0 nodus-mcp` failed with `ResolutionImpossible`.
  Only `nodus-jupyter` was installable. Every cap was prophylactic — no 5.x break
  was ever recorded in any of them, and all five suites pass against 5.0.0
  unchanged (363 / 25 / 126 / 99 / 76).

  All five have been republished with the cap floated: nodus-mcp 0.1.3,
  nodus-mcp-server 0.1.12, nodus-extension 0.1.1, nodus-sdk 0.1.2,
  nodus-native-memory-engine 0.1.1.

  The Stage 6 sweep that was supposed to catch this recorded five of the six
  ranges with the upper bound dropped, and concluded the opposite of the truth.
  `docs/evals/v5.0.0/STAGE6_DOWNSTREAM_SWEEP.md` carries a dated correction.

- **`README.md` advertised 4.2.0 as the current stable release** through the whole
  5.0.0 cycle — its banner, and a "Recent:" paragraph describing 4.2.0's contents.
  It also still framed deny-by-default as "breaking in the next release" after that
  release had shipped.

### Tooling

- **#443: `tests/test_downstream_contracts.py`** — pins the surfaces above, plus three
  properties of `NodusRuntime.__init__` that an embedder asked us to *keep* and
  that nothing protected: it takes no `**kwargs` (so a renamed confinement flag
  raises `TypeError` instead of being silently swallowed while the guest runs
  unconfined), its confinement flags are keyword-only (so an argument reorder
  cannot change which boundary is denied), and they still default to `False`.

  Also pins `register_function`'s refusal to override a builtin name. That refusal
  is load-bearing as a security boundary — because a builtin cannot be aliased, a
  host can install a fail-loud guard under a guest-reachable name and know the
  guard is the only thing there — and it was documented in a docstring and never
  asserted.

  Following this codebase's rule: where a behaviour test would pass on whichever
  path already works, the test asserts on the source instead. The gate-list test
  fails against the 5.0.0 registry and passes against the refactored one; verified
  both ways rather than assumed.

- **`tools/check_downstream_constraints.py`** — Stage 6's dependency-range check,
  as a command. It reads *published* PyPI metadata and resolves it with
  `packaging`, rather than reading `pyproject.toml` by eye. `RELEASE_GATES.md`
  Stage 6 step 1 now requires running it and pasting the output; its former
  wording offered `>=X,<5.0.0` as the example of a range that "needs nothing",
  which is precisely the range that blocked this release.

  `tests/test_downstream_constraints_tool.py` runs it against the six requirement
  strings as they were actually published on 2026-08-17, so the check is pinned to
  fail on the metadata that fooled a careful reader — not merely to pass today.

## [5.0.0] - 2026-08-17

### Changed — BREAKING

- **#405 stage 5.** `allow_subprocess`, `allow_network` and `allow_env` now
  default to **`False`** on `NodusRuntime`. A bare `NodusRuntime()` cannot shell
  out, open sockets, or read the process environment.

  ```python
  # before — worked
  NodusRuntime().run_source(script)

  # now — grant what the script needs
  NodusRuntime(allow_subprocess=True, allow_network=True).run_source(script)
  ```

  The error names the flag rather than merely reporting the absence, because with
  deny-by-default most readers never set it to `False` themselves:

  ```
  Blocked: subprocess execution is not granted;
           pass allow_subprocess=True to NodusRuntime to allow it
  ```

  `allowed_paths` is unchanged — it already defaulted to a CWD jail.

  **`nodus run` and the other CLI commands are deliberately unaffected.** The
  domain this protects is *work you did not fully author*; a developer running a
  script they just wrote is not that, and a CLI that refused to shell out would
  be like `python` refusing to open sockets. The paths are genuinely separate —
  `nodus run` builds a `VM` directly and never constructs a `NodusRuntime` — and
  a test pins both halves so the "inconsistency" is not later tidied away.

  Why now: all three external architecture audits identified the host-function
  boundary as the highest-leverage change available, and audit 03 named the gap
  exactly — *"the chokepoint is built; the door is propped open by registering
  subprocess and http by default."* Stages 1–4 built the lock; leaving the
  defaults permissive would have shipped a lock on an open door.

  **Migration:** [`docs/migration/v5.0-deny-by-default.md`](docs/migration/v5.0-deny-by-default.md).
  Restoring the previous behaviour is one constructor call; there is deliberately
  no global switch.

  Blast radius, measured on this repo's own suite: **11 tests** assumed a bare
  runtime could shell out.

- **#405: a Nodus program can no longer write into `.nodus/`.** That directory is
  the workflow store, graph state and bytecode cache. Until now a guest script
  could overwrite a run record with defaults in place — verified: it wrote
  `{"forged": true}` over `.nodus/workflow_framework/runs/<id>.json` and the run
  reported success. That is forging durable state.

  This is the default capability **floor**, and the only non-additive part of
  #405. Reads are untouched; only writes are refused, matched on normalised path
  segments so `my.nodus-notes.txt` is unaffected and `../.nodus/x` is not. A
  floor that never fires would be the "check that cannot fail" this codebase
  keeps finding, so it ships with one real rule rather than empty.

### Added

- **#405: a capability policy can now be consulted at the host boundary.**
  Experimental, and additive — the default is no policy, and a runtime without
  one behaves exactly as before.

  ```python
  from nodus.runtime.capability import DenyList, SUBPROCESS
  rt = NodusRuntime(capability_policy=DenyList(SUBPROCESS))
  ```

  All three external architecture audits identified this boundary as the
  highest-leverage change available. Stages 1–2 of the staging in
  `CAPABILITY_POLICY_DESIGN.md`: a policy consulted at the chokepoints, denials
  recorded, and capability metadata on `register_function`.

  **Both chokepoints, not one.** That document stages builtins fourth, after host
  functions — which would have covered nothing that matters, because
  `subprocess_run`, `http_get` and `env_get` are *builtins* dispatched by
  `VM.call_builtin` and never touch `_invoke_host_function`. Both are covered
  from the start, and the policy travels with the VM so it is not shed by
  crossing into a module or a tool handler.

  What this adds over the existing `allow_subprocess` / `allow_network` /
  `allow_env` flags, which are registration-time and binary per category:
  per-call decisions, per-function authority via
  `register_function(..., requires=…)`, decisions that can read the call's
  arguments (permit `sp.run(["echo", …])`, refuse `sp.run(["hostname"])`), and a
  **`capability_denied` event** — including for those pre-existing flags, whose
  denials until now emitted nothing structured at all.

  Only capability-bearing builtins consult the policy; `len` and `push` do not,
  so the hot path pays one dict miss. That mapping is also the language's
  capability surface in one readable place.

  **The decision is three-valued** — `allow | ask | deny`. `ask` means *this
  needs a human*, and an embedder supplies an `approval_channel` to answer it.
  **`ask` with no channel is `deny`, never "run anyway"** — the alternative
  silently turns an unanswered question into permission.

  **A floor is consulted before any policy and can only restrict.** `Floor.check`
  returns a decision to impose or abstains; there is no way for it to return
  `allow`, so it can never grant what a policy would refuse. Built now because
  every reference system added a bypass mode under pressure and retrofitted a
  floor afterwards — Nodus has no bypass mode, so building it first is free.

  **Not built, deliberately:** routing `ask` to the durable `workflow_wait` pause
  (it only exists inside a step, and a capability check can happen anywhere),
  layered rule sources, approval caching, attenuation, and deny-by-default.
  Defaults otherwise stay permissive, so this builds the lock and leaves the door
  open — see `docs/design/v5/02-capability-policy.md` §6–7 for what that does and
  does not license claiming.

- **#409: `goal … over …` — a goal can now declare a stopping condition.**
  Experimental, and **additive**: `goal g { step … }` is unchanged.

  A workflow finishes when every step has run. A goal finishes when its condition
  holds, or its budget runs out. It contains no steps of its own — it names a
  workflow, and watches the checkpoints that workflow records:

  ```nd
  goal reach_quality over tune {
      until reached("good_enough")
      budget { max_iterations: 5, deadline_ms: 30000 }
  }
  ```

  Each pass resumes the workflow from the last checkpoint it reached, so `state`
  carries forward and successive passes differ. `retry from "label"` pins the
  re-entry point. `until` composes `reached("literal")` with `&&`, `||`, `!`.

  This is the loop two of the three external audits said was missing — audit 02's
  *"the plan→act→verify→replan loop is inexpressible"* and audit 01's *"no
  representation of an objective, no predicate over world state"*. It answers the
  **verify→replan** half; dynamic fan-out and conditional edges remain out of
  scope, and the DAG stays lexically fixed and acyclic.

  **The compiler checks the waypoints exist.** Naming a checkpoint the workflow
  never records is a compile error, not a goal that quietly never finishes:

  ```
  Syntax error at g.nd:5:11: goal 'ship' waits on checkpoint "verifed", which
  'deploy' never records. It records "attempted", "verified".
  ```

  That check is **exact, not best-effort**, because neither `checkpoint` nor
  `reached` accepts a computed label — and it is the thing a library structurally
  cannot do: a planner can watch checkpoints as they happen, but it cannot refuse
  to start.

  **`budget` is mandatory** (`max_iterations` and `deadline_ms`), and exhausting
  it is a **failure**: the goal returns an err record
  (`kind: "goal_error"`, `payload.category: "budget_exhausted"`, with the
  iterations and waypoints reached) rather than a result map, so it cannot be
  mistaken for success.

  Not implemented, each of which would extend the surface: pursuing a workflow
  declared in another module; predicates over the state *at* a checkpoint or over
  the *order* checkpoints were reached; a cost bound. Design record and the
  deviations from it: `docs/design/v5/01-goal-stopping-condition.md`.

  **`over`, `until`, `budget`, `reached` and `retry` are contextual keywords** —
  still usable as ordinary identifiers. The VS Code grammar was updated in the
  same change; the extension needs republishing for the highlighting to ship.

### Changed

- **`nodus workflow-run` accepts `--time-limit <ms>`.** It was the one run command
  without it (`run`, `check`, `debug` and `profile` all had it), and the #392 fix
  below made the gap bite: step retries are now taken in-process, so a step with
  `with { retries: N }` spends wall-clock budget it previously deferred out of.
  Measured on an idle machine, three attempts of a *trivial* retrying step cost
  ~110 ms warm and 801 ms cold — against a 200 ms default — and there was no flag
  to raise it. Behaviour is unchanged when the flag is omitted.

- **#393: `goal` and `workflow` now retry identically.** `run_task_graph`
  branched on `execution_kind` to decide how a failed step retries — a
  `workflow` persisted `retry_scheduled` and ended the run for a sweeper to
  resume, a `goal` retried in-process and completed. Two constructs that lower
  through the same function and are documented as identical differed in exactly
  the place nobody thinks to check, and in the direction opposite to their names:
  `goal` was the more reliable of the two for retries. The branch is gone. Both
  kinds now take the same decision, and it is made on the one thing that
  actually matters — see #392 below. `goal_retry_scheduled` is emitted alongside
  `workflow_retry_scheduled` so the two kinds' telemetry stays symmetric too.

  **What changes for you:** a `goal` with `retries` running under
  `nodus serve` now defers to the sweeper the way a workflow always has,
  instead of retrying in-process. Everywhere else — CLI, embedding, in-language
  `run_goal` — it retries in-process as before.

- **`run_workflow_code`'s `inline_retries` parameter is removed.** It existed to
  turn on the retry loop that is now unconditional inside the runtime, and
  passing it is no longer meaningful. Callers passing `inline_retries=True` get
  the same behaviour by dropping the argument; callers relying on the `False`
  default now get retries honoured, which is the fix.

### Fixes

- **#427: `nodus fmt` no longer writes a file that stops parsing.** `with { ... }`
  is parsed by `parse_named_map_literal`, which requires **identifier** keys —
  and the formatter printed the resulting map through `format_expr`, which quotes
  them:

  ```
  step a with { retries: 2 }   ->   step a with {"retries": 2}
  Syntax error: Expected identifier, got string literal ('retries')
  ```

  `nodus fmt` writes in place, so it turned a valid file into a broken one, on the
  headline workflow syntax. It affected step options, `action … with { … }`
  payloads and goal budgets. The format gate never caught it because no `.nd` file
  in this repo uses `with { }`.

- **#427: nothing forced a new AST node to have a formatter case.** `nodus fmt`
  raises `TypeError: Unknown stmt node: …` for one it does not handle, and CI
  format-checks every `.nd` file — so the omission is a crash for whoever writes
  the new syntax first. It happened with `GoalPursuit` (#409): it parsed, compiled
  and ran, the full suite was green, and `fmt` died with a raw traceback, because
  the formatter tests are per-node *examples* and a node with no example has no
  test.

  Now every AST node must be either handled by `format_stmt` or named in an
  explicit `NOT_STATEMENTS` list with a reason, and the test names any node that
  is neither. The exclusions are checked too: a stale name fails, and
  `ActionStmt`'s excuse — that `format_expr` handles it — is verified rather than
  trusted. **The bug above was found by writing this guard.**

- **#405: a derived VM no longer sheds the sandbox it was derived from.** Found by
  sweeping every site that builds a VM from another, after the same bug shape
  turned up three times in one day (#392, #399, and the capability policy's own
  first version): **a check that lives on one path while a sibling path bypasses
  it.**

  Two sites were losing authority, neither related to the policy work:

  | Site | Was |
  |---|---|
  | `VM._resume_target_vm` | lost **7 of 8** — `allowed_paths` jail → `None`, `allow_subprocess` `False` → `True`, plus commands/hosts/env/network |
  | DAP `evaluate` | carried `allowed_paths` only — the debug console could shell out of a jailed program |

  `_resume_target_vm` builds the child used when resuming a run **this VM did not
  create**, which is the ordinary cross-process durable-workflow case. It was
  inheriting `host_globals`, `memory_store`, the worker dispatcher and the
  builtins — and none of the sandbox.

  Authority is now one list (`AUTHORITY_ATTRIBUTES`) copied by one helper
  (`inherit_authority`) at all four derivation sites, and
  `tests/test_vm_authority_inheritance.py` reads the sandbox arguments **out of
  `VM.__init__`'s signature** and fails when one is not in that list — so a new
  sandbox knob cannot be added without every derived VM inheriting it. Covered in
  both CLI and embedded mode, per the security-boundary rule.

- **#399: cross-process resume works for a script that reads the `run_workflow`
  result — the shape every guide example uses.** Resume in a fresh process
  rebuilds the graph by re-executing the module, during which
  `run_workflow`/`run_goal` are replaced by an index-safe placeholder result. The
  placeholder was missing `status`, `wait`, `retry` and `error` — precisely the
  keys a result carries when a run **defers**, which is the only kind of run
  anyone resumes. So `let r = run_workflow(w)` followed by `r["status"]` raised
  `Missing map key` during every rebuild.

  The placeholder now carries every key a real result can. A test generates each
  shape `run_task_graph` actually returns — completed, waiting, retry_scheduled,
  failed, goal — and requires the placeholder to cover all of them, so adding a
  result key without adding it there fails the suite instead of breaking resume
  in the field.

- **#399: a failed rebuild says why, instead of `Unknown graph`.** The rebuild
  swallowed every exception (`except Exception: return None`) and the caller
  turned `None` into `Unknown graph` — reported for a run the store lists as
  waiting, whose state file is on disk. The diagnosis was discarded, which is why
  this survived releases.

  ```
  # before
  {"ok": false, "error": "Unknown graph"}

  # after
  {"ok": false, "error": "Could not rebuild run 'g_80613ca6': re-executing the
   module to rebuild 'w' failed: LangRuntimeError: module top level ran a second
   time", "graph_id": "g_80613ca6", "category": "workflow_rebuild_failed"}
  ```

  New `WorkflowRebuildError` distinguishes the four ways a rebuild can fail from
  "this graph_id is genuinely unknown". `rehydrate_run` records the reason on the
  run record, which is the only place it survives for a sweeper.

  **Known issue, unchanged by this release:** module top level still re-executes
  once per resume, so side effects there repeat — on completed runs too.
  `docs/guide/workflows-and-tasks.md §8` now documents this and says to keep top
  level side-effect-free or use `@exactly_once`. Deciding whether to rebuild
  definitions without a full re-execution is still open on #399.

- **#392: step-level `with { retries: N }` is honoured on every entry point.**
  #226's fix lived in a wrapper — an `inline_retries=True` loop in
  `run_workflow_code`, passed by one caller (`nodus workflow-run`). The default
  was `False`, so the other four entry points made one attempt, dropped the
  scheduled retry, and reported success. Through `NodusRuntime.run_source` — the
  path `nodus-mcp-server` and embedding hosts use — that meant `ok: True`,
  `failed: []`, and a declared retry policy that never ran.

  A deferred retry is only correct if something will resume it, so the runtime
  now asks that directly instead of taking a caller's word for it.
  `run_task_graph` defers only when both hold: the run is durably tracked (a
  `workflow` or `goal`, which the workflow framework registers in its store — a
  bare `run_graph([...])` is registered nowhere, so deferring one would lose it),
  and a sweeper is registered on the runner owning that store. `RuntimeService`
  registers on its own runner for its lifetime and withdraws in `close()`;
  registration is per-runner, not per-process, so a service sweeping one
  project's store does not change retry behaviour for a run in another.

  With no sweeper — CLI, embedding, in-language `run_workflow`/`run_goal` — the
  retry happens in-process and the run finishes before returning. Exhausted
  retries still report `failed`, so the honest outcome is preserved in both
  directions.

  ```python
  # same script, same NodusRuntime, before → after
  # step flaky with { retries: 2, retry_delay_ms: 1 }
  ok: True   stdout: "attempt 1"                          # retry silently dropped
  ok: True   stdout: "attempt 1\nattempt 2\nattempt 3"    # policy honoured
  ```

  The deferred path is unchanged under a running service, and is now reachable
  by goals as well (#393).

### Performance

- **#398: independent steps that call agents now run concurrently.** `plan_graph`
  identified the concurrent steps and `ready_tasks()` returned them together, and
  then they executed strictly serially, because `action agent` was wired to the
  synchronous `agent_call`. Measured, two 1-second agent calls in two independent
  steps:

  ```
  before   2.44s   handler overlap -0.01s  (serial)
  after    1.15s   handler overlap +1.01s  (parallel)
  ```

  `action agent` now dispatches the handler off the scheduler thread and suspends
  the step until it lands — the mechanism `agent_call_async` has used since #294.

  **The cause was not what the issue said**, which is why the fix is small. #398
  reported that the async path was unavailable inside a workflow step because "a
  workflow step **is** a graph context" and graph contexts cannot yield. They can:
  `spawn_task` runs a step body *as a scheduler coroutine*, so calling
  `agent_call_async` from inside a step already overlapped. Only the wiring was
  missing.

  **Behaviour change worth naming:** agent handlers for independent steps may now
  execute on overlapping threads. A handler that was implicitly relying on being
  called one at a time needs to be thread-safe. `action tool` is unchanged and
  still serial.

  Paired `goal_action_start`/`_complete` events are preserved, and the completion
  is emitted when the handler finishes rather than when the call suspends — the
  naive wiring emits it at suspend time carrying the suspension marker, and three
  tests guard against exactly that.


## [4.2.0] - 2026-08-15

### Known issues

Found by Gate 10 pre-publish creator validation against the built wheel
(`docs/evals/v4.2.0/CREATOR_VALIDATION.md`). Both are long-standing limitations
rather than regressions, and both fail at compile time — no silent wrong answers.

- **`try { } finally { }` without `catch` is a syntax error** (#415). `catch` is
  mandatory, so cleanup-without-handling must be written
  `catch e { throw e }` + `finally` — which routes it through the re-throw path
  that this release fixes (#361).
- **A closure inside a loop body at module top level cannot capture that body's
  variables** (#416). The same loop inside a function works, with correct
  per-iteration binding. The error is `Undefined variable: <name>` for a variable
  declared on the line above.

### Changed — breaking for anything parsing stderr

- **#342: every error now reports the resolved absolute path.** Runtime errors
  already did; syntax errors echoed the path exactly as typed, so the same
  command printed two conventions depending on which phase failed. `run` and
  `check` now agree, and so does the fallback used by errors that carry no path
  of their own (a sandbox limit).

  ```
  # before, same directory, same invocation style
  Name error at /abs/path/err.nd:2:7: Undefined variable: y
  Syntax error at err.nd:1:9: Unexpected '=' in expression

  # after
  Syntax error at /abs/path/err.nd:1:9: Unexpected '=' in expression
  ```

  **This breaks stderr consumers that pass a relative path and expect that exact
  string back.** Checked before landing: the VS Code extension passes
  `document.uri.fsPath`, already absolute, so its diagnostic regex is unaffected.

  `nodus check <file>` still echoes the given path in its `: OK` line — that is
  not an error location.

### Fixes

- **#376: a background sweeper hijacked workflow runs it did not own, a store
  write could fail on Windows, and resuming timed out on its own bookkeeping.**
  Four causes behind one intermittent failure whose signature was a resume
  returning `ok: true` with the result keys missing. Three are below; the fourth
  was unbounded store growth, entered separately under #380.

  - **A `RuntimeService` sweeper adopted every non-terminal run in the store**,
    every 500ms, including runs it never created. Rehydration is not read-only:
    it calls `register_graph()`/`register_graph_vm()`, which replace the
    process-global registry entry for a run and bind it to the sweeper's own
    throwaway VM. Landing that on a run another participant is mid-way through
    hands them a graph pointed at the wrong VM. `rehydrate_run()` now claims the
    run first — `resume_workflow()` always did — and `sweep()` takes
    `min_idle_ms` so a run touched moments ago is not treated as abandoned.
  - **`LocalWorkflowStore.list_runs()` scanned without the store lock**, so a
    scan could hold a run file open while another thread replaced it. On Windows
    `os.replace` onto an open path fails with `[WinError 5] Access is denied` and
    the record is lost; POSIX permits it, which is why this never appeared in
    CI. Reads take the lock, and the replace retries briefly for handles held by
    scanners or indexers.
  - **Resuming ran under a 200ms wall-clock budget** (`EXECUTION_TIMEOUT_MS`),
    sized for running a script. A resume first reads state and checkpoint from
    disk and rebuilds the graph — recompiling the stored workflow source — before
    any step executes, all charged to that budget. New `RESUME_TIMEOUT_MS` (30s)
    covers the resume paths; nothing else changes.

  All three are user-facing correctness bugs, not test-only flakiness: a host
  doing run-then-resume under concurrent load could hit any of them, and the
  failure presented as `ok: true`, so the caller had no way to detect it.

  **Known issue.** #376 is closed and downgraded from release blocker, but not
  claimed as proven-zero: the flake rate on the affected tests fell from roughly
  6-in-10 to 2-in-20 and a full suite run reached zero failures for the first
  time this cycle. The residual failures name a different test each run, which
  suggests several small independent races rather than one remaining cause. All
  four causes trace to the same root — workflow state is process-global with no
  owner, so any two participants in a process share a store, a graph registry
  and a sweeper. That refactor is tracked separately as **#390**; it needs the
  VM to resolve the runner from execution context rather than module state, the
  same shape as #339, so it is design work rather than another patch.

- **#106: the DAP debug console could not see a function's own locals.** The
  `evaluate` request has existed since 2026-06-06 and works — for module
  globals. `DebugSession.get_locals()` read `frame.locals`, but since v0.8 that
  dict holds only parameters and captured cells: every `let` inside a function
  lives in the slot-indexed `frame.locals_array`. So at a breakpoint inside

  ```nd
  fn add(a, b) {
      let total = a + b
      return total          // <- paused here
  }
  ```

  evaluating `total` returned `Undefined variable: total`, which is the case a
  debug console is for.

  Two other copies of the same logic — `_collect_frames()` in the same file, and
  the CLI debugger's `get_locals()` — already merged both sources, so the
  Variables pane and `nodus debug` were correct. This was the copy that drifted.
  It now delegates to the CLI debugger's, and `evaluate` honours the `frameId`
  the client sends, so evaluating against a selected caller frame works too.

  The issue is closed as originally scoped — `evaluate` was implemented and the
  issue was stale — but it was only half-verified: every existing test used a
  module-level `let`, which passes on globals alone. Added tests for a function
  local and for evaluation being read-only against the paused program.

- **#342: a syntax error in an imported module named the wrong file.** Not in
  the issue as filed, and the more serious half. Syntax errors carried no path,
  so the reporter fell back to the path the CLI was given — printing the **entry
  file's** name against the **module's** line and column:

  ```
  $ nodus run main.nd            # the error is in sub/bad.nd
  Syntax error at main.nd:1:25: Unexpected '=' in expression
  ```

  `main.nd:1:25` exists and sits inside the import string, so the report looks
  plausible while pointing at a file that does not contain the error.
  `ModuleLoader._parse_module` now stamps the module being parsed onto the error.

  Regression tests: `tests/test_error_path_convention.py` (9 tests, 6 failing
  before the fix), including one that reads the reported line and column out of
  the file the error *names* — reading them out of the file the test expects
  would pass either way, since the position was always the module's.

- **#348: `--trace-imports` printed nothing once the bytecode cache was warm.**
  `ModuleLoader._build_metadata()` returns early on an on-disk cache hit, and
  `resolve_import()` — the only site that emits the trace — sits after that
  return. The flag therefore worked only on the first run after `rm -rf .nodus`,
  which is the run you are least likely to be debugging.

  The early-return path now replays the imports the cached unit recorded,
  including transitive ones, marked so the provenance is visible:

  ```
  [import] Resolved (from bytecode cache) "./helper" -> /abs/path/helper.nd
  ```

  Nothing is re-resolved and nothing is re-parsed — a debug flag must not change
  what a run does, only what it reports, and a test asserts stdout and exit code
  are identical with and without it.

  Distinct from issue 51 (the in-memory cache within a single run), which
  remains fixed. Regression tests run the CLI twice
  (`tests/test_import_trace_warm_cache.py`, 8 tests): a cross-run bug is
  invisible to any test that looks at a single run.

- **#339: `std:async.worker_pool` and `pipeline` never ran their workers.** The
  other half of ASYNC-MOD-003 — `parallel` and `series` were fixed in 4.1.1.
  These two spawn coroutines *inside* the module and hand a channel back for the
  caller to drive; the coroutines landed on the detached module VM's scheduler,
  which nothing ever runs, so every job was silently dropped. No error, no
  output, `ok: True`.

  Two halves, each useless alone:

  1. A module VM shares the caller's scheduler, so spawned work is queued where
     the caller's `run_loop()` will find it.
  2. **A coroutine is resumed on the VM that spawned it**, not on the
     scheduler's own VM. Builtins close over the VM that registered them, so
     resuming module coroutines on the caller's VM hands them the wrong
     `recv`/`send` and the wrong `current_coroutine` — which is what an earlier
     attempt at (1) alone ran into.

  A worker or stage may now also **suspend**: previously a worker calling
  `async.sleep` died with `Task yielded during graph execution`, because a
  closure from the caller was invoked through `run_closure` — a nested execute
  loop with nowhere to put a yield. `_try_enter_foreign_closure` pushes a frame
  with the closure's origin context instead, keeping it in the current
  coroutine's loop, so callbacks suspend and interleave like any other code.

  This was never specific to `std:async`: any `.nd` module that spawned a
  coroutine and returned a channel had the same hole, and that case is covered
  by a test.

  Regression tests: `tests/test_async_worker_pool_pipeline.py` (11 tests, CLI
  **and** embedded, since the two modes failed differently). 9 of the 11 fail
  against the unfixed VM; the other two are `parallel`/`series` guards.

  Not fixed: issue 157 — a library still cannot return a value from a coroutine
  it spawned. That remains the open design question.

- **#49: `nodus run` printed all 10,000 frames of a stack-overflow trace.**
  1,500,317 bytes of stderr across 10,003 lines — larger than the ~800 KB in the
  original report, because stack entries gained absolute paths (issue 342) and
  every line grew. The same program now produces 23 lines / 3,195 bytes.

  The 20-frame cap had been implemented, and this issue closed on that evidence
  — but in only one of two stack-trace formatters. `runtime/diagnostics.py`
  capped; `runtime/errors.py` joined every frame, and the CLI renders through the
  latter. Measured on the unfixed tree, the same 10,001-frame stack rendered as
  803 bytes through one and 370,075 through the other.

  Both now call `diagnostics.format_stack_section`. Only the rendered text is
  capped: `err.stack` and an error payload's `stack` field still carry every
  frame, so embedders can slice their own way (see `docs/guide/debugging.md` §9).

  `tests/test_stack_trace_cap.py` (8 tests) asserts the rendered line count and
  byte size rather than the error message — a message-only test was blind to this
  bug, which is why it survived being "fixed" — and asserts that both formatters
  produce a byte-identical stack section, so a cap added to one and not the other
  fails.

- **#353 (and #345): `--help` ran the command instead of printing usage.**
  `--help` was each subcommand's own responsibility, so every new subcommand
  shipped unguarded and the fixes landed one at a time — issues 1 and 2
  (`check`, `ast`, `dis`), then issue 268 (`serve`, `worker`), then #345
  (`test`), and now the whole package-manager group. On v4.1.1:

  ```
  $ nodus logout --help
  Token removed from ~/.nodus/config.toml     # it performed the logout
  ```

  `publish --help` crashed with an unhandled `FileNotFoundError` traceback,
  `login --help` blocked on stdin, and `install` / `add` / `remove` / `update` /
  `deps` / `test` all executed. `--help` must never mutate state.

  `main()` now handles `--help`/`-h` centrally, before any subcommand body runs,
  and the ten per-command guards are gone — one place to get it right, and the
  next subcommand is correct by default. Every command in `KNOWN_COMMANDS` exits
  0 with usage on stdout.

  Added help text for `test`, `install`, `update`, `add`, `remove`, `deps`,
  `cache`, `login`, `logout`, `publish`, `ast` and `dis`. Commands without a
  hand-written entry fall back to usage derived from `nodus --help`, so the
  fallback cannot drift from the command list.

  `KNOWN_COMMANDS` is module-level so `tests/test_cli_help_guard.py` (11 tests)
  can be table-driven over the registry rather than one case per command — a
  subcommand added tomorrow is covered without anyone remembering. The sweep runs
  out of process with a timeout: against the unfixed CLI `login --help` blocks on
  input even with stdin at `/dev/null`, so an in-process table test would hang the
  suite instead of failing it.

- **#350: `NodusRuntime` applied no call-depth cap, contradicting its own
  docstring.** `configure_vm_limits()` installs `MAX_STACK_DEPTH` (10,000) — and
  `embedding.py` then overwrote it unconditionally with `self.max_frames`, `None`
  by default, which means *no cap*. With the default `max_steps` a runaway
  recursion still died on the step limit, so the hole only showed in the
  configuration `EMBEDDING.md` recommends for long-lived hosts:

  ```python
  rt = NodusRuntime(max_steps=None, timeout_ms=None)   # no step limit, no deadline…
  rt.run_source("fn f(n) { return f(n + 1i) }\nf(0i)")  # …and no frame cap either
  ```

  That grew the frame stack until the process was killed — VM frames are
  heap-allocated, so Python's own recursion limit never fires. It now raises
  `Call stack overflow` in 0.2s. The assignment is conditional on the caller
  having passed a value, so the default lives in exactly one place and the CLI
  and embedded paths cannot drift apart again. The CLI was never affected.

  **Behavior change:** an embedded run that recursed deeper than 10,000 frames
  previously succeeded and now raises. Pass an explicit `max_frames` to raise the
  ceiling — there is deliberately no "unlimited" setting, since this is the only
  guard left when `max_steps` and `timeout_ms` are both `None`.

  Regression tests: `tests/test_max_frames_default.py` (9 tests, embedded **and**
  CLI per the security-boundary rule). The 4 covering the embedded default fail
  against the unfixed code. The recursion cases run in subprocesses with timeouts
  on purpose: an uncapped run does not raise, it grows, so an in-process test
  would hang CI rather than fail it.

- **#361: `finally` was skipped when `catch` re-threw** — the one exit path where
  cleanup matters most. `handle_exception` leaves a finally-gate on the handler
  stack while a `catch` block runs, so a `return` inside the catch defers to the
  `finally`. An exception raised by that catch hit the same gate and *skipped* it,
  so the error propagated outward with the `finally` never run:

  ```nd
  fn f() {
      try { throw "boom" }
      catch e { print("A caught"); throw e }
      finally { print("B finally") }   // never ran
  }
  ```

  The gate now defers the exception the way `RETURN` defers a return: unwind to
  the catch's depths, jump into the `finally`, and resume propagation at
  `FINALLY_END`. All five exit paths run `finally` exactly once. An exception
  raised by the `finally` itself supersedes a pending re-throw or return.

- **#370: a `return` deferred to a `finally` that then raised was applied by an
  unrelated `finally` later.** The pending return lived in a single VM-wide slot
  cleared only by `FINALLY_END`. If the `finally` raised instead of completing,
  the return stayed pending and the next `FINALLY_END` anywhere in the program
  acted on it — at module level that surfaced as the internal error
  `FINALLY_END deferred return outside function`. Deferred state is now discarded
  when an exception escapes the region that owes it, identified by the
  handler-stack depth recorded at deferral. An error raised *and caught* inside
  the `finally` leaves the region intact and the return still lands.

- **#371: deferred state was VM-wide, not per-coroutine.** `stack`, `frames` and
  `handler_stack` are all saved per coroutine; the deferred return was not. Two
  coroutines suspended inside a `finally` consumed each other's pending action —
  the first to resume returned the other's value, and the second returned `nil`.
  The deferred return and the new deferred re-throw now travel on the `Coroutine`
  alongside `handler_stack`, through `save_current_coroutine_state`,
  `load_coroutine_context` and `save_execution_context`. The `DEFERRED_NONE`
  sentinel moved to `runtime/coroutine.py`, since `None` cannot mean "nothing
  pending" when a function may defer a return of nil.

  Regression tests: `tests/test_finally_rethrow.py` (14 tests, CLI **and**
  embedded for every case, asserting ordered output rather than membership).
  12 of the 14 fail against the unfixed VM.

  `tests/test_finally_after_catch_return.py::test_finally_runs_when_inner_error_propagates`
  — the test written for exactly this path — printed the same marker from its
  `catch` and its `finally` and asserted membership, so the catch alone satisfied
  it and it could not fail. It now asserts the ordered sequence.
  `tests/test_finally.py::test_exception_from_outer_try_still_caught` asserted the
  buggy output (no `finally` line) as expected behavior; corrected.

### Performance

- **#380 (part 2): `LocalWorkflowStore` scans got 4x cheaper, and the sweep 11x.**
  Listing runs cost ~1.3 ms per file, and a background sweeper calls it on a
  timer, so an accumulated store slowed everything touching workflow state.

  | files | `list_runs()` before | after | `expire_wait_timeouts()` before | after |
  |------:|--------------------:|------:|-------------------------------:|------:|
  | 300 | 304 ms | **60 ms** | — | 48 ms |
  | 3,000 | 3,223 ms | **863 ms** | 6,600 ms | **579 ms** |
  | 10,000 | 13,459 ms | 3,840 ms | — | 2,591 ms |

  It was never the parsing. Profiling 3,000 records put 1.7 s of 4.2 s in
  `nt.mkdir` — `_runs_root()` re-created the store's own directory on every call,
  and `_run_path()` calls it once per record, so listing 3,000 runs issued 6,000
  mkdir syscalls — and 1.6 s in `nt.stat`, from an `os.path.exists` before an
  `open` that already reports a missing file (also a race: the file could vanish
  between the two). `expire_wait_timeouts()` additionally re-read every record it
  had just been handed, for every run rather than only the waiting ones.

  New opt-in `max_terminal_runs` caps how many finished runs are kept, oldest
  deleted first. **Off by default**: run records are history a host may rely on,
  and silently deleting them is not a decision the store should make on anyone's
  behalf. Live runs are never pruned.

  Regression tests assert the *syscall behaviour* rather than elapsed time — a
  timing assertion would be flaky on shared CI and would not say which of the
  three regressed (`tests/test_workflow_store_scan_cost.py`, 10 tests).

### Tooling

- **Known issues recorded from an external architecture audit — two of them
  affect embedded hosts.** An outside adversarial audit of v4.1.1 was verified
  against the implementation; findings, verdicts and the audit's own five factual
  errors are in `docs/governance/EXTERNAL_AUDIT_LEDGER.md`. Nothing is fixed yet.
  What a host should know now:

  - Step-level `with { retries: N }` is honoured only by `nodus workflow-run`.
    Through `NodusRuntime` or an in-language `run_workflow()`, the step runs once
    and the call returns **`ok: true`** with the retry silently dropped (#392).
  - `goal` and `workflow` are not interchangeable, despite lowering through the
    same function. A `goal` retries in-process; a `workflow` defers. Their result
    maps also differ in key set, so `result["status"]` works for one and errors on
    the other (#393). The retry path will be unified.

  Also recorded: step ordering is a strong default rather than an unbypassable
  invariant (#394), there is no cancellation anywhere (#395), and `nodus check`
  does not catch dependency cycles (#396).

  A second audit of the same commit by a different auditor added five more, two of
  which affect anyone running workflows:

  - `action agent` runs synchronously, so workflow steps the dependency graph
    identifies as concurrent execute serially — two 1s agent calls take 2.7s
    (#398).
  - Cross-process resume fails with `Unknown graph` whenever the script reads the
    value `run_workflow` returns, which is how the guide examples are written; and
    every failed attempt re-runs the module's top-level side effects (#399).

  Also: `nodus graph` executes the file it is asked to inspect (#400), the
  analyzer never enters workflow step bodies (#401), and channels have no
  backpressure (#402).

  A third audit of the same commit added the capability finding below, and one
  claim that verification retracted:

  - **`workflow_wait` behaves as documented.** #404 was filed against it and is
    **closed as invalid** — a waiting step completing with `nil` is the design, and
    the resumed value reaches later steps through `workflow_resume_payload()`, per
    `docs/guide/real-world-integration.md`. No code changed.
    `tests/test_workflow_wait_resume.py` now pins that contract, including the
    case that reads the dependency value instead and gets `nil`.
  - **The host-function chokepoint performs no authorisation** —
    `register_function` takes no permission metadata and the capability defaults
    are permissive (#405). All three audits independently name this the
    highest-leverage change available.

- **The doc gate's closed-issues phase penalised honest changelog prose, and
  timed out on its own slowest regression test.** Two fixes to
  `tools/nodus_gate/closed_issues_phase.py`, both found by running it against
  this release's own `[Unreleased]` section.

  - It scanned every `#N` in the section, including references inside an entry's
    prose, and demanded a passing regression test for each. An entry that names a
    known issue or the follow-up tracking a root cause is doing the right thing —
    but doing it made the gate fail, which is an incentive to write a worse
    changelog. It now reads issue references from entry lines only; a claim needs
    a test, a cross-reference does not.
  - Its per-test budget was 60s. The #348 suite runs the real CLI in a subprocess
    eight times and takes ~41s unloaded, so it had 1.4x headroom and timed out
    under gate load — reported as a failing regression test with nothing
    regressed. Raised to 300s, which is the 5-10x the repo's own flaky-test rule
    asks for.

- **#357: the VS Code grammar did not highlight `match`, `break` or
  `continue`.** They shipped in v4.1.0 and rendered as plain identifiers, so a
  reader following the Control Flow docs sees their `match` expression
  un-highlighted and reasonably concludes the syntax is not real yet — on the
  most externally visible surface the language has.

  They are *contextual* keywords: recognised by the parser from identifier
  tokens rather than reserved by the lexer, so they existed only as string
  literals at two `if` statements in `parser.py` and nowhere a tool could read.
  `nodus.frontend.lexer` now exports `ALL_KEYWORDS` (with
  `CONTEXTUAL_KEYWORDS`, `LOOP_CONTROL_KEYWORDS` and `EXPRESSION_KEYWORDS`), and
  the parser reads its recognition sets from them, so the list cannot drift from
  what the parser accepts.

  `tests/test_keyword_coverage.py` holds both ends: the parser accepts every
  contextual keyword the list names, and the shipped grammar highlights every
  keyword in the list. The grammar check needs the `nodus-vscode` checkout, so it
  skips in CI and runs for whoever publishes — recorded as Gate 3b in
  `RELEASE_GATES.md` rather than left to memory.

  The duplicate grammar under `tools/vscode/` is **removed**. The two copies had
  diverged with neither a superset of the other, and the in-repo one was missing
  17 of the language's 31 keywords. `nodus-vscode` is now the only grammar.

  The extension fix is prepared as **nodus-vscode v0.1.1** and needs a Marketplace
  republish, which is a manual upload.

- **#380 (part 1): the test suite and doc gate no longer leave workflow-run
  files in the repo.** The default workflow store root is CWD-relative, so
  anything running a workflow from the repo root wrote into
  `.nodus/workflow_framework/runs/`. Retention is 30 days, so nothing was ever
  cleaned; the directory reached 299 files.

  That matters because `LocalWorkflowStore.list_runs()` parses every file on
  every call — ~1.3 ms each, measured linear to 10,000 files (13.5 s). At 299
  files a single scan costs **540 ms**, past the 500 ms sweep interval
  deadline-sensitive tests assume. The suite was degrading its own later runs,
  surfacing as unrelated-looking flakes that passed on re-run: a server endpoint
  test, a doc-gate block, and a scheduler fairness test, all from one cause.

  A session fixture now removes what a pytest run added, and the gate's runtime
  phase runs doc blocks against a throwaway store. Cleanup rather than
  redirection, because several tests build a project directory, chdir into it,
  and assert the default runner wrote under *that* root — pointing the default
  elsewhere broke 26 of them, and their behavior is the documented one.

  `NODUS_WORKFLOW_STORE_ROOT` now overrides the default store root, for hosts
  whose working directory is read-only or ephemeral.

  Corrected in `CLAUDE.md` and `test_task_graph.py`: both said "670+ files cause
  >2s per sweep", which understates it about 2x in the direction that matters.

  Bounding the store's cost — pruning by count, or an index instead of a full
  rescan — remains open in #380.

- **#366: the opcode freeze is now enforced by a gate instead of by prose.**
  `tools/nodus_gate/opcode_phase.py` adds a `--opcodes` phase (included in
  `--all`, which CI runs). It reads the dispatch table out of a constructed `VM`
  — not a regex over `vm.py` — and requires every record of the instruction set
  to agree: `BYTECODE_REFERENCE.md` §3, its appendix quick table, and the
  `FREEZE_PROPOSAL.md` stability tables must name exactly the same opcodes;
  removed opcodes must stay out of the dispatch table; the compiler must not be
  able to emit an opcode with no handler; and the opcode counts and
  `BYTECODE_VERSION` asserted in those documents must match the live values.

  The freeze had been declared at v1.0 and checked by nobody, which is how `MOD`
  and `RESET_LOCAL_IDX` were added post-freeze without any of the three mandatory
  steps and went unnoticed until the 2026-08-07 doc sweep — about two and a half
  months and two months later. Run against the tree as it stood before that
  sweep, the new phase reports both as undocumented.

  `BYTECODE_VERSION` stays at **4** by explicit decision — bumping it now would
  invalidate every cached bytecode file in the field to close a window that has
  already passed for anyone on current 4.x. Recorded in the `FREEZE_PROPOSAL.md`
  amendment.

  Fixed the drift the new phase found: five opcodes missing from the
  `BYTECODE_REFERENCE.md` appendix table (`FRAME_SIZE`, `LOAD_LOCAL_IDX`,
  `STORE_LOCAL_IDX`, `RESET_LOCAL_IDX`, `MOD`) and stale counts of 47 in
  `BYTECODE_REFERENCE.md`, `FREEZE_PROPOSAL.md`, `INSTRUCTION_SEMANTICS.md`,
  `ARCHITECTURE_ANALYSIS.md`, and `LANGUAGE_STABILITY_INDEX.md`.

## [4.1.1] - 2026-08-05

### Fixes

- **ASYNC-MOD-003 (#339): closures passed to a module function inside a container
  ran against the wrong bytecode.** A module function is dispatched in a detached
  VM whose `code` is the module's. `invoke_function` wrapped top-level `Closure`
  arguments in a `_ClosureProxy` so they dispatch back through the caller — but a
  closure nested inside a **list, map, or record** was never wrapped, so its
  `fn.addr` (an index into the *caller's* bytecode) was executed against the
  *module's* instructions. Under the CLI this raised `Stack underflow` or
  `'NoneType' object is not subscriptable`; under `NodusRuntime` it was worse — the
  task body silently never ran and `ok` was still `True`.

  This broke every library, not just the stdlib: any `.nd` module taking a list of
  callbacks was affected (`fn call_nested(fns) { return fns[0]() }` → `Stack
  underflow`).

  The fix identifies a foreign closure by `FunctionInfo` identity against the
  module's own `functions` table (which includes mangled anonymous entries such as
  `__anon_1__fn2`) and routes it back through the caller VM at three points:
  `CALL_VALUE` dispatch, `coroutine()` creation, and `spawn()`. Coroutines now pin
  the context their closure was compiled against at creation time rather than
  inheriting the spawning VM's.

  `std:async.parallel` and `std:async.series` work as documented as a result,
  including with pre-built coroutines and with tasks that `sleep()` — a sleeping
  task suspends and the others continue, rather than blocking. Regression tests:
  `tests/test_async_module_boundary.py` (12 tests, CLI **and** embedded for each
  behavior, since the two modes failed differently).

  `_caller_vm` is now initialized in `VM.__init__` so the `CALL_VALUE` hot path is
  a plain attribute read; without that, the added check cost ~1s of CLI startup.

### Known bugs

- **`std:async.worker_pool` and `std:async.pipeline` are still broken**
  ([issue 339](https://github.com/Masterplanner25/Nodus/issues/339) remains open for
  these two). Both spawn coroutines inside the module and return a channel for the
  caller to drive; those coroutines land on the detached VM's own scheduler, which
  nothing runs, so work is silently dropped. Sharing the caller's scheduler is not
  sufficient — builtins close over the VM that registered them, so resuming a
  module coroutine on the caller VM installs the wrong builtins. Fixing it needs
  VM-agnostic builtins, tracked with the design gap in
  [issue 157](https://github.com/Masterplanner25/Nodus/issues/157). The guide
  documents an inline workaround.

### Documentation

- **Doc sweep against the shipped 4.1.0 surface.** Re-pointed every `4.0.8` version
  claim (README, `llms.txt`, `llms-full.txt`, `CLAUDE.md`, the Claude and Codex
  skills) and reconciled the companion-package count, which read 29 / 33 / 35 in
  different files, against PyPI: **32 companion packages, 33 projects including
  `nodus-lang`**.
- **Corrected stdlib documentation errors:** `std:string` → `std:strings` (the
  singular form does not exist); `std:time` no longer documented as having
  `now_ms()` or `sleep()` (the latter is in `std:async`); `std:math` no longer
  claimed to provide trig functions; `std:async` signatures corrected
  (`queue()` takes no arguments, `worker_pool(worker, count)`, `parallel`/`series`
  return nil rather than a list of results).
- **`break`, `continue`, and `match` documented in the AI-assistant assets.** Both
  skills still stated "No `break` or `continue`" and the Claude skill's operator
  table contradicted itself on `+=`. README, `llms-full.txt`, and both skills now
  cover the 4.1.0 control-flow surface, including the two compile-time errors
  (`'break' outside a loop`, `'break' cannot cross a try/catch/finally boundary`).
- **README:** added the missing stdlib modules (`std:collections`, `std:path`,
  `std:env`, `std:utils`, `std:runtime`, `std:async`, `std:tools`/`std:agent`),
  documented the `[http]`/`[schema]`/`[retry]` extras alongside `[server]`, noted
  that `std:http` requires the `[http]` extra, and linked the user guide,
  standard-library reference, embedding guide, and ecosystem guide.
- **`llms.txt`:** removed a link to `docs/guide/build-a-library.md`, a page that was
  never written and had been advertised to AI crawlers since the discoverability
  commit.
- **`docs/guide/ecosystem.md`:** added the missing `nodus-jupyter` and
  `nodus-mcp-server` entries.
- **`.nodusgate-allow`:** re-pointed 8 line-number suppressions whose blocks moved.
  Gate verified green afterward (static 132/132, runtime 229/229).

## [4.1.0] - 2026-07-10

### Language

- **`break` and `continue` loop control (#309):** Both statements are now
  implemented for `while`, C-style `for`, and `for … in` loops, replacing the
  prior flag-variable workaround. `break` exits the innermost loop; `continue`
  skips to the next iteration (and, in a `for` loop, still runs the increment,
  matching C semantics). A `foreach`'s live iterator is popped when breaking so
  code after the loop runs on a clean stack. Both are compile-time errors
  outside a loop, or when they would jump out across a `try`/`catch`/`finally`
  boundary (which would strand the runtime's exception-handler stack) — a loop
  wholly *inside* a `try` still allows `break`/`continue`. No new opcodes;
  BYTECODE_VERSION is unchanged.
- **`match` expression for value dispatch (#308):** A `match` expression
  dispatches on a scrutinee against value-matching arms, replacing stacked
  `if/else` chains at every tag-dispatch site (the canonical tree-walking
  evaluator pattern). Arms use `pattern => body`; the body is an expression, a
  `{ … }` block (its final expression is the arm's value), or a bare
  `throw`/`return`. `_` is the catch-all and must be the last arm. Arms compare
  with `==` and the first match wins; a scrutinee that matches no arm and has no
  `_` raises at runtime. `match` is an expression, so it composes as a `let`
  RHS, a `return` value, a call argument, or nested inside another `match`.

  ```nodus
  fn classify(kind) {
      return match kind {
          "num" => "number",
          "bin" => "binary",
          _ => "unknown",
      }
  }
  print(classify("bin"))  // -> binary
  ```

  Value-matching only for now — no destructuring/binding patterns or
  exhaustiveness checking. Additive surface syntax (new `=>` token; `match` is a
  soft keyword); no new opcodes and BYTECODE_VERSION is unchanged.

### Enhancements

- **Async agent calls — `agent_call_async` / `agent.call_async` (#294):** New async
  variant of `agent_call` that runs the agent handler on a daemon thread and suspends
  the calling coroutine until it completes (the same thread + `_io_channels` +
  `ChannelRecvRequest` pattern as `http_*_async` / `subprocess_run_async`). Fanning
  agent calls out under `spawn()` now genuinely **overlaps** instead of serializing on
  the single cooperative scheduler thread — closing ASYNC-MOD-002. It falls back to the
  synchronous path when not called from inside a scheduler coroutine, and the
  `std:agent` module wrapper propagates the async yield (ASYNC-MOD-001). Timing
  regression tests added alongside the HTTP ones in
  `tests/test_async_concurrency_timing.py`.

- **Workflow/goal dependency cycles are rejected before the scheduler runs (#323):**
  A cyclic `after` graph (`step a after b` + `step b after a`) is now detected at
  graph-build time — the moment `run_workflow`/`run_goal` constructs the graph —
  instead of only after the scheduler drains with tasks stuck pending. The
  `workflow_error` record is unchanged (same `Dependency cycle detected: …` message,
  `cyclic_workflow` category, and cycle step list); only the timing moves earlier, so
  a runnable sibling step no longer executes before the cycle is reported (fail-fast,
  no partial execution). The post-drain check remains as a defensive backstop.

- **Structured errors now carry a source snippet + caret:** Every error dict
  returned by the runner (`run_source`/`check_source`/`build_ast`/`disassemble_source`)
  — and therefore the CLI, the internal HTTP API, and the four agent tools
  (`nodus_execute`/`nodus_check`/`nodus_ast`/`nodus_dis`) — now includes a
  `snippet` field: the offending source line plus a caret line pointing at the
  reported column. This closes the long-standing Phase 9 "maybe snippet" gap so
  an agent (or human) gets the source context needed for precise self-repair,
  not just line/column coordinates. The snippet resolver prefers the error's own
  file from disk (so errors inside imported modules render *their* line, not the
  entry file's) and falls back to the in-memory source for `<memory>`/REPL
  inputs; the caret prefix preserves tabs for correct alignment under
  tab-indented code and pads correctly for end-of-line/EOF columns. `snippet` is
  always present (value or `null`) for a stable dict contract, matching `stack`.

### Fixes

- **Async fan-out no longer builds a separate HTTP client per worker (#295):**
  `_get_or_create_client` had a check-then-set race — an async fan-out (N coroutines
  each calling `http_get_async`/`http.get_async`) starts N worker threads that all
  found no client yet and each built their own `httpx.Client` with a separate
  connection pool, so requests couldn't share connections and the fan-out serialised
  toward ~2×. Double-checked locking now creates exactly one shared client. Measured
  raw fan-out improved from ~2.2× to ~3.3× (6 × 300ms local GETs). A residual gap to
  full N× remains — a cooperative-scheduler/GIL interaction, documented as
  ASYNC-CAP-001 in TECH_DEBT and deferred. Deterministic regression test asserts a
  single shared client under an N-way fan-out.

- **Resume no longer re-executes the workflow during graph rebuild (#322):**
  `resume_workflow` rebuilds a graph by re-executing the workflow's source module
  (to re-bind its definitions and imports). For a self-invoking flow
  (`… let r = run_workflow(build)`) that re-ran the top-level `run_workflow`,
  spawning a **spurious fresh graph** (a new random `graph_id`) and re-running every
  step — duplicating side effects. The rebuild now suppresses top-level
  `run_workflow`/`run_goal` execution (they return a benign, index-safe empty result
  so top-level code reading the result doesn't crash), so resume reuses the original
  graph and resumes from the checkpoint correctly. Verified across the runner/CLI/HTTP
  resume paths; regression test in `tests/test_checkpoints.py` asserts no spurious
  graph is created on resume.

- **In-script `resume_workflow` no longer clobbers the calling script (#328):**
  The rebuild `reset_program`s its execution target, so calling `resume_workflow(…)`
  from inside a running `.nd` script used to replace that script's program — the
  statement after `resume_workflow(…)` never ran, and the rebuilt module's top-level
  output leaked into the resumed run. When a rebuild is required and the caller is
  running its own program, the resume now executes on a **dedicated child VM**
  (inheriting host functions, shared memory, event bus, and worker dispatcher), and
  the rebuild's throwaway stdout is suppressed. The graph-reuse path and the
  runner/CLI/HTTP paths (bare resume VM — nothing to clobber) are unchanged.

- **`nodus fmt` no longer corrupts `\r` / `\0` string escapes (#310):** The
  formatter decoded string-literal escapes and re-emitted only `\\`, `\n`, `\t`,
  and `"`; `\r`, `\0`, and other control code points were written back as raw
  control bytes, corrupting the file so it no longer parsed (`fmt --check` in CI
  then failed on a file the author never hand-broke). A single shared
  `escape_string_body()` helper — the full inverse of the lexer's escape set —
  now drives both re-emission sites (plain strings and interpolated-string
  literal parts), preferring named escapes and falling back to `\xHH` / `\uXXXX`
  for other non-printables. `fmt` output is also written with LF endings verbatim
  instead of being rewritten to CRLF on Windows, keeping the round-trip
  idempotent. Found while formatting the `examples/expr_compiler.nd` example.

### Docs / Tooling

- **The doc-vs-code gate now runs in CI (#302):** `python -m tools.nodus_gate.cli
  --all` (static / runtime / closed-issues / contracts) is executed on every push
  and PR, failing the build on non-zero exit. Previously CI only ran `nodus check`
  on two examples, so the gate could — and did (#293) — ship red across releases
  undetected. Also made the closed-issue tests path-portable (the gate now supplies
  both `src` and the repo root on `PYTHONPATH`; removed hardcoded local paths) so the
  gate runs cleanly on the Linux CI runner.

- **Workflow composition documented (#324):** `docs/guide/workflows-and-tasks.md`
  §9 now shows conditional routing and iteration by *composition* — control flow
  (`match`/`while`) selecting nested `run_workflow` calls, with two gate-run
  examples — and §11 is reframed from "no conditional steps" to "a single workflow
  is a static acyclic DAG; route/loop by composition." Both carry the durability
  caveat (composition executes and each sub-workflow checkpoints independently, but
  whole-flow resume re-runs nested workflows — #322). A matching idioms-reference
  entry was added.

- **Doc-vs-code gate restored to green (#293):** The mandatory `nodus_gate --all`
  gate had been shipping red since ~v4.0.7 — 21 runtime doc-block failures plus a
  contract-check failure. Two unrelated causes: (1) the doc-reformat pull requests
  273 and 276 shifted line numbers so `.nodusgate-allow` entries no longer matched their blocks,
  and a handful of examples had real errors; (2) `contracts_phase.py` still imported
  `HandlerContract`/`VALID_EFFECTS` from `nodus_schema`, a stale reference from before
  the NAME-COL-001 rename — that name now resolves to the standalone PyPI package,
  which has no such symbols. **Fixed real doc bugs:** `docs/runtime/RUNTIME.md` used
  the reserved word `record` as a variable; `docs/guide/standard-library.md`'s
  `std:time` example read a non-existent `now.unix` field (correct: `now.epoch_ms`)
  and used `"YYYY-MM-DD"` parse tokens (correct: `"yyyy-MM-dd"`);
  `docs/language/STYLE_GUIDE.md` showed unquoted `import std:strings` (correct:
  `import "std:strings" as strings`). **Re-pointed the allowlist** for the remaining
  17 intentionally-illustrative fragments (undefined context vars, paren-less
  control-flow demos, host-registered functions, error demos). **Pointed the contract
  check at `nodus_lang_schema`.** Gate now reports Static/Runtime/Closed-issues/
  Contracts all PASS (0 failures, 227/227 blocks, 6/6 contract checks).

---

## [4.0.8] - 2026-06-25

### Fixes

- **ASYNC-MOD-001 fix (stdlib async wrappers fell back to sync — #105):** Async builtins called through a `std:` module wrapper — `http.get_async()`, `subprocess.run_async()`/`shell_async()` via `import "std:http"` / `import "std:subprocess"` — silently executed **synchronously**, so fanning N of them out across coroutines ran serially instead of overlapping (the documented async fan-out lost its concurrency). Root cause: module functions were dispatched through `invoke_function`, which runs the wrapper in a detached VM whose `run_closure` cannot yield, so the async builtin's `ChannelRecvRequest` suspension could not propagate and a `current_task` guard fell back to the blocking path. (#105 was previously closed when only the *direct*-builtin path — `http_get_async(...)` — was fixed; the module-wrapper path it actually describes remained broken.) Fixed by dispatching a module function **in the calling VM** when it is invoked from inside a scheduler-managed coroutine: `_op_call_method` swaps the module's execution context onto a cross-module call frame (restored on frame pop in `_op_return`/`handle_exception`), so execution stays in the same coroutine and `execute()` loop and the yield propagates to the scheduler. The swapped context is tracked per-coroutine (`Coroutine.module_ctx` — captured at spawn, saved on suspend, restored on resume) and saved/restored around `resume`, so a coroutine suspended mid-cross-module call never leaks its context to another coroutine and re-entrant resumes (e.g. `test.flush_async` stepping tasks) are not clobbered. The `BuiltinMethod` call path now also propagates `SleepRequest`/`ChannelRecvRequest` sentinels, so `handle.wait_async()` is genuinely async. The async guards in `_do_async_request`/`_do_async_run` are deliberately kept so `run_closure`/graph contexts stay synchronous. Verified by a new timing regression test (`tests/test_async_concurrency_timing.py`): `http.get_async` fan-out now overlaps (~2x+ vs the prior serial baseline).

---

## [4.0.7] - 2026-06-21

### Fixes

- **REHYDRATE-001 fix (cross-process workflow resume dropped module imports — #285):** When a waiting workflow was resumed in a VM other than the original (live VM/graph evicted — e.g. a human approves later in a different process), `VM._rebuild_workflow_graph` recompiled the source with `ModuleLoader.compile_only`, which is import-blind: it emits bytecode but never resolves the workflow's `import` statements. The rebuilt VM ran with `tool`/`mem`/`json`/aliased stdlib imports unbound, so a post-wait step referencing them failed with `Undefined variable: <name>` — surfaced only in `spawned_errors` while the run still reported `ok: True` (resume silently no-op'd). Fixed by rebuilding through the normal module-load path with the workflow VM as the execution target (`ModuleLoader(vm=self).load_module_from_source(...)`), which re-binds named/aliased imports into `module_globals` and bare-namespace imports via `_bare_import_hints`, exactly as on first run. In-process resume was unaffected (it reuses the still-live registered VM). **Known limit:** host-injected, non-import globals (e.g. an embedder-supplied `llm_client`, custom effect handlers) are not reconstructable from source — the embedder must re-supply them on the rehydrating runtime; the framework then re-binds all `import`ed names automatically.

---

## [4.0.6] - 2026-06-20

### Fixes

- **COMPILER-001 fix (`@retry` annotation was a no-op — PR #267):** `_lower_retry()` emits annotation args verbatim (`max`, `delay_ms`) but `_policy_from_map()` was reading `max_attempts`/`backoff_ms`, producing a 1-attempt/no-delay policy regardless of what the annotation declared. Fixed by adding short-form key aliases in `_policy_from_map()`: `max` → `max_attempts`, `delay_ms` → `backoff_ms`. Both spellings are now accepted. `@retry(max: 3i, delay_ms: 50i)` now retries up to 3 times as expected.
- **WARN-001 fix (spurious "spawned task never executed" warning — PR #268):** `run_workflow()` and `run_graph()` were printing a false warning after every successful run. Coroutines spawned *during* `run_loop()` by task callbacks were incrementing `_spawned_without_loop` and the counter was only reset at the *start* of `run_loop()`, not the end. Fixed by resetting to 0 at the end of `run_loop()` as well. Tasks that run inside a loop are not unrun.

### CLI

- **`nodus serve --help` and `nodus worker --help` now print help and exit (PR #267):** Both commands were starting the server / attempting live worker registration instead of showing usage. Added `--help`/`-h` guards matching the pattern used by every other command. Full usage text added to `_COMMAND_HELP` for both commands.

### Documentation

- **`@exactly_once` scope warning (EXACT-001 — PR #268):** Added a scope note to `_lower_exactly_once()` in the compiler and a new `@exactly_once` subsection in `docs/guide/ai-primitives.md` clarifying that the annotation deduplicates within a single `NodusRuntime` instance only — not across separate instances, threads, or process restarts. Documents how to get durable idempotency via a persistent `EffectStore`.
- **`std:async` channel builtin note (CHAN-001 — PR #268):** `docs/guide/standard-library.md` now explicitly notes that `channel()`, `send()`, `recv()`, `close()`, `spawn()`, and `coroutine()` are VM builtins and must be called directly — `async.channel()` fails with "Missing module export: channel".
- **Type annotation enforcement note (TYPES-001 — PR #268):** `LANGUAGE_STABILITY_INDEX.md` entry for optional type annotations now explicitly states that `let x: int = "hello"` succeeds silently with no runtime enforcement, and names `nodus check --strict` as the forward path.

---

## [4.0.5] - 2026-06-15

### Stability graduations

The following experimental language surfaces have completed the graduation
criteria (two eval cycles without regression, ≥70% coverage, closed issues,
documented semantics) and are promoted in the Language Stability Index:

- **`spawn`, `coroutine`, `channel`**: Experimental → **Mostly Stable**
  SCHED-001 (#94), SCHED-002 (#95), CHAN-001 (#107), and CIRC-001 (#103) are
  all resolved. API is frozen.
- **`workflow`, `goal`, `step`**: Experimental → **Mostly Stable**
  WorkflowFrameworkRunner path unified (#108, #109). WF-SCAN-001 (#102) and
  checkpoint API (#110) resolved. NAME-COL-001 (#104) resolved via Option A
  (in-tree rename completed 2026-05-31).
- **`yield expr`**: Mostly Stable → **Stable**
  Semantics and `YIELD` opcode unchanged since v1.0; promoted to Stable.

### Documentation

- **Language Stability Index** updated to v4.0.5: graduation entries above,
  string interpolation corrected to Stable (was incorrectly marked "planned
  for v4.0" — shipped in v4.0), `+=/-=/*=/=/=` compound assignment added
  (shipped in v4.0.1), DAP evaluate corrected (implemented, #106 closed),
  coverage gate updated to 70% (raised from 60% on 2026-05-31).

### Companion tooling (published alongside this release)

- **nodus-vscode v0.1.0** — VS Code extension; TextMate grammar, snippets,
  diagnostics, run/format/DAP/LSP support. Published to VS Code Marketplace
  under publisher `MasterplanInfiniteWeave`.
- **nodus-jupyter v0.1.0** — Jupyter kernel for Nodus. Cross-cell state via
  full source accumulation. `pip install nodus-jupyter`. Published to PyPI.
- **nodus-mcp-server v0.1.0** — Standalone MCP tool server wrapping a
  NodusRuntime. 6 MCP tools. Available on GitHub.
- **nodus-adapter-base v0.1.0** — Abstract base for channel adapters;
  reconnect loop, health recording, `ConnectionManager`. Published to PyPI.

---

## [4.0.4] - 2026-06-13

### Fixes

- **#254 fix (`identity.session_id()` nil under CLI — residual from #236):** `module.py` now propagates `session_id` to child VMs alongside `trace_id`. One-line addition: `vm.session_id = getattr(caller_vm, "session_id", None)` after the existing `trace_id` propagation.
- **#255 fix (retry error trace bleeds to stderr on eventual workflow success):** `task_graph.py` marks the exception with `_retry_pending = True` when a step will be retried. `scheduler.py` checks that flag before printing and suppresses the per-attempt trace; the error is only printed if retries are exhausted and the step permanently fails.

---

## [4.0.3] - 2026-06-11

### Fixes

- **#225 fix (tool.register in imported module → re-execution storm):** `builtin_tool_invoke` now saves the bytecode context at registration time and creates an isolated child VM when invoking a handler whose code differs from the current root VM. Eliminates the entry-script re-execution loop caused by `run_closure` executing the wrong bytecode after `reset_program`.
- **#226 fix (step `with { retries: N }` no-ops under `nodus run`):** Added `inline_retries=True` path to `run_workflow_code` that loops on `retry_scheduled` responses — sleeping `retry_delay_ms` then calling `resume_graph` — so `nodus run` honours step-level retries without a long-running workflow framework sweeper. The workflow framework's external retry path is unchanged (default `inline_retries=False`).
- **#227 fix (state vars invisible in string interpolation):** `_StateRewriter` in `workflow_lowering.py` now recurses into `InterpolatedString` sub-expressions, so `"\(x)"` inside a workflow step correctly rewrites `x` to `__state["x"]`.
- **#228 fix (`let` in `for` loop — no per-iteration binding):** New `RESET_LOCAL_IDX` opcode emitted before `STORE_LOCAL_IDX` in `ForEach` (for the loop variable) and `Let` (for all let bindings). It writes `None` directly to the locals-array slot without touching any existing Cell, so the next `MAKE_CLOSURE` creates a fresh per-iteration Cell rather than reusing the previous iteration's Cell.
- **#229 fix (`run_loop()` swallows coroutine errors):** `builtin_run_loop()` now returns the list of coroutine error strings (e.g. `["worker failure"]`) when any worker failed, instead of returning `nil`. Coroutine isolation is preserved (session continues), but callers can detect partial failure by checking the return value.
- **#230 fix (`tool.register` JSON-Schema form crashes at invoke):** `_normalize_schema` now deep-converts nested Nodus Records in `properties` values via `_as_dict`, so `"type" in prop` succeeds at validation time. JSON-Schema-style registration (`{type: "object", properties: {x: {type: "string"}}, required: [...]}`) now works end-to-end.
- **#231 fix (`time.format()` garbled with strftime tokens):** `builtin_time_format` now detects `%` in the format string and delegates to Python's `datetime.strftime`, enabling standard strftime syntax (`%Y-%m-%d %H:%M:%S`). The existing Java/ICU token syntax (`yyyy-MM-dd HH:mm:ss`) continues to work unchanged.
- **#232 fix (`nodus test` UnicodeEncodeError on Windows):** Test runner output is now written through `_safe_write`, which falls back to `sys.stdout.buffer.write(...encode("utf-8", errors="replace"))` on `UnicodeEncodeError`, fixing the crash on Windows cp1252 consoles caused by `✗`/`✓` characters.
- **#233 fix (`nodus test` rejects `../lib/x` from `tests/` subdir):** `_run_one_file` now calls `_find_project_root` to walk up from the test file directory to find `nodus.toml`, using that as the sandbox root instead of the test file's directory. `import "../lib/tools"` from `tests/` is now valid when the resolved path stays within the project root.

### Known bugs (found during Sentinel evaluation against v4.0.2, filed 2026-06-10)

**Critical (P0)**
- **#225 (tool.register in imported module → re-execution storm):** Fixed in this release — see Fixes above.
- **#226 (step `with { retries: N }` no-ops under `nodus run`):** Fixed in this release — see Fixes above.

**High (P1)**
- **#227 (state vars invisible in string interpolation):** Fixed in this release — see Fixes above.
- **#228 (`let` in `for` loop — no per-iteration binding):** Fixed in this release — see Fixes above.
- **#229 (`run_loop()` swallows coroutine errors):** Fixed in this release — see Fixes above.

**Medium (P2)**
- **#230 (tool JSON-Schema form explodes at invoke):** Fixed in this release — see Fixes above.
- **#231 (`time.format()` garbled):** Fixed in this release — see Fixes above.
- **#232 (`nodus test` UnicodeEncodeError on Windows):** Fixed in this release — see Fixes above.
- **#233 (`nodus test` rejects `../lib/x` from tests/ subdir):** Fixed in this release — see Fixes above.

**Low (P3) — Fixed in this release**
- **#214 (`_last_vm` still public):** Renamed internal storage to `__last_vm` (name-mangled). `_last_vm` is now a `@property` that emits `DeprecationWarning` pointing to `get_execution_stats()`.
- **#234 (`cb.create` map form crashes):** Python builtin now accepts both positional `(name, threshold, timeout_secs)` and map `(name, {failure_threshold, recovery_timeout_ms})` forms. `.nd` wrapper retains 3-arg positional signature; `create_config(name, config)` added for map form.
- **#235 (`cb.call` never throws on circuit-open):** `cb.call` now throws `circuit_open` when the breaker is in open state. Function-call failures still return `{kind: "circuit_error", message: ...}` to allow failure accumulation before the breaker trips.
- **#236 (`identity.trace_id/session_id` nil under CLI):** `runner.py` now auto-generates `trace_id` and `session_id` UUIDs before script execution, matching the documented auto-generation behaviour.
- **#237 (`mem.tag`/`mem.forget` not implemented):** Both functions added to `std:memory`: `forget(key)` aliases `delete(key)`; `tag(key, tags)` stores tags under `__nodus_tags__:<key>`.
- **#238 (`tool.execute`/`tool.available` missing in `std:tool`):** Added `execute(name, args)` (alias for `invoke`) and `available(name)` (alias for `has`) to `std:tool`. Added `has(name)` to `std:tools`.
- **#239 (`fx.get_result()` absent):** `effect_get_result(action_id)` builtin added; `std:effects` exposes it as `get_result(action_id)` — returns the cached result value or `nil` if not yet complete.
- **#240 (failed-step IDs inconsistent wf vs goal):** `failed_id()` in `task_graph.py` now always prefers `step_name` over `task_id`, making `result["failed"]` consistent for both workflows and goals.
- **#241 (`nodus test` absent from `--help`):** `test [path]` added to the Execution section of `_render_help()`.
- **#242 (`.nodus/` run artifacts never cleaned up):** `nodus workflow cleanup` now removes runs in `failed` and `dead_lettered` terminal states in addition to `completed`.

### Tests

- **#252 (stdlib contract test suite):** 87-test contract suite added to `tests/test_stdlib_contracts.py`, gated on `NODUS_RUN_CONTRACTS=1`. Verifies installed-wheel API shapes match documentation for all stdlib modules (tool, identity, effects, sys, memory, retry, circuit-breaker, channel, http, subprocess, hash, time, fs, encoding, json, math). Run with `NODUS_RUN_CONTRACTS=1 python -m pytest tests/test_stdlib_contracts.py`.

---

## [4.0.2] - 2026-06-10

### Fixed

- **#207/#208 (@exactly_once broken):** Idempotency not enforced; return value always nil.
- **#209 (allowed_commands not enforced):** Blocked binaries run freely in embedded mode.
- **#210 (@retry silent skip):** Function body runs 0 times when nodus-retry missing.
- **#212 (event_sinks never fires):** Sink callable wired but never called.

### Added

- **#211 (trailing comma in multiline):** `[1i, 2i,]` now valid syntax.
- **#213 (channel() docs):** Correct positional API documented (`channel(2i)` not `channel(maxsize=N)`).

---

## [4.0.1] - 2026-06-10

### Added

- **#101 (@annotation syntax): `@exactly_once` and `@retry(...)` function decorators.**
  Annotations are lowered at compile time — no new opcodes, no BYTECODE_VERSION bump.
  Lexer: `@` added to the OP token set. AST: new `Annotation(name, args)` node; `FnDef`
  gains an `annotations` list field. Parser: `annotated_fn_def()` collects one or more
  `@name` / `@name(k: v, ...)` annotations before `fn`; works in top-level and `export`
  positions. Compiler lowering:
  - `@retry(max_attempts: N, backoff_ms: M)` — wraps the original body in a zero-arg
    closure and calls `retry_call(fn() { body }, policy_map)`. Parameters are captured as
    upvalues automatically. Requires `nodus-retry`.
  - `@exactly_once` — generates the full `effect_resolve` wrapper: computes action ID from
    fn-name + params, checks `effect_resolve().done` (Record field access via `Attr`), calls
    `effect_pending` on a cache miss, runs the body, calls `effect_complete`, and returns the
    result. Idempotent across calls with the same arguments.
  - Unknown annotations raise a compile-time `LangSyntaxError`.
  Closes #101.

- **Compound assignment operators `+=`, `-=`, `*=`, `/=` (PR #183).**
  Desugared by the parser — no new opcodes, no BYTECODE_VERSION bump. Works on
  variables (`x += 1i`), index targets (`lst[i] += n`), and field targets
  (`rec.field += n`). The formatter preserves the short form as a round-trip.

- **Multiline expressions inside delimiters (PR #178).**
  Function calls, list literals, and map literals can now span lines. Newlines
  inside an unclosed `(`, `[`, or `{` are silently consumed instead of terminating
  the statement — the same rule used by Python, JavaScript, and Go.

- **`std:math` bit operations (PR #172):** `math.bit_and(a, b)`, `math.bit_or(a, b)`,
  `math.bit_xor(a, b)`, `math.bit_not(a)`, `math.bit_lshift(a, n)`,
  `math.bit_rshift(a, n)`. All six validate int-typed arguments; shifts require a
  non-negative amount.

- **`NodusRuntime(allow_subprocess=False)` and `allow_network=False` (PR #165).**
  Capability flags added end-to-end: `VM.__init__`, `BuiltinRegistry`, and
  `NodusRuntime`. When disabled, the matching stdlib modules are replaced with
  sandbox-error stubs so every call path — including calls routed via
  `import "std:subprocess"` — is gated. Critical bug fix: `NodusModule.invoke_function()`
  now propagates both flags to child VMs (previously they could be bypassed via a
  module import).

- **`NodusRuntime(allow_env=False)` (PR #189).**
  Gates all six `env_*` builtins and their `std:env` module-method equivalents.
  Mirrors the `allow_subprocess` / `allow_network` pattern. Bug fix:
  `invoke_function()` now propagates all three capability flags to child VMs
  consistently.

- **`NodusRuntime(allowed_commands=[...])` (PR #198).**
  Subprocess allowlist — scripts may only invoke binaries named in the list.
  Shell mode (`shell=True`) is blocked entirely when the list is set.
  Closes #161.

- **`NodusRuntime(allowed_hosts=[...])` (PR #198).**
  HTTP allowlist — requests to hosts not in the list raise a sandbox error.
  Closes #162.

- **`NodusRuntime(event_sinks=[...])` (PR #200).**
  Wires event observer callables to `vm.event_bus` immediately after VM construction
  so sinks observe the full execution. Closes #190.

- **`NodusRuntime(coroutine_timeout_ms=N)` (PR #200).**
  Per-coroutine wall-clock deadline. `builtin_spawn()` stamps it onto each spawned
  coroutine as `task_timeout_ms`; the scheduler enforces it on first resume.
  Closes #191.

- **`NodusRuntime.get_execution_stats()` (PR #200).**
  Returns `{"instructions_executed": int, "coroutines_spawned": int}` — the
  documented public replacement for the deprecated `_last_vm`.

- **`NodusRuntime.clear_shared_state()` class method (PR #172).**
  Resets process-level singletons (`GLOBAL_MEMORY_STORE`, `AGENT_REGISTRY`,
  `_GRAPH_*`) for clean sequential restart after `shutdown()`. Does not fix
  concurrent multi-instance isolation (tracked as #166 RUNTIME-001).

- **`channel(N)` optional capacity cap (PR #197).**
  `send()` raises `runtime_error("channel", ...)` when the cap is exceeded.
  Omitting the capacity argument preserves the existing unbounded behaviour.
  Correct call syntax is positional: `channel(2i)` — not `channel(maxsize=N)`.
  Closes #175.

- **String indexing (PR #197).**
  `"hello"[1]` returns `"e"` with bounds checking. Out-of-range raises
  `runtime_error("index", ...)`. Closes #171.

- **Capability audit events (PR #165).**
  `vm.event_bus` now emits `RuntimeEvent("capability_use")` for `fs_read`,
  `fs_write`, `fs_exists`, `fs_append`, `fs_list`, `http_request` (method + URL),
  and `subprocess_run` (cmd + shell flag). Embedders get a real-time capability
  log with no extra configuration.

- **`nodus serve` unauthenticated startup warning (PR #165).**
  A `stderr` warning is printed when `--auth-token` is not configured, telling
  operators that all requests are accepted without authentication.

### Changed

- **`NodusRuntime.last_vm` renamed to `_last_vm` (PR #200).**
  Signals this is an implementation detail, not a stable API. Use
  `get_execution_stats()` for runtime metrics. **Migration:** replace `rt.last_vm`
  with `rt._last_vm` (or switch to `get_execution_stats()`). Closes #186.

- **`httpx` is now an optional dependency (PR #172).**
  `pip install nodus-lang` no longer installs httpx. Use `pip install nodus-lang[http]`
  or `nodus-lang[server]` to restore it. When httpx is absent all `std:http` builtins
  emit a clear install-hint error instead of an import crash.

- **Integer division now returns an integer (PR #197).**
  `6i / 2i` returns `3` (floor division) instead of `3.0`. Mixed-type expressions
  (`6i / 2.0`) still return a float. Closes #151.

- **Expression nesting depth limit raised from 50 to 100 (PR #178).**
  Accommodates generated code and macro expanders that previously hit the ceiling.

### Fixed

- **#106 (DAP-001): DAP `evaluate` command implemented — expression evaluation at breakpoints.**
  VS Code debug console and any DAP client can now evaluate Nodus expressions while paused.
  The server compiles the expression as `let __eval_result__ = (<expr>)`, runs it in a
  child VM that inherits a Cell-unwrapped copy of the paused VM's globals and current-frame
  locals (read-only — side effects do not modify the paused session). Returns `result`,
  `type`, and `variablesReference: 0`. Syntax errors and runtime errors return a DAP error
  response; the debug server never crashes on a bad expression. `allowed_paths` and
  `host_globals` are forwarded to the child VM so sandbox integrity is preserved.
  Closes #106.

- **UX: six runtime-audit gaps (PR #150).**
  - `HostFunctionError` from host-registered callbacks now returns `ok=False` instead
    of escaping `run_source()` as a live Python exception.
  - Indexing a caught error record (`e[0]`) adds: _"this is a caught thrown value —
    access the original via e.payload"_.
  - `spawn()` without `run_loop()` appends `"Warning: N spawned tasks never executed"`
    to `Result.stderr`.
  - Spawned-coroutine errors are collected in `result["spawned_errors"]` for embedder
    inspection without parsing stderr.

- **UX: error-message improvements from user reality audit (PR #159).**
  `import "std:channel"` now gives _"channel(), send(), recv(), and close() are
  built-in functions — no import needed"_ instead of an unhelpful path dump.
  Additional targeted hints for other common mistake sites.

- **#163 (SEC-004): `NODUS_ALLOWED_PATHS` env var now honoured in embedded mode
  (PR #197).** `NodusRuntime()` reads it when `allowed_paths` is not passed explicitly.

- **#164 (SEC-005): Symlink traversal fixed (PR #197).** All path enforcement points
  now use `os.path.realpath` instead of `os.path.abspath`.

- **#152 / #153: Division and modulo by zero raise `runtime_error("math", ...)` (PR #197).**
  Previously returned IEEE 754 `inf` / `nan` or inconsistent error records.

- **`run_source()` thread safety (PR #178).** `NodusRuntime` gains `_run_lock`
  (threading.Lock); concurrent `run_source()` calls serialize instead of racing on
  `_last_vm`.

- **Default workflow sweep thread auto-starts (PR #178).** `get_default_workflow_runner()`
  starts a daemon thread (`nodus-workflow-sweep`) on first call; calls
  `expire_wait_timeouts()` every 30 seconds so workflow wait-deadlines are enforced
  without host involvement.

- **#187: `legacy_error_dict()` consolidated onto `coerce_error()` path (PR #196).**
  Eliminates duplicate exception-parsing logic; all exception types derive their
  legacy dict from `coerce_error()` except `TypeError` (preserved to keep the
  `"type"` prefix that `format_error_payload` depends on).

- **#184 (BI-03): Core value types extracted to `src/nodus/vm/types.py` (PR #201).**
  `Cell`, `Closure`, `_ClosureProxy`, `Record`, `BuiltinMethod`, and `Frame` moved
  out of `vm.py`. Re-imports in `vm.py` preserve backwards compatibility for existing
  code using `from nodus.vm.vm import Record`.

### Removed

- **`nodus.run_source` top-level re-export dropped (PR #196, closes #188).**
  Deprecated in v4.0; removed from `nodus.__init__`. Use `NodusRuntime.run_source()`
  from `nodus.runtime.embedding`.

---

## [4.0.0] - 2026-06-04

> **SemVer note:** The following additions were implemented during the v4.0.0
> development cycle and are all part of v4.0.0. Published to PyPI 2026-06-04.

### Added (Phase 6 — AI-native primitives)

- **Phase 6A — Execution identity auto-propagation:** VM gains `execution_unit_id`
  (always set, `secrets.token_hex(8)`, unique per VM instance) and injectable `trace_id`
  (nil by default; set via `NodusRuntime.set_trace_id()`). Both fields are automatically
  injected into every `RuntimeEvent` emitted (memory, tool, workflow, error, syscall).
  New `std:identity` stdlib module exposes `identity.trace_id()`, `identity.session_id()`,
  `identity.execution_unit_id()`. Module VM propagation: `NodusModule.invoke_function`
  now forwards `trace_id`, `execution_unit_id`, `event_bus`, `effect_store`,
  `memory_store`, and `circuit_breakers` from the caller VM to each cross-module invocation.

- **Phase 6B — Stdlib memory extensions:** `std:memory` gains three namespaced KV
  operations: `memory.recall_from(ns, key)`, `memory.recall_all(ns)`,
  `memory.share(ns, key, val)`. Keys are prefixed `{ns}::` in the in-process
  `MemoryStore`. All three emit dedicated runtime events (`memory_recall_from`,
  `memory_recall_all`, `memory_share`). Memory builtins extracted from `VM.__init__`
  inline dict into `builtins/memory_module.py` (pure refactor).

- **Phase 6C — sys.v1.* syscall dispatch:** New `services/syscall_runtime.py` with
  `SYSCALL_REGISTRY`, `call_syscall(name, payload, vm)`, and a stable uniform envelope:
  `{status: "ok"|"error", data, error, trace_id}`. Four initial syscalls registered:
  `sys.v1.memory.get`, `sys.v1.memory.put`, `sys.v1.memory.delete`,
  `sys.v1.memory.recall_from`. New `syscall(name, payload)` and `syscall_list()`
  builtins. New `std:sys` stdlib module with ergonomic helpers.

- **Phase 6D — EffectStore as language primitive:** `nodus-retry` promoted from optional
  to required dependency. VM gains `self.effect_store = InMemoryEffectStore()`. New
  `builtins/effects_module.py` registers: `effect_resolve(id)`, `effect_pending(id, hash)`,
  `effect_complete(id, status, result)`, `effect_action_id(type, payload, scope)`,
  `effect_store_size()`. New `std:effects` stdlib module. `NodusRuntime.set_effect_store()`
  for Python-host injection.

- **Phase 6E — Retry/circuit-breaker stdlib bindings:** Optional-dep stdlib wrappers for
  `nodus-retry` (`std:retry` — `retry.call(func, policy_map)`) and `nodus-circuit-breaker`
  (`std:circuit_breaker` — `cb.create/call/state/reset`). Both packages remain optional;
  builtins return a `{kind: "dependency_error"}` map when not installed. `VM` gains
  `self.circuit_breakers: dict` (propagated cross-module). `_ClosureProxy`-aware execution
  in both bridge builtins.

- **Phase A — HandlerContract in nodus_schema:** New `src/nodus_schema/contracts.py`
  defines `HandlerContract` dataclass with `name`, `description`, `input_schema`,
  `returns_schema`, `effects`, `capabilities_required`, `version`, `tags`, `deprecated`.
  `VALID_EFFECTS` frozenset: `pure | reads_state | writes_state | network | filesystem |
  spawns_task`. `validate()` returns structural error list. Exported from
  `nodus_schema.__init__`.

- **Phase B — tool.register() effects and returns_schema enforcement:**
  `builtins/tool_module.py` adds `_validate_effects()` and `_validate_return()` helpers.
  `tool.register()` now accepts `effects` (validated against `VALID_EFFECTS`; `pure` is
  mutually exclusive; unknown effects → `invalid_metadata` error) and `returns_schema`
  (normalized at registration). `tool.invoke()` validates handler return value against
  `returns_schema`; violation produces a `contract_violation` error record.

- **Phase C — nodus-extension contract fields:** `nodus-extension`'s `ToolSurface` gains
  `returns_schema` and `effects` fields with Pydantic validator enforcing the closed effects
  vocabulary. Bridge passes new fields through to the tool registry entry.

- **Phase D — nodus_gate --contracts flag:** New `tools/nodus_gate/contracts_phase.py`
  implements 6 smoke-test checks on `HandlerContract` infrastructure. `--contracts` flag
  added to `nodus_gate` CLI; wired into `--all`. Output formatted via `format_contracts()`
  in `output.py`.

### Changed

- `nodus-retry>=0.1.0` promoted from optional to required dependency in `pyproject.toml`.
  `EffectStore` is now always available — agents can rely on it without checking installation.

### New packages (ecosystem)

- **nodus-sdk v0.1.0** — Unified platform SDK at `C:\dev\nodus-sdk`. Single-package
  installation story: `pip install nodus-sdk[agent,sql,fastapi]`. Provides
  `NodusSDKRuntime` with fluent `attach_*` bridge methods, `create_runtime(**kwargs)`
  factory, and 9 bridge modules: redis, http, llm, observability (wrappers over existing
  packages), sql (SQLAlchemy), vector (pgvector), scheduler (APScheduler), webhook (HMAC
  signing + retry), api (FastAPI router + `NodusTraceMiddleware`). 99 tests.

- **nodus-store-sql v0.1.0** — Promoted from incubator scaffold at `packages/nodus-store-sql`
  to standalone production package at `C:\dev\nodus-store-sql`. SQLAlchemy 2.x persistence
  adapters for three durable state surfaces: `RunStore` (optimistic locking, `list_by_status`,
  `list_by_owner`), `EventStore` (append-only with `append_batch`, pagination),
  `JobStore` (atomic `claim_pending`). `[async]` extra adds `AsyncSqlStore` / `AsyncRunStore`
  / `AsyncEventStore` / `AsyncJobStore` via `sqlalchemy.ext.asyncio`. 47 tests (31 sync +
  16 async). Closes the last gap in both ecosystem audits.

### Fixed

- **#107 (CHAN-001): recv() blocked on empty channel no longer orphaned silently.**
  The scheduler now tracks channels with waiting receivers in `_recv_channels`. When
  `recv()` blocks, the channel is registered; when `send()` or `close()` wakes receivers,
  it's deregistered. The scheduler exits its loop only when all pending work is truly
  exhausted. If only blocked `recv()` calls remain with no possible sender (no runnable
  coroutines, no timers, no daemon channels), the scheduler raises a `deadlock` runtime
  error instead of silently returning. Closes #107.
- **#99 (EMBED-003): `subprocess_spawn` pump threads are now joined on `reset()`/`shutdown()`.**
  Each `subprocess_spawn` call registers its two daemon pump threads (stdout + stderr)
  in `vm._spawned_handles`. `NodusRuntime.reset()` and `NodusRuntime.shutdown()` now
  kill any live subprocesses and join their threads (500ms timeout per thread) before
  releasing the VM reference. The handles list is cleared so no stale references accumulate
  across calls in long-lived embedded servers. Closes #99.
- **#108/#109: `run_goal()` and `resume_goal()` now route through `WorkflowFrameworkRunner`.**
  Both functions previously bypassed the framework runner and called the task-graph layer
  directly. They now call `get_default_workflow_runner().start_graph()` and
  `get_default_workflow_runner().resume_workflow()` respectively, so every goal execution
  creates a persisted framework run record with `execution_kind='goal'`, and resumptions
  increment `resume_count` in the store. The `_rebuild_workflow_graph` callback handles both
  `goal` and `workflow` kinds transparently. Closes #108, #109.
- **#110: Checkpoint API documented and tested.** Eight new tests in `tests/test_checkpoints.py`
  cover checkpoint label creation, multi-checkpoint ordering, resume-from-checkpoint,
  `resume_count` increment, duplicate-label last-wins semantics, and rollback scope
  (checkpointed task + dependents only; sibling steps unchanged). Module docstring
  documents the `checkpoints` (public) vs `engine_checkpoints` (internal snapshot) split.
  Closes #110.
- **#102: `LocalWorkflowStore.list_runs()` uses mtime-based scan to skip old files.**
  Switched from `os.listdir()` full-read to `os.scandir()` with `entry.stat().st_mtime`
  check. Files older than `terminal_max_age_days` (default 30) are skipped without loading
  their JSON. New constructor parameter `terminal_max_age_days` (set to 0 to disable).
  Prevents >2s sweep latency seen in CI with 670+ accumulated run files. Closes #102.
- **#94 (SCHED-001): cooperative sleep no longer counted against execution deadline.**
  The scheduler now extends `vm.deadline` by the actual wall-clock duration of each
  `time.sleep()` it calls while waiting for timers or I/O channels. Only active
  instruction execution consumes the deadline budget; idle sleep time is excluded.
  A coroutine sleeping 4×100ms with `timeout_ms=200` now completes cleanly. CPU
  tight-loops are still killed. Closes #94.
- **#96 (SCHED-003): scheduler sandbox deadline path now has test coverage.**
  `SchedulerSandboxLimitTests` exercises the full `run_source` → scheduler → deadline path.
  `Chan001OrphanTests` covers the `_recv_channels` deadlock detection path. Closes #96.
- **#83 (BUG-NEW-01): `1ii` now gives a parse error with a suggestion.** The lexer detects
  integer literals followed immediately by identifier characters (e.g. `1ii`, `5ib`) and
  raises `LangSyntaxError` with a "did you mean `1i`?" message instead of a confusing
  runtime name error.
- **#116 (BUG-116): `spawn().wait_async()` is now truly async.** Previously a synchronous
  alias for `wait()`; now uses the same daemon-thread + channel suspension pattern as
  `subprocess_run_async`, allowing multiple spawned processes to wait concurrently.
- **#128 (BUG-128): `push()` is now a top-level builtin alias for `list_push()`.** Resolves
  the naming inconsistency where `push` only worked after `import "std:collections"`.
- **#131 (BUG-131): Em-dashes in `nodus --help` and `nodus stability` replaced with ASCII
  `--`.** Prevents mojibake on Windows console (cp1252/cp850).

### Documentation

- **`EXECUTION_INVARIANTS.md` — added I-WFLOW-04/05/06:** Documents step dependency
  ordering (steps do not run until all `after` dependencies complete), checkpoint snapshot
  semantics (state deep-copied at call time, public API strips internal `state` field),
  and resume idempotency (completed steps are never re-executed). Closes #111.

### Added (original 4.0.0 scope)

- **Third-party .nd module resolution via `nodus.nd` entry-point group:** Pip-installed
  Nodus libraries can now be imported with a bare `import "library-name"` after
  `pip install library-name`, with no additional setup steps. Libraries declare
  a `[project.entry-points."nodus.nd"]` entry in their `pyproject.toml`; the
  value is a `module:callable` reference where the callable returns the absolute
  path to the package's `.nd` source root directory. The resolver fires this
  check as the fourth lookup tier, after project-root, `.nodus/modules/`, and
  stdlib — local always wins, installed is last resort. The colon form
  `import "library-name:submodule"` resolves `submodule.nd` within the nd root.
  Import failure errors now list all attempted paths including `.nodus/modules/`
  (previously omitted) and the entry-point check result. See
  `docs/guide/library-entry-points.md` for the full contract and library-author
  checklist. This is the final v4.0 language-complete piece; nodus-mcp and
  nodus-a2a can now scaffold with `pip install` as the sole install step.

- **3D.2 — Equality coercion narrowing (Doc 11):** `==` now performs numeric-only
  coercion (int ↔ float) and rejects cross-family coercions. `0i == false` is
  `false` in v4.0 (was `true`). `1i == true`, `"" == false`, `"1" == 1i` are
  all `false`. Number-family coercion preserved: `1i == 1.0` is still `true`.
  `!=` updated for consistency. New builtins: `type_eq(a, b)` (strict same-type
  equality), `bool_equal(value, bool_value)`. New `std:bool` module exposing
  `bool.equal(x, bool_value)`. Breaking change for code relying on `0 == false`
  or `1 == true`.

- **3D.1 — type() naming reconciliation (Doc 10):** `type(1.0)` now returns
  `"float"` (was `"number"`). `type(42)` (unadorned literal) also returns
  `"float"`. `type(1i)` unchanged (`"int"`). New math helpers: `math.is_float(x)`,
  `math.is_numeric(x)` (joins existing `math.is_int`). Breaking change for code
  comparing `type(x) == "number"` — update to `math.is_float(x)` or `"float"`.

- **3C.4 — nodus_gate doc-vs-code reconciliation gate (Doc 12):** New
  `tools/nodus_gate/` Python tool implementing the three-phase verification gate.
  `python -m tools.nodus_gate.cli --static` verifies every `import "std:*"` and
  `nodus <cmd>` in docs exists in the codebase. `--runtime` executes all
  ` ```nodus ` and ` ```nodus-expect=output ` code blocks in documentation and
  verifies they run clean / produce expected output. `--closed-issues` parses
  `CHANGELOG.md [Unreleased]` for issue references, locates tests by file
  convention or `# closes: #N` marker, and runs them. `--all` runs all three.
  Supports `.nodusgate-allow` allowlist, `--verbose`/`--quiet`/`--format` flags.
  Mandatory pre-release step per the PLAYBOOK_MAJOR.md Phase 4 exit criterion.

- **3C.3 — std:test framework (Doc 07 + Doc 08):** New `std:test` namespace
  implementing a full pytest/jest-equivalent test framework. 11 assertions
  (`assert`, `assert_eq`, `assert_neq`, `assert_err`, `assert_ok`, `assert_kind`,
  `assert_throws`, `assert_close`, `assert_contains`, `assert_has_key`,
  `assert_in_range`). Suite/case API: `test.suite`, `test.case`, `test.case_async`,
  `test.skip`. Lifecycle hooks: `before_all`, `after_all`, `before_each`,
  `after_each`. Fixtures with test/suite scopes and `test.cleanup` teardown.
  Parameterized tests via `test.parameterize` (list and map row forms). Async
  tests with virtual clock: `test.advance_clock`, `test.flush_async`. Test
  isolation by default (env, cwd, tool registry reverted between tests).
  CLI: `nodus test [path] [--filter] [--format] [--coverage] [--bail]
  [--verbose] [--quiet]`. Output formats: pretty, plain, JSON, JUnit XML.
  Coverage: line-hit collection via event bus; JSON + HTML reports written
  to `./coverage/` with `--coverage` flag. Doc 08 coverage integration.

- **3C.2 — Tool registry library-side handlers (Doc 06):** New `std:tool`
  namespace for dynamic tool registration. `tool.register({name, handler,
  description, schema?, version?, tags?, deprecated?, metadata?})` — conflict
  on duplicate name returns err (`category: "registration_conflict"`). Schema
  supports simple flat map form (auto-normalized to JSON Schema) and full JSON
  Schema. `tool.unregister(name)`, `tool.invoke(name, args)`,
  `tool.lookup(name)`, `tool.list_tools(filter?)`, `tool.has(name)`. Deprecated
  tools emit a warning once per VM instance on first invocation.
  `NodusRuntime.tool_registry` property exposes a Python-side `ToolRegistry`
  wrapper with the same API; Python-registered tools persist across `run_source`
  calls and are pre-populated into each VM. Value translation (Nodus ↔ Python)
  for Python callable handlers. `threading.RLock` for concurrent host access.

- **3C.1 — String interpolation:** Swift-style `"\(expr)"` syntax for inline
  expression embedding in string literals. Lexer uses a character-by-character
  mode-stack (`_lex_string` / `_lex_interp`) replacing the prior regex-based
  string match; plain strings (no `\(`) still emit the classic `STR` token for
  full backward compatibility. Interpolated strings emit a token sequence:
  `STRING_START`, zero or more `STRING_LITERAL` / (`INTERP_START` expr-tokens
  `INTERP_END`) interleaved parts, `STRING_END`. Parser builds an
  `InterpolatedString(parts)` AST node where each part is `StringLiteralPart`
  or `InterpolationPart`. Compiler lowers to existing opcodes: each literal
  part becomes `PUSH_CONST`, each interpolated expression is compiled then
  coerced with `CALL str 1`; all parts are joined with N−1 `ADD` ops. No new
  bytecode opcodes (BYTECODE_VERSION stays at 4). Escape sequences (`\n`,
  `\t`, `\r`, `\0`, `\"`, `\\`, `\xHH`, `\uXXXX`) decoded inline in the lexer
  so they work correctly in both literal and interpolated segments. Literal
  `\(` is written `\\(` in source. Empty interpolations (`"\()"`) and format
  specifiers (`"\(x:.2f)"`) are parse errors with descriptive messages. Nesting
  depth capped at 32 levels. Formatter round-trips interpolated strings
  correctly. Analyzer treats `InterpolatedString` as `STRING` type. AST printer
  handles the new nodes. 39 new tests added (`tests/test_string_interpolation.py`).
  1227 total tests passing.

- **3B.5 — std:subprocess:** New `std:subprocess` namespace with 7 public
  functions: `run(argv, options?)`, `run_async(argv, options?)`,
  `shell(command, options?)`, `shell_async(command, options?)`,
  `spawn(argv, options?)`, `spawn_shell(command, options?)`,
  `shell_quote(string)`. `run`/`shell` block until process exit and
  return a result record (`stdout`, `stderr`, `exit_code`, `duration_ms`,
  `command`) or err record (`kind: "subprocess_error"`, five `category`
  values: `exit_code`, `timeout`, `signal`, `spawn_error`, `io_error`).
  `spawn`/`spawn_shell` return a process handle with `stdout`/`stderr`
  Channels (background-thread pumped, registered on root-VM scheduler's
  `_io_channels`), a `stdin` record with `send`/`close` BuiltinMethods,
  and lifecycle methods (`wait`, `wait_async`, `is_alive`, `terminate`,
  `kill`, `interrupt`, `signal`). Options: `output`, `stdout`, `stderr`
  (per-stream override including file-path redirect with `>>` prefix),
  `output_encoding` (`"utf-8"` or `"bytes"`), `stdin`, `env`/
  `env_inherit`/`env_passthrough` for environment merging, `cwd`,
  `timeout_ms`/`kill_grace_ms`, `check` (default true), `process_group`,
  `chunk_mode` (`"lines"` default or `"bytes"`) for spawn streams.
  `_async` variants are Phase 3B synchronous under the hood (true async
  bridging deferred to Phase 3C). `shell_quote` uses
  `subprocess.list2cmdline` on Windows and `shlex.quote` on Unix.
  No new dependencies (Python stdlib only). 48 new tests, 1186 total passing.

- **3B.4 — std:http:** New `std:http` namespace with 19 public functions:
  8 sync verbs (`get`, `post`, `put`, `delete`, `patch`, `head`, `options`,
  `request`), 8 `_async` counterparts (Phase 3B: synchronous at I/O level;
  parallelism via Nodus scheduler), `stream`, and `sse`. Buffered response
  records have `status`, `headers`, `body`, `url`, `method`, `ok`,
  `is_redirect`, `is_client_error`, `is_server_error` fields plus
  `json()`, `header(name)`, `headers_all(name)` method fields.
  Options: `json`, `form`, `text`, `bytes`, `multipart` body keys
  (mutually exclusive); `headers`, `query`, `auth_bearer`, `auth_basic`
  shortcuts; `timeout_ms`, `connect_timeout_ms`, `read_timeout_ms`;
  `follow_redirects`, `verify_tls`, `proxy`. Stream responses carry a
  `chunks` channel filled by a background thread; scheduler's new
  `_io_channels` list is polled by `run_loop` to wake blocked coroutines.
  SSE responses carry an `events` channel with parsed event dicts
  (`event`, `data`, `id`, `retry` fields). `r.as_sse()` converts a stream
  to an SSE channel. Err records use `kind: "http_error"` with six
  `category` values (`network`, `timeout`, `client_error`, `server_error`,
  `decode_error`, `redirect_error`). Requires `httpx>=0.27,<1` (already
  in `pyproject.toml`). Scheduler extended with `_io_channels` polling
  for thread-backed Channel wakeup.

- **3B.3 — std:hash, std:encoding, std:secrets:** Three new namespaces
  using Python stdlib only (no new dependencies).
  `std:hash`: 15 hash functions (5 algorithms × one-shot/builder/file),
  5 HMAC functions, constant-time `compare`. Hash records have `to_hex`,
  `to_hex_upper`, `to_base64`, `to_base64_url`, `to_bytes` method fields
  (via `BuiltinMethod`) plus `algorithm` and `length`. Builder pattern
  is single-use; reuse after `finalize` returns err
  (`kind: "state_error"`). `std:encoding`: base64 standard/URL-safe
  encode/decode, hex lower/upper encode, hex decode, URL RFC 3986
  percent-encode, URL form-encode/decode. `std:secrets`: `random_bytes`,
  `random_int` (rejection sampling), `token_hex/base64/urlsafe/
  alphanumeric`, `uuid_v4`, `uuid_v7` (RFC 9562 manual implementation).

- **3B.2 — std:time:** New `std:time` namespace with 7 datetime constructors
  (`now`, `now_in`, `at`, `from_epoch_ms`, `from_iso8601`, `from_http_date`,
  `parse`), 6 duration constructors plus `duration_between`, 12 calendar
  operations, chrono-style format engine, and serialization helpers
  (`to_iso8601`, `to_http_date`, `to_epoch_ms`). Datetimes store
  `epoch_ms + zone`; durations store `total_ms`. DST gap/fold detection
  with `on_invalid`/`on_ambiguous` options. Err records use
  `kind: "time_error"` with four categories. `datetime` and `duration`
  Records support comparison operators (`==`, `!=`, `<`, `>`, `<=`, `>=`).
  Requires `tzdata>=2024.1` (added to `pyproject.toml`).

- **3B.1 — std:env:** New `std:env` namespace with `get`, `set`, `unset`,
  `has`, `list`, `list_keys`. All values are strings; `env.get` accepts an
  optional default; `env.set` with an invalid name (contains `=` or null byte)
  returns an err record (`kind: "env_error"`, `category: "invalid_name"`).
  Modifications affect the current process only.

- **Doc 15:** Cyclic workflow dependency detection now returns an err record
  (`kind: "workflow_error"`, `origin: "stdlib"`) instead of a plain dict.
  The payload contains `category: "cyclic_workflow"`, `cycle` (ordered list
  of step names forming the cycle), and `workflow_name`. The DFS cycle
  detector extracts the actual cycle path; ambiguous "missing tasks" cases
  return `category: "missing_tasks"`. `run_workflow_code` runner translates
  err-record returns to `ok: false` for CLI/API consumers.

- **Doc 14:** `len()`, `count()`, `index_of()`, `last_index_of()`, and `range()`
  now return `int`. `math.floor()`, `math.ceil()`, and new `math.round()` return
  `int`. `index_of()` and `last_index_of()` return `nil` when not found (was
  `-1`). New top-level builtins `count`, `index_of`, `last_index_of`, `range`
  (1–3 args) added.

- **Doc 09:** Float division by zero now returns IEEE 754 `inf`/`nan` instead
  of throwing. `0.0 / 0.0` → `nan`; `1.0 / 0.0` → `inf`; `-1.0 / 0.0` →
  `-inf`. Float modulo by zero returns `nan`. Integer division or modulo by
  zero returns an err record (`kind: "math_error"`, `origin: "vm"`). New
  `math.is_nan(x)`, `math.is_inf(x)`, `math.is_finite(x)` functions and
  `math.nan`, `math.infinity`, `math.neg_infinity` constants added to
  `std:math`.

- **Doc 13 (#78):** All err records now carry five location fields: `path`,
  `line`, `column`, `stack`, and `origin`. Stdlib-returned errs are augmented
  in `call_builtin()` with `origin="stdlib"` and the call-site location.
  VM-thrown errs get `origin="vm"` via `build_runtime_error()`. User-thrown
  errs get `origin="user"` via `_op_throw()`.

### Breaking Changes

- **`type(float)` returns `"float"` not `"number"`** (Doc 10). Code checking
  `type(x) == "number"` will silently stop matching. Migrate: use
  `math.is_float(x)` or `type(x) == "float"`. Grep for `"number"` in type
  comparisons.

- **`==` no longer coerces across type families** (Doc 11). `0 == false`,
  `1 == true`, `"" == false`, `"1" == 1` are all `false` in v4.0. Number-family
  coercion (`1i == 1.0`) is preserved. Migrate: use `bool.equal(x, true/false)`,
  `type_eq(a, b)`, or explicit type-checked comparisons.

- **`index_of()` and `last_index_of()` return `nil` for not-found** (Doc 14,
  v4.0). Was `-1` in v3.x. Migrate: check `result == nil` instead of `== -1`.

- **Float division by zero returns `inf`/`nan`** instead of throwing (Doc 09).
  Code catching `RuntimeError: Division by zero` will silently get `inf`/`nan`.
  Migrate: use `math.is_nan(x)` or `math.is_inf(x)` to check results.

- **Cyclic workflow returns err record** instead of a plain dict (Doc 15).
  Migrate: check `type(result) == "error"` for cyclic workflow detection.

- **Err records now carry location fields** (`path`, `line`, `column`, `stack`,
  `origin`) in v4.0 (Doc 13). Code pattern-matching err record fields must
  allow for the new fields.

### Fixed

- **BUG-V31E-03 (#77):** `nodus workflow run --help` and `nodus graph run --help`
  now display help text instead of treating `--help` as a script filename and
  producing "File not found: --help".

## [3.0.2] - 2026-05-25

Patch release fixing two issues surfaced by the v3.0.1 independent stress-test
eval: a patch closure failure (BUG-V31E-01, #75) and a new HIGH bug introduced
by v3.0.1's `math.log` addition (BUG-V31E-02, #76).

### Fixed (undocumented in original release)

- `strings.split(x)` (wrong arity) now produces a Nodus-voice type error
  (`type error: split(x, delimiter) expects a string`) instead of leaking the
  internal "Stack underflow" message. This was an unintended side effect of
  the v3.0.2 work that was not captured in the original release notes.
  Identified by the v3.0.2 stress-test eval. The fix is real and shipped in
  the v3.0.2 wheel; this note is a retroactive disclosure.

### Fixed

- **BUG-V31E-01 (#75):** `1I` (uppercase integer suffix) now reliably produces
  a parse-time syntax error in all distribution artifacts. The lexer fix was
  committed in v3.0.1 but was absent from the v3.0.1 wheel due to a packaging
  gap (see `docs/governance/TECH_DEBT.md` § Patch closure verification gap).
- **BUG-V31E-02 (#76):** `math.log(value, base)` now correctly returns
  `log_base(value)`. The v3.0.1 implementation silently computed `ln(base)` and
  ignored `value` for all two-argument calls. The `log` and `log_base` wrappers
  in `std:math` have been unified into a single `fn log(n, base)` that passes
  `nil` for the base when called with one argument. The separate `log_base`
  export has been removed; callers should use `math.log(n, base)`.

## [3.0.1] - 2026-05-25

Patch release addressing 22 issues found during the v3.0.0 stress-test eval.
All issues filed as GitHub #53–#74 against the v3.0.1 milestone.

### Fixed

**Replace contract completeness (Commit 1)**

- **BUG-E01 (#53):** `json.parse` type-check now returns a `type_error` err
  record when the argument is not a string, instead of throwing a VM runtime
  error.
- **BUG-E02 (#54):** `math.sqrt(-1)` now returns a `value_error` err record
  instead of throwing. The Replace contract now covers all `std:math` domain
  errors.
- **BUG-E05 (#57):** `math.log(n)` and `math.log_base(n, base)` are now
  exposed in `std:math`. Previously `math_log` was wired as a builtin but
  never surfaced through the stdlib module.
- **BUG-E06 (#58):** `math.pow(base, exp)` is now exposed in `std:math`.
  Handles `OverflowError` and returns a `math_error` err record on overflow.
- **BUG-E07 (#59):** `fs.mkdir(path)` is now exposed in `std:fs`. Creates
  the directory; returns an `io_error` err record if the path already exists
  or is inaccessible.
- **BUG-E10 (#62):** `fs.delete(path)`, `path.relative(p, base)`, and
  `path.absolute(p)` are now exposed in `std:fs` and `std:path` respectively.
  All three are Replace-wrapped and return err records on failure.
- **BUG-E13 (#65):** The parser now accepts `catch (err)` with parentheses
  around the catch variable, in addition to the existing `catch err` form.

**Embedding API (Commit 2)**

- **BUG-E03 (#55):** `NodusRuntime.run_source(host_globals=...)` now correctly
  forwards `host_globals` to the `ModuleLoader`, so named variables injected
  from the host are accessible in Nodus scripts.
- **BUG-E04 (#56):** Python exceptions raised by host-registered functions
  (via `NodusRuntime.register_function`) now propagate to the Python caller
  as the original exception type. Previously they were silently absorbed by
  the VM's `except Exception` handler and converted to `LangRuntimeError`.
  A new `HostFunctionError` sentinel in `nodus.runtime.diagnostics` bypasses
  the VM wrapper.

**Documentation reconciliation (Commit 3)**

- **BUG-E08 (#60):** `docs/policy/error-surfaces.md` now documents that sandbox
  validation fires before stdlib error wrapping. Includes a code example showing
  that absolute paths produce sandbox errors, not `io_error` records.
- **BUG-E09 (#61):** `docs/policy/error-surfaces.md` §5 trace-errors example
  output updated to match the actual `print_trace()` format emitted at runtime.
- **BUG-E19 (#71):** `docs/migration/v2-to-v3.md` now includes an explicit
  breaking-change callout that `has_key(err, key)` **crashes** in v3.0 (throws
  a runtime type error) rather than silently returning a wrong value. Includes
  the error message, an audit call-to-action, and replacement patterns.
- **BUG-E20 (#72):** CHANGELOG v3.0.0 `path.join` entry corrected — removed
  the incorrect claim "in addition to the variadic form". The function accepts
  a single list argument only.

**Polish, deprecations, and design capture (Commit 4)**

- **BUG-E11 (#63):** The lexer now emits `"Identifiers must use ASCII letters
  only: '<char>'"` when a non-ASCII alphabetic character appears at identifier
  position, instead of the generic `"Unexpected character"` message.
- **BUG-E12 (#64):** `1I`, `42I`, and similar integer literals with an
  uppercase `I` suffix now produce a parse error (`"Integer suffix must be
  lowercase 'i'"`) instead of silently splitting into a number and a name that
  later causes a confusing runtime name-lookup failure.
- **BUG-E16 (#68):** Import error messages no longer double the `.nd` extension.
  `import "logparse.nd"` that fails now shows `"logparse.nd"` in the tried
  paths, not `"logparse.nd.nd"`. Fixed in both the local resolution path and
  the stdlib fallback path.

### Changed

- **BUG-E14 (#66):** `nodus.tooling.loader.run_source()` now emits
  `DeprecationWarning` on every call, directing callers to
  `NodusRuntime.run_source()` from `nodus.runtime.embedding`. Planned removal
  in v4.0. See `docs/governance/DEPRECATIONS.md`.

### Documentation

- **BUG-E15 (#67):** `docs/guide/standard-library.md` now notes that `len()`
  returns a float (e.g., `3.0`) in v3.x. Changing to `int` is a v3.1 design
  candidate; see `docs/governance/V3_1_PLAN.md §1`.
- **BUG-E17 (#69):** `docs/guide/standard-library.md` now notes the `type()`
  naming asymmetry (`"number"` for floats, `"int"` for integers). Renaming
  `"number"` to `"float"` is a v3.1 design candidate; see
  `docs/governance/V3_1_PLAN.md §2`.
- **BUG-E21 (#73):** `docs/guide/standard-library.md` now documents that
  `print(42i)` displays `42` (not `42i`). The `i` suffix is source syntax only;
  it is not part of the runtime string representation.
- **BUG-E22 (#74):** `docs/guide/standard-library.md` now notes that
  `json.stringify` accepts `int` values natively (e.g., `42i` serializes as
  `42` in JSON output).
- `docs/governance/V3_1_PLAN.md` created — captures deferred design items
  (BUG-E15, BUG-E17, the `finally`/`catch`-return bug) as v3.1 candidates
  with rationale and proposed resolution options.
- `docs/governance/DEPRECATIONS.md` updated with the `run_source()` entry.

## [3.0.0] - 2026-05-25

### Breaking changes

**v2.1.1 is the last v2.x release.** v3.0 folds the v2.2 bug-fix milestone
and all breaking language changes into a single release. Migration guide:
`docs/migration/v2-to-v3.md`.

- **`{foo: bar}` is now a record literal, not a map lookup.** In v2.x, bare
  (unquoted) identifier keys in a map literal context were evaluated as variable
  lookups. In v3.0, `{ host: "localhost" }` is a **record literal** — `host`
  is a field name, not a variable. To use a variable's value as a map key, wrap
  it in parentheses: `{ (mykey): value }`. To create a map with a literal string
  key, quote it: `{ "host": "localhost" }`.

- **Bare identifier as map key is now a parse error.** Using a bare identifier
  as a map key (e.g. `{ host: ... }` in a map context) was a silent runtime error
  in v2.x. In v3.0 it is a parse error with a helpful message naming the two
  correct forms.

- **`fs.*` and `json.*` errors are returned, not thrown.** `fs.read`, `fs.write`,
  `json.parse`, and similar stdlib functions now **return** an err record when
  they fail. They no longer throw a runtime error. `try/catch` still works for
  VM-level errors; returned err records are the preferred pattern for expected
  I/O and parse failures. Check with `type(result) == "error"`.

- **New err.kind values for stdlib failures.** Code that branched on
  `err.kind == "runtime"` to catch file or JSON errors will no longer match.
  The specific kinds are:

  | v2.x kind | v3.0 kind | What changed |
  |-----------|-----------|--------------|
  | `"runtime"` | `"io_error"` | `fs.read`, `fs.write`, `fs.listdir`, etc. |
  | `"runtime"` | `"parse_error"` | `json.parse` failures, `math.parse_int` failures |
  | `"runtime"` | `"type_error"` | `json.stringify` with non-serializable value, `math.idiv` with float args |
  | `"runtime"` | `"math_error"` | `math.idiv` division by zero |
  | (new) | `"value_error"` | Domain errors in math functions (`math.sqrt(-1)`) |
  | (new) | `"internal_error"` | Unexpected internal error in a wrapped stdlib function |

- **`err.payload` is always present.** In v2.x, `err.payload` was absent on
  runtime errors and string throws — accessing it raised `"Key error: Missing
  record field: payload"`. In v3.0, `err.payload` is always present and is `nil`
  for runtime errors and string throws. Existing guards (`has_key(err, "payload")`)
  are still safe; they return true where they previously returned false.

- **Integer type: `42i` literals, `type()` returns `"int"`.** v3.0 introduces
  the `int` type. Integer literals use the `i` suffix (`42i`, `0i`, `-1i`). Plain
  number literals (`42`) remain floats. `type(42i)` returns `"int"`; `type(42)`
  still returns `"number"`. Integer arithmetic (`int + int`) returns `int`;
  integer division always returns float. Code that checks `type(x) == "number"`
  for values that may now be integers should also check `type(x) == "int"`.

### Added

- **Integer type** (`42i` syntax, `"int"` type). New integer stdlib functions in
  `std:math`: `math.parse_int(s)`, `math.to_int(n)`, `math.to_float(n)`,
  `math.is_int(v)`, `math.idiv(a, b)`. Large integers maintain exact precision.
  Booleans continue to coerce to float in arithmetic.
- **`--trace-errors` CLI flag and `NODUS_TRACE_ERRORS=1` env var.** When set,
  prints the original Python exception to stderr whenever a stdlib function
  converts a Python exception to an err record. Script behavior is unchanged —
  `err.message` always contains only Nodus-voice text.
- **`docs/policy/error-surfaces.md`** — new policy doc describing the Replace
  contract, which stdlib surfaces are wrapped, and how to use `--trace-errors`.
- **`docs/migration/v2-to-v3.md`** — migration guide for all six breaking changes,
  "What does NOT break" section, and list of non-breaking v2.2 improvements.

### Fixed (v2.2 backlog, folded into v3.0)

- **`finally` now runs correctly in all cases** except the one known case where
  `catch` has a `return` (tracked as a v3.1 bug). Previously, `finally` was
  silently skipped in several exit paths.
- **Import errors inside function bodies and `if/else` blocks now work
  correctly.** Previously, a failed import inside a function body or `if/else`
  branch silently left the module name undefined instead of propagating the error.
- **Imports inside function bodies and `if`/`else` blocks now work correctly** —
  the module is loaded and the alias is defined in the enclosing scope, matching
  expected behavior. Note: import errors inside `try/catch` are still not catchable
  (the alias is left undefined and accessing it raises a `"name"` error); this
  is a known v3.1 bug, documented in error-handling.md §6.
- **`strings.is_blank` correctly returns `true` for whitespace-only strings.**
  Previously returned `false` for strings containing only spaces, tabs, or newlines.
- **`path.join` accepts a list of path segments.** `path.join(["a", "b", "c"])`
  joins a list of strings into a path. The function takes a single list argument,
  not variadic arguments.
- **`path.ext` now returns the leading dot.** `path.ext("file.nd")` returns
  `".nd"` (previously returned `"nd"`).
- **`utils.get(map, key, default)` added** — new function for safe map access
  with a default value when the key is absent.
- **Multi-line map literals work.** The value of a map entry can now start on
  the line after the `:` without a parse error.
- **`err.line`, `err.column`, `err.path`, `err.stack` are now documented fields.**
  These fields were always present but undocumented. `err.line` and `err.column`
  are `int` values in v3.0.
- **`type()` and `rt.typeof()` are now consistent and documented.** Previously
  the two functions returned different strings for the same value in some cases.
  `rt.typeof()` returns the runtime type name; `type()` returns the user-facing
  type name. See `docs/guide/types-and-values.md` for the complete comparison table.
- **`collections.has_key` O(n) shadow fixed.** The stdlib `has_key` function
  in `std:collections` was inadvertently shadowing the O(1) builtin `has_key`
  with an O(n) implementation.
- **`coalesce` now evaluates arguments lazily.** Previously `coalesce(a, b)`
  evaluated `b` even when `a` was non-nil.
- **Cyclic workflow dependency now errors correctly.** Previously, a workflow
  with a cyclic step dependency produced exit code 0 silently.
- **Stack overflow trace truncated.** Previously, a call stack overflow would
  print all 10,000 frames to stderr. Now truncated to a readable summary.
- **`nodus debug --help` no longer outputs "File not found".**
- **`nodus fmt --check` false-negative on fresh files fixed.**
- **`else if` is now valid syntax.** Previously required `else { if ... }` nesting.

### Documentation

- `docs/guide/types-and-values.md` — complete rewrite for v3.0: integer type
  section, `42i` syntax, arithmetic semantics, integer stdlib table, `{key: value}`
  disambiguation (record vs map), updated falsy values list, equality coercion
  documented as stable behavior.
- `docs/guide/error-handling.md` — major update: new stdlib err.kind table,
  err.payload always present, returned-not-thrown pattern documented, Section 5
  rewritten with guidance on try/catch vs. err-record checks, `--trace-errors`
  usage in Section 7.
- `docs/guide/standard-library.md` — v3.0 update: integer type additions,
  `json.parse_int`, updated fs error docs, rt.typeof comparison table corrected.

## [2.1.1] - 2026-05-24

### Security
- **BUG-046 — `allowed_paths` sandbox bypassed via `std:fs` module calls (CRITICAL):** `fs.read`, `fs.write`, `fs.append`, `fs.exists`, `fs.listdir`, and `fs.ensure_dir` now correctly enforce `NodusRuntime(allowed_paths=...)` restrictions. Previously, `NodusModule.invoke_function` created a new internal VM without forwarding `allowed_paths` or `fs_root` from the calling VM, allowing any embedded script to read or write arbitrary files by routing calls through the `std:fs` module. Direct builtin calls (`read_file`, `write_file`, etc.) were correctly sandboxed; stdlib wrappers were not. Also fixes the same bypass in CLI mode when `fs_root` enforcement is active. Path traversal via `std:fs` is now also blocked.

## [2.1.0] - 2026-05-24

### Added
- **BUG-020 — `has_key(map, key)` builtin:** New top-level builtin for O(1) map membership testing. No import required. Raises a `type` error when called on non-map values.
- **BUG-010 — Modulo operator `%`:** Integer and floating-point modulo now supported as a first-class arithmetic operator.
- **BUG-011 — Scientific notation literals:** Numeric literals in scientific notation (`1e3`, `2.5e-4`, `1E10`) are now parsed correctly by the lexer.
- **BUG-019 — `strings.replace(s, old, new)` / `str_replace` builtin:** New string replacement function available via `import "std:strings"` and as a raw builtin.

### Fixed
- **BUG-015 — Stdlib errors report user call site:** Runtime errors originating inside stdlib modules (e.g. `fs.read`, `math.sqrt`) now report the user's call site (file and line) instead of the internal stdlib file path. Implemented via `_is_stdlib_path()` helper and `_caller_vm` fallback in `build_runtime_error()`.
- **BUG-005 — `NodusRuntime.run_source` no longer raises on error:** The embedding API now catches all runtime and syntax errors and returns `{"ok": false, ...}` instead of propagating exceptions to the caller.
- **BUG-018 — `json.parse` returns maps, not records:** `json.parse` (and `json_parse` builtin) now returns plain maps, enabling `obj["key"]`, `keys(obj)`, `values(obj)`, and `has_key(obj, "key")`. Previously returned Record objects, which only supported dot notation.
- **BUG-022 — `print()` inside workflow/goal steps now visible:** Output from `print()` calls inside workflow and goal step functions is now captured and shown in CLI output.
- **BUG-027 — `throw` kind is `"thrown"` not `"runtime"`:** Throwing a string or primitive value (`throw "msg"`) now sets `err.kind = "thrown"`. Previously all throws reported `"runtime"`.
- **BUG-026 — `while` without parentheses gives helpful hint:** `while true { }` (missing parentheses) now produces: `while condition must be in parentheses: while (condition) { ... }` instead of a generic parse error.
- **BUG-008 — Unclosed string literal error message:** An unterminated string literal now reports `Unterminated string literal` instead of the misleading `Unexpected character`.
- **BUG-009 — Parser errors use ASCII hyphens:** Error messages in the parser used Unicode em-dashes (`—`). Replaced with ASCII hyphens (`-`) for terminal compatibility.
- **BUG-024 — `nodus init` prints success message:** `nodus init` now prints `Initialized Nodus project at <path>/` instead of silently succeeding.
- **BUG-028 — `--trace-no-loc` trailing whitespace removed:** Opcode lines emitted with `--trace-no-loc` no longer include trailing spaces when no context string is present.
- **BUG-001 / BUG-002 — `nodus check` / `nodus ast` / `nodus dis` `--help` handling:** `--help` after a subcommand is now handled correctly instead of being treated as a filename. `nodus check` now prints `OK` on success.
- **BUG-003 — `nodus check` help text accuracy:** Help text now correctly describes check as parse-only validation (does not detect undefined variable/function references).
- **BUG-023 — Unicode arrow in `NodusRuntime` docstring:** Replaced `→` with `->` in `embedding.py` docstrings, preventing `UnicodeEncodeError` on Windows CP1252 terminals.

### Documentation
- **BUG-014 — `foreach` removed from docs:** `foreach` does not exist in Nodus. All references in `LANGUAGE_VISION.md` and `docs/onboarding/NODUS.md` updated to `for item in list`.
- **BUG-021 — REPL.md lists `:modules` and `:reload`:** REPL command reference now matches the actual help text output by `nodus repl`.

## [2.0.1] - 2026-05-23

### Security
- **BUG-016 — path traversal in `fs.*` builtins (CRITICAL):** `read_file`, `write_file`, `append_file`, `mkdir`, `list_dir`, and `exists` now enforce a filesystem root in CLI mode. When no `allowed_paths` sandbox is active, scripts are restricted to the process working directory (or the `nodus.toml` project root when one is discovered). Paths that resolve outside this root raise a `sandbox` runtime error. Previously, any script could read or write arbitrary files on the host machine regardless of where `nodus run` was invoked.

### Fixed
- **BUG-017 — Python traceback on UTF-8 BOM files (CRITICAL):** Source files that begin with a UTF-8 BOM (`\xef\xbb\xbf`) — commonly produced by Windows editors — previously caused a raw Python `SyntaxError` or `UnicodeDecodeError` crash rather than a clean Nodus error. All file-read paths (`cli.py`, `module_loader.py`, `embedding.py`, `builtins/io.py`) now open files with `encoding="utf-8-sig"`, which transparently strips the BOM before parsing. `read_file()` also strips BOMs from data files read at runtime.
- **BUG-007 — `RecursionError` on 100+ nested parentheses (CRITICAL):** Deeply nested expressions (e.g. `((((…))))` with 100+ levels) caused Python's recursion limit to be exceeded, surfacing as an unhandled `RecursionError` traceback. The parser now tracks expression nesting depth and raises a `LangSyntaxError("Expression too deeply nested")` at depth 50, well before Python's stack limit is reached.

### Changed
- **PyPI classifier downgrade:** `Development Status :: 5 - Production/Stable` → `Development Status :: 4 - Beta`. The v2.0.0 stress-test evaluation revealed three CRITICAL bugs that disqualify a Production/Stable rating.

## [2.0.0] - 2026-05-23

### Fixed
- **CI lint regression (Phase 5A):** Two ruff errors introduced in Phase 6 test additions (commit `0568185`) caused the `ruff check .` CI gate to exit 1. Fixed `tests/test_run_trace.py:64` (E741: renamed ambiguous loop variable `l` -> `line`) and `tests/test_workflow_unification.py:56` (F841: removed unused `exit_code` assignment from `test_workflow_no_args_shows_usage`). `ruff check .` now exits 0.
- **`--trace-imports` Windows encoding crash (Phase 5B):** `src/nodus/runtime/module_loader.py` used the Unicode arrow `→` (U+2192) in the `[import] Resolved` output line and an em dash `—` (U+2014) in the `[import] Failed` line. Both characters are non-ASCII; the arrow is not encodable in Windows CP1252, causing `UnicodeEncodeError` when `--trace-imports` wrote to a CP1252 terminal. Replaced `→` with `->` and `—` with `--` (ASCII equivalents). Existing tests were unaffected because they redirect stderr to `io.StringIO()`.
- **CHANGELOG.md E402 count discrepancy (Phase 5B):** Corrected the E402 fix count in the Refactoring section from 8 to 11. The actual count resolved in commit `b9e6418` was 11, matching the git commit message and AUDIT_REPORT_2.md baseline.
- **TECH_DEBT.md vm.py line count stale (Phase 5B):** Updated from "2,418 lines as of v1.1.2" to "2,438 lines as of v1.1.2 (post-Phase 6)" to reflect the +20 lines added for `builtin_memory_has` in Phase 6.

### Documentation
- **README.md: JSON-LD structured metadata (Phase 5C):** Added a `<script type="application/ld+json">` block at the end of `README.md` with `schema.org/SoftwareApplication` metadata (name, description, author, category, language, OS, URLs, license, version, Python requirement). Improves discoverability by AI indexers and search engines.
- **LANGUAGE_SPEC.md: `--strict` flag and `nodus status` added (Phase 5B):** Added a "Run mode flags" entry documenting `--strict` (disables project auto-discovery, requires explicit file path) and `--trace-imports` (ASCII format). Added `nodus status` to the CLI commands section describing its three-field output and always-zero exit behavior.

### Added
- **AUTHORS file (Phase 5C):** Added `AUTHORS` at the project root listing Shawn Knight as the sole author with a GitHub profile link. Standard file for PyPI/GitHub attribution.
- **Cross-platform documentation (Task 7.2):** Audited `CONTRIBUTING.md` and `docs/onboarding/DEVELOPMENT.md` for shell commands that differ between bash and PowerShell. All three bash-only constructs in `CONTRIBUTING.md` now have adjacent PowerShell equivalents: `source .venv/bin/activate` ↔ `.venv\Scripts\Activate.ps1` (pre-existing), `pip install dist/*.whl` ↔ `pip install (Get-Item dist\*.whl).FullName` (added by Task 7.1), and `NODUS_RUN_DIST_SMOKE=1 python -m pytest ...` ↔ `$env:NODUS_RUN_DIST_SMOKE = "1"; python -m pytest ...` (added by Task 7.1). `DEVELOPMENT.md` contains no platform-diverging shell commands (all invocations use `nodus <tool> file.nd` or `python` forms that are identical across platforms); no changes required.
- **CI distribution validation (Task 7.1):** CI pipeline now has an explicit `Build wheel` step (`python -m build --wheel`) that runs after `Install build tooling` and before the smoke test, making the wheel build visible as its own CI step. The `Installed wheel smoke test` step was already gated by `NODUS_RUN_DIST_SMOKE: "1"` and creates an isolated venv for clean-install verification. Added `nodus --help` smoke check to `tests/test_distribution_smoke.py` (verifies exit 0 and "Usage" in stdout). Updated `_build_wheel` to reuse a pre-built wheel from `dist/` when available (avoids a redundant second build in CI). `CONTRIBUTING.md` updated with a new "Distribution Testing" section documenting the wheel build and smoke-test commands.
- **Execution trace format update (Task 6.2):** `nodus run --trace` now writes opcode trace lines to **stderr** (previously stdout) with the format `[trace] <OPCODE padded to 14 chars>  line N  <context>`. Opcode-specific context: `CALL` shows `fn=<name>`, `LOAD`/`STORE` show `name=<var>`, `LOAD_FIELD`/`STORE_FIELD` show `field=<name>`, `PUSH_CONST` shows `val=<repr>`, `JUMP` shows `target=<ip>`. `--trace-no-loc` omits the `line N` field. Existing `--trace-filter` and `--trace-limit` flags are unchanged. Three existing tests in `tests/test_nodus.py` updated to capture stderr; 6 new tests added in `tests/test_run_trace.py`. `_COMMAND_HELP["run"]` updated to note high-volume stderr output.
- **Memory API stabilization (Task 6.1):** Added `memory_has(key)` top-level builtin and `has(key)` method to `std:memory`. The previous `has` implementation incorrectly used `value != nil` and returned `false` when `nil` was stored under a key; it now calls `memory_has` which checks key existence directly. `memory_has` is registered in `BUILTIN_NAMES`, the VM builtin dispatch, and `memory_runtime.py`. All four stable methods (`put`, `get`, `delete`, `has`) and their top-level counterparts are now fully tested. Non-string keys raise a runtime `TypeError` across all methods. `LANGUAGE_SPEC.md` updated with a dedicated Memory API section. Tests added in `tests/test_memory_api.py` (19 tests).
- **Path traversal error message improvement (Task 5.1):** The error raised when a relative import would escape the project root now names the offending path: `Invalid import: path '../outside.nd' escapes the project root.` Previously the message did not include the path. The check continues to fire before any filesystem access, in both project mode (explicit `nodus.toml`) and single-file mode (no manifest, root defaults to entry file's directory). Tests added in `tests/test_path_traversal.py` (6 tests covering: project-mode rejection, error message names the path, in-tree relative import accepted, double-dot chain blocked, single-file-mode rejection, single-file in-tree accepted). `LANGUAGE_SPEC.md` and `docs/governance/TECH_DEBT.md` updated.
- **REPL import parity verified and tested (Task 5.2):** The REPL uses the same `ModuleLoader` and `resolve_import_path` code path as CLI execution. Automated tests in `tests/test_repl_import_parity.py` confirm: (1) bare project-root-relative imports resolve from project root in the REPL, (2) path traversal (`../outside.nd`) is blocked in the REPL with the same error as CLI, (3) `lib/index.nd` fallback resolution works in the REPL. No separate REPL import code path exists or was introduced.
- **CLI help system (Task 1.1):** Every primary subcommand now has a per-command `--help` that shows usage, a one-sentence description, all options with descriptions, and at least two examples. Commands covered: `run`, `repl`, `init`, `check`, `fmt`. Implemented via a `_COMMAND_HELP` dict in `src/nodus/cli/cli.py`; `--help` after a command no longer falls through to the global help.
- **Execution transparency (Task 1.3):** `nodus run` now prints two lines to stderr when auto-discovering a project (no file argument, or a directory argument): `Running project from: <absolute path>` and `Entry: <relative path>`. Single-file invocations (`nodus run script.nd`) are unchanged. Tests added in `tests/test_project_run_header.py`.
- **Project-root-relative imports (Task 3.1):** Bare import paths (no leading `./`) resolve against the project root first, then `.nodus/modules/`, then stdlib. When all fail, the error message now names all paths tried including stdlib candidates. Tests added in `tests/test_bare_imports.py`.
- **Index module support (Task 3.2):** When a bare or relative import path has no extension and no exact file match, Nodus now checks `<path>/index.nd` and `<path>/index.tl` as fallbacks. Resolution order: `path.nd` → `path.tl` → `path/index.nd` → `path/index.tl`. Tests added in `tests/test_bare_imports.py`.
- **`nodus run --trace-imports` flag (Task 3.3):** When set, prints one `[import] Resolved "path" → /abs/path` line to stderr for each import resolved at module-load time. Failed imports print `[import] Failed "path" — <reason>` before the error is raised. No effect on execution behavior. Tests added in `tests/test_trace_imports.py`.
- **Strict run mode (Task 2.2):** `nodus run --strict` disables project auto-discovery and requires an explicit file path. Without a file argument it prints `Error: --strict mode requires an explicit file path.` and exits non-zero. The flag is documented in `nodus run --help`. Tests added in `tests/test_strict_mode.py`.
- **`nodus status` command (Task 2.3):** New command that reports the project root, entry file, and working directory that would be used if `nodus run` were called from the current directory. Prints `No project found in current directory` when no `nodus.toml` is reachable; always exits 0. Appears in `nodus --help`. Help text available via `nodus status --help`. Tests added in `tests/test_status_command.py`.
- **Context-aware REPL prompt (Task 4.2):** `run_repl()` now calls `load_project_from(os.getcwd())` at startup. When a project is found the prompt becomes `nodus (<name>)> `; without a project it shows `nodus> `. The `ModuleLoader` is also initialised with the project root rather than raw cwd when a project is detected, so bare imports resolve correctly inside the REPL.
- **REPL error deduplication verified (Task 4.3):** Investigation confirmed the REPL prints exactly one error message per failed user action; `_execute_source` raises exceptions rather than printing them, and the `run_repl` loop prints exactly once via `format_error`. Two regression tests added to `tests/test_repl_commands.py` (`ReplErrorDeduplicationTests`) to lock this behaviour in place.
- **REPL `:modules` and `:reload` commands (Task 4.1):** `:modules` lists all modules imported in the current REPL session (paths from `import_state["loaded"]`), or prints `No modules imported.` when the session is clean. `:reload` clears session state and recreates the VM and loader, then prints `REPL session restarted.`. Unknown colon-commands now print `Unknown REPL command ':xyz'. Type :help for available commands.` instead of raising an exception. `:help` output updated to include all seven commands. `execute_repl_command` return type extended to a 4-tuple `(handled, output, should_exit, should_reload)`. Tests updated in `tests/test_repl_commands.py`; 5 new tests added.
- `llms.txt` at project root: machine-readable AI crawler index with project name, tagline, creator attribution, key concept definitions, and links to 8 key documents.

### Changed
- **CLI command visibility (Task 1.2):** `nodus --help` now shows `nodus init` instead of the internal `package-init` alias. `login`, `logout`, and `publish` added to the known-commands dispatch table (they were listed in help but silently failed at runtime). `nodus --help` now requires `--help` to be the first argument; `--help` after a command routes to per-command help.
- **Parser error messages (Task 1.4):** Parser errors no longer expose raw token kind names (`ID`, `COLON`, `RBRACE`, etc.). All error messages in `eat()`, `parse_pattern()`, and `parse_primary()` now use human-readable terms: `identifier` for `ID`, `end of file` for `EOF`, `end of statement` for `SEP`, `'{'`/`'}'` for brace tokens, etc. Context-specific hints added for `Unexpected '}'` and `Unexpected end of file` in expression position.

### Changed
- `pyproject.toml` `[server]` optional extras now pin `fastapi>=0.136.0,<1` and `uvicorn>=0.30.0,<1`; lower bound raised to the tested 0.136 series after a clean upgrade from 0.111.0.
- CI: `permissions: contents` downgraded from `write` to `read`; the job no longer requires write access now that the auto-format commit step has been removed.
- `pyproject.toml` `filterwarnings`: removed `ignore::PendingDeprecationWarning:starlette` suppression — starlette 1.0.1 no longer emits the python_multipart `PendingDeprecationWarning`.

### Security
- Updated `certifi` 2026.2.25 → 2026.5.20 (security certificate bundle; pinned in `requirements.txt`).
- Updated `idna` 3.11 → 3.16 (IDNA protocol library; pinned in `requirements.txt`).
- Updated `fastapi` 0.111.0 → 0.136.1 and `starlette` 0.37.2 → 1.0.1; both pinned in `requirements.txt`. The `services/server.py` FastAPI code (`FastAPI()`, `@app.middleware("http")`, `@app.get/post/delete` decorators, `Request`, `JSONResponse`, `request.json()`) is compatible with starlette 1.0 — no `on_startup`/`on_shutdown`, no bare `@app.route()`, no removed Starlette-level decorators are used. All 413 pytest tests pass against the upgraded versions.

### Fixed
- CI: `test_formatter_foreach.py` was silently excluded from the CI `unittest` runner. Added a `Pytest` step (`python -m pytest -q`) so pytest-style tests are covered.
- CI: Auto-format step that committed `.nd` changes directly to the branch on every push has been removed. Format enforcement is now check-only via the existing `nodus fmt --check` step.
- `nodus.py` shim: `main` was referenced in the `__main__` block without an explicit import (ruff F821). Added `from nodus.cli.cli import main` inside the block so the name is unconditionally resolved.
- `src/nodus/frontend/types.py`: replaced `exec(compile(...))` pattern with explicit `from types import ...` statements. No behavior change; removes exec() risk and makes the module statically analysable.
- `src/nodus/runtime/project.py`: removed 9 unused imports (`DependencySpec`, `create_project`, `find_project_root`, `load_manifest`, `load_project`, `load_project_from`, `parse_dependencies`, `read_lockfile`, `write_lockfile`). None were referenced in the file body or consumed via re-export from this module.

### Improved
- None.

### Documentation
- `README.md`: added Shawn Knight creator attribution and Masterplan Infinite Weave / Infinity Algorithm canonical definition in the opening paragraph; added CI, PyPI, and license badges; added Documentation section with links to language spec, architecture, changelog, contributing guide, and llms.txt.
- `CONTRIBUTING.md`: updated repository structure diagram from stale flat layout to current `src/nodus/` package structure; fixed `requirements-dev.txt` reference to `requirements.txt`; fixed `LANGUAGE_SPEC.md` bare reference to `docs/language/LANGUAGE_SPEC.md`.
- `docs/onboarding/DEVELOPMENT.md`: updated all core component file references from bare filenames to full `src/nodus/` paths (`src/nodus/frontend/lexer.py`, `src/nodus/frontend/parser.py`, `src/nodus/frontend/ast/ast_nodes.py`, `src/nodus/compiler/compiler.py`, `src/nodus/vm/vm.py`, `src/nodus/orchestration/task_graph.py`, `src/nodus/orchestration/workflow_lowering.py`).

### Tests
- **CI: Coverage gate added (Phase 5C):** Added a `Coverage` step to CI running `pytest --cov=src/nodus --cov-report=term-missing --cov-fail-under=60`. Three timing-sensitive tests are deselected from the coverage run (they pass in the regular `Pytest` step but fail under instrumentation overhead): `test_scheduler_fairness.py::test_multiple_tasks_progress`, `test_scheduler_fairness.py::test_long_running_task_rotates_with_budget`, `test_task_graph.py::TaskGraphTests::test_worker_death_detection`. Overall baseline: 77% (14,232 stmts). `pytest-cov==7.1.0` added to `requirements.txt`.
- **CI: GitHub Actions SHA pinning (Phase 5C):** Both `actions/checkout` and `actions/setup-python` are now pinned to 40-character commit SHAs with inline version comments. `actions/checkout v4.3.1` → `34e114876b0b11c390a56381ad16ebd13914f8d5`; `actions/setup-python v5.6.0` → `a26af69be951a213d495a4c3e4e4022e16d87065`. Prevents supply-chain attacks via tag mutation.
- **CI: mypy non-blocking baseline (Phase 5C):** Added a `Type check` step with `continue-on-error: true` running `mypy src/nodus/ --ignore-missing-imports --no-error-summary`. Current baseline: 208 errors across 29 modules (top offenders: `cli/cli.py` 49, `vm/vm.py` 24, `formatter.py` 18, `task_graph.py` 18). Baseline recorded in `TECH_DEBT.md`. `mypy==2.1.0` added to `requirements.txt`; `[tool.mypy]` section added to `pyproject.toml`.
- CI: Added `Lint` step (`ruff check .`) positioned immediately after `Set up Python`, before all test and format steps. The step fails the build on any lint error, surfacing the existing backlog of 77 errors.

### Refactoring
- **`BuiltinRegistry` extracted to `builtins/registry.py` (Phase 5C):** Moved `BuiltinRegistry` class from `src/nodus/builtins/__init__.py` to `src/nodus/builtins/registry.py`. `__init__.py` now re-exports it with `# noqa: F401`. `register_all()` moved to the class body; all four category-module registrations (`io`, `math`, `coroutine`, `collections`) are performed there. Only `vm.py` imported `BuiltinRegistry` from `nodus.builtins`; no consumer changes required.
- **`src/nodus/__init__.py` function-body imports removed (Phase 5C):** Three wrapper functions (`resolve_imports`, `run_source`, `main`) that existed only to provide lazy-import deferred loading were replaced with `__getattr__` handlers plus `globals()` caching. Startup cost unchanged (imports still deferred); module-body wrapper definitions eliminated. `if __name__ == "__main__"` updated to use `__getattr__("main")()`.
- **Lint cleanup — ruff error count 66 → 0** (Phase 4A): resolved all outstanding ruff errors so CI passes on every push.
  - F811: removed duplicate `import threading` at `services/server.py:48`; kept the import at line 12.
  - F401 (46): removed 45 unused imports across `builtins/collections.py`, `lsp/server.py`, `orchestration/workflow_lowering.py`, `runtime/errors.py`, `services/server.py`, `tooling/analyzer.py`, `tooling/loader.py`, `tooling/registry_client.py`, `tooling/runner.py`, `tooling/user_config.py`, `vm/vm.py`, and test files; `runtime/semver.py` re-exports protected with `# noqa: F401`.
  - E402 (11): moved `TASK_STEP_BUDGET` constant in `runtime/scheduler.py` to after imports; moved `from nodus.support.version import VERSION` in `services/server.py` to top-level import block; added `# noqa: E402` to `cli.py`, `language.py`, and `task_graph.py` shims where imports must follow `sys.path` manipulation.
  - E401 (2): split multi-import lines in `tmp_demo/` (auto-fixed).
  - F841 (6): removed `scheduler_hint` initial declaration and intermediate assignment in `orchestration/task_graph.py`; removed unused `by_id` dict in `orchestration/task_graph.py`; removed dead `else_header` in `tooling/formatter.py`; narrowed `except Exception as err:` to `except Exception:` in `lsp/server.py`; dropped unused assignment targets in `tests/test_incremental_compilation.py` and `tests/test_registry_client.py`.

## [1.1.2] - 2026-04-27

### Added
- `nodus repl` CLI command.

### Fixed
- duplicate execution when both `main.nd` and `src/main.nd` exist.
- circular import detection with full chain reporting.
- stdlib packaging issues.

### Changed
- clarified execution behavior for `nodus run`.

### Notes
- runtime behavior is now consistent between development and installed environments.

## 1.1.1 - 2026-04-26

### Added
- Optional `server` install extra for FastAPI/Uvicorn: `pip install "nodus-lang[server]"`.

### Changed
- `nodus check` now mirrors `nodus run` project resolution and can validate the default project entry file when invoked with no explicit file from a project directory.
- HTTP server docs now identify canonical route names and compatibility aliases for overlapping endpoint names.

### Improved
- Added installed-wheel smoke coverage for the packaged `nodus` CLI, including `run`, `init`, `repl`, `serve`, and stdlib import resolution.

### Documentation
- Clarified that `nodus serve` is the canonical user-facing HTTP API surface.
- Documented optional server dependency behavior for plain installs versus `nodus-lang[server]`.

### Tests
- Added installed-wheel distribution smoke validation.
- Added CLI coverage for `nodus check` project-root and project-directory resolution.

## 1.1.0

* Added automatic `main()` execution
* Introduced installable PyPI package (`nodus-lang`)
* Cleaned repository boundary (removed A.I.N.D.Y. concepts)
* Clarified execution model

## [0.9.0] - 2026-03-15 — Registry Auth, Publish & Ecosystem Completeness

### Added
- **Registry authentication**: Bearer token support via `--registry-token` flag, `NODUS_REGISTRY_TOKEN` env var, and `~/.nodus/config.toml` user config file. Three-tier resolution: flag > env > config.
- **`nodus login` / `nodus logout`** commands: write and clear the registry token in `~/.nodus/config.toml`.
- **`nodus publish`**: uploads a package archive to the registry via POST with SHA-256 digest sent as `X-SHA256` header. 409 Conflict returns a clear error. Implemented via `create_package_archive()` and `publish_package()`.

### Changed
- `compile_source()` public re-export removed from `nodus.__init__`; loader body retained in `nodus.tooling.loader` for internal use until v1.0.

### Fixed
- CI: `tests/test_formatter_coverage.py` was using `import pytest`, causing `ModuleNotFoundError` in the unittest-based CI runner. Converted to `unittest.TestCase`.

### Documentation
- `CONTRIBUTING.md`: replaced stale `pytest` commands in the Running Tests section with `python -m unittest` equivalents.
- `docs/tooling/TESTING.md`: added `test_formatter_coverage.py` entry to the Formatter Test Files section; updated Known Flaky Tests run command from `python -m pytest` to `python -m unittest`; removed stale `pytest` alternative from Running Tests.

### Tests
- 11 new tests covering registry authentication: token resolution priority (flag > env > config), `nodus login`/`nodus logout`, and Bearer token header injection.
- 9 new tests covering publish: archive creation, POST upload, `X-SHA256` header, and 409 Conflict handling.
- Converted `tests/test_formatter_coverage.py` from pytest to `unittest.TestCase` (CI fix).

### Provisional Opcodes
- `GET_ITER`/`ITER_NEXT` `pending_get_iter` cleanup deferred to v1.0 by design; behavior documented in `INSTRUCTION_SEMANTICS.md`.
- Exception model: `finally` blocks and typed catches deferred to v1.0. `SETUP_TRY`, `POP_TRY`, and `THROW` remain provisional.

## [0.8.0] - 2026-03-15 — Stability and Package Ecosystem

### Added
- **Registry-backed package resolution**: new `RegistryClient` (`src/nodus/tooling/registry_client.py`) fetches package index, resolves semver constraints, downloads archives with SHA-256 verification, and extracts to `.nodus/_staging/`. Registry URL resolved from `--registry` flag, `NODUS_REGISTRY_URL` env var, or `registry_url` in `nodus.toml`. 12 new tests in `tests/test_registry_client.py`.
- **FRAME_SIZE opcode**: pre-allocates `frame.locals_array` (list of N slots) at function entry. First instruction of every compiled function body. Bytecode version bumped to `BYTECODE_VERSION = 2`.
- **LOAD_LOCAL_IDX opcode**: slot-indexed read from `frame.locals_array[slot]`; replaces name-keyed `LOAD_LOCAL` for all function-scope locals. ~40%+ hot-loop improvement over name-keyed dict lookup.
- **STORE_LOCAL_IDX opcode**: slot-indexed write to `frame.locals_array[slot]`; handles Cell boxing in-place for closure capture. Emitted for all let-bindings, assignments, loop variables, catch variables, and destructuring targets.
- **Opcode freeze proposal**: `docs/governance/FREEZE_PROPOSAL.md` — formal stability table for all 47 opcodes (39 stable, 7 provisional, 1 deprecated), freeze prerequisites, post-freeze extension process, and version history.
- **Formatter coverage complete**: handlers added for `Yield`, `Throw`, `TryCatch`, `DestructureLet`, `VarPattern`, `ListPattern`, `RecordPattern`. New `format_pattern()` helper. All 48 AST node types now covered. See `tests/test_formatter_coverage.py`.

### Changed
- `Frame` dataclass extended with `locals_array: list | None` and `locals_name_to_slot: dict[str, int] | None`. `STORE_ARG` syncs to both `locals` dict and `locals_array`.
- `SymbolTable.define()` now assigns `Symbol.index` (local slot) for function-scope symbols. `Upvalue.index` carries the local slot when `is_local=True`.
- `FunctionInfo` gains `local_slots: dict[str, int]` field; serialized to/from bytecode cache.
- `capture_local()` prefers `locals_array` path when available; Cell boxing goes through array slot.
- `ProjectConfig` gains optional `registry_url` field; written to `nodus.toml` when set.
- LSP server `serverInfo.version` bumped to `0.8.0`.

### Fixed
- LSP `_uri_to_path` now uses `os.path.realpath` instead of `os.path.abspath`, normalising double-slash paths (`//tmp/…`) that arise from 4-slash `file:////…` URIs on Linux.
- LSP `_publish_diagnostics` echoes back the exact URI registered via `textDocument/didOpen` instead of reconstructing one, preventing URI mismatches on Linux.

### Deprecated / Removed
- `compile_source()` internal callers fully migrated to `ModuleLoader` in v0.8. Public stub in `nodus.__init__` retained with `DeprecationWarning` until v1.0. All 24 test files migrated to `ModuleLoader.compile_only()`.
- `LOAD_LOCAL` opcode classified **deprecated**; retained as fallback only. Removal target: v1.0 after full bytecode migration.

### Documentation
- `docs/governance/FREEZE_PROPOSAL.md`: new — opcode stability classifications and v1.0 freeze process.
- `docs/runtime/BYTECODE_REFERENCE.md`: added FRAME_SIZE, LOAD_LOCAL_IDX, STORE_LOCAL_IDX entries; opcode count updated to 47; reference to FREEZE_PROPOSAL.md added.
- `docs/governance/TECH_DEBT.md`: GET_ITER/pending_get_iter cleanup and Exception model finalization sections added; all v0.8 items marked complete.
- `docs/governance/ROADMAP.md`: all five v0.8 goals marked ✅.
- `docs/language/FORMAT.md`: formatting rules for Yield, Throw, TryCatch, DestructureLet.
- `docs/tooling/PACKAGE_MANAGER.md`: Registry Installation section added.
- `docs/tooling/TESTING.md`: corrected CI step description; updated formatter test authoring guidance.

### Tests
- `tests/test_formatter_coverage.py`: 7 new tests covering all previously-missing AST formatter nodes.
- `tests/test_registry_client.py`: 12 new tests covering HTTP fetch, semver resolution, checksum verification, install/extract, and full integration flow.
- Rewrote `tests/test_formatter_fnexpr.py` as a `unittest.TestCase` class.

## [0.7.0] - 2026-03-15 — Runtime Orchestration, Diagnostics, Debugging, and Sprint Fixes

### Added
- Incremental module compilation backed by a persistent dependency graph (`.nodus/deps.json`).
- Disk bytecode cache for compiled modules (`.nodus/cache/*.nbc`).
- DAP debug adapter over stdio with `nodus dap`.
- LSP server with completion, hover, go-to-definition, and diagnostics.
- Workflow persistence snapshots and checkpoint files under `.nodus/graphs/`.
- Workflow management CLI commands: `nodus workflow list`, `nodus workflow resume`, `nodus workflow cleanup`.
- `NodeVisitor` base class (`src/nodus/frontend/visitor.py`) — automatic `visit_<ClassName>` dispatch for all AST walkers.
- `BuiltinRegistry` class (`src/nodus/builtins/__init__.py`) — category modules (`io`, `math`, `coroutine`, `collections`) register builtins at VM construction time.
- String escape sequences: `\r`, `\0`, `\xHH`, `\uXXXX` now supported in the lexer.
- Import chain depth limit: configurable via `NODUS_MAX_IMPORT_DEPTH` env var (default 100); raises `LangSyntaxError` instead of `RecursionError`.
- Formatter handlers for `FnExpr` (anonymous functions), `FieldAssign` (`obj.field = val`), and `RecordLiteral` (`record { ... }`).
- CI auto-formats `examples/*.nd` before the format check and commits back with `[skip ci]`.

### Changed
- Runtime module loader now skips recompilation when dependency mtimes are unchanged.
- Workflow resume logic rehydrates persisted task state and scheduler order.
- `nodus deps` now reports the incremental compilation dependency graph.
- `compile_source()` marked deprecated since v0.5.0; `ModuleLoader(...).load_source(src)` is the canonical pipeline. Removal target: v1.0.
- AST `Base` dataclass carries explicit `_tok` and `_module` fields (excluded from `__repr__`/`__eq__`) on all node types.
- Bytecode cache format changed from `pickle` to `marshal` with `NDSC` magic header + format version byte + SHA-256 integrity check. Eliminates pickle's arbitrary-code-execution risk.
- Channel `waiting_receivers` / `waiting_senders` converted from `list` to `collections.deque`; `pop(0)` replaced with `popleft()` (O(1)).
- Optimizer `collect_jump_targets()` hoisted to once per outer fixed-point iteration; O(n) list-equality dirty-detection fallback removed in favour of a boolean `changed` flag.
- Legacy `.tl` files removed from `examples/`; `examples/` now contains only `.nd` files.

### Fixed
- `decode_string_literal` now raises `LangSyntaxError` directly with line/col rather than bare `SyntaxError`; tokenize() re-raise workaround removed.
- Optimizer bool constant folding normalised: arithmetic ops convert bool operands to int before folding to match VM runtime semantics.
- `builtin_close` now guards receiver wake-up with `state == "suspended"` check to prevent waking non-suspended coroutines.

### Improved
- VM `execute()` dispatch replaced `if/elif` chain with a dict dispatch table (`_build_dispatch_table()`). Benchmark: 388 ms → 260 ms (~33% throughput improvement).
- `LOAD_LOCAL` opcode: compiler emits `LOAD_LOCAL name` instead of `LOAD name` for confirmed function-local variables, bypassing the 4-scope probe in `load_name()`. Benchmark: ~21% additional improvement on tight loops.
- Scheduler fairness via round-robin execution and `TASK_STEP_BUDGET` enforcement.
- LSP diagnostics are dependency-aware with cross-module publishing and incremental refresh.
- Debugger integration reused by both interactive debugger and DAP server.
- Workflow checkpoint handling preserves upstream task outputs while rolling back downstream steps.

### Documentation
- Added/updated docs for LSP, DAP, debugging entrypoints, workflow persistence, and scheduler fairness.
- Documentation synchronisation pass: FORMAT.md, TESTING.md, BYTECODE_REFERENCE.md, RELEASE_CHECKLIST.md, TECH_DEBT.md, GETTING_STARTED.md updated to reflect Phases 1–4.

### Tests
- Added coverage for bytecode cache, incremental compilation, scheduler fairness, workflow persistence, LSP diagnostics, and DAP server behavior.
- Added/expanded tests for module isolation and runtime module objects.
- Added `tests/test_formatter_fnexpr.py` covering FnExpr, FieldAssign, RecordLiteral formatting.

### Refactoring
- `_StateRewriter` documented in `src/nodus/runtime/workflow_lowering.py`.

## [0.5.0] - 2026-03-14 — Interactive Shell and Inspection

### Added
- REPL multiline editing with `... ` continuation for brace-delimited blocks.
- Persistent REPL history via `~/.nodus_history` when Python `readline` is available.
- REPL inspection commands: `:ast <expr>`, `:dis <expr>`, `:type <expr>`, `:help`, and `:quit`.
- Dedicated REPL documentation in `docs/tooling/REPL.md`.
- Profiler documentation and runtime integration for the 0.5.0 tooling milestone.

### Changed
- REPL inspection output now supports compact expression AST views and expression bytecode inspection.
- Onboarding and runtime docs now describe the interactive shell workflow and inspection commands.
- Project metadata now aligns on version `0.5.0`.

### Fixed
- None.

### Removed
- None.

## [0.4.x Tracking]
- Module bytecode unit format and bytecode version headers.
- Minimal runtime module objects and debugger MVP.
- Semver parsing and lockfile format groundwork.

## [0.4.0] - 2026-03-14 — Runtime Architecture & Packaging

### Added
- Bytecode version headers in compiled modules.
- Runtime sandbox limits (steps/time/stdout).
- Embedding API for host execution and host function registration.
- Runtime module system with module objects and caching.
- Per-module bytecode units and per-module global namespaces.
- Project manifest parsing (`nodus.toml`) and dependency resolution.
- `nodus.lock` lockfile generation with resolved metadata.
- Debugger MVP with breakpoints, stepping, stack inspection, and variable inspection.
- Tooling-side package management modules for project parsing, semver, dependency resolution, installation, and registry metadata.
- Deterministic `[[package]]` lockfile entries with `name`, `version`, `source`, and `hash`.
- Test coverage for installer behavior, lockfile generation, runtime loading from `.nodus/modules`, and manifest/resolution flows.

### Changed
- Imports now resolve through the runtime module loader with dependency-first resolution.
- Module execution is isolated per module with cached module objects.
- Tooling execution flows updated for module-based runtime execution.
- CLI includes `nodus update` for dependency refresh.
- Refactored package management so runtime execution no longer performs manifest parsing, dependency resolution, registry access, or network operations.
- Installed dependencies now live under `.nodus/modules/` instead of `deps/`.
- Runtime module loading now resolves imports in the order: local project modules, `.nodus/modules/`, then standard library.
- `nodus install` and `nodus update` now route through tooling-side resolution and installation.

### Internal
- Module loader integrates project manifests, lockfile resolution, and dependency paths.
- VM supports module-bound function wrappers for module exports.
- Package manager routes through the runtime project system and lockfile format.

### Tests
- Added coverage for manifest parsing, semver ranges, and dependency resolution.
- Updated package tests for the new lockfile format and module execution behavior.

### Fixed
- Worker-required tasks always dispatch through the worker manager.

### Removed
- Package-management responsibilities from the runtime project/loading path.

## [0.3.0] - 2026-03-13

### Added
- Workflow and goal syntax with task graph planning, execution, resume, and checkpoints.
- Cooperative coroutines, scheduler, and channels (`coroutine`, `resume`, `spawn`, `run_loop`, `sleep`, `channel`, `send`, `recv`, `close`).
- Runtime event bus with human/JSON sinks and CLI flags `--trace-events`, `--trace-json`, `--trace-file`.
- Service mode `nodus serve`, session snapshots (`nodus snapshot`, `nodus snapshots`, `nodus restore`), and worker registration (`nodus worker`).
- Orchestration CLI commands: `nodus graph`, `workflow-*`, `goal-*`.
- Runtime service CLI commands: `tool-call`, `agent-call`, `memory-get`, `memory-put`, `memory-keys`.
- Package management commands: `nodus init`, `nodus install`, `nodus deps` with `nodus.toml`/`nodus.lock`.
- Stdlib modules: `std:json`, `std:math`, `std:runtime`, `std:tools`, `std:memory`, `std:agent`, `std:async`, `std:utils`.
- Editor support: TextMate grammar, VS Code config, and snippets under `tools/vscode/`.
- Inspection tooling: `nodus ast`, `nodus dis`, `nodus ast --compact`, `nodus dis --loc`.
- Debug command: `nodus debug`.
- Example smoke test command: `nodus test-examples`.
- Added `examples/project_layout_demo/` as a small multi-file onboarding example.

### Changed
- Formatter preserves integer-looking numeric literals and uses a dedicated unary minus AST node.
- Trailing comment behavior clarified and `--keep-trailing` option added.
- `nodus run` adds `--no-opt`, `--project-root`, scheduler tracing, and trace filters/limits.
- Bytecode reference updated to document the `NEG` opcode explicitly.

### Fixed
- Expire polling workers after heartbeat timeout to ensure dead workers are removed promptly.

### Removed
- None.

## [0.2.0] - 2026-03-11

### Added
- Module system (imports/exports, selective imports, re-exports, `std:` aliases).
- Deterministic import resolution with package/index support and project-root overrides.
- Standard library modules: `std:strings`, `std:collections`, `std:fs`, `std:path`.
- `nodus fmt` (formatter) with `--check` and comment handling controls.
- `nodus check` for syntax/import/compile validation without execution.
- Debug flags: `--dump-bytecode` and `--trace` with controls.
- CI workflow via GitHub Actions.
- Release discipline docs: `RELEASE_CHECKLIST.md`, `VERSIONING.md`, `COMPATIBILITY.md`.

### Changed
- Primary source extension is `.nd` (legacy `.tl` remains supported).
- Public CLI is `nodus` (legacy launchers still supported).
- Centralized version metadata in `version.py`.
- Compatibility: `.tl` extension still supported with warnings; legacy launchers remain available.

### Fixed
- None.

### Removed
- None.

## [0.1.0] - 2026-03-09

### Added
- Modular runtime architecture (lexer, parser/AST, compiler, VM, loader).
- Imports/exports with selective and namespaced imports.
- Deterministic import resolution with `std:` aliases.
- Stack traces with source mapping.
- Debugging flags: `--dump-bytecode` and `--trace`.
- Package/index resolution and project-root overrides.
- Re-export support (`export { name } from "./mod.nd"`).

### Changed
- Primary source extension is `.nd` (legacy `.tl` remains supported).
- Public CLI is `nodus` (legacy launchers still supported).

### Fixed
- None.

### Removed
- None.
