# v6.5.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.5.0-py3-none-any.whl` (196 files) and
`nodus_lang-6.5.0.tar.gz` (557 regular files). Both were built in a fresh
`git worktree add --detach` of the tag (`v6.5.0` → `ffad69c`, the merge of PR
#1184). `twine check` passes both. SHA-256 of the wheel:
`26f6aecfcd4f13156b8943b00bea813ae0e2e587b672341cb9c3c8f6ec2215c1`.

**Date:** 2026-12-08

6.5.0 is a debugger release with no feature. Its three fixes:

- **#1179**: `nodus dap` compiled the program with `ModuleLoader.compile_only`,
  which does not load imports, so any program with an import failed with
  `Undefined variable` at its first imported name. The program now loads through
  `load_module_from_source`, as `nodus run` and `nodus debug` load it. The sibling
  in `nodus debug`: its entry stop paused inside the first imported module; it now
  waits for the program's code (`scheduler.running_import`).
- **#1176**: every DAP launch paused at entry and the adapter had no
  `configurationDone`, so VS Code stopped on line 1 before the first breakpoint.
  `launch` now holds the program at its first line, `configurationDone` starts it,
  and it pauses at entry only with `stopOnEntry: true`.
- **#1177**: documented `--time-limit` values were milliseconds (the flag takes
  seconds): two examples, PROJECTS.md and seven commands in the agent skills.

Two rows in `docs/migration/what-can-stop-working.md` (a DAP client that never
sends `configurationDone` gets no run; `nodus debug`'s first pause on a program
with imports comes after their top-level code), so a minor.

## Artifact contents

Checked by reading the wheel, not the build config:

- `nodus/dap/server.py` calls `load_module_from_source(`, declares
  `"supportsConfigurationDoneRequest": True`, handles `configurationDone` and reads
  `params.get("stopOnEntry")`. `launch` no longer calls `compile_only`.
- `nodus/runtime/debugger.py` defines `_at_entry` and gates the entry stop on
  `not vm.scheduler.running_import`.
- `version.py` reads `__version__ = "6.5.0"`; `nodus/llms.txt` is present; the
  wheel's METADATA carries the 6.5.0 **Recent:** paragraph.

The sdist's file list was compared with the published 6.4.0 sdist: **identical**,
557 regular files each. 6.5.0 edits existing files only, and the sdist does not
carry `tests/closed_issues/`.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run on `main` at `ffad69c`, the tagged commit, with nothing else running.
**Exit 1, with one failure that is the recorded, accepted one.**

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 388 passed, 2 warnings in 49.94s |
| nodus-mcp-server | PASS | 84 passed, 1 warning in 9.45s |
| nodus-extension | PASS | 154 passed in 24.36s |
| nodus-sdk | PASS | 145 passed, 1 warning in 16.90s |
| nodus-native-memory-engine | FAIL | 1 failed, 108 passed in 2.18s |
| nodus-jupyter | PASS | 40 passed in 1.87s |
| nodus-workflow-ai | PASS | 38 passed in 0.60s |
| nodus-a2a-wire | PASS | 213 passed in 16.34s |

The one failure is `tests/test_invariants.py::TestNativeExtensionLoaded::test_core_version`:
`assert '0.2.0' == '0.1.1'`. It compares the compiled core's version (0.2.0) with
the package metadata of this repo's `.venv`, whose editable install of the engine
still says 0.1.1. Refreshing that metadata needs a Rust build, which this machine
cannot do. The maintainer accepted this failure when the engine moved to 0.2.0, on
the condition that its other 108 tests pass; they do. It does not involve
nodus-lang. Everything else is green, and nodus-jupyter's suite now includes its
0.1.1 import and depth-cap tests.

## Gate 10b — the wheel in `.venv-validation`

The wheel was installed into `.venv-validation` in place
(`pip install --force-reinstall --no-deps`), which reports `Version: 6.5.0` from
its own `site-packages`.

**Release probes**, run from `%TEMP%`, outside the repo:

```
.venv-validation/Scripts/python.exe tests/eval/release_claims_probe.py \
  --repo "C:/dev/Coding Language" --require-installed
```

The header resolves `nodus` to `.venv-validation\Lib\site-packages\nodus`,
version 6.5.0. **222/222 passed.** The five 6.5.0 probes:

| probe | result |
|---|---|
| `nodus dap` debugs a program with imports (#1179) | PASS |
| a `nodus dap` launch runs to the first breakpoint; `stopOnEntry` pauses (#1176) | PASS |
| documented `--time-limit` values are seconds (#1177) | PASS |
| README names the 6.5.0 surface | PASS |
| no stale "6.4.0 is current" claim survives | PASS |

Both DAP probes were also run against the published 6.4.0 (`.venv-postpublish`,
before Stage 5 upgraded it) and **fail there on their own bug**: the imports probe
gets no `ABC` output, and the handshake probe finds
`supportsConfigurationDoneRequest: False`. The `--time-limit` probe passes there,
because it reads the repo's documents, which were already fixed.

**Regression tests against the wheel** (Gate 4):

```
nodus_gate --closed-issues --section 6.5.0 --installed .venv-validation/Scripts/python.exe
```

The first run reported **2 passed, 1 failed**: `tests/closed_issues/issue_1177.py`
listed files with `git ls-files`, and `--installed` runs the tests from a copy of
the tracked tree that has no `.git`. Two of its four tests errored before scanning
anything; the one that pins the unit (`_parse_time_limit("5") == 5000`) passed
against the wheel. A test fault, not a release one. PR #1185 makes it walk the copy
when there is no `.git`. With that fix: **3 passed, 0 failed, 0 missing**: #1176,
#1179 (`tests/test_dap_server.py`) and #1177 (`tests/closed_issues/`). The test is
not in the sdist or the wheel, so the artifacts are unaffected.

## Pre-tag gates

- `nodus_gate --all`: exit 0. `--versions` 13/13 against 6.5.0; Consumers
  STALE 1/3 (run-action and the wiki, republished at Stage 6).
- `--closed-issues --section 6.5.0` against `src/`: 3/3.
- `refresh_issue_states` + `--open-claims --strict`: pass. Keyword coverage: 15 passed.
- Release probes against `src/`: 222/222, three runs in a row.
- CI on the release PR: 12/12.

## Verdict

**Publish.** The wheel carries every fix, the companions are green against it
apart from the accepted engine-metadata check, and every claim the release makes
holds against the artifact.
