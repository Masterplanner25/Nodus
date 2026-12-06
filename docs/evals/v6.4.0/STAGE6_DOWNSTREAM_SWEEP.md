# v6.4.0 — Stage 6 downstream sweep

**Date:** 2026-12-06, after `nodus-lang==6.4.0` reached PyPI and the GitHub
release `v6.4.0` was created.

## Ranges admit 6.4.0

`python -m tools.check_downstream_constraints`: **all 8 companions admit
nodus-lang 6.4.0.** No companion caps nodus-lang, and no companion published
since 6.3.0.

## Published code matches each checkout

`python -m tools.check_publish_drift`: **all 13 companions match what they
published.** At 6.3.0 it reported nodus-sdk and nodus-workflow-ai as drifting on
line endings alone; PR #1165 normalises CRLF, and both now read identical to
their published versions. That is the fix working, not a change in either
package.

Gate 10a ran all eight dependent suites green on the first run.

## Non-PyPI consumers

`nodus_gate --consumers` flagged two, both because they name the nodus-lang
version. Both were republished, and `tools/consumers.json` is updated in this
commit.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.6 | 0.1.6 | nothing: no keyword or grammar change |
| nodus-run-action | v1.0.29 | **v1.0.30** (`2fc1e93`) | README examples pin `version: '6.4.0'`, through PR #7 (CI green), and CI on `main` green at `2fc1e93` before tagging. Tagged `v1.0.30` and moved the floating `v1` to the same commit (`git ls-remote`: both at `2fc1e93`); GitHub release created. The action itself is unchanged |
| nodus-wiki | `b331e7c` | **`2615679`** | version banners on Home, Getting-Started, Roadmap, `_Footer` (release link to v6.4.0) and `_Sidebar` (`v6.4`). Security's supported-versions table gains a `v6.4.x (latest)` row, `v6.3.x` says to upgrade if a guest must not read the host's tools, and a note describes #1164. Embedding-API's `extensions` row says what 6.4.0 adds |

## Checkouts

All 15 checkouts (the companions, nodus-vscode, nodus-run-action and the wiki)
are on their default branch, level with their remote after a fetch, with no
uncommitted changes. Checked after both republishes.

## Verdict

**Nothing downstream is broken or left behind.** Every range admits 6.4.0, every
companion matches what it published, and the two consumers that name the
version were republished.
