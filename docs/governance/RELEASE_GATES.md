# Release Gates

**Last reviewed:** 2026-12-03, against 6.1.0
**Status:** Governing document
**Maintainer:** Shawn Knight (Masterplanner25)

This document lists every gate that must pass before a Nodus release is declared
ready, and defines each gate's standard. **The order the gates run in is not here:**
it is `.claude/commands/release-sequence.md`, which is the authority for the release
sequence (`RELEASE_CHECKLIST.md` is now only a pointer to it). In particular, the
GitHub release is created only after the PyPI upload succeeds.

---

## Gate 1: Test suite

**Command:**
```powershell
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/ -q
```

**Passing criteria:**
- All tests pass (0 failures, 0 errors), under both `pytest` and
  `python -m unittest discover -s tests` — CI runs both, and they are not
  interchangeable (root `CLAUDE.md`, "Test suite")
- Coverage ≥ 70% (gate: `--cov-fail-under=70`; raised from 60% on 2026-05-31). CI's
  coverage step (`.github/workflows/ci.yml`) is the authority for the exact command;
  as of 6.1.0 it deselects only
  `tests/test_task_graph.py::TaskGraphTests::test_worker_death_detection`. The
  scheduler-fairness flake this section used to name was fixed by #631 (closed).

**Exemptions:** None. The coverage gate cannot be lowered without a TECH_DEBT.md entry
documenting the reason and a plan to recover.

---

## Gate 2: Ruff lint and mypy

**Command:**
```powershell
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m ruff check .
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m mypy src/nodus/ --ignore-missing-imports --no-error-summary
```

These are CI's invocations (`.github/workflows/ci.yml`, which pins the ruff version).
Locally, add `--no-site-packages` to mypy: without it mypy silences errors in
`src/nodus_lang_workflow/` that CI reports (root `CLAUDE.md`, "Lint gate").

**Passing criteria:**
- Zero ruff violations, tree-wide. The tree is clean (re-checked 2026-12-03 with
  ruff 0.15.14: `All checks passed!`), so any violation is new. The list of
  pre-existing violations this gate used to exempt was fixed long ago, and
  scoping the check to changed files now only hides regressions.
- mypy clean. Both block merges in CI; ruff passing is not evidence mypy will.

**Exemptions:** None.

---

## Gate 3: Doc-vs-code gate (nodus_gate)

**Command:**
```powershell
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --all
```

**Passing criteria:** every phase passes. What each phase checks, and why, is in
`tools/CLAUDE.md`; the phases are those `tools/nodus_gate/cli.py` accepts (`--static`,
`--runtime`, `--closed-issues`, `--contracts`, `--consumers`, `--shapes`, `--opcodes`,
`--versions`, `--invariants`, `--flips`, `--open-claims`). The ones with release-specific
handling:

- `--static`: every documented symbol exists in the codebase
- `--runtime`: all doc code blocks run without failure (0 failures; allowlist covers
  intentionally non-runnable blocks)
- `--closed-issues`: all closed-issue regression tests pass
- `--opcodes`: the VM dispatch table matches `BYTECODE_REFERENCE.md` §3, its appendix
  table, and the `FREEZE_PROPOSAL.md` stability tables exactly, and the opcode counts
  and `BYTECODE_VERSION` claimed in those docs match the live values
- `--versions`: `version.py` and `pyproject.toml` agree, and every claim declared in
  `tools/version_claims.json` still quotes the current value. **Re-run this after the
  version bump** — see Gate 3d, because running it before the bump proves nothing

**Exemptions:** New failing blocks must either be fixed before release OR added to
`.nodusgate-allow` with a comment explaining why they are intentionally non-runnable.
No silent additions to the allowlist.

---

## Gate 3b: Editor grammar keeps up with the language

