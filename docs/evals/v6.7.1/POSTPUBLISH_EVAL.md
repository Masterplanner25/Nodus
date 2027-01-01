# v6.7.1 — Stage 5 post-publish evaluation

**Date:** 2027-01-01
**Installed:** `nodus-lang==6.7.1` from PyPI into `.venv-postpublish`, upgraded in place.
PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus init`, then `nodus check` and `nodus run` on a workflow using four modules | `OK`, `{"a": 5, "b": 17}` |
| 36 `nodus run` processes, 12 at a time, each round with no cache | 0 failed |
| a program with no workflow, with a plain file where `.nodus/` goes | runs |
| the same, with a workflow | fails at `run_workflow`, `[WinError 183]`, both tries |
| the same, with `NODUS_RUN_STATE_ROOT` set | runs |
| release probes, `--require-installed` | 241/241 |

## Findings

**The README and changelog in the package say too much.** They say a project whose
`.nodus/` cannot be written runs. That holds for the cache, which is what #1205 fixed. A
workflow still has to save its run state there. Nothing got worse, so the release stands.
The GitHub release notes, `README.md` and `CHANGELOG.md` are corrected; the PyPI page for
6.7.1 keeps the old sentence.
