# v6.7.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.7.0-py3-none-any.whl` and `nodus_lang-6.7.0.tar.gz`, built in a
fresh `git worktree add --detach` of the tag (`v6.7.0` → `67954b5`, the merge of PR #1203).
SHA-256 of the wheel:
`69a1fa9c01c474084fa7b5c6d949dfc11bc4471de6607db201d71b662245547a`.

**Date:** 2026-12-10

A security minor: GHSA-v7q6-mggc-hf2m, #1199 and #1200. Three rows in
`what-can-stop-working.md`.

## Gate 10a — dependent suites

Exit 1: seven green, and nodus-native-memory-engine's accepted `test_core_version`. Its
locally built Rust core says 0.2.0 and its installed metadata 0.1.1, whatever nodus-lang is.

## Gate 10b — the wheel

- **Release probes** in `.venv-validation`, from outside the repo: **236/236**. The five
  6.7.0 behaviour probes fail against 6.6.1's source.
- **Gate 4** (`--section 6.7.0 --installed`): **2 passed**, #1199 and #1200.
- **The advisory's tests**, which that gate does not read because the entry has no issue
  number: `test_run_output_isolation.py` and `test_serve_session_state.py` against the
  wheel's unpacked contents, **30 passed, 1 skipped** (FastAPI, which that venv lacks; CI
  runs it).
- **nodus-sentinel** against the wheel: **10 runs of 10**. Its first two tries here failed
  0/10 because the venv lacked `nodus-circuit-breaker` and `nodus-retry`; both were
  supplied from a separate directory.

## Not run

`twine check`: Windows Application Control blocked `nh3`, which it imports. `twine upload`
does not import it.

## Pre-tag gates

`nodus_gate --all` and ruff pass; versions 13/13. On the release PR one `test` job failed
before any test: the GitHub machine had no Ubuntu package source, so `zsh` and `fish` could
not be installed. The re-run passed.
