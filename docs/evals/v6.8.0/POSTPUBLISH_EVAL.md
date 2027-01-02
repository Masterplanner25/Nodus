# v6.8.0 — Stage 5 post-publish evaluation

**Date:** 2027-01-01
**Installed:** `nodus-lang==6.8.0` from PyPI into `.venv-postpublish`, upgraded in place.
PyPI serves the wheel Gate 10 validated (same SHA-256).

| check | result |
|---|---|
| `nodus init`, then `check` and `run` on a workflow whose step writes a file | `OK`, `{"a": 1, "b": 2}` |
| `nodus workflow runs`, `nodus cache clear`, `nodus memory-get --help` | the run is listed, two entries cleared, `--session` shown |
| forge a bytecode cache entry, then `nodus run` an unchanged script | the write is refused; no host command ran |
| forge a waiting run's record, then resume it | the write is refused; nothing ran outside the sandbox |
| the security fix's 23 tests | passed |

## Findings

None.

**Cost, as documented:** the check adds about 2 ms to each guest file write on the Windows
machine it was measured on.
