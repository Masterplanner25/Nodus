# Technical debt register

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

Entries separate confirmed behavior from inference. Priority is consequence-dependent, not inferred from TODO counts. No fixes, issues or PRs were created. Each entry includes issue, location/evidence, apparent cause, contributing choice, mitigation, consequence and classification.

## TD01: Optional types are not execution contracts

- Classification: Intentional limitation.
- Location/evidence: E08/E09/E18/E70, resolved in EVIDENCE_LEDGER.md.
- Issue: Annotations are accepted and preserved, but ordinary run_source accepts a string through an int-annotated function.
- Cause/contributing architecture: Dynamic runtime plus separately invoked analyzer.
- Current mitigation: Documented experimental tier; check can infer/reject some mismatches.
- Consequence: Hosts expecting annotations to validate untrusted handler data can run ill-typed values.
- Horizon/evidence limit: Structural unless a mandatory checked mode is introduced; X confirms behavior.

## TD02: Confinement varies by entry point

- Classification: Intentional security boundary / integration risk.
- Location/evidence: E13/E18/E19/E38/E58, resolved in EVIDENCE_LEDGER.md.
- Issue: VM defaults are permissive while NodusRuntime denies environment/network/process.
- Cause/contributing architecture: CLI authoring and embedded untrusted execution use different trust defaults.
- Current mitigation: Central embedded VM configuration, child authority/bounds inheritance and policy registry.
- Consequence: An integration using the low-level VM can unintentionally omit expected confinement.
- Horizon/evidence limit: Structural; no universal sandbox claim is justified.

## TD03: Timeout cannot terminate arbitrary Python effects

- Classification: Structural runtime limitation.
- Location/evidence: E39, resolved in EVIDENCE_LEDGER.md.
- Issue: Timed-out agent callbacks may leave abandoned threads still running.
- Cause/contributing architecture: Python callbacks and external requests are outside cooperative bytecode preemption.
- Current mitigation: Deadline handling, abandoned-call counters and operator visibility.
- Consequence: Work/effects can continue after a timeout; resource consumption accumulates.
- Horizon/evidence limit: Structural host obligation; not evidence timeout reporting itself is broken.

## TD04: At-least-once crash replay repeats effects

- Classification: Documented execution contract.
- Location/evidence: E30–E36/E41, resolved in EVIDENCE_LEDGER.md.
- Issue: Real process termination after a checkpoint produced a repeated between marker.
- Cause/contributing architecture: Checkpoint and external effect are not one distributed transaction.
- Current mitigation: Persist-before-requeue, transactional claims and effect-store/idempotency APIs.
- Consequence: A non-idempotent API can charge/send/change twice after a crash.
- Horizon/evidence limit: Structural; X establishes this simple case, not a violation of the stated contract.

## TD05: Exactly-once naming exceeds the default scope if read literally

- Classification: Misinterpretation risk.
- Location/evidence: E06/E41, resolved in EVIDENCE_LEDGER.md.
- Issue: Annotation performs resolve/pending/body/complete and defaults to instance-local bookkeeping; it is not distributed atomicity.
- Cause/contributing architecture: Convenient source annotation wraps effect management.
- Current mitigation: Compiler scope warning and host-injectable persistent store.
- Consequence: Concurrent/restarted work or an effect before complete can escape deduplication expectations.
- Horizon/evidence limit: Structural external transactional/fencing obligation.

## TD06: Continuations have a deliberately restricted live-state subset

- Classification: Architectural limitation.
- Location/evidence: E30/E31, resolved in EVIDENCE_LEDGER.md.
- Issue: Captured cells, module-sharing aliases, blocked resources and unsupported frames can refuse serialization.
- Cause/contributing architecture: Identity/resource semantics cannot be recovered from JSON values alone.
- Current mitigation: Explicit assess/capture refusal and program fingerprint validation.
- Consequence: A valid ordinary coroutine can fail only when checkpointing; recovery surface is narrower than source language.
- Horizon/evidence limit: Structural subset; individual missing supported forms may be transitional.

## TD07: Persistent control data is trusted executable state

- Classification: Security assumption.
- Location/evidence: E20/E30, resolved in EVIDENCE_LEDGER.md.
- Issue: Continuation instruction pointers and cached bytecode are not authenticated semantic proofs.
- Cause/contributing architecture: Restoration needs saved control positions and avoids full recomputation.
- Current mitigation: Version/fingerprint/checksum and controlled store requirements.
- Consequence: An attacker controlling the store can redirect execution; checksum is not provenance.
- Horizon/evidence limit: Structural storage access/control obligation; no bypass was attempted.

## TD08: Rebuild can depend on changing external context

- Classification: Unverified semantic risk.
- Location/evidence: E10/E30/E33, resolved in EVIDENCE_LEDGER.md.
- Issue: Source reconstruction binds globals anew; read effects may be allowed and configuration can differ.
- Cause/contributing architecture: Whole-process globals and host resources are not entirely serialized.
- Current mitigation: Default refuse for effectful top-level calls; stored source and code identity.
- Consequence: A restored position can observe different config/handlers or imports.
- Horizon/evidence limit: Structural determinism boundary; comprehensive continuity testing remains U.

