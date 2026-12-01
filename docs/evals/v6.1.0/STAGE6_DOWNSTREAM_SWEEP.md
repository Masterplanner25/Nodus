# v6.1.0 — Stage 6 downstream sweep

**Date:** 2026-11-30, after `nodus-lang==6.1.0` reached PyPI and the GitHub
release `v6.1.0` was created.

Four questions: do published ranges still admit 6.1.0, has any companion drifted
from what it published, are the non-PyPI consumers current, and is work left
behind in any checkout?

## Ranges admit 6.1.0

`python -m tools.check_downstream_constraints`, which resolves each published
range with `packaging`. **All 8 companions admit nodus-lang 6.1.0. Exit 0.**

| companion | published | nodus-lang range |
|---|---|---|
| nodus-a2a-wire | 0.1.0 | `>=4.0.0` |
| nodus-extension | 0.1.2 | `>=4.0.0` |
| nodus-jupyter | 0.1.0 | `>=4.0.0` |
| nodus-mcp | 0.1.6 | `>=4.0.0` |
| nodus-mcp-server | 0.2.1 | `>=5.15.1` |
| nodus-native-memory-engine | 0.1.1 | `>=4.0.0` |
| nodus-sdk | 0.2.0 | `>=4.0.0` |
| nodus-workflow-ai | 0.1.0 | `>=5.8.0` |

## Published code matches each checkout

`python -m tools.check_publish_drift`, which compares file contents from the
published sdist. **All 13 companions match what they published. Exit 0.** No
companion needs a republish for 6.1.0. None depends on calling a gated builtin
on a VM after construction, and Gate 10a ran all eight dependent suites green.

## Non-PyPI consumers

`nodus_gate --consumers` flagged two, both because they pin or name the
nodus-lang version. Both were republished, then `tools/consumers.json` was
updated in this commit. After that: **3/3 in step.**

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.6 | 0.1.6 | nothing: keywords unchanged, so no grammar republish |
| nodus-run-action | v1.0.26 | **v1.0.27** (`fbf7f05`) | README examples pin `version: '6.1.0'`. Tagged `v1.0.27` and moved the floating `v1` to the same commit (checked with `git ls-remote`: `main`, `v1` and `v1.0.27` all at `fbf7f05`); GitHub release created. The action itself is unchanged |
| nodus-wiki | `5e5d1f3` | **`ed2ac9c`** | version banners on Home, Getting-Started, Roadmap and `_Footer` (release link to v6.1.0), and `_Sidebar` to `v6.1`. Security's supported-versions table gains a `v6.1.x (latest)` row, and `v6.0.x` now says to upgrade a `nodus serve`. A note names the fix and links the release |

## Checkouts

All 14 checkouts (the companions, nodus-vscode and nodus-run-action) are on
their default branch with no uncommitted changes, checked with `git status
--porcelain` in each. The wiki was pushed above and is clean.

## Verdict

**Nothing downstream is broken or left behind.** Every range admits 6.1.0,
every companion matches its published code, and the two consumers that name the
version were republished.
