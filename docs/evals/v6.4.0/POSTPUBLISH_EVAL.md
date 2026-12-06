# v6.4.0 — Stage 5 post-publish evaluation

**Date:** 2026-12-06
**Installed:** `nodus-lang==6.4.0` from PyPI into `.venv-postpublish`, upgraded in
place (`pip install --upgrade --no-cache-dir`). The first attempt found the
version not yet on the index, the second installed it. `nodus` resolves to
`.venv-postpublish\Lib\site-packages\nodus`.

PyPI lists both files, `nodus_lang-6.4.0-py3-none-any.whl` and
`nodus_lang-6.4.0.tar.gz`, and the project page's **Recent:** paragraph is the
6.4.0 one ("6.4.0 fixes the boundary between Nodus code and its host").

## As a new user

From an empty directory outside the repo:

```
$ python -m nodus --version
Nodus 6.4.0
$ python -m nodus run hello.nd
hello 6.4.0
```

Embedded:

| check | result |
|---|---|
| `print(1 + 2)` | `3.0` |
| `syscall("sys.v1.memory.get", {key: "s5"})` after a record-payload `put` | `v` |
| `syscall("sys.v1.memory.get", nil)` | error envelope, `Syscall payload must be a map or record, got nil` |
| a host tool with an `"integer"` schema, `tool_invoke(..., {x: 21})` | `record {"v": 42}`; the handler received an `int` |
| a host tool under `extensions=[]`: `tool_has`, `tool_list`, `tool_lookup` | `false`, `[]`, `Tool 'app.secret' is not registered` |
| the same tool in a default runtime | listed and described; no `handler` field |
| `tool_invoke` of it under `extensions=[]` | refused, kind `sandbox`, naming `extensions=["tool"]` |

## The release's claims, against the published package

- `tests/eval/release_claims_probe.py --require-installed`: **217/217 passed**.
- `tests/closed_issues/issue_1160.py`, `issue_1164.py` and `issue_1167.py`
  (copied outside the repo with the `sys.path` insert removed), under `unittest`
  since this venv has no pytest: **27 tests, OK**.

## Findings

None. The published package matches the validated wheel on every check above.
