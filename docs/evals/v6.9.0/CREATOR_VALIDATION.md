# v6.9.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.9.0-py3-none-any.whl` and `nodus_lang-6.9.0.tar.gz`, built in a
fresh `git worktree add --detach` of the tag (`v6.9.0` → `13ba485`, the merge of PR #1243).
`twine check` passes both. SHA-256 of the wheel:
`f314e339b40bbcfb8233f626b0f12e65ba7632a56be82d33aefb0f8f03ab1fef`.

**Date:** 2027-01-01

GHSA-wrxh-g24r-p8xc. Six rows in `what-can-stop-working.md`, so a minor.

**The gates, the companion suites and a trial wheel were run before the fix was pushed**, so
the time between the public fix and the release was spent on CI alone.

## Gate 10a — dependent suites

Exit 1: seven green, and nodus-native-memory-engine's accepted `test_core_version` (EXP-015:
its local Rust core says 0.2.0 and its metadata 0.1.1). Run on the release branch, whose tree
is identical to the tag's.

## Gate 10b — the wheel

- **Release probes** in `.venv-validation`, from outside the repo: **254/254**. The four
  security probes fail against the published 6.8.0 wheel.
- **The fix's own tests**, copied out of the repo and run against the wheel: **23 passed**.
- **Gate 4** has nothing to read: the release's one entry names an advisory and no issue.
- **nodus-sentinel**, in a copy of its checkout: **10 runs of 10**, and its 17 tests.

## Pre-tag gates

`nodus_gate --all`, ruff and mypy pass; versions 13/13. CI passed on both PRs. Nothing was
run on macOS.

**One thing is unexplained.** An early run of the suite in a local Linux container had three
failures, and the third was never identified. It did not recur in later container runs of the
same files, or in the four CI runs of the full suite.
