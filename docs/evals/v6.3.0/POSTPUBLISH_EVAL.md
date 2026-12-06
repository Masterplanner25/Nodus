# v6.3.0 — Stage 5 post-publish evaluation

**Date:** 2026-12-05
**Installed:** `nodus-lang==6.3.0` from PyPI into `.venv-postpublish`, upgraded in
place (`pip install --upgrade --no-cache-dir`). The first attempt found the
version not yet on the index, the second installed it. `nodus` resolves to
`.venv-postpublish\Lib\site-packages\nodus`.

PyPI lists both files, `nodus_lang-6.3.0-py3-none-any.whl` and
`nodus_lang-6.3.0.tar.gz`, and the project page's **Recent:** paragraph is the
6.3.0 one ("6.3.0 is a security release ...").

## As a new user

From an empty directory outside the repo:

```
$ python -m nodus --version
Nodus 6.3.0
$ python -m nodus run hello.nd
hello 6.3.0
```

Embedded, a default `NodusRuntime()`:

| check | result |
|---|---|
| `print(1 + 2)` | `3.0` |
| `env_has("PATH")` called directly | refused, kind `sandbox` |
| the same call passed to `tool_call("nodus_execute", ...)` | refused inside; did not read the environment |
| a host-registered tool through `tool_invoke` under `extensions=[]` | refused, kind `sandbox`; the handler was not called |

## The release's claims, against the published package

- `tests/eval/release_claims_probe.py --require-installed`: **212/212 passed**.
- `tests/test_derived_execution_authority.py` (copied outside the repo, `sys.path`
  insert removed, the CLI case on `python -m nodus`), under `unittest` since this
  venv has no pytest: **20/20 OK**.

## Findings

None. The published package matches the validated wheel on every check above.
