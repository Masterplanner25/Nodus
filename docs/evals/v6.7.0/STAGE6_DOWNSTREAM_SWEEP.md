# v6.7.0 — Stage 6 downstream sweep

**Date:** 2026-12-10, after `nodus-lang==6.7.0` reached PyPI, the GitHub release `v6.7.0`
was created and GHSA-v7q6-mggc-hf2m was published.

- `tools.check_downstream_constraints`: **all 8 companions admit 6.7.0.**
- `tools.check_publish_drift`: **all 13 companions match what they published.**
- The 14 companion checkouts are on their default branch, level with their remote as last
  fetched, with nothing uncommitted.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.8 | 0.1.8 | nothing: no keyword change |
| nodus-run-action | v1.0.33 | **v1.0.34** | README examples pin `version: '6.7.0'` |
| nodus-wiki | `d82b43e` | **`d0a0ed2`** | version banners, and Security's versions table and advisory notes |
