# v6.0.2 — Stage 6 downstream republish sweep

**Date:** 2026-11-29, after the PyPI upload and the GitHub release
(https://github.com/Masterplanner25/Nodus/releases/tag/v6.0.2).

Four questions: do companion ranges admit the new version, has any companion
drifted from what it published, which non-PyPI consumers did the release leave
behind, and is work left uncommitted in any checkout.

## 1. Ranges — `tools/check_downstream_constraints.py`

**All 8 companions admit nodus-lang 6.0.2**, read from published metadata.
No companion caps nodus-lang. The highest floor is nodus-mcp-server's `>=5.15.1`.

## 2. Drift — `tools/check_publish_drift.py`

**All 13 companions match what they published.** 6.0.2 needed no companion
republish.

## 3. Non-PyPI consumers — `nodus_gate --consumers`

Two were stale, both because `nodus_version` moved from 6.0.1 to 6.0.2. Both
are republished, and `tools/consumers.json` is updated in this commit:

| consumer | was | now | what was done |
|---|---|---|---|
| nodus-run-action | v1.0.25 | **v1.0.26** (`5293cf3`) | README examples pin `version: '6.0.2'`. Tagged `v1.0.26`, the floating `v1` moved to the same commit (checked with `git ls-remote`: `main`, `v1` and `v1.0.26` all at `5293cf3`), and the GitHub release created |
| nodus-wiki | `35ae550` | **`5e5d1f3`** | version banners on Home, Getting-Started and Roadmap, and `_Footer` (release link to v6.0.2). Roadmap's "Self-Hosting Compiler" entry now says it is written and records the 2026-11-29 decisions: the Python compiler stays the default and the VM stays in the host. `_Sidebar` (`v6.0`) and Security's `v6.0.x (latest)` row were already right |
| nodus-vscode | 0.1.6 | unchanged | in step; it does not track the nodus-lang version |

After the update, `--consumers` reports **3/3 in step**.

## 4. Work left behind — `git status` per checkout

All 15 checkouts (the 13 companions, nodus-run-action and the wiki) have no
changes, are on their default branch, and have nothing unpushed after a fetch.

## Found during the release

- **Gate 10a, nodus-native-memory-engine:** Windows Application Control now
  refuses the engine's unchanged `_core.pyd`, so 3 of its 76 tests fail on this
  machine with no nodus-lang involved. Recorded in `CREATOR_VALIDATION.md` and as
  `docs/AGENT_EXPERIENCE.md` EXP-015. The user chose to publish with the evidence
  on record. Not a companion defect, and nothing to republish.
- **CI on the release PR:** the first #1052 release probe ran an `@retry`
  program, which needs the `nodus-lang[retry]` extra CI does not install. Fixed
  in the release PR before merge.

## Verdict

**Swept.** No companion was broken or left behind, and both non-PyPI consumers
are republished for 6.0.2.
