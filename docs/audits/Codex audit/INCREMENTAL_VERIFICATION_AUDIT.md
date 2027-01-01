# Incremental compilation and verification reuse

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

Implemented reuse is module-bytecode caching and import dependency tracking. No definition-addressed semantic store, function-level proof reuse, dependency-selected test runner or cached test verdict system was established. Workflow dependency graphs are execution graphs, not compiler verification graphs. [I: E10/E20/E21/E24/E47; U for unsupported broader capabilities]

The cache filename key is SHA-256 over absolute module path plus mtime. **Validity also checks raw source SHA-256, bytecode format version, exact Nodus compiler version, module path, mtime and optimization mode.** It would be wrong to characterize the implementation as timestamp-only. The source copy passed direct hit, same-mtime content-edit invalidation and corrupt-envelope miss probes. [I: E20; X]

The envelope uses magic, format version, unkeyed SHA-256 checksum and marshal primitive payloads. This detects accidental corruption; it is not authenticity against someone able to rewrite cache data and recompute a checksum. marshal removes pickle's ordinary object-construction behavior but does not turn untrusted bytes into safe executable code. Bounds/resource robustness and arbitrary bytecode validation were not independently established. [I: E12/E20; A]

ModuleLoader gates both reading and writing on the supplied source really being the labeled file and on absence of a statement filter. It records AST-derived metadata needed on cache hits, including top-level main calls and externs. Optimized compiles are stored; debug/no-opt compiles do not replace ordinary entries. [I: E10]

The persistent dependency graph records module import paths, original import strings, resolved targets and compilation mtimes. Staleness recursively follows imports and re-runs current resolution to detect a newly preferred target. Missing graph/spec evidence forces reprocessing. Same-mtime source validity is separately checked in bytecode loading; the graph alone is not a complete content-addressed dependency proof. [I: E10/E21]

Concurrent publication is a meaningful weakness: bytecode writers use a shared `<key>.nbc.tmp`, write without a per-key lock and os.replace; dependency graph save rewrites JSON in place. Two concurrent writers can contend or expose partial graph data. A forced-overlap probe observed FileNotFoundError once, but subsequent attempts did not consistently reproduce it; this audit treats the general publication issue as implementation-supported risk with limited reproduction, not a quantified frequent failure. Corrupt graph JSON generally falls back to an empty graph, sacrificing reuse. [I: E20/E21; X: preliminary experiment artifact; U: complete race behavior]

Compiler validity binds the release version string, not a content hash of the development compiler's source. A compiler fix made without changing that version can leave cached bytecode acceptable. This is a structural development-cache limitation unless callers invalidate their caches. The isolated experiment did not mutate compiler code to demonstrate a stale execution. Python/marshal-version compatibility and all host configuration fingerprints were not established as complete. [I: E20; A]

A source/hash time-of-check-time-of-use window also deserves testing: compilation reads source earlier while write_cached_bytecode hashes the live file later. The read/source identity gate narrows the window but does not provide a filesystem snapshot/transaction. No stale-bytecode counterexample was demonstrated. [I: E10/E20; A]

These mechanisms are performance optimizations with conservative misses at inspected gates, not incremental semantic verification guarantees. Direct cache tests do not substitute for end-to-end warm/cold import-shadowing, source-race, optimizer and malformed-metadata campaigns. No such full campaign was executed. [X/U]
