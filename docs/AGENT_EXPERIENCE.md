# Agent experience

**Problems agents have hit while working on this repository, what caused them, and what fixed
them.** Search it by the text of the failure in front of you:

```
grep -n -i "<a distinctive part of the error>" docs/AGENT_EXPERIENCE.md
```

This is not an instruction file. Rules live in `CLAUDE.md`, the directory `CLAUDE.md` files
and `.claude/commands/`. This file records what was **observed**, and an entry is evidence,
not policy. A lesson becomes a rule only once it has been reproduced and is general enough
to apply on every task, and then it moves to the rule file and the entry points there.

## What belongs here, and what does not

**A failure you would notice.** Every entry starts from a symptom: an error message, a test
that skips, a gate that disagrees with CI. Retrieval works by searching for that symptom, so
an entry no one could find by its error text does not belong here.

**A silent trap does not belong here.** A test that passes while checking nothing, a pipe that
reports the wrong exit code, or a `git add` that skips a path all give no signal that would
send anyone looking. Those stay in the files that load on their own: `CLAUDE.md` (for
example "Mechanics that have each cost a session") and `tests/CLAUDE.md` ("Writing a test
that can fail").

**One class of defect has its own table.** For a check on one path with a sibling path that
bypasses it, see `.claude/commands/recurring-bug-shape.md`. It is not repeated here.

## Adding or changing an entry

- **Lead with the exact text** of the error or output, in a code block, so a search finds it.
- **Name the evidence:** the issue, PR or measurement that established the cause.
- **State the status.** *Verified* means the cause was reproduced or measured. *Inferred*
  means it follows from the code or from a related diagnosis but was not re-run. *Open* means
  the defect is still live and tracked. *Obsolete* means the cause was fixed: keep the entry
  for anyone on an older build and say from which version it no longer applies.
- **Point to the canonical detail** instead of copying it. The entry is the index from
  symptom to cause, not a second account of the fix.
- **Before adding, search for an existing entry with the same cause** and extend it. Two
  entries for one cause are two voices that will drift.
- **Say "tracked in #N"** for an open defect. `nodus_gate --open-claims` flags the entry once
  #N closes, which is the cue to update its status.

---

## EXP-001: a different test fails on each run, `PermissionError` on `.nodus/graphs`

```
PermissionError: [WinError 5] Access is denied: '...\.nodus\graphs\....tmp' -> '...\.nodus\graphs\....json'
```

- **Cause:** two test runs, or a test run and the doc gate, sharing the repo-root `.nodus/`
  store at the same time. It looks exactly like the #376 race and is not one.
- **Resolution:** stop the other run, then re-run. In the case that established this, the
  same tests then passed 17 of 17.
- **Evidence:** CLAUDE.md, "Test suite"; memory note "Never run two suites at once".
- **Status:** Verified.
- **Applies when:** a suite, gate or companion suite is running in the background.

## EXP-002: `PermissionError` reading or writing a workflow run record from two processes

```
PermissionError: [Errno 13] Permission denied: '...\runs\<id>.json'
PermissionError: [WinError 5] Access is denied: '...\runs\<id>.json.<hex>.tmp' -> '...\runs\<id>.json'
```

- **Cause:** on Windows, a second process holding the record open while
  `LocalWorkflowStore` replaces it. Reads have no retry. Writes retry five times, about
  0.2 s, and a busy reader can outlast that.
- **Measured:** about 5% of reads failed with a reader polling every 10 ms. With a tight-loop
  reader, the writer's `save_run` failed in 5 of 5 runs, within 1–3 s.
- **Resolution:** fixed in the JSON store by #939 (5.17.0). Reads retry now, and a
  write retries within a 2-second budget instead of five tries in about 0.2 s. With a
  reader polling every 10 ms, 113 of 1,374 reads were denied before and 0 of 3,682
  after. On an earlier version, use the SQLite store for anything more than one process
  touches (`NODUS_WORKFLOW_STORE_BACKEND=sqlite`).
- **Evidence:** #939; #376 for the write retry; `OPERATOR_OR_EMBEDDER_RUNBOOK.md` §6.1.
- **Status:** Fixed in 5.17.0. Expected to be Windows-only; Linux and macOS were not tested.
- **Applies when:** a server, sweep or CLI command runs against a store a program is writing.

## EXP-003: tests skip and pytest reports success in a fresh venv

```
DLL load failed ... An Application Control policy has blocked this file
```

The test run then shows `N skipped` and no failures.

- **Cause:** Windows Application Control on this machine blocks native DLLs it has not seen
  before. A fresh venv's new wheel builds are unseen, so an import fails and every test that
  needs it skips.
- **Resolution:** upgrade the existing venvs in place rather than recreating them. If a fresh
  venv is unavoidable, pin to a build the policy already allows (`pydantic-core==2.50.2`),
  and check a native import before trusting a run.
- **Evidence:** CLAUDE.md, "The venvs in this directory"; 2026-11-09.
- **Status:** Verified.
- **Applies when:** creating a venv, or a run's skipped count is higher than expected.

## EXP-004: CI runs stuck in `queued` that can be neither cancelled nor re-run

```
Cannot cancel a workflow run that is completed
run <id> cannot be rerun; This workflow is already running
```

The PR shows "no checks reported" and is blocked.

- **Cause:** runs created during a GitHub Actions outage stayed stranded after GitHub
  recovered, with contradictory state.
- **Resolution:** push an empty commit to the PR branch
  (`git commit --allow-empty -m "Re-trigger CI"`). The squash merge folds it away.
- **Evidence:** PR #930, 2026-11-11. The runs had been queued for about 4 hours, and
  githubstatus.com had shown an Actions major outage.
- **Status:** Verified.
- **Applies when:** a PR is blocked on checks that never start.

## EXP-005: just after an upload, PyPI or the drift check says the release is not there

```
nodus-mcp   DRIFT ...
```

The PyPI JSON API also reports the previous version as latest, or zero files for the new
one, and `pip install <name>==<new>` fails for a few minutes.

- **Cause:** PyPI's JSON API and simple index lag an upload. `check_publish_drift` reads the
  same index.
- **Resolution:** do not treat it as a failed upload. Wait, then verify with
  `pip install <name>==<version>`, which is the only authoritative check, and re-run the
  drift check.
- **Evidence:** `release-sequence.md`, "Verify a publish by installing it". Seen at 5.6.0
  and 5.8.0, and with nodus-mcp 0.1.5.
- **Status:** Verified.
- **Applies when:** Stage 5 or Stage 6, right after a publish.

## EXP-006: `nodus run` stops with `Execution timed out`

```
Sandbox error at <file>.nd: Execution timed out
```

- **Cause:** `nodus run` has a 200 ms default budget, and anything longer is stopped. Each
  workflow resume costs about 99 ms, so two of them already exceed it.
- **Resolution:** `nodus run --time-limit <seconds> <file>`, or
  `NodusRuntime(timeout_ms=None)` when embedding.
- **Evidence:** `.claude/commands/nodus-quirks.md`; #873 for the resume cost.
- **Status:** Verified (reproduced 2026-11-11 with a 10^8-iteration loop).
- **Applies when:** running examples, probes or test `.nd` code through the CLI.

## EXP-007: behaviour contradicts the code you are reading

There is no error message. A fix you can see in `src/` does not take effect, or a
documented flag is unknown.

- **Cause:** the `nodus` that ran is not this tree. Either a venv holds a PyPI install
  rather than the editable one, or the process ran from a directory where a different
  install wins.
- **Resolution:** `.venv/Scripts/python.exe -m pip show nodus-lang` should list
  `Editable project location: C:\dev\Coding Language`. When validating a wheel, run from
  outside the repo, because the root `nodus.py` shim resolves `src/` whenever the working
  directory is the checkout.
- **Evidence:** CLAUDE.md, "Running code during development". `.venv` drifted fifteen
  minors behind before 2026-11-09. The 5.0.3 release passed 32 probes run against the wrong
  tree.
- **Status:** Verified.
- **Applies when:** anything that should have changed did not.

## EXP-008: tests time out and a different one fails each run, and the suite is 2× slower

```
subprocess.TimeoutExpired
```

This shows up in `test_cli_completion.py`'s bash tests, or in any test with a subprocess
timeout.

- **Cause:** the host runs out of physical memory, so starting a process stalls on hard page
  faults.
- **Resolution:** check free memory first (`Get-CimInstance Win32_OperatingSystem`). Under
  about 1.5 GB, treat every timeout-shaped failure as suspect. Re-run the failing test alone,
  then let CI decide.
- **Evidence:** `tests/CLAUDE.md`, measured 2026-09-08.
- **Status:** Verified. It recurs; the condition is the machine, not the tree.
- **Applies when:** any local suite run.

## EXP-009: mypy is clean locally, and CI fails on `src/nodus_lang_workflow/`

```
src/nodus_lang_workflow/<file>.py:<line>: error: ...
```

CI reports this, and the local run of the same command does not.

- **Cause:** locally, mypy reaches that package through a path registered in site-packages,
  and it silences errors in installed packages. CI has no such install.
- **Resolution:** run locally with `--no-site-packages` added.
- **Evidence:** CLAUDE.md, "Lint gate". A planted error was reported only with the flag
  (2026-11-09).
- **Status:** Verified.
- **Applies when:** a change touches `src/nodus_lang_workflow/`.

## EXP-010: `durable_spawn` refuses to start

```
durable_spawn needs a workflow store whose claims are exclusive across processes, ... LocalWorkflowStore is not
```

- **Cause:** the JSON store's claims hold only within one process, so it cannot
  guarantee that a sweep and a restarted program do not both resume one run.
- **Resolution:** `NODUS_WORKFLOW_STORE_BACKEND=sqlite`. Move existing runs with
  `nodus workflow migrate-store --to sqlite`.
- **Evidence:** #180, #937, `docs/guide/durable-coroutines.md`.
- **Status:** Verified. By design. Since 6.0.0 the default store is SQLite (#797), so this
  appears only where `NODUS_WORKFLOW_STORE_BACKEND=local` chose the JSON store.
- **Applies when:** running a durable coroutine on a default setup.

## EXP-011: `git add` refuses a path under `.claude/`

```
The following paths are ignored by one of your .gitignore files:
.claude
hint: Use -f if you really want to add them.
```

- **Cause:** `.claude/` is gitignored, but some files under it are tracked. A refused path
  can abort the whole `git add`, and a following `git push` then pushes a branch without the
  change.
- **Resolution:** `git add -f <path>`, and chain the steps with `&&`.
- **Evidence:** CLAUDE.md, PR workflow; reproduced 2026-11-11.
- **Status:** Verified.
- **Applies when:** editing `.claude/commands/`.

## EXP-012: a compiler change seems to have no effect on a `.nd` program

There is no error message. The program behaves as it did before the edit to
`src/nodus/compiler/`.

- **Cause:** a `.nodus/cache/` entry is reused when the source's path, mtime and SHA-256
  match and the nodus-lang version matches (`_is_valid_cache_payload` in
  `runtime/bytecode_cache.py`; #449, #704). Nothing in that key describes the compiler, so
  an edit to it in a dev tree, with the version unchanged, leaves every cached module as the
  old compiler built it.
- **Resolution:** delete `.nodus/cache/` and run again.
- **Evidence:** #449's diagnosis of the same key after an upgrade; memory note on the #411
  work.
- **Status:** Inferred: it follows from the cache key, read on 2026-11-11, but was not
  re-run for a dev-tree edit.
- **Applies when:** working on the compiler or the lowering of a construct.

## EXP-013: the doc gate fails `standard-library.md`'s `std:subprocess` block from PowerShell

```
FAIL docs\guide\standard-library.md:1405
    Block raised error: Missing record field: stdout
```

- **Cause:** the block runs `sp.run(["echo", "hello"])`, which needs an `echo` executable
  on `PATH`. Git Bash has `/usr/bin/echo`. PowerShell's `PATH` has none, because `echo` is
  a shell builtin there, so `sp.run` returns its not-found error record, which has no
  `stdout`. The runtime is behaving as documented.
- **Resolution:** run `nodus_gate` from the Bash tool, or from any shell with `echo` on
  `PATH`. CI runs on Linux and is unaffected.
- **Evidence:** at the 5.20.0 cut on 2026-11-27, `--all` from PowerShell failed 302/303,
  and `--runtime` from Git Bash passed 303/303 on the same tree.
- **Status:** Verified.
- **Applies when:** running the doc gate on this Windows box outside Git Bash.

## EXP-014: a workflow, `nodus workflow` or the suite fails with "the default workflow store is SQLite"

```
Error: the default workflow store is SQLite (...workflow_framework.sqlite3), and 1194 run
record(s) in the file-backed JSON store at ...workflow_framework are not in it, ...
```

- **Cause:** since 6.0.0 the default store is SQLite (#797), and with no backend
  configured it refuses to open while the JSON store holds runs SQLite lacks. A checkout
  used under 5.x has such runs: this repo's root held 1194 and `tests/` held 362, all
  suite artifacts. In a full suite run, any test that leaves JSON runs in the repo root
  makes every later test that opens the default store from there fail, so a refusal in
  an unrelated test is usually this.
- **Resolution:** for real runs, `nodus workflow migrate-store --to sqlite`. For suite
  artifacts in this repo, move `.nodus/workflow_framework/runs` aside. They are test
  output, and CLAUDE.md records deleting them as safe here.
- **Evidence:** the #797 flip PR, 2026-11-28: `test_cli_serve_command_starts_and_stops`
  failed in the full suite and passed alone. At the 6.0.0 cut, Gate 10a failed
  nodus-mcp-server on its checkout's 215 JSON runs; the gate now runs every suite
  against empty run state of its own, so that case no longer arises there.
- **Status:** Verified.
- **Applies when:** working in a checkout, or a project, that ran workflows under 5.x.

## EXP-015: Gate 10a fails nodus-native-memory-engine on its native-extension tests

```
ImportError: DLL load failed while importing _core: An Application Control policy has blocked this file.
AssertionError: Rust extension not loaded — run maturin develop first
```

Three tests fail (`tests/test_invariants.py::TestNativeExtensionLoaded`), and the rest of
the suite passes on the pure-Python fallback.

- **Cause:** Windows Application Control on this machine refused the engine's compiled
  `_core.cp311-win_amd64.pyd`. Unlike EXP-003, the file was neither new nor rebuilt: it
  dated from June and had loaded the day before. The policy's verdict on an unchanged
  file can change, so "already allowed" is not permanent.
- **Resolution:** confirm it has nothing to do with nodus-lang before acting on the
  gate's exit 1. From the engine checkout,
  `python -I -c "import nodus_native_memory_engine._core"` imports no nodus-lang; if
  it fails the same way, the failure is the machine's. Record it in the release's
  `CREATOR_VALIDATION.md` and let the user decide whether to publish; the gate's
  verdict is not overridden silently. Allowing the file in Windows Security, or a
  build the policy accepts, clears it.
- **Evidence:** the 6.0.2 cut, 2026-11-29. 6.0.1's Gate 10a, on 2026-11-28, passed the
  same suite with 76 tests and the same `.pyd`. The user chose to proceed.
- **Status:** Verified.
- **Applies when:** Gate 10a reports `nodus-native-memory-engine` failing only
  `TestNativeExtensionLoaded`.

## EXP-016: a Bash loop over `path:item` pairs finds no file at a path that exists

Every iteration reports the checkout missing, though the directory is there.

- **Cause:** splitting a `"C:\dev\x:item"` pair on `:` cuts at the drive letter's colon
  first, so the path becomes `C` and the rest shifts into the item.
- **Resolution:** use a separator that cannot appear in a Windows path, such as `|`
  (`"C:/dev/x|item"`, then `${pair%%|*}` and `${pair#*|}`).
- **Evidence:** the 5.17.0 cycle, 2026-11-22, in a loop over companion checkouts.
- **Status:** Verified.
- **Applies when:** a shell loop splits pairs that include a Windows path.

## EXP-017: a fresh venv's first run fails a native-backed package's tests, then every run passes

```
AttributeError: module 'sqlalchemy' has no attribute 'dialects'
```

The nodus-sdk 0.4.0 wheel check reported `14 failed, 120 passed, 10 errors`, every one
in the SQL bridge. The next run, in the same venv and unchanged, passed 144/144.

- **Cause:** Windows Code Integrity blocked one compiled extension
  (SQLAlchemy 2.1.10's `engine/_row_cy.cp311-win_amd64.pyd`) on its first load, and
  the package was left half-imported, so the error names a missing attribute rather
  than a DLL. No later load was blocked. Unlike EXP-003, nothing says "DLL load
  failed", and unlike EXP-015 the block happened once.
- **Resolution:** read the log before re-running:
  `Get-WinEvent -LogName "Microsoft-Windows-CodeIntegrity/Operational" -MaxEvents 400`,
  filtered on the venv's path. Event **3077** (with 3033) names the file and the time.
  If it matches the failing run, and the same suite passes in a second fresh venv,
  the failure is the machine's. A failure with no such event is a real one.
- **Evidence:** nodus-sdk 0.4.0, 2026-12-06: one 3077 for `_row_cy.pyd` at the first
  run's time; three more runs in that venv and the first run in a second fresh venv
  all passed 144/144.
- **Status:** Verified.
- **Applies when:** a wheel check in a fresh venv fails in tests of one native-backed
  dependency, with an import-shaped error that is not "DLL load failed".

## EXP-018: CI's `probes` job fails in under a minute, `ReadTimeoutError` from pip

```
pip._vendor.urllib3.exceptions.ReadTimeoutError: HTTPSConnectionPool(host='files.pythonhosted.org', port=443): Read timed out.
```

- **Cause:** PyPI's file host timed out while the job installed its dependencies. No probe
  ran. The same job passed in the PR's other run (push and pull_request run separately).
- **Resolution:** re-run only the failed job: `gh run rerun <run-id> --failed`. While any
  job in that run is still going, this refuses with `cannot be rerun; This workflow is
  already running`; wait for the run to finish first.
- **Evidence:** PR #1187, 2026-12-09: the re-run passed, as did every other check.
- **Status:** Verified.
- **Applies when:** a job fails during dependency installation, before its own step runs.
  A failure inside the probes themselves is a real one.
