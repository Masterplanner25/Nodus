# v6.7.1 — Stage 6 downstream sweep

**Date:** 2027-01-01, after `nodus-lang==6.7.1` reached PyPI and the GitHub release
`v6.7.1` was created.

- `tools.check_downstream_constraints`: **all 8 companions admit 6.7.1.**
- `tools.check_publish_drift`: **all 13 companions match what they published.**
- The 14 companion checkouts are on their default branch, level with their remote, with
  nothing uncommitted.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.8 | 0.1.8 | nothing: no keyword change |
| nodus-run-action | v1.0.34 | **v1.0.35** | README examples pin `version: '6.7.1'` |
| nodus-wiki | `d0a0ed2` | **`652edae`** | version banners and footer |