**Standard (established after #357):**

A release that adds or removes a language keyword must update the VS Code
grammar in the `nodus-vscode` repository and republish the extension.

`match`, `break` and `continue` shipped in v4.1.0 and were not highlighted for
two releases, because contextual keywords live in the parser rather than the
lexer's reserved set and nothing listed them where a tool could read them.

**Check:**

```powershell
PYTHONPATH="C:/dev/Coding Language/src" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m pytest tests/test_keyword_coverage.py -q
```

`nodus.frontend.lexer.ALL_KEYWORDS` is the source of truth. The grammar check
needs the `nodus-vscode` checkout and **skips without it**, so it does not run in
this repository's CI — run it locally before a release that touched syntax.

**That skip is the hole, and Gate 3c closes it.** `when` shipped in the step-guard
work with the grammar unupdated, precisely because the only check that would have
caught it cannot run where merges are gated.

---

## Gate 3d: Version claims still quote the current version

**Standard (established after three consecutive releases shipped a stale one):**

`src/nodus/support/version.py` and `pyproject.toml` are the authority. Every sentence
that quotes them is a copy, and copies rot. CLAUDE.md's SemVer paragraph read 5.0.1
through the whole of 5.0.2; `ECOSYSTEM_READINESS_ASSESSMENT.md` sat at v4.1.1 for four
releases and was *still* wrong at the 5.1.0 cut. The response each time was a longer
list of places to check by hand, and hand-checking is what failed.

```powershell
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --versions
```

**Run it twice.** Once as part of `--all` at Gate 3, and again **after the version
bump**. The first run compares prose against the version it already matches and passes
by construction; only the second can tell you which sentences still quote the version
you just left. This is the same trap as the `--closed-issues` re-run in Gate 4 — a
phase that reports a pass because there was nothing left for it to check.

Claims are declared in `tools/version_claims.json`, not grepped, because *"X is
current"* goes stale and *"as of X"* does not, and no pattern over version tokens can
tell them apart. A second, advisory sweep reports claim-shaped lines that are **not**
registered, so a new one cannot hide — on its first run it found a fourth nodus-lang
claim in `ECOSYSTEM_READINESS_ASSESSMENT.md` that CLAUDE.md's hand-maintained list of
three had missed.

**Failing behaviour:** a stale claim or an unlocatable pattern fails the gate. Unlike a
stale consumer, which needs an external republish, the fix is one line in this repo.
An unregistered line is advisory only.

---

## Gate 3c: Non-PyPI consumers are in step

**Standard (established after the `when` keyword shipped unhighlighted):**

Stage 6's downstream sweep detects drift by hashing published sdists and wheels
against local source. Anything **not on PyPI is invisible to it**. `tools/consumers.json`
is the list of what is: as of 6.1.0, `nodus-vscode` (a Marketplace VSIX),
`nodus-run-action` (a GitHub Action) and the GitHub wiki. Each has shipped stale with
nothing to notice.

**Check:**

```powershell
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --consumers
```

Unlike Gate 3b this reads **no sibling checkout and makes no network call**, so it
runs everywhere including CI. Each consumer records, in `tools/consumers.json`, the
fingerprint of whatever it must stay in step with — measured in *this* repo at the
moment it was last published. When the live value moves, the consumer is stale:

```
  [--] nodus-vscode (0.1.2) — NEEDS REPUBLISH
       keywords moved: 8670d9baf85b0313 -> 602761bf77ebb21e
```

**Advisory by default** — it prints and exits 0. `--strict` makes a stale consumer
fail the run. A stale consumer is a release obligation, not a broken tree, and
flagging it weeks early is worth more than blocking an unrelated merge. A manifest
that cannot be read is always a failure: a check is not allowed to pass by being
unable to run.

**Clearing a flag:** republish the consumer, then update its `fingerprint` and
`published` in `tools/consumers.json` **in the same commit** — the manifest is the
record of what was published, so letting it drift from reality defeats the gate.

**Adding a consumer:** add an entry naming what it `tracks`, run the gate, and
paste the value it reports. A `tracks` value the phase cannot measure is an error
rather than a skipped check.

---

## Gate 3e: No document calls a closed issue open

"The gap is #395", "still open in #380", "SCHED-002 (#95) open": each is true the
day it is written and false the day the issue closes, and closing an issue touches
no document that cites it. #931 found three documents calling #395 "the gap" two
and a half months after it closed, through four releases of reviews. Run against
the tree as it stood that day (`cfc0890`), this phase reports 18 such claims.

**Check, refreshing the issue states first:**

```powershell
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m tools.refresh_issue_states
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --open-claims --strict
```

The phase reads `tools/issue_states.json` and makes no network call, so it runs in
CI's `--all`, where it is **advisory**. The cache only knows what was true at its
last refresh, which is why the release runs the refresh first and then the phase
`--strict`. Commit the refreshed cache in the release PR.

**Passing criteria:** no present-tense claim cites a closed issue, and no
`open-claim:` allowlist entry is dead. Fix a stale claim by saying what is true now,
which usually means checking what the issue's fix actually did: "#380 closed on a
speed-up, not a bound" is the true sentence, and "#380 (closed)" would not have
been. Allowlist (`open-claim:<path>#<N>` in `.nodusgate-allow`) only history that
says "open" about a past moment.

---

## Gate 4: Closed-issue regression test gate

**Standard (established after v3.0.1 incident):**
Every issue marked as closed and referenced in CHANGELOG.md must have at least one
regression test that exercises the specific behavior fixed. Before cutting a release
wheel, the regression tests for all closed issues in the release must pass against
the **installed wheel**, not just the dev source.

**Procedure:**
1. Build the wheel: `python -m build`
2. Install it into `.venv-validation` (upgraded in place; it needs `pytest`):
   `.venv-validation/Scripts/python.exe -m pip install --force-reinstall --no-deps dist/nodus_lang-X.Y.Z-py3-none-any.whl`
3. Run the closed-issue regression tests against the installed wheel, with the
   gate's installed mode:

   ```powershell
   PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
     "C:/dev/Coding Language/.venv/Scripts/python.exe" -m tools.nodus_gate.cli `
     --closed-issues --section "X.Y.Z" `
     --installed "C:/dev/Coding Language/.venv-validation/Scripts/python.exe"
   ```

   It prints where each package was imported from, and refuses to run if any of
   them resolves to a source tree rather than an installed location.

> **Running the repo's tests with the wheel's interpreter does not do this.** Until
> 2026-12-03 that was the instruction, and it tested the source tree whatever was
> installed: the gate put `src/` on `PYTHONPATH`, `tests/conftest.py` inserts it, most
> test files insert it again (some by this machine's absolute path), and the repo-root
> `nodus.py` shim makes `import nodus` resolve to the checkout from the repo. `.venv-validation`
> had no pytest, so the step had not been run as written in any case. Installed mode
> runs from a copy of the tracked tree whose `src/` is the installed packages, without
> the shim, and `tests/conftest.py` imports the packages before any test can insert a
> path (`NODUS_TEST_INSTALLED`). Checked by falsification: against the 6.1.0 wheel it
> fails the 26 `[Unreleased]` tests whose fixes 6.1.0 lacks, all of which pass against
> `src/`. A test that runs the `nodus.py` shim fails in this mode; use `python -m nodus`.

**Why this gate exists:** v3.0.1 shipped without a fix that was present in source but
not in the wheel (missing push before PyPI upload). This gate catches that class of error.

**The trap: this gate goes vacuous the moment the CHANGELOG is cut.** The
`--closed-issues` phase scans `[Unreleased]` by default. Once that section has
been moved to `[X.Y.Z]` as part of release prep, the default scan finds an empty
section and reports:

```
Scanning CHANGELOG [Unreleased] section
Found 0 issue reference(s)
Closed-issues: PASS - 0 passed, 0 failed, 0 missing (of 0 referenced issues)
```

That is a **pass that checked nothing**, and a green `--all` run after the version
cut is not evidence the regression tests were verified. At release time it must be
run against the release section:

```powershell
PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
  "C:/dev/Coding Language/.venv/Scripts/python.exe" `
  -m tools.nodus_gate.cli --closed-issues --section "X.Y.Z"
```

Found during the v4.2.0 release (16 issues, all passing once scanned correctly).

---

## Gate 5: Version sync check

**Check:**
- `src/nodus/support/version.py` contains `__version__ = "X.Y.Z"`
- `pyproject.toml` contains `version = "X.Y.Z"`
- Both match the intended release version
- `nodus --version` (from dev source) outputs `X.Y.Z`

**Exemptions:** None.

---

## Gate 6: CHANGELOG.md entry

**Check:**
- `CHANGELOG.md` has a section for the release version
- The `[Unreleased]` section is empty or does not exist
- All significant changes in the release are listed

**Exemptions:** Trivial patch releases (e.g., version bump only) may have minimal
CHANGELOG entries.

---

## Gate 7: README is final before the tag

**Check:**
- Every `README.md` edit is finished before the tag. `pyproject.toml` sets
  `readme = "README.md"`, so the README is the PyPI project page for that version,
  permanently.
- The `**Recent:**` paragraph is *replaced* with this release's, not added above the
  last one; `tests/test_readme_shape.py` fails if they pile up.
- Version claims in the README are registered in `tools/version_claims.json` and
  checked by Gate 3d.
- `README.md` describes current features accurately (no forward-looking claims as present)

The README no longer carries a JSON-LD block, so the `"version"` field this gate used to
check does not exist. Details: `.claude/commands/release-sequence.md`, step 2.

**Exemptions:** Patch and minor releases do not require a full README review.

---

## Gate 8: Doc-vs-code gate on companion libraries

For any release that includes companion library changes, the doc-vs-code gate must
pass for all affected repos before any of them is published.

For a **nodus-lang** release, the dependents' suites are run by Gate 10 step 0
(`tools.check_dependent_suites`, registry `tools/nodus_lang_dependents.json`), not by
the hand commands below. Per-repo test commands: `docs/ecosystem/COMPANION_REPOS.md`.

**Companion library test commands:**
```powershell
# nodus-mcp
cd C:\dev\nodus-mcp
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/ -q

# nodus-a2a
cd C:\dev\nodus-a2a
PYTHONPATH="C:/dev/Coding Language/src" "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest tests/ -q
```

---

## Gate 9: Spec version verification (for companion library releases)

Before any companion library is published to PyPI, a final-pass spec check
must confirm the library implements the version of the spec it claims.

For nodus-mcp: verify against the 2026-07-28 RC (or final, if available)
For nodus-a2a: verify against A2A 1.0.0 (Linux Foundation)

This catches spec changes between implementation and release.

---

## Gate 10: Pre-publish creator validation

**When:** after the tag is pushed and the wheel is built **from the tagged tree**,
before `twine upload` to PyPI (release-sequence steps 6-9).

**Purpose:** the maintainer actively tries to break the language against a real installed
wheel — not dev source — with the explicit goal of finding bugs before users do. This is
adversarial by design. It is different from the post-publish eval (Stage 5): that
stage evaluates "does this work as a new user would expect?" This gate asks
"what can I personally make fail?"

**Protocol:**

0. **Run every dependent suite — before the upload, not after.**

   ```powershell
   PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
     "C:/dev/Coding Language/.venv/Scripts/python.exe" `
     -m tools.check_dependent_suites
   ```

   | exit | meaning |
   |:---:|---|
   | 0 | every companion still passes against this tree |
   | 1 | at least one **new** failure — do not publish |
   | 2 | a checkout was missing or a suite timed out — not a pass; an unrun suite covers nothing |
   | 3 | every failure matched a recorded flake in `tools/dependent_flakes.json` |

   **Exit 3 is not a pass.** Re-run those suites serially, with nothing else
   running, and publish only if they go green. A recorded flake changes the advice,
   never the verdict — letting one through the gate would rebuild "re-run until
   green" one level up, which is the failure this whole process exists to prevent.

   A red run names each failing node id, marks which match a recorded flake, and
   writes full output including tracebacks to `.dependent-suites/<companion>.log`.
   Before #528 it printed only a count, so the operator had to leave the tool and
   re-run the companion by hand to learn anything — the manual step the gate was
   written to replace, and a path that ends in re-running until green.

   `--retry-failed` re-runs only the failed tests and reports both results. It is
   opt-in rather than automatic, and cannot change the verdict: a test that passes
   on retry is evidence, not an acquittal.

   > **This step exists because v5.0.3 shipped without it.** A change to
   > `NodusRuntime.__init__` assigned `self.memory_store`, and
   > `nodus_sdk.NodusSDKRuntime` subclasses it with `memory_store` as a *read-only
   > property* holding its own vector store. Every construction of that subclass
   > raised `AttributeError: ... has no setter`; nodus-sdk went from 99 passed to
   > 29 failed and 10 errors.
   >
   > Gate 10 validates nodus-lang **against itself** and passed cleanly — 32
   > adversarial probes, all green. Stage 6 runs the dependents and caught it, but
   > Stage 6 is **post-publish**, and PyPI is immutable. The break was found one
   > release too late and needed 5.0.4.
   >
   > The lesson generalises beyond that bug: a base class adding a public attribute
   > can break a subclass that made the same name a property, and no amount of
   > testing nodus-lang against nodus-lang will reveal it.

1. Build the wheel from the tagged tree. Delete `build/` first, or build in a fresh
   `git worktree add --detach <dir> vX.Y.Z` (what 5.16.0 through 6.1.0 did), which
   also proves the wheel holds only tracked files.
2. Install it into `.venv-validation` (not the dev venv). **Upgrade that venv in place;
   do not delete and recreate it**: Windows Application Control on the release machine
   blocks native DLLs it has not seen, and a fresh venv's tests then *skip* while
   pytest reports success (root `CLAUDE.md`, "The venvs in this directory"):
   ```powershell
   & "C:/dev/Coding Language/.venv-validation/Scripts/python.exe" -m pip install --force-reinstall --no-deps dist/nodus_lang-X.Y.Z-py3-none-any.whl
   ```
   The venv already carries the `[http]` extra, which one probe needs (see CI's
   `probes` job); `--no-deps` leaves it in place.
3. Run the release-claims probes (**Gate 10b**) from a directory outside the repo with
   `--require-installed`; the command is in `.claude/commands/release-sequence.md`,
   step 8b. The probes live in `tests/eval/release_claims_probe.py`; write this
   release's new ones there **before the tag**. The categories to attack:
   - **Closures and upvalue capture** — nested closures, mutation through outer scope
   - **Coroutines and channels** — spawn/yield/recv sequences, closed-channel behavior
   - **Error handling** — try/catch/finally interaction, throw inside finally, rethrow
   - **Import system** — multi-file imports, circular import detection, alias resolution
   - **Operator and type edge cases** — division by zero, nil coercion, integer vs float arithmetic
   - **Error messages** — are they user-legible or internal garbage? Trigger each error category
   - **The documented quirks** in `.claude/commands/nodus-quirks.md` — every quirk must
     behave exactly as documented; any deviation is a bug
   - **At least one workflow or goal execution** if the release touches the orchestration layer
4. For each failure found, apply the disposition:
   - **Fixable before publish** (clear root cause, low regression risk) → fix it now; it ships
     in this version; add a regression test; add to CHANGELOG
   - **Not fixable before publish** (requires design, risky, or too large) → file a GitHub issue
     immediately with full repro; note it as a known issue in the release announcement; commit
     to a fast turnaround (see `docs/governance/ISSUE_RESPONSE_POLICY.md`)
5. Record findings in `docs/evals/vX.Y.Z/CREATOR_VALIDATION.md` — even if everything passes.
   A clean run is evidence, not silence.

**Passing criteria:**
- No unfiled bugs. Every failure either has a fix committed or a filed issue with a severity label.
- Every probe passes against the installed wheel (`--require-installed` exits 2 if the
  probes resolved the source tree instead).
- No regressions introduced by any fix made during this stage (Gate 1 reruns after each fix).

**Exemptions:**
- Emergency security patches may run an abbreviated version scoped to the patched code path only.
- Pure doc-only releases are exempt.

**Why this gate exists:** prior to v4.0.0, discovery of language bugs happened post-publish via
the independent eval (Stage 5). This placed bugs in front of users before the maintainer knew
about them. Creator validation closes that window by moving adversarial testing to before the
upload, when fixes are still cheap.

---

## Stage 5: Post-publish eval

**When:** immediately after `twine upload` succeeds, before announcing the release.

**Purpose:** Gate 10 asks *"what can I make fail?"* against a locally-built wheel.
This stage asks a different question — **"does this work as a new user would
expect?"** — against the package as actually published. It catches the class of
problem a local wheel cannot: a bad upload, a missing file in the sdist, a
dependency that resolves differently from PyPI, or a README instruction that no
longer matches the shipped CLI.

**Protocol:**

1. `.venv-postpublish`, nothing else installed, **no `PYTHONPATH`**, upgraded in
   place for the same Application Control reason as Gate 10:
   ```powershell
   & "C:/dev/Coding Language/.venv-postpublish/Scripts/python.exe" -m pip install --upgrade nodus-lang==X.Y.Z
   ```
   The PyPI index lags an upload by minutes; only a successful
   `pip install nodus-lang==X.Y.Z` proves the publish.
2. `nodus --version` matches the release.
3. **Run the README quickstart verbatim** in an empty directory. If the README
   says `nodus init` then `nodus run`, type exactly that and nothing else — the
   point is to find the gap between what the docs say and what ships.
4. Verify every user-facing claim the release advertises — the CHANGELOG headline
   entries and the README's "Recent" line. Each one, against the published
   package, not dev source.
5. Confirm the known issues shipped in the CHANGELOG are the ones you actually
   hit, and that none of them blocks the new-user path.
6. Record in `docs/evals/vX.Y.Z/POSTPUBLISH_EVAL.md` — **even if everything
   passes.** A clean run is evidence, not silence.

**Passing criteria:**
- Installs from PyPI into a clean environment.
- The README quickstart works as written.
- Every advertised claim verified against the published artifact.
- Findings filed as issues; a finding here does not un-publish the release, but it
  does set the priority for the next patch.

**Why this stage exists:** Gate 10 validates a wheel on the maintainer's disk.
Everything between that wheel and `pip install` — the upload, the sdist contents,
dependency resolution — is untested until someone installs it, and historically
that someone was a user.

---

## Stage 6: Downstream republish sweep

**When:** after Stage 5, once the release is published and verified.

**Purpose:** a nodus-lang release can leave companion packages stale in two ways —
a pinned dependency range that no longer admits the new version, or a fix that was
committed to a companion during the release cycle and never published. Both are
invisible from this repository.

**Protocol:**

1. **Dependency ranges — run the script, do not read the files.**

   ```powershell
   PYTHONPATH="C:/dev/Coding Language/src;C:/dev/Coding Language" `
     "C:/dev/Coding Language/.venv/Scripts/python.exe" `
     -m tools.check_downstream_constraints
   ```

   Paste its output into the sweep document. Exit 0 means every published
   companion admits the new version; exit 1 lists the ones that do not; exit 2
   means the index was unreachable, which is not a pass.

   It reads **published** metadata from PyPI, because that is what a user's `pip
   install` resolves against. A cap floated in a companion's `main` but not
   released helps nobody — the check must fail until the companion is republished.
2. **Content drift — compare the published artifact, not version strings and not
   git history.** `python -m tools.check_publish_drift` downloads each companion's
   published sdist and compares its files against the local checkout. Equal content
   means the publish is current; any difference is unpublished work. It exits 2 on a
   skip, which is not a pass.
3. **Uncommitted work in companion checkouts.** `git status` each one. A fix
   written during a release cycle and left in a working tree is the most common
   miss, and the one this stage exists for.
4. **Non-PyPI consumers** (`nodus-vscode`, `nodus-run-action`, the wiki). None is
   on PyPI, so none shows up in step 2; `nodus_gate --consumers` (Gate 3c) reports
   which need republishing.
5. Record in `docs/evals/vX.Y.Z/STAGE6_DOWNSTREAM_SWEEP.md`.

> **Do not read dependency ranges by eye.** The v5.0.0 sweep did, and transcribed
> **five of six** with the upper bound dropped — recording `>=4.0.0` where the
> published metadata said `>=4.0.0,<5.0.0`. It then concluded "no companion caps
> its range" when in truth only one of the six could install alongside the new
> release; `pip install nodus-lang==5.0.0 nodus-mcp` was `ResolutionImpossible`
> for a day, until a downstream team reported it.
>
> This is not a lapse that more care prevents. `>=4.0.0,<5.0.0` reads as admitting
> 4.x — which is what the eye is checking — and the clause that forbids the new
> version sits at the far end of the string. Resolve it with `packaging`; that is
> what the script does.
>
> A second lesson from the same miss: **a passing companion suite says nothing
> about installability.** §2 of that sweep correctly recorded every dependent
> suite passing against 5.0.0, because they were run against the dev source. The
> suites could not have been reached through a normal `pip install` at all, and
> noticing that would have exposed the cap a day earlier.

> **Do not use git heuristics to detect drift.** "Commits since the last
> version-bump commit" looks like the right test and is not: a version line is
> often set early in a cycle and published from a later commit, so the heuristic
> reports every fix in between as unpublished. During the v4.2.0 sweep this
> produced **four false positives**, including a claim that a published kernel was
> broken when the published artifact already contained the fix. Hashing the
> published files gave the correct answer — zero drift — in one pass.

**Passing criteria:**
- Every companion's dependency range admits the new nodus-lang version.
- Zero content drift between published artifacts and local source, or a republish
  for each package that has drift.
- No uncommitted work left in a companion checkout.

**Why this stage exists:** the v4.2.0 sweep found the #357 VS Code grammar fix
sitting uncommitted in the `nodus-vscode` working tree — the nodus-lang half had
shipped in the release while the half users actually see had not. Nothing in the
release process would have caught it, because it was not in this repository.

---

## Gate failure handling

A failed gate blocks the release. The options are:

1. Fix the failing gate → proceed with release
2. Document the failure as a known issue in `docs/governance/TECH_DEBT.md` → release
   with a corresponding GitHub issue tracking the fix (only for non-blocking failures)
3. Change the gate criteria → requires a governance discussion and update to this document

Option 2 is only available for non-critical gates. Tests, ruff, mypy and
doc-vs-code failures cannot be deferred.

---

## Gate summary table

| Gate | Applies to | Deferrable? |
|------|-----------|------------|
| Test suite | All releases | No |
| Ruff lint and mypy | All releases | No |
| Doc-vs-code | All releases | No |
| No document calls a closed issue open (3e) | All releases | No |
| Closed-issue regression | Patch/minor | No |
| Version sync | All releases | No |
| CHANGELOG entry | All releases | Minor for trivial patches |
| README final before the tag | All releases (full review for majors) | No |
| Companion library tests | Coordinated release | No |
| Spec version verification | Companion library releases | No |
| **Pre-publish creator validation** | All releases (abbreviated for security patches) | No |
| **Post-publish eval (Stage 5)** | All releases | No — runs *after* upload, so it cannot block it; a finding sets the next patch's priority |
| **Downstream republish sweep (Stage 6)** | All releases | No — companions can be stale independently of this repo |

Gate 10, Stage 5 and Stage 6 each produce a document in `docs/evals/vX.Y.Z/`:
`CREATOR_VALIDATION.md`, `POSTPUBLISH_EVAL.md` and `STAGE6_DOWNSTREAM_SWEEP.md`. **A
release is not finished until all three exist**, whether or not any found anything.

---

## Related documents

- `.claude/commands/release-sequence.md` — the release sequence (authority for order)
- `docs/governance/RELEASE_CHECKLIST.md` — pointer to the sequence, plus the new-opcode procedure
- `docs/governance/RELEASE_PLAYBOOK.md` — full release playbook
- `docs/governance/TECH_DEBT.md` — known gate-adjacent issues
