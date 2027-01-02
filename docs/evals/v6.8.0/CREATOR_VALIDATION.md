# v6.8.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.8.0-py3-none-any.whl` and `nodus_lang-6.8.0.tar.gz`, built in a
fresh `git worktree add --detach` of the tag (`v6.8.0` → `0709427`, the merge of PR #1228).
`twine check` passes both. SHA-256 of the wheel:
`b4ec2309dcba96bd90cd311743ff40522c6c5f8e2d9b668953099043c3603c53`.

**Date:** 2027-01-01

GHSA-jcm2-32jj-vqcq, #1209, #1210 and #1211. Four rows in `what-can-stop-working.md`, so a
minor.

## Gate 10a — dependent suites

Exit 1: seven green, and nodus-native-memory-engine's accepted `test_core_version` (EXP-015:
its local Rust core says 0.2.0 and its metadata 0.1.1). Run on the release branch, whose tree
is identical to the tag's.

## Gate 10b — the wheel

- **Release probes** in `.venv-validation`, from outside the repo: **248/248**.
- **The security fix's own tests**, copied out of the repo and run against the wheel:
  **23 passed**. Every denial among them fails on 6.7.1.
- **Gate 4** (`--section 6.8.0 --installed`): **3 passed**, #1209, #1210 and #1211. It does
  not read GHSA-only entries, which is why the tests above were run by hand.
- **nodus-sentinel**, in a copy of its checkout: **10 runs of 10**, and its 17 tests.

## Pre-tag gates

`nodus_gate --all`, ruff and mypy pass; versions 13/13. CI passed on both PRs. The security
tests also ran on Linux in a container before the fix was public. Nothing was run on macOS.
