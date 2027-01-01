# v6.7.1 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.7.1-py3-none-any.whl` (197 files) and `nodus_lang-6.7.1.tar.gz`
(562 regular files), built in a fresh `git worktree add --detach` of the tag (`v6.7.1` →
`dd41406`, the merge of PR #1213). `twine check` passes both. SHA-256 of the wheel:
`005a4b6a2f47d34cf96292a6f2ffaa7dfc31a6ad4e6d37e748574a26a389ed46`.

**Date:** 2027-01-01

Three fixes: #1205, #1206 and #1207. No row in `what-can-stop-working.md`, so a patch.

## Gate 10a — dependent suites

Exit 1: seven green, and nodus-native-memory-engine's accepted `test_core_version`. Its
locally built Rust core says 0.2.0 and its installed metadata 0.1.1, whatever nodus-lang is.
Run on the release branch, whose tree is identical to the tag's.

## Gate 10b — the wheel

- **Release probes** in `.venv-validation`, from outside the repo: **241/241**. The three
  6.7.1 behaviour probes fail against published 6.7.0, where 26 of 36 cold-start runs failed.
- **Gate 4** (`--section 6.7.1 --installed`): **3 passed**, #1205, #1206 and #1207.
- **nodus-sentinel**, in a copy of its checkout: **10 runs of 10**, and its 17 tests. Eight
  runs started together with no cache: 8 of 8.

## Pre-tag gates

`nodus_gate --all`, ruff and mypy pass; versions 13/13. CI passed on the release PR.
Locally, `tests/closed_issues` had one failure, `issue_999`, which depends on test order
(#1212).
