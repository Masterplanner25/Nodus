# v6.0.2 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.0.2-py3-none-any.whl` (195 files) and
`nodus_lang-6.0.2.tar.gz`, built from the tagged tree (`v6.0.2` → `7890998`, the
merge of PR #1059). The checkout had no tracked changes. Apart from setuptools'
generated `PKG-INFO`, `setup.cfg` and `*.egg-info/`, every one of the sdist's 541
files is tracked at the tag.

**Date:** 2026-11-29

6.0.2 is a patch release: three fixes and one performance change, all found
after 6.0.1.

| change | PR | what it does |
|---|---|---|
| #1052 `fmt` deleted annotations | #1053 | `nodus fmt` keeps `@exactly_once` and `@retry`, in order, with their arguments. Since 4.0.1 it deleted them, and the formatted program lost the guarantee |
| #1048 `fmt` dropped flow parameters | #1049 | `workflow build(mode, label) {` and `goal` headers keep their parameters. Since 5.6.0 they were dropped |
| #1043 a raising workflow left `running` | #1045 | any raise out of the graph records the run `failed` with the error. `sweep(rebuild_effects=...)` checks the mode even with nothing to resume |
| #1050 dynamic functions in module calls | #1057 | a dynamic function runs compiled in `run_closure`'s temporary coroutine. A suspension there still gives the interpreter's error |

Not in the wheel: the self-hosted compiler in `examples/selfhost/` (#173, closed
2026-11-29). The wheel listing has no `selfhost` path.

## Wheel contents

Checked by listing the wheel, not by reading the build config:

- still no `.tl` file, `nodus/main/language.py` or `tiny_vm_lang_functions`;
- `nodus/support/staged_flips.json` and `nodus/llms.txt` present;
- `version.py` reads `__version__ = "6.0.2"`.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run at `7890998`, the tagged commit, with nothing else running and 1.1 GB free.
**Exit 1: 7 of 8 pass.**

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 376 passed, 2 warnings in 48.17s |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 9.19s |
| nodus-extension | PASS | 126 passed in 20.49s |
| nodus-sdk | PASS | 132 passed, 2 skipped, 1 warning in 16.69s |
| nodus-native-memory-engine | **FAIL** | 3 failed, 73 passed in 3.58s |
| nodus-jupyter | PASS | 32 passed in 1.27s |
| nodus-workflow-ai | PASS | 28 passed in 0.37s |
| nodus-a2a-wire | PASS | 188 passed in 14.72s |

**The failure is the machine's, not nodus-lang's.** The three failures are
`tests/test_invariants.py::TestNativeExtensionLoaded` (`test_is_native_true`,
`test_core_module_importable`, `test_core_version`). Each checks only that the
engine's Rust extension loads, and Windows Application Control refused it:

```
ImportError: DLL load failed while importing _core: An Application Control policy has blocked this file.
```

- The same import fails from the engine checkout with
  `python -I -c "import nodus_native_memory_engine._core"`, which loads no
  nodus-lang.
- `_core.cp311-win_amd64.pyd` dates from June. At 6.0.1's Gate 10a, on
  2026-11-28, the same file loaded and the suite passed with 76 tests. The policy
  changed, not the file.
- The 73 tests that use nodus-lang, through the pure-Python fallback, passed.
- The engine repo has no CI, so no run elsewhere was available.

The gate's verdict is exit 1, and it is not overridden here. **The user chose to
proceed with this evidence on record.** Recorded as `docs/AGENT_EXPERIENCE.md`
EXP-015. Allowing the file in Windows Security, or a build the policy accepts,
should return the suite to 76 passed.

## Gate 10b — adversarial probes against the wheel

The wheel was installed into `.venv-validation`, upgraded in place with
`--force-reinstall --no-deps`. `%TEMP%` held **no** JSON run records under
`.nodus/workflow_framework`, so the #797 refusal had nothing to refuse. The
probes ran from `%TEMP%`, outside the repo, with `--require-installed`. The
header reported the package at `.venv-validation\Lib\site-packages\nodus`,
version 6.0.2.

**198/198 probes passed. Exit code 0.** Six are new this cycle, written before
the tag:

- `nodus fmt` keeps stacked `@retry(...)` and `@exactly_once` in order and is
  stable, and a formatted `@exactly_once` program still runs its body once
  (#1052);
- `nodus fmt` keeps a workflow's typed parameters and a goal's, and the formatted
  workflow runs with its arguments (#1048);
- a workflow refused for an unhonoured `worker:` is stored `failed`, with the
  worker named (#1043);
- `dynamic_may_run` allows outside any coroutine and in a temporary one but not in
  one the scheduler runs, and a `sleep` under a module call still gives "Task
  yielded during graph execution" (#1050);
- the README names the 6.0.2 surface;
- no document still calls 6.0.1 the current release.

**Found by CI on the release PR, and fixed there:** the first version of the
#1052 probe ran an `@retry` program, and CI's probes job has no
`nodus-lang[retry]` extra. It now checks `@retry` by formatting only and runs an
`@exactly_once` program. Checked with `nodus_retry` blocked from import.

The run's stderr held the same two lines as 6.0.1's, from probes that cause these
errors on purpose: a sandbox timeout, and `--compile` given with `--no-compile`.
Neither is a failure.

## Verdict

**Publish on the user's decision.** Every probe passes against the installed
wheel, and 7 of 8 dependent suites pass. The eighth fails only on its native
extension, which this machine's policy blocks with no nodus-lang loaded.
