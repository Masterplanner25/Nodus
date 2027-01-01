# Claims versus implementation

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

| Claim or interpretation | Classification | Evidence-based reconciliation |
|---|---|---|
| Distinct language | I/X | Own lexer/grammar/AST/compiler/bytecode/closures, executing examples; E03–E19 |
| Primarily orchestration DSL + embedded runtime | I/A | Dedicated flow lowering and host runtime services; general scripting remains real |
| Workflow dependency names checked early | I/X | Unknown after target rejected at parse time; E04 |
| Compiler guarantees all workflow graphs execute successfully | C | Cycles/error outcomes are runtime concerns; E24, cycle probe |
| ok=True means workflow succeeded | C as inference | A guest can successfully return/print an error value; cycle probe |
| Optional type annotations | I/X | Analyzer detects some mismatches; runtime accepts annotated string call; E08/E09/E70 |
| Statically typed safe language | C if inferred | No mandatory type analysis or ownership proof found |
| Coroutines are VM-level | I | Saved state and YIELD; spawn/channel operations mostly builtins; E15/E27/E28 |
| Task graphs are language opcodes | C | Map/closure lowering feeds runtime TaskGraph; E22–E24 |
| Self-hosting | I/X, qualified | Alternative .nd compiler runs on Python VM; small parity sample matches; E44–E46 |
| Host-independent bootstrap | C | Python compiler/runtime/VM remain operational requirements; E01/E02 |
| Universal production/reference parity | U | Harness can skip/refuse unsupported corpus; only a sample run here |
| Incremental compilation | I, module-qualified | Module bytecode plus persistent import graph; E10/E20/E21 |
| Incremental proof or test-verdict reuse | U/not established | No such subsystem identified; module caching is different |
| Timestamp-only cache | C | Validity includes content hash/compiler version/optimization; E20 |
| Cross-process persistence | I/X, supported subset | SQLite-backed checkpoint survives os._exit/restart; durable experiment |
| Exactly-once external effects | C as blanket interpretation | Marker repeated after crash; annotation/store scope is limited; E06/E41 |
| Deterministic application outcomes | U/C as universal inference | Scheduling structure does not fix external values, effects or provider timing |
| Embedded deny-by-default | I/X, path-qualified | Environment denial confirmed; low-level VM is intentionally more permissive |
| OS-equivalent hostile-code sandbox | U | Trusted Python/host objects and process boundaries remain; no isolation proof |
| Core implements agent intelligence | C | Host registry dispatch, no model/reasoning loop established; E39/E42 |
| MCP/A2A shipped by core | C | External companion integrations; E02/E55–E57 |
| All companion publications verified | D | Current core metadata checked; external repos/artifacts not comprehensively inspected |
| Release probes independently test installed claims | I, qualified | Installed-path and selected behavior/prose checks; first-party curated, not external certification |
| 6.x means all surfaces stable | C | Explicit surface tiers include Experimental; E01/E52 |
| Unit-test success proves deployed artifact | C as inference | Source shadowing/optional dependencies can invalidate that conclusion; E49/E50/E77 |

Rows labeled C often reject a tempting interpretation rather than accusing the project of making it. The current README and stability/spec documents already qualify many of these boundaries. Those qualifications are preserved even where they make a simpler favorable or unfavorable verdict impossible.
