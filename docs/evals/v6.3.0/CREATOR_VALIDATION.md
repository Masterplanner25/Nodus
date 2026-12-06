# v6.3.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.3.0-py3-none-any.whl` (196 files) and
`nodus_lang-6.3.0.tar.gz` (585 files). Both were built in a fresh
`git worktree add --detach` of the tag (`v6.3.0` → `001f9bb`, the merge of PR
#1162). `twine check` passes both.

**Date:** 2026-12-05

6.3.0 is a security minor. It carries the two fixes from PR #1161:

- **GHSA-q4rf-c4xg-8hf5** (critical): `tool_call("nodus_execute", ...)` ran its
  code on a fresh VM with the CLI's defaults, so a guest escaped every
  `NodusRuntime` and `nodus serve` capability flag, a `capability_policy`, the
  `allowed_paths` jail and the step budget. It now runs on a VM derived from the
  caller.
- **GHSA-23q4-82vg-4x2v** (medium): `extensions=` withheld its surfaces on the
  top-level VM only, so module functions (`std:tools`, `std:agent` included)
  reached them, and `tool_invoke` reached host-registered tools with `tool`
  withheld.

Three rows in `docs/migration/what-can-stop-working.md`, so a minor.

## Wheel contents

Checked by reading the wheel, not the build config:

- `nodus/tooling/runner.py` calls `derive_child_vm(vm, parent_vm)`;
  `nodus/services/tool_runtime.py` marks `nodus_execute` `"runs_code": True`;
  `nodus/runtime/capability.py` lists `"extensions"` in `AUTHORITY_ATTRIBUTES`;
  `nodus/builtins/tool_module.py` has the `refuse_withheld_group(rvm, "tool")`
  branch. The fix is in the artifact.
- `version.py` reads `__version__ = "6.3.0"`; `nodus/llms.txt` is present.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run at `3b959d1`, the release branch head, whose tree is identical to the tag's
(`git diff 3b959d1 v6.3.0` is empty), with nothing else running. **Exit 0: all
eight pass, first run.**

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 376 passed, 2 warnings in 46.40s |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 9.11s |
| nodus-extension | PASS | 126 passed in 20.88s |
| nodus-sdk | PASS | 144 passed, 1 warning in 15.04s |
| nodus-native-memory-engine | PASS | 76 passed in 1.49s |
| nodus-jupyter | PASS | 32 passed in 1.25s |
| nodus-workflow-ai | PASS | 34 passed in 0.47s |
| nodus-a2a-wire | PASS | 205 passed in 14.69s |

nodus-workflow-ai calls `tool_call` with tools in the global registry, and
nodus-sdk wraps `NodusRuntime`; both are the consumers closest to the change.

## Gate 10b — adversarial probes against the wheel

The wheel was installed into `.venv-validation`, upgraded in place with
`--force-reinstall --no-deps`; `pip check` reports no broken requirements. The
probes ran from `%TEMP%`, outside the repo, with `--require-installed`; the
package resolved to `.venv-validation\Lib\site-packages\nodus`.

**212/212 probes passed.** The five new ones:

| probe | result |
|---|---|
| 6.3.0: code run through nodus_execute is refused what its caller is refused | refused with the caller's `allow_env` denial; granted on the caller, it runs |
| 6.3.0: nodus_execute under `nodus run --allow-paths` cannot write outside the jail | the write is blocked by the caller's jail (run from `outside`, where an unconfined inner run would succeed) |
| 6.3.0: extensions= reaches module functions and host-registered tools | `std:tools` and a host tool refused under `extensions=[]`; both run when granted |
| README names the 6.3.0 surface | pass |
| no stale '6.2.0 is current' claim survives | pass |

**Each behaviour probe fails against the published 6.2.0** (`.venv-postpublish`,
6.2.0 from PyPI): "nodus_execute read the environment for a runtime denied
allow_env", "the inner run wrote outside --allow-paths", and the host tool ran
with `tool` withheld. So the probes measure the fix, not the harness.

## Gate 4 — regression tests against the wheel

`nodus_gate --closed-issues --section 6.3.0 --installed .venv-validation/...`
passes vacuously: the section references advisories, not issue numbers, so it
names no `# closes:` test. The fix's own tests were therefore run against the
wheel directly: `tests/test_derived_execution_authority.py`, copied outside the
repo with its `sys.path` insert removed and the CLI case switched from the repo
shim to `python -m nodus`, under `.venv-validation`. **20/20 passed**, with
`nodus` resolving to `site-packages`. On the unfixed tree 15 of the 20 fail;
the other 5 are the controls for what must keep working.

## CI

PR #1162: every job green in both runs. The PyPy job failed once in one run on
`test_two_execution_paths.py::test_a_wall_clock_jump_does_not_end_the_loop_early`
(the 400 ms loop finished inside the 200 ms deadline), passed in the other run of
the same commit, and passed on re-run. The PR changes no runtime code. It passes
12/12 in isolation under `.venv-pypy`. #1132 was reopened with the evidence
rather than re-run silently; the cause (state left by an earlier test, by the
look of it) is not yet found.

## Verdict

Publish. The two fixes are in the artifact, measured by probes that fail on
6.2.0, and nothing that depends on nodus-lang broke.
