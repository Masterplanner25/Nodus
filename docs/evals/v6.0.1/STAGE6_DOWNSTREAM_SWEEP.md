# v6.0.1 — Stage 6 downstream republish sweep

**Date:** 2026-11-28, after the PyPI upload and the GitHub release
(https://github.com/Masterplanner25/Nodus/releases/tag/v6.0.1).

Four questions: do companion ranges admit the new version, has any companion
drifted from what it published, which non-PyPI consumers did the release leave
behind, and is work left uncommitted in any checkout.

## 1. Ranges — `tools/check_downstream_constraints.py`

**All 8 companions admit nodus-lang 6.0.1**, read from published metadata.
No companion caps nodus-lang. The highest floor is nodus-mcp-server's `>=5.15.1`.

## 2. Drift — `tools/check_publish_drift.py`

**All 13 companions match what they published.** Each one's published files
are identical to its checkout. 6.0.1 needed no companion republish.

## 3. Non-PyPI consumers — `nodus_gate --consumers`

Two were stale, both because `nodus_version` moved from 6.0.0 to 6.0.1. Both
are republished, and `tools/consumers.json` is updated in this commit:

| consumer | was | now | what was done |
|---|---|---|---|
| nodus-run-action | v1.0.24 | **v1.0.25** (`7a38484`) | README examples pin `version: '6.0.1'`. Tagged `v1.0.25`, the floating `v1` moved to the same commit (checked with `git ls-remote`), and the GitHub release created |
| nodus-wiki | `fc50f45` | **`35ae550`** | version banners on Home and Getting-Started, Roadmap and `_Footer` (release link to v6.0.1), and the `--staged` paragraph in Workflows-and-Task-Graphs now says the register targets 7.0.0. `_Sidebar` (`v6.0`) and Security's `v6.0.x (latest)` row were already right |
| nodus-vscode | 0.1.6 | unchanged | in step; it does not track the nodus-lang version |

After the update, `--consumers` reports **3/3 in step**.

The wiki's `Changelog.md` stops at v4.1.1. It was not maintained through 5.x,
and the 6.0.0 sweep did not extend it either, so it is left as it is. It
links to the repository CHANGELOG as the full history.

## 4. Work left behind — `git status` per checkout

All 15 checkouts (the 13 companions, nodus-run-action and the wiki) have no
changes, are on their default branch, and have nothing unpushed.
nodus-mcp-server's `Session Handoff Summary.md` is gitignored and local by design.

## Found during the release

- **#1043**, from Stage 5: a workflow refused for its `worker:` is left in the
  store as `running`. It has been present since 6.0.0, and the release notes
  list it as a known issue.

## Verdict

**Swept.** No companion was broken or left behind, and both non-PyPI consumers
are republished for 6.0.1.
