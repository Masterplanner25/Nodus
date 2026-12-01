# v6.1.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.1.0-py3-none-any.whl` (195 files) and
`nodus_lang-6.1.0.tar.gz` (550 files). Both were built in a fresh
`git worktree add --detach` of the tag (`v6.1.0` → `1ad047a`, the merge of PR
#1068). Apart from setuptools' generated `PKG-INFO`, `setup.cfg` and
`*.egg-info/`, every file in the sdist is tracked at the tag. `twine check`
passes both.

**Date:** 2026-11-30

6.1.0 is a minor release for one security fix. It adds a "not additive" row, and
under the SemVer rule in `release-sequence.md` that makes it a minor even with no
feature.

| change | PR | what it does |
|---|---|---|
| capability flags set after a VM is built withhold their builtins | #1067 | `allow_subprocess`, `allow_network` and `allow_env` withheld their builtins only at construction. `nodus serve` confines its VMs after construction, so a default server refused `import "std:subprocess"`, `std:http` and `std:env` and ran `subprocess_run`, the `http_*` builtins and `env_*` called directly. This was present since 5.10.0 (#754). The resume child of a confined `NodusRuntime` held the real builtins for the same reason. The flags are properties now, and setting one re-applies its gate |

Found while re-checking `docs/security/SECURITY_MATRIX.md` by running each row.
Fixed before disclosure: the issue is filed after this release is published.

## Wheel contents

Checked by listing the wheel, not by reading the build config:

- `nodus/vm/vm.py` holds the `allow_env` property setter, so the fix is in the
  artifact;
- `version.py` reads `__version__ = "6.1.0"`;
- `nodus/support/staged_flips.json` and `nodus/llms.txt` are present;
- still no `.tl` file, `nodus/main/language.py`, `tiny_vm_lang_functions` or
  `selfhost` path.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run at `1ad047a`, the tagged commit, with nothing else running. **Exit 3: 7 of 8
pass, and the one failure matched a recorded flake.**

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | FAIL (recorded flake) | 1 failed, 375 passed in 47.76s: `tests/test_phase_m.py::test_m2_bearer_wrong_returns_401` |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 8.11s |
| nodus-extension | PASS | 126 passed in 19.68s |
| nodus-sdk | PASS | 132 passed, 2 skipped, 1 warning in 15.52s |
| nodus-native-memory-engine | PASS | 76 passed in 2.26s |
| nodus-jupyter | PASS | 32 passed in 1.19s |
| nodus-workflow-ai | PASS | 28 passed in 0.33s |
| nodus-a2a-wire | PASS | 188 passed in 14.69s |

Exit 3 is not a pass, so nodus-mcp was re-run serially with
`--only nodus-mcp`, with nothing else running, twice. **Both runs passed: 376
passed in 48.06s and 46.86s.** The failing test is one of the two
port-sensitive `test_phase_m.py` tests recorded in `tools/dependent_flakes.json`.

**nodus-native-memory-engine passes again: 76 tests.** At 6.0.2 its native
extension was refused by Windows Application Control (EXP-015). It loads now, so
the suite is back to its full count.

## Gate 10b — adversarial probes against the wheel

The wheel was installed into `.venv-validation`, upgraded in place with
`--force-reinstall --no-deps`. The probes ran from the session scratchpad,
outside the repo, with `--require-installed`. The header reported the package at
`.venv-validation\Lib\site-packages\nodus`, version 6.1.0.

**201/201 probes passed. Exit code 0.** Three are new this cycle, written before
the tag:

- a default `RuntimeService` refuses `subprocess_run`, `http_get` and `env_get`
  called directly, each with `kind="sandbox"` and its flag named. A control
  program runs, and a service granted each flag runs the same program. #754's
  existing probe uses the `std:subprocess` form, which was refused all along,
  so it could not see this;
- the README names the 6.1.0 surface;
- no document still calls 6.0.2 the current release.

The run's stderr held the same two lines as 6.0.1's and 6.0.2's, from probes
that cause these errors on purpose: a sandbox timeout, and `--compile` given
with `--no-compile`. Neither is a failure.

## Verdict

**Publish.** Every probe passes against the installed wheel. All eight dependent
suites pass; nodus-mcp's one recorded flake went green on two serial re-runs.
