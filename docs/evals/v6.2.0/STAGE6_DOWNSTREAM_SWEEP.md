# v6.2.0 — Stage 6 downstream sweep

**Date:** 2026-12-04, after `nodus-lang==6.2.0` reached PyPI and the GitHub
release `v6.2.0` was created.

Four questions: do published ranges still admit 6.2.0, has any companion drifted
from what it published, are the non-PyPI consumers current, and is work left
behind in any checkout?

## Ranges admit 6.2.0

`python -m tools.check_downstream_constraints`, which resolves each published
range with `packaging`. **All 8 companions admit nodus-lang 6.2.0. Exit 0.**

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
companion needs a republish for 6.2.0, and Gate 10a ran all eight dependent
suites green on the first run.

**The behaviour changes a companion could meet were checked against that run,
not assumed.** The exit-code changes (#1117, #1119, #1077) reach a companion
only through the CLI, and the import refusal only through an import that leaves
the project root; none of the eight suites failed on either. nodus-a2a's
documentation was corrected separately (nodus-a2a#4, merged 2026-12-04); that
was docs only, so there is nothing to republish.

## Non-PyPI consumers

`nodus_gate --consumers` flagged two, both because they pin or name the
nodus-lang version. Both were republished, then `tools/consumers.json` was
updated in this commit. After that: **3/3 in step.**

| consumer | was | now | what changed |
|---|---|---|---|
| nodus-vscode | 0.1.6 | 0.1.6 | nothing: keywords unchanged, so no grammar republish |
| nodus-run-action | v1.0.27 | **v1.0.28** (`6fb2eb6`) | README examples pin `version: '6.2.0'`. Tagged `v1.0.28` and moved the floating `v1` to the same commit (checked with `git ls-remote`: `v1` and `v1.0.28` both at `6fb2eb6`); GitHub release created. The action itself is unchanged |
| nodus-wiki | `ed2ac9c` | **`0bfe56e`** | version banners on Home, Getting-Started, Roadmap and `_Footer` (release link to v6.2.0), and `_Sidebar` to `v6.2`. Security's supported-versions table gains a `v6.2.x (latest)` row; `v6.1.x` and `v6.0.x` say to upgrade to 6.2.0, and a note names the import-confinement fix and its advisory. The two agent-skill pages state a minimum (`v5.0.0+`), not a current version, so they did not move. `Embedding-API.md` was checked against the constructor: all 28 parameters are named |

## Checkouts

All 15 checkouts (the companions, nodus-vscode, nodus-run-action and the wiki)
are on their default branch, level with their remote after a fetch, with no
uncommitted changes. Checked after both republishes.

## Verdict

**Nothing downstream is broken or left behind.** Every range admits 6.2.0,
every companion matches its published code, and the two consumers that name the
version were republished.