## TD09: Cache publication lacks same-key writer isolation

- Classification: Implementation-supported concurrency risk.
- Location/evidence: E20/E21, resolved in EVIDENCE_LEDGER.md.
- Issue: One .nbc.tmp filename per cache key and direct deps.json writes lack a visible per-key transaction.
- Cause/contributing architecture: Simple local performance cache design.
- Current mitigation: Atomic final cache replace and corrupt-cache misses; graph rebuild after parse error.
- Consequence: Writer errors, lost graph updates or repeated recompilation. One forced overlap failed; repeats were inconsistent.
- Horizon/evidence limit: Local implementation debt; quantify on real parallel compiles before severity escalation.

## TD10: Development compiler changes share a release-version cache identity

- Classification: Cache limitation / inference.
- Location/evidence: E20, resolved in EVIDENCE_LEDGER.md.
- Issue: Cache binds __version__, not production compiler source hash.
- Cause/contributing architecture: Release-oriented cache invalidation is cheaper and simpler.
- Current mitigation: Version changes invalidate; manual cache clear; source payload hashes.
- Consequence: Same-version compiler edits can leave old compiled artifacts eligible.
- Horizon/evidence limit: Structural key choice; no stale execution demonstrated here.

## TD11: Reference parity can exclude unsupported inputs

- Classification: Verification-scope risk.
- Location/evidence: E44–E46, resolved in EVIDENCE_LEDGER.md.
- Issue: Harness reports unsupported/skipped inputs separately from disagreements.
- Cause/contributing architecture: Reference implementation and production language evolve together.
- Current mitigation: Exact comparisons for supported cases; explicit unsupported reporting.
- Consequence: An all-green exit can be overstated as universal self-hosting equivalence.
- Horizon/evidence limit: Structural corpus/coverage obligation, not an assertion that observed matching bytecode is false.

## TD12: Multiple optimized execution paths multiply parity obligations

- Classification: Accepted complexity.
- Location/evidence: E11/E14/E15/E17/E64, resolved in EVIDENCE_LEDGER.md.
- Issue: VM handler table/fast dispatch and bytecode-to-Python execution coexist.
- Cause/contributing architecture: Runtime throughput and self-hosted compiler performance.
- Current mitigation: Shared builtin chokepoint, VM-based constant-fold semantics and engine tests.
- Consequence: Error/step/suspension/accounting divergence can affect both safety and observability.
- Horizon/evidence limit: Structural; individual mismatches are transitional.

## TD13: Mutable memory/session and output state need explicit concurrency ownership

- Classification: Structural integration risk.
- Location/evidence: E40/E67–E69, resolved in EVIDENCE_LEDGER.md.
- Issue: MemoryStore is mutable; global fallbacks exist; sessions use locks and output uses run context.
- Cause/contributing architecture: Embedders and concurrent server requests share a process.
- Current mitigation: Per-runtime store, per-session lock, ContextVar output routing, central host-state inheritance.
- Consequence: Cross-run attribution or lost updates if integrations bypass these owners.
- Horizon/evidence limit: Structural; current release fixes do not prove all sharing safe.

## TD14: Publication/source identity can invalidate a green gate

- Classification: Known historical validation hazard.
- Location/evidence: E01/E49/E50/E65/E77, resolved in EVIDENCE_LEDGER.md.
- Issue: Root shim and sitecustomize can make a wheel interpreter import working source.
- Cause/contributing architecture: Developer convenience and editable installations.
- Current mitigation: Outside-CWD --require-installed probes and isolated installed-suite copies.
- Consequence: Tests can certify source rather than the wheel users receive.
- Horizon/evidence limit: Transitional gate hardening plus structural packaging vigilance.

## TD15: Ecosystem claims exceed in-tree inspection

- Classification: Evidence/ownership limitation.
- Location/evidence: E55–E57, resolved in EVIDENCE_LEDGER.md.
- Issue: Ten incubator directories and separate companion publications represent different artifacts.
- Cause/contributing architecture: Python-first incubators precede/follow separate package releases.
- Current mitigation: Companion registry, dependent suites and consumer fingerprint gates.
- Consequence: Core users can attribute external or scaffold capabilities to the base language.
- Horizon/evidence limit: Structural cross-repo release coordination obligation.

## TD16: Stage-era comments and catalogs can drift from implementation

- Classification: Documentation debt.
- Location/evidence: E32/E55/E65/E66, resolved in EVIDENCE_LEDGER.md.
- Issue: durable.py still says clock continuity/sweeps are not yet present, while later functions/history implement them.
- Cause/contributing architecture: Staged delivery leaves phase-specific commentary behind.
- Current mitigation: Doc-code gates, release probes and history records.
- Consequence: Readers misclassify completed features or follow obsolete operational assumptions.
- Horizon/evidence limit: Transitional prose debt; instructions themselves are evidence to verify.
