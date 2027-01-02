# v6.9.0 — Stage 5 post-publish evaluation

**Date:** 2027-01-01
**Installed:** `nodus-lang==6.9.0` from PyPI into `.venv-postpublish`, upgraded in place.
PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus init`, then `check` and `run` on a workflow whose step writes a file | `OK`, `{"a": 1, "b": 2}` |
| `nodus workflow runs` | the run is listed |
| `allowed_commands=["git"]`: `subprocess_run` and `subprocess_spawn` of `git`, then of Python | git runs both ways; Python is refused |
| `allowed_hosts=["github.com"]`: `http://github.com`, which redirects within the host | 200 |
| `allowed_hosts=["pypi.python.org"]`: a real redirect to `pypi.org` | refused, naming `pypi.org` |
| a running `nodus serve`, sent a `filename` in the project and one outside it, to `/execute` and `/check` | the first works, the second is refused, and nothing is created outside |
| the fix's 23 tests | passed |

## Findings

None.
