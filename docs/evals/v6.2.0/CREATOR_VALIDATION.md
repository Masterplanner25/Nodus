# v6.2.0 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.2.0-py3-none-any.whl` (196 files) and
`nodus_lang-6.2.0.tar.gz` (555 files). Both were built in a fresh
`git worktree add --detach` of the tag (`v6.2.0` → `a2c820e`, the merge of PR
#1156). Apart from setuptools' generated `PKG-INFO`, `setup.cfg` and
`*.egg-info/`, every file in the sdist is tracked at the tag. `twine check`
passes both.

**Date:** 2026-12-04

6.2.0 is a minor. It carries one security fix (GHSA-6qxw-vwfr-mxqv: import
paths of every form are confined to the project root) and about thirty fixes.
Fourteen of them add a row to `docs/migration/what-can-stop-working.md`, and a
release with a row is a minor. The rows a CI pipeline is most likely to meet are
the exit codes: `nodus run` and `nodus test` fail when a spawned coroutine fails
with nobody waiting on it (#1117, #1119), and every command refuses a positional
argument it does not read (#1077).

## Wheel contents

Checked by listing the wheel, not by reading the build config:

- the containment refusal (`escapes the project root`) is in
  `nodus/runtime/module_loader.py` and `nodus/vm/vm.py`, so the fix is in the
  artifact;
- `version.py` reads `__version__ = "6.2.0"`;
- `nodus/support/staged_flips.json` and `nodus/llms.txt` are present;
- still no `.tl` file, `nodus/main/language.py`, `tiny_vm_lang_functions` or
  `selfhost` path.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run at `a2c820e`, the tagged commit, with nothing else running. **Exit 0: all
eight pass, first run.**

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 376 passed, 2 warnings in 45.01s |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 8.65s |
| nodus-extension | PASS | 126 passed in 19.58s |
| nodus-sdk | PASS | 134 passed, 1 warning in 15.02s |
| nodus-native-memory-engine | PASS | 76 passed in 2.42s |
| nodus-jupyter | PASS | 32 passed in 1.17s |
| nodus-workflow-ai | PASS | 28 passed in 0.33s |
| nodus-a2a-wire | PASS | 188 passed in 14.68s |

nodus-sdk ran 134 with none skipped (6.1.0: 132 passed, 2 skipped).

## Gate 10b — adversarial probes against the wheel

The wheel was installed into `.venv-validation`, upgraded in place with
`--force-reinstall --no-deps`; `pip check` reports no broken requirements. The
probes ran from the session scratchpad, outside the repo, with
`--require-installed`. The header reported the package at
`.venv-validation\Lib\site-packages\nodus`.

**207/207 probes passed. Exit code 0.** Six are new this cycle, written before
the tag:

- an import that escapes the project root is refused in the CLI and in
  `NodusRuntime(project_root=...)`, and a path inside the root still resolves in
  both (the control);
- `nodus run` exits 1 with `spawned coroutine failed` when a spawned coroutine
  fails unwaited, and the same program without the failure exits 0 (#1117);
- `nodus run a.nd stray` is refused by name before the program runs, and
  `nodus run a.nd` runs (#1077);
- a re-thrown error keeps its kind, and `rt.typeof(1.0)` is `"float"` (#1109,
  #1102);
- the README names the 6.2.0 surface;
- no document still calls 6.1.0 the current release.

**Each of the four behaviour probes was run against the published 6.1.0**
(`.venv-postpublish`) before the tag, and each failed on the point it checks:
the CLI loaded the module outside the root, both exit codes were 0, and
`typeof` said `int`. So they can tell the two releases apart.

The run's stderr held the same two lines as the last three releases', from
probes that cause these errors on purpose: a sandbox timeout, and `--compile`
given with `--no-compile`. Neither is a failure.

## Gate 4 — regression tests against the wheel

```
nodus_gate --closed-issues --section 6.2.0 --installed <abs path>/.venv-validation/Scripts/python.exe
```

**33 passed, 0 failed, 0 missing (of 33 referenced issues).**

The relative form `--installed .venv-validation/Scripts/python.exe`, which
`release-sequence.md` shows, failed first with `[WinError 2] The system cannot
find the file specified`. The absolute path ran. A refusal, not a pass, so
nothing was hidden, but the documented command does not work as written.

## Verdict

**Publish.** Every probe passes against the installed wheel, all eight
dependent suites pass on the first run, and every referenced regression test
passes against the wheel.
