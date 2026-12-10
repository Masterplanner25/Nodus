# v6.6.1 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.6.1-py3-none-any.whl` (196 files) and
`nodus_lang-6.6.1.tar.gz` (557 regular files), built in a fresh
`git worktree add --detach` of the tag (`v6.6.1` → `e45282f`, the merge of PR #1196).
`twine check` passes both. SHA-256 of the wheel:
`93bd7b0090e6ffad8ad3c39a6a39820666c9035c626bea74e3f9b0806ae0c24f`.

**Date:** 2026-12-09

6.6.1 is one fix, **#1194**, for 6.6.0's regression: `VM.run_closure` sets the running
coroutine's time slice aside while it runs code that cannot be interrupted. No row in
`what-can-stop-working.md`, so a patch.

## Beyond the regression test

Because 6.6.0 passed its own tests, the fix was compared with 6.5.0 over **88 tool-handler
programs**: 22 handlers (a nested workflow, a graph, channels, recursion, `@retry`,
`@exactly_once` and so on), each called from top level, a step, a coroutine, and through
`std:tool`. **Five differ, all for the better.** Four are this bug, which 6.5.0 already had
for the `tool_invoke` builtin; in one, a spawned coroutine's output that 6.5.0 lost appears.

## Gate 10a — dependent suites

Seven green, and nodus-native-memory-engine's accepted `test_core_version` (EXP-015). The
counts are 6.6.0's.

## Gate 10b — the wheel

- **Release probes** in `.venv-validation`, from outside the repo: **229/229**. The
  6.6.1 behaviour probe fails against 6.6.0.
- **Gate 4** (`--section 6.6.1 --installed`): **1 passed**, #1194.
- **nodus-sentinel**, with its workarounds for #1190 and #1191 removed: **10 runs of 10**.
  On 6.6.0 that version failed every time.

## Pre-tag gates

`nodus_gate --all` and ruff pass; versions 13/13. The release PR's first CI run failed one
test on PyPy: `test_nodus_run_stops_a_stdlib_loop_at_its_deadline` expects the 200 ms
deadline to stop a loop, and PyPy reached the CLI's 10M-step limit first. A race in the
test, fixed in the release PR; the second run was 12/12.
