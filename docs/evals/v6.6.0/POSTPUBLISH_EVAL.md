# v6.6.0 — Stage 5 post-publish evaluation

**Date:** 2026-12-09
**Installed:** `nodus-lang==6.6.0` from PyPI into `.venv-postpublish`, upgraded in place.
PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus --version`, a hello program, an embedded `run_source` | work |
| a workflow in an imported file | `{"a": 1, "b": 2}`; on 6.5.0 its steps never run |
| a step that spawns a failing coroutine | the next step runs; exit 1 with the failure named |
| release probes, `--require-installed` | 226/226 |

## Findings

**#1194, a regression**, found while updating nodus-sentinel to 6.6.0, after the GitHub
release. A Nodus tool handler called from a workflow step or a coroutine fails with `Task
yielded during graph execution` once its slice reaches 1,000 instructions. It fails
visibly. Fixed forward in 6.6.1; 6.6.0 is listed as superseded, and not yanked.
