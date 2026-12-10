# v6.6.1 — Stage 6 downstream sweep

**Date:** 2026-12-09, after `nodus-lang==6.6.1` reached PyPI and the GitHub release
`v6.6.1` was created. It covers 6.6.0 as well.

- `tools.check_downstream_constraints`: **all 8 companions admit 6.6.1.**
- `tools.check_publish_drift`: **all 13 companions match what they published.**
- `nodus_gate --consumers`: **3/3 in step**, with `tools/consumers.json` updated in this
  commit.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.8 | 0.1.8 | nothing: no keyword or grammar change |
| nodus-run-action | v1.0.32 | **v1.0.33** (`c1ed3b3`) | README examples pin `version: '6.6.1'`. CI on `main` green before tagging; `v1.0.33` and the floating `v1` both at `c1ed3b3` |
| nodus-wiki | `fd0d085` | **`d82b43e`** | version banners, and Security's supported-versions table |

**nodus-sentinel**, an example project and not a companion, now needs 6.6.1 and dropped its
workarounds for #1190 and #1191.

All 15 checkouts are on their default branch, level with their remote, with nothing
uncommitted.
