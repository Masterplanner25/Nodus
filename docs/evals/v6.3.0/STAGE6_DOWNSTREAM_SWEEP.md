# v6.3.0 — Stage 6 downstream sweep

**Date:** 2026-12-05, after `nodus-lang==6.3.0` reached PyPI, the GitHub release
`v6.3.0` was created, and both advisories (GHSA-q4rf-c4xg-8hf5,
GHSA-23q4-82vg-4x2v) were published with 6.3.0 as the patched version.

## Ranges admit 6.3.0

`python -m tools.check_downstream_constraints`: **all 8 companions admit
nodus-lang 6.3.0.** No companion caps nodus-lang; the floors are unchanged from
6.2.0 except that nodus-sdk (0.3.0), nodus-workflow-ai (0.2.0) and
nodus-a2a-wire (0.2.0) published new versions today, each with a floor 6.3.0
satisfies.

## Published code matches each checkout

`python -m tools.check_publish_drift` reported **two companions as drifting**,
nodus-sdk (7 files) and nodus-workflow-ai (`validation.py`). **Neither is real.**
Both published today; their published sdists have CRLF line endings, the
checkouts LF, and every listed file is identical once `\r` is removed (checked
file by file against the downloaded sdists). `git diff v0.3.0 origin/main --
nodus_sdk` and the same for workflow-ai's `v0.2.0` show no source change. The
tool compares bytes and does not normalise line endings, so a package built on
this Windows host shows as drifting against its own checkout. That is a tooling
gap, recorded here, not fixed in this cycle.

Gate 10a ran all eight dependent suites green on the first run. The change most
likely to reach a companion is `nodus_execute` now running under its caller's
authority: nodus-workflow-ai calls `tool_call`, and nodus-sdk wraps
`NodusRuntime`; both suites passed.

## Non-PyPI consumers

`nodus_gate --consumers` flagged two, both because they name the nodus-lang
version. Both were republished, and `tools/consumers.json` is updated in this
commit.

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.6 | 0.1.6 | nothing: no keyword or grammar change |
| nodus-run-action | v1.0.28 | **v1.0.29** (`514e190`) | README examples pin `version: '6.3.0'`, through PR #6 (all 7 checks green), and CI on `main` green before tagging, per the rule recorded after `main` sat red from 11-22 to 12-05. Tagged `v1.0.29`, moved the floating `v1` to the same commit (`git ls-remote`: both at `514e190`), GitHub release created. The action itself is unchanged |
| nodus-wiki | `0bfe56e` | **`b331e7c`** | version banners on Home, Getting-Started, Roadmap, `_Footer` (release link to v6.3.0) and `_Sidebar` (`v6.3`). Security's supported-versions table gains a `v6.3.x (latest)` row, the older rows say to upgrade to 6.3.0, and a note names both advisories with the `DenyList("tool.invoke")` workaround. Embedding-API's `extensions` row said "Extension names to load"; it now names the five surfaces and what 6.3.0 changed |

## Checkouts

All 15 checkouts (the companions, nodus-vscode, nodus-run-action and the wiki)
are on their default branch, level with their remote after a fetch, with no
uncommitted changes. Checked after both republishes.

## Verdict

**Nothing downstream is broken or left behind.** Every range admits 6.3.0, the
reported drift is line endings only, and the two consumers that name the version
were republished.
