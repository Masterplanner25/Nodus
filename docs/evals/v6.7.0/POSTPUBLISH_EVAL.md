# v6.7.0 — Stage 5 post-publish evaluation

**Date:** 2026-12-10
**Installed:** `nodus-lang==6.7.0` from PyPI into `.venv-postpublish`, upgraded in place.
PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus check` and `nodus run` on a workflow that sleeps, with a variable starting as `nil` | `OK`, `hi there` |
| `nodus serve`: `GET /memory?key=k` without naming the session that stored it | `null` |
| the same with `&session=<id>` | `"v"` |
| `nodus serve`: a step that sleeps | `{"a": 1}`; on 6.6.1, `Task yielded during graph execution` |
| `nodus serve`: six programs at once | each reply held its own output |
| release probes, `--require-installed` | 236/236 |

## Findings

None.
