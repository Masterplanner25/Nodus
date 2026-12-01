# v6.1.0 — Stage 5 post-publish eval

**Package:** `nodus-lang==6.1.0` from PyPI (https://pypi.org/project/nodus-lang/6.1.0/),
installed into `.venv-postpublish` and upgraded in place from 6.0.2. The first
`pip install` after the upload resolved it.

**Date:** 2026-11-30. Everything below ran with `python -I`, from a fresh
directory under `%TEMP%`, outside the repo. `PYTHONPATH` and every `NODUS_*`
variable were unset. The package resolved to
`C:\dev\Coding Language\.venv-postpublish\Lib\site-packages\nodus`.

The question this stage answers: does the published package work as a new user
expects, and does the one 6.1.0 change behave as the changelog says? That change
is a security fix for `nodus serve`, so it was checked the way an operator would
meet it: against a live server started with `python -m nodus serve`, over HTTP.

## As a new user (the README's Quick Start)

| step | result |
|---|---|
| `nodus --version` | `Nodus 6.1.0` |
| `nodus init` then `nodus run` | `hello from nodus`, exit 0 |
| `nodus run hello.nd` | `hello` |
| `nodus check hello.nd` | `hello.nd: OK`, exit 0 |

## The 6.1.0 change, against a live `nodus serve`

A default server (`nodus serve --port N`, no `--allow-*` flag), `POST /execute`:

| program | result |
|---|---|
| control, `print("ran")` | `ok: true`, `ran` |
| `subprocess_run([...])` called directly | `ok: false`, `kind: sandbox`, *"Blocked: subprocess execution is not granted; ..."* |
| `http_get(...)` called directly | `ok: false`, `kind: sandbox`, *"Blocked: network access is not granted; ..."* |
| `env_get("PATH")` called directly | `ok: false`, `kind: sandbox`, *"Blocked: environment variable access is not granted; ..."* |
| `import "std:subprocess"`, `sp.run(...)` | `ok: false`, `kind: sandbox` (as in 5.10.0 onward) |
| `import "std:env"`, `e.get(...)` | `ok: false`, `kind: sandbox` (as in 5.10.0 onward) |

On 6.0.2 the three direct calls ran. The same programs against a server started
with the matching grant:

| server | program | result |
|---|---|---|
| `--allow-subprocess` | `subprocess_run([...])` | `ok: true`, `exit=0` |
| `--allow-network` | `http_get("http://127.0.0.1:9/")` | `ok: true`, `done` (the connection refusal is a value, not a sandbox error) |
| `--allow-env` | `env_get("PATH") != nil` | `ok: true`, `path=true` |

### The other half, and what did not change

| check | result |
|---|---|
| `NodusRuntime()` running `env_get("PATH")` | `ok: false`, `kind: sandbox` (unchanged) |
| the child VM a resume diverts to, under a bare `NodusRuntime()` | `env_get` is the refusing stub (on 6.0.2 it was the real builtin) |
| `nodus run` of a file calling `env_get` and `subprocess_run` directly | `path=true`, `exit=0`, exit 0. The CLI is permissive by decision, and still is |

## Finding

**F1: a server's refusal names the embedding API, not the server's flag.** Every
denial above reads *"pass allow_subprocess=True to NodusRuntime to allow it"*.
An operator of `nodus serve` grants it with `--allow-subprocess`, which the
message does not mention. The wording is older than this release (it is
`_denied_reason` in `nodus/builtins/registry.py`, shared by every context), and
the flag name in it is the denial contract embedders match on, so the fix would
add the CLI form rather than replace the sentence. Not a defect in 6.1.0; to be
filed.

## Verdict

**The published 6.1.0 does what its changelog says.** The direct-call bypass is
closed on a live server, each grant still works, embedded confinement is
unchanged and now reaches the resume child, and `nodus run` is untouched.
