# v6.6.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.6.0-py3-none-any.whl` (196 files) and
`nodus_lang-6.6.0.tar.gz` (557 regular files), built in a fresh
`git worktree add --detach` of the tag (`v6.6.0` → `c2333fc`, the merge of PR #1193).
`twine check` passes both. SHA-256 of the wheel:
`7822d36da0994b5a199847022ee9a4d2d67fdaecdcd5fe5e7f967387b93215dd`.

**Date:** 2026-12-09

> **This release was superseded the same day.** Every check below passed, and it carried a
> regression none of them looked for (#1194). See *What this validation missed*.

6.6.0 fixes workflows that lost work and reported success:

- **#1190**: a failing spawned coroutine ended whichever workflow's loop was running.
- **#1191**: a workflow, goal, graph or tool handler from an imported file did not run, or
  ran the wrong function.

Three rows in `docs/migration/what-can-stop-working.md`, so a minor.

## Artifact contents

Read from the wheel: `task_graph.py` calls `adopt_coroutine(vm, coroutine)`,
`scheduler.py` defines `_settled`, `tool_module.py` records `_handler_origin`, `vm.py`
defines `_caller_origin`, `version.py` reads 6.6.0, and METADATA carries the 6.6.0
**Recent:** paragraph.

## Gate 10a — dependent suites

Run on the release branch, whose tree is identical to the tag. **Exit 1, with the one
accepted failure**: nodus-native-memory-engine's `test_core_version` (EXP-015); its other
108 pass. The other seven are green: nodus-mcp 388, nodus-mcp-server 84, nodus-extension
154, nodus-sdk 145, nodus-jupyter 40, nodus-workflow-ai 38, nodus-a2a-wire 213.

## Gate 10b — the wheel in `.venv-validation`

- **Release probes**, from outside the repo with `--require-installed`: **226/226**. Both
  6.6.0 behaviour probes fail against the published 6.5.0.
- **Gate 4** (`--closed-issues --section 6.6.0 --installed`): **2 passed**, #1190, #1191.

## What this validation missed

#1191 moved a tool's handler from a VM built for the call onto the program's VM. There,
the scheduler's 1,000-instruction time slice applied to code that cannot be interrupted, so
a handler that ran longer failed inside a step or coroutine.

Nothing here ran a tool for that long. nodus-sentinel comes close to the limit: one copy of
it, with its workarounds taken out, passed 25 runs of 25 against the fix, and the version
written after the upload failed every run. **A release that changes how guest code is
called should run a real project against the wheel first.** 6.6.1 did.
