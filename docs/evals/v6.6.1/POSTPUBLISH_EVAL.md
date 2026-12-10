# v6.6.1 — Stage 5 post-publish evaluation

**Date:** 2026-12-09
**Installed:** `nodus-lang==6.6.1` from PyPI into `.venv-postpublish`, upgraded in place.
The second attempt found it. PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus --version`, a hello program, an embedded `run_source` | work |
| a workflow in an imported file | `{"a": 1, "b": 2}` |
| a tool that loops 3,000 times, from a step | `{"a": 3000}`; on 6.6.0, `Task yielded during graph execution` |
| the same tool from a spawned coroutine | `3000` |
| release probes, `--require-installed` | 229/229 |

## Findings

None.
