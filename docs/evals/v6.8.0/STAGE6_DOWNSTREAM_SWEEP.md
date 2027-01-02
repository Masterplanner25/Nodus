# v6.8.0 — Stage 6 downstream sweep

**Date:** 2027-01-01, after `nodus-lang==6.8.0` reached PyPI and the GitHub release
`v6.8.0` was created.

- `tools.check_downstream_constraints`: **all 8 companions admit 6.8.0.**
- `tools.check_publish_drift`: **all 13 companions match what they published.**

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.8 | 0.1.8 | nothing: no keyword change |
| nodus-run-action | v1.0.35 | **v1.0.36** | README examples pin `version: '6.8.0'` |
| nodus-wiki | `652edae` | **`0a711c1`** | version banners, footer, supported versions and the security note |
