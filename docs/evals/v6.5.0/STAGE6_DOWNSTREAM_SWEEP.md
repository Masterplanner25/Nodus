# v6.5.0 — Stage 6 downstream sweep

**Date:** 2026-12-08, after `nodus-lang==6.5.0` reached PyPI and the GitHub
release `v6.5.0` was created.

## Ranges admit 6.5.0

`python -m tools.check_downstream_constraints`: **all 8 companions admit
nodus-lang 6.5.0.** No companion caps nodus-lang.

## Published code matches each checkout

`python -m tools.check_publish_drift`: **all 13 companions match what they
published.** Since 6.4.0, nodus-jupyter published 0.1.1 (its CI, cell imports
through `load_module_from_source`, its own call-depth cap); its checkout is
identical to it.

Gate 10a ran the eight dependent suites: seven green, and nodus-native-memory-engine
green but for the accepted `test_core_version` metadata check (see
`CREATOR_VALIDATION.md`).

## Non-PyPI consumers

`nodus_gate --consumers` flagged two, both because they name the nodus-lang
version. Both were republished, and `tools/consumers.json` is updated in this
commit; the phase now reports **3/3 in step**.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.7 | 0.1.7 | nothing: no keyword or grammar change. It starts `nodus dap`, so its users get #1176 and #1179 by upgrading nodus-lang. Offering `stopOnEntry` in its launch configuration is a follow-up in that repo |
| nodus-run-action | v1.0.31 | **v1.0.32** (`c6e827b`) | README examples pin `version: '6.5.0'` and CHANGELOG gains `[1.0.32]`, through PR #14 (CI green), and CI on `main` green at `c6e827b` before tagging. Tagged `v1.0.32` and moved the floating `v1` to the same commit (`git ls-remote`: both at `c6e827b`); GitHub release created. The action itself is unchanged |
| nodus-wiki | `2615679` | **`fd0d085`** | version banners on Home, Getting-Started, Roadmap, `_Footer` (release link to v6.5.0) and `_Sidebar` (`v6.5`). Security's supported-versions table gains a `v6.5.x (latest)` row; `v6.4.x` says to upgrade for the debugger, with no security change. Debugger: the DAP handshake (`configurationDone`, `stopOnEntry`), and the interactive debugger's first pause coming after imports. Its DAP section had said every launch starts paused at entry |

## Checkouts

All 15 checkouts (the companions, nodus-vscode, nodus-run-action and the wiki)
are on their default branch, level with their remote after a fetch, with no
uncommitted changes. Checked after both republishes.

## Verdict

**Nothing downstream is broken or left behind.** Every range admits 6.5.0, every
companion matches what it published, and the two consumers that name the
version were republished.
