# Audit coverage and limitations

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The investigation progressed from tracked inventory and boundaries through entry tracing, implementation sampling, dependency analysis, historical reconstruction, documentation reconciliation, test machinery review, risk registration, controlled execution and synthesis. Raw inventory/history and inspection excerpts were retained during the work. Full requested topic coverage means each topic receives an evidence disposition, not that every line was audited.

| Subsystem | Actual depth | Not established |
|---|---|---|
| Repository/history | Whole tracked-file/hash/line scan; first trees/tags/selected milestones | Exact logical SLOC, private experiments, first historical PyPI install |
| Lexer/parser | Token/AST contracts and flow validation traced | Every grammar ambiguity, malformed-input fuzz coverage |
| Compiler/types | Program/function/annotation/flow lowering and analyzer boundary traced | Every opcode generation, scope edge, formal correctness |
| Optimizer/VM | Shared policy path and fast-path eligibility/dispatch inspected; small configuration probe | Full instruction/exception/budget parity, hostile bytecode verification |
| Modules/cache | Read/write validity, dependency staleness/resolution and persistence deeply inspected | Full concurrent publication, all import/warm/cold/race cases |
| Selfhost | Harness comparison/unsupported policy inspected; one end-to-end sample | Entire compiler self-source corpus, multiple generations and all production features |
| Workflow/state | Lowering, runtime graph/cycle/worker boundary and state-owner design inspected | Every fold/compensation/fan-out/retry/deadlock behavior |
| Durable execution | Capture/refusal/claims/checkpoint/rebuild paths inspected; real-process crash test | Power failure, all alias graphs, long leases and multi-host deployment |
| Policy/embedding | Central VM factory/defaults/inheritance/chokepoint traced; env denial | All bypass attempts, Python callback isolation, complete server auth audit |
| Standard library | Whole path inventory; agent/effects and representative host facades sampled | Every numerical/I/O/time/encoding routine |
| Ecosystem | Incubators/manifests/ownership mapped | Independent companion code and installed publications |
| Test/release tooling | Native runner/coverage/parity/release probes and CI inspected | Full suites, coverage measurement, current CI run receipts |
| Editor/tooling | CLI/LSP/formatter/discovery boundaries sampled | Interactive REPL/LSP/DAP/profile and package-manager install behavior |
| Security/release history | Current policy/tier and selected historical fixes reconciled | Independent audit, penetration testing, artifact provenance certification |

No inference of AI authorship, production quality, formal proof or complete safety was made from line counts or creator records. Documentation and prior audits were leads, not authorities. Preliminary malformed probes and dependency failures were explicitly separated from product behavior. Some broad source-output calls were truncated; stored excerpt context must not be interpreted as line-by-line manual review.

Audit-owned copied source and generated state live only under the authorized output directory. No source/test/config/history/remote changes, fixes, PRs or external messages were made. The destination is inside the repository solely because the user explicitly requested it after the outside-directory instruction. Tracked implementation integrity is verified separately.

Important remaining evidence: exact-wheel isolated install, full mandatory+optional tests, all supported-construct selfhost parity, end-to-end cache mutation/import-shadowing histories, concurrent policy/claim takeover tests, continuation drift/refusal corpus, real provider idempotency/fencing tests, and sustained multi-tenant service operation. This audit provides an architectural map and bounded validation, not exhaustive assurance.
