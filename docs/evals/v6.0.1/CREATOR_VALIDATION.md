# v6.0.1 — Gate 10 creator validation (pre-publish)

**Artifacts:** `nodus_lang-6.0.1-py3-none-any.whl` (195 files) and
`nodus_lang-6.0.1.tar.gz`, built from the tagged tree (`v6.0.1` → `09a17ec`, the
merge of PR #1042). The checkout had no tracked or untracked changes. Apart from
setuptools' generated `PKG-INFO`, `setup.cfg` and `*.egg-info/`, every one of the
sdist's 547 files is a tracked file. The tagged tree is byte-identical to the
release branch's `a7cdbe1`, which CI ran on (`git diff a7cdbe1 v6.0.1` is empty).

**Date:** 2026-11-28

6.0.1 is a patch release with three fixes and one register change, all found
during or after the 6.0.0 cycle:

| change | PR | what it does |
|---|---|---|
| #1035 deleted SQLite store | #1037 | the store recreates its schema and warns once that runs were lost; the server sweep records a `sqlite3.Error` and keeps running |
| auto-sweep reports failure | #1040 | the default runner's background sweep warns once (`AutoSweepWarning`) and keeps sweeping, where it used to `except Exception: pass` |
| error prefix | #1041 | `Workflow error at ...`, not `Workflow_error error at ...`; `error["kind"]` is unchanged |
| register target | #1038 | `staged_flips.json` targets 7.0.0, with nothing staged |

Tooling that does not ship in the wheel: Gate 10a gives each dependent suite
empty run state of its own (#1039). The release PR also made both new warnings
safe under `-W error`. Before that, the store's warning raised inside `_connect`
and the sweep's ended its thread.

## Wheel contents

Checked by listing the wheel, not by reading the build config:

- still no `.tl` file, `nodus/main/language.py` or `tiny_vm_lang_functions`;
- `nodus/support/staged_flips.json` and `nodus/llms.txt` present;
- `version.py` reads `__version__ = "6.0.1"`.

## Gate 10a — dependent suites (before upload)

```
PYTHONPATH="src;." python -m tools.check_dependent_suites
```

Run at `09a17ec`, the tagged commit, with nothing else running. **Exit 0, all 8
pass on the first run**:

| companion | verdict | detail |
|---|---|---|
| nodus-mcp | PASS | 376 passed, 2 warnings in 62.13s |
| nodus-mcp-server | PASS | 80 passed, 1 warning in 12.29s |
| nodus-extension | PASS | 126 passed in 20.72s |
| nodus-sdk | PASS | 132 passed, 2 skipped, 1 warning in 16.55s |
| nodus-native-memory-engine | PASS | 76 passed in 1.51s |
| nodus-jupyter | PASS | 32 passed in 1.25s |
| nodus-workflow-ai | PASS | 28 passed in 0.63s |
| nodus-a2a-wire | PASS | 188 passed in 14.77s |

An earlier run, on the release branch while the release commit was being made,
gave the same result. This run on the tag is the one the verdict relies on.

**The 6.0.0 run's gap is closed:** at 6.0.0, nodus-mcp-server failed 6 tests on
215 JSON run records left in its checkout. Its runs are now migrated to SQLite.
Its own tests isolate their run state (nodus-mcp-server PR #16), and this gate
gives each suite a fresh `NODUS_RUN_STATE_ROOT` (#1039). It went from 72 passed
and 6 failed to 80 passed: the 78 from 6.0.0 plus that PR's 2 isolation tests.

## Gate 10b — adversarial probes against the wheel

The wheel was installed into `.venv-validation`, upgraded in place with
`--force-reinstall --no-deps`. `%TEMP%` held **no** JSON run records, so the
#797 refusal had nothing to refuse. The probes ran from `%TEMP%`, outside the
repo, with `--require-installed`. The header reported the package at
`.venv-validation\Lib\site-packages\nodus`, version 6.0.1.

**192/192 probes passed. Exit code 0.** Six are new this cycle, written before
the tag:

- a SQLite store whose file is deleted comes back empty with its schema, warns
  once with "recreated empty", and does not fail under `-W error` (#1035);
- the background sweep warns once naming the error, stays quiet after that, and
  does not raise under `-W error`;
- `format_error_payload` prints `Workflow error at w.nd:1:2: m`, a `type` error
  still prints `Type error: m`, and an unhonoured `worker:` still has `kind`
  `workflow_error`;
- the packaged register targets 7.0.0 and has nothing staged;
- the README names the 6.0.1 surface;
- no document still calls 6.0.0 the current release.

The run's stderr held two lines from probes that cause these errors on purpose:
one probe hits a sandbox timeout, and another passes `--compile` with
`--no-compile`. Neither is a failure. Unlike the 6.0.0 run, no sweeper
traceback appeared: the probe now closes its services, and the store survives
its file being deleted.

## Verdict

**Ready to publish.** Every dependent suite passes on the first run, and every
probe passes against the installed wheel. Nothing new was found.
