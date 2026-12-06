# v6.4.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.4.0-py3-none-any.whl` (196 files) and
`nodus_lang-6.4.0.tar.gz` (557 regular files). Both were built in a fresh
`git worktree add --detach` of the tag (`v6.4.0` → `a7848a7`, the merge of PR
#1171). `twine check` passes both.

**Date:** 2026-12-06

6.4.0 is a minor with no feature. Its four fixes are all at the host boundary:

- **#1167**: a syscall read a record payload (`{key: "a"}`) as `{}`, because the
  `syscall` builtin and `call_syscall` each emptied any payload that was not a
  Python `dict`. `call_syscall` now reads it with `as_dict` and refuses anything
  else by name.
- **#1164**: with the `tool` group withheld, a guest could still list, describe,
  remove and fail to shadow a host tool, and every tool record carried the
  host's Python handler. All six `tool_*` verbs ask one `_hidden_from_guest` now,
  and the record has no `handler`.
- **#1160**: a schema's `"integer"` refused `21` written in Nodus (a whole
  float). Both checkers ask one `is_json_integer`, and a syscall handler receives
  an `int`.
- **#1132**: `nodus serve`'s resume and replay routes reused a VM carrying a
  stale deadline; each request gets a fresh one. The deadline's design (it stops
  work, it does not fail finished work) is written down and pinned.

Three rows in `docs/migration/what-can-stop-working.md` (#1167, and two for
#1164), so a minor.

## Artifact contents

Checked by reading the wheel, not the build config:

- `nodus/builtins/tool_module.py` calls `_hidden_from_guest(` in six places and
  `_entry_for_nodus` drops `handler`.
- `nodus/services/syscall_runtime.py` reads `as_dict(payload)` and no longer
  assigns `payload = {}`. `VM.builtin_syscall` no longer inspects the payload.
- `nodus_lang_schema/validation.py` defines `is_json_integer` and
  `coerce_integers`.
- `nodus/services/server.py` sets a fresh `vm.deadline` per request.
- `version.py` reads `__version__ = "6.4.0"`; `nodus/llms.txt` is present.

The sdist's file list was compared with the published 6.3.0 sdist: identical but
for one new file, `tests/test_publish_drift_line_endings.py`. 6.3.0's record says
585 files; its sdist holds 556 regular files, so that figure counted another
way. The 557 here is regular files.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run on `main` at `a7848a7`, the tagged commit, with nothing else running.
**Exit 0: all eight pass, first run.** The host had 1.0 GB of physical memory free.

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 376 passed, 2 warnings in 51.26s |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 8.72s |
| nodus-extension | PASS | 126 passed in 20.39s |
| nodus-sdk | PASS | 144 passed, 1 warning in 15.83s |
| nodus-native-memory-engine | PASS | 76 passed in 2.75s |
| nodus-jupyter | PASS | 32 passed in 1.42s |
| nodus-workflow-ai | PASS | 34 passed in 0.48s |
| nodus-a2a-wire | PASS | 205 passed in 15.90s |

The change most likely to reach a companion is the record losing `handler`.
The guest-side `tool_*` records were checked across every companion checkout
before #1164 merged, and none reads `handler` from them; nodus-mcp's adapter
reads its own registry.

## Gate 10b — the wheel in `.venv-validation`

The wheel was installed into `.venv-validation` in place
(`pip install --force-reinstall --no-deps`), which reports `Version: 6.4.0` from
its own `site-packages`.

**Release probes**, run from `%TEMP%`, outside the repo:

```
.venv-validation/Scripts/python.exe tests/eval/release_claims_probe.py \
  --repo "C:/dev/Coding Language" --require-installed
```

The header resolves `nodus` to `.venv-validation\Lib\site-packages\nodus`.
**217/217 passed.** The five 6.4.0 probes:

| probe | result |
|---|---|
| a syscall reads a record payload and refuses a non-map one (#1167) | PASS |
| a withheld tool group hides host tools from every `tool_*` verb (#1164) | PASS |
| a schema's integer accepts a whole number written in Nodus (#1160) | PASS |
| README names the 6.4.0 surface | PASS |
| no stale "6.3.0 is current" claim survives | PASS |

Each of the three behaviour probes was also run against the published 6.3.0
(`.venv-postpublish`, before Stage 5 upgraded it) and **fails there on its own
bug**: the record payload's field access fails, `tool_has` is `true` and the
list prints the host's handler, and the whole number is refused.

**Regression tests against the wheel** (Gate 4):

```
nodus_gate --closed-issues --section 6.4.0 --installed .venv-validation/Scripts/python.exe
```

**4 passed, 0 failed, 0 missing**: #1160, #1164, #1167 (`tests/closed_issues/`)
and #1132 (`tests/test_two_execution_paths.py`).

## Pre-tag gates

- `nodus_gate --all`: exit 0. `--versions` 13/13 against 6.4.0; Consumers
  STALE 2/3 (run-action and the wiki, republished at Stage 6).
- `--closed-issues --section 6.4.0` against `src/`: 4/4.
- `refresh_issue_states` + `--open-claims --strict`: pass.
- Release probes against `src/`: 217/217.
- CI on the release PR: 12/12, first run.

## Verdict

**Publish.** The wheel carries every fix, the companions are green against it,
and every claim the release makes holds against the artifact.
