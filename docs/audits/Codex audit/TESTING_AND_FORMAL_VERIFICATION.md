# Testing and verification infrastructure

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The test tree combines Python unittest/pytest regression and integration tests, issue-specific fixtures, Nodus-native std:test execution, optional asynchronous/service tests, self-hosted compiler parity and installed-release probes. The tracked inventory identifies 483 files under tests, not a count of executed test cases. Existing evaluation records were treated as project evidence rather than independently passed gates. [I: E44/E47–E51/E61–E64/E72/E73]

| Mechanism | Evidence it can provide | Limit |
|---|---|---|
| Unit/issue regressions | Expected behavior for concrete cases | Cannot establish absent bug classes |
| Native test hooks/assertions | Guest behavior, setup/teardown and async outcomes | Runner attribution/scheduling is itself correctness-sensitive |
| Python coverage | Source exercised in selected environment | Not proof of assertions or release-package correctness |
| ND line coverage | Execution of emitted source locations | Denominator derived from observed location tables; not all source branches |
| Self-host differential harness | Agreement for supported corpus | Unsupported/skipped cases and shared execution oracle |
| Virtual-time tests | Repeatable scheduling-clock behavior | External effects and host threads may remain nondeterministic |
| Continuation/crash tests | Reconstruction and recovery in tested scenarios | Supported-state subset; storage/power-loss assumptions |
| Release probes | Selected behavioral claims and prose consistency | Curated by same project; regex/static alignment not independent proof |
| Installed probes | Packaging/import path behavior for an artifact | Only strong if resolved path actually excludes source tree |

Anchors E29/E30/E44/E47–E51/E61–E64. The audit ran its own bounded probes, not the complete repository suite.

Release-claims probes are more useful than merely recounting suite totals: they mix public-behavior exercises and stale-prose checks, print the package path/version, and fail on assertion or unexpected exception. CI builds a wheel and runs --require-installed from outside the repository. This directly addresses root nodus.py/sitecustomize shadowing. It tests a published contract through an installed artifact, but is still first-party selected validation; it is not an independent external audit. [I: E49/E50/E77]

The selfhost harness compares exact bytecode values after transport tagging and normalization. A green run can still omit unsupported inputs. Native coverage's executable-line denominator comes from emitted tables the observer sees, so an entirely unseen module is not automatically represented. Formatter node-completeness checks alone cannot protect new fields: the instructions record historical semantic loss and motivate AST round-trip tests. [I: E44/E48; D: E65]

Suite isolation is material: repository instructions warn that concurrent gates share CWD-relative .nodus state and ports. Existing native DLL/import failures have previously caused skips to be mistaken for success. We avoided the shared venv and root state, used isolated copied sources, and did not describe optional integrations as passing. [D: E65/E66/E72; X: experiment harness]

Searches found a seeded randomized dispatch test, but did not establish a general property-based shrinker, fuzz campaign, model checker or formal proof framework. Virtual time is discrete-event simulation, not exhaustive schedule exploration. Durability suitability analysis is a rejection predicate, not a formal correctness proof of continuation serialization. [I: E29/E31; sampled search; U for broader infrastructure]

Failures are reported through structured diagnostics, Result objects, test status vocabulary and parity differences. Durable regressions include real process termination; formatter round-trip and cache/source identity tests address known sibling-path hazards. Neither proof soundness nor complete mutation coverage of the test machinery was established. [I: E19/E47/E61–E64]

Audit mistakes are retained explicitly: initial probes lacked tzdata under -S, several used invalid print/while syntax, and one assumed a nonexistent store.close() during harness cleanup. These were corrected in audit-owned files. They are not Nodus failures or passing evidence; preliminary logs remain labeled separately.
