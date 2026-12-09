# v6.5.0 — Stage 5 post-publish evaluation

**Date:** 2026-12-08
**Installed:** `nodus-lang==6.5.0` from PyPI into `.venv-postpublish`, upgraded in
place (`pip install --upgrade --no-cache-dir`). The first attempt found the
version not yet on the index, the second installed it. `nodus` resolves to
`.venv-postpublish\Lib\site-packages\nodus`.

PyPI serves the wheel that Gate 10 validated: a fresh download's SHA-256 is
`26f6aecfcd4f13156b8943b00bea813ae0e2e587b672341cb9c3c8f6ec2215c1`, the same as
the file built from the tag.

## As a new user

From an empty directory outside the repo:

```
$ python -m nodus --version
Nodus 6.5.0
$ python -m nodus run hello.nd
hello 3.0
```

Embedded, `NodusRuntime().run_source("print(1 + 2)")`: `ok`, `3.0`.

**The debugger, as VS Code drives it.** A real `python -m nodus dap` process from
the published package, spoken to over stdio:

| program and requests | result |
|---|---|
| `import "std:strings" as s` / `print(s.upper("abc"))`; `launch`, `setBreakpoints` line 2, `configurationDone`, `continue` | stops at the line-2 breakpoint, prints `ABC`, terminates. On 6.4.0: `Undefined variable: s` |
| `let total = 1 + 2` / `print(...)`; `launch` with no `stopOnEntry`, `setBreakpoints` line 2, `configurationDone` | the first stop is `breakpoint` on line 2, with no `entry` stop; `continue` prints `total is 3.0`. On 6.4.0 the first stop was `entry` on line 1 |

## The release's claims, against the published package

- `tests/eval/release_claims_probe.py --require-installed`: **222/222 passed**,
  the header naming `.venv-postpublish\Lib\site-packages\nodus` at 6.5.0.

## Findings

None. The published package matches the validated wheel on every check above.
