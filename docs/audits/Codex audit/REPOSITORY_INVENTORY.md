# Repository inventory

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The tracked inventory contains **1,243 files**, **295,823 physical text lines** and **243,953 nonblank lines**. Python accounts for **695 files / 167,374 physical lines**; Nodus source accounts for **101 files / 10,011 physical lines**. These include tests, examples, generated mirrors and data; they are not production implementation counts. All paths, bytes and SHA-256 baselines are retained in artifacts/files.csv. [X]

| Boundary | Tracked files | Physical lines | Nonblank lines |
|---|---:|---:|---:|
| .claude | 25 | 4,105 | 3,280 |
| demos | 8 | 728 | 561 |
| docs | 342 | 93,079 | 71,135 |
| examples | 38 | 7,463 | 6,974 |
| packages | 86 | 5,973 | 5,022 |
| skills | 10 | 2,756 | 2,120 |
| src/nodus | 179 | 55,938 | 49,448 |
| src/nodus_lang_schema | 7 | 692 | 582 |
| src/nodus_lang_workflow | 5 | 4,143 | 3,730 |
| tests | 483 | 98,118 | 82,035 |
| tools | 37 | 8,303 | 7,210 |

The three production src packages together contain **60,773 physical lines**: nodus 55,938, nodus_lang_workflow 4,143 and nodus_lang_schema 692. The test classifier identifies 494 files and 100,055 lines, including package-local tests. Documentation dominates several aggregate counts; the changelog alone is 11,392 lines. Numbers measure maintained bytes, not architectural quality. [X]

The inventory uses Git-tracked paths, decoded UTF-8 with replacement, splitlines and nonblank counting. It does not pretend docstrings, embedded ND snippets, Python tables and executable statements can be separated by subtracting comment prefixes. Exact logical SLOC and handwritten origin remain U. Header-positive generated files are listed; generated package examples and llms copies are declared in packaging comments. [X/D: E01]

The working directory also contains ignored venvs, wheel/build directories, cached state, output files and other local artifacts. They were enumerated as environment context but excluded from source totals and not treated as releases or trustworthy dependencies. No tracked file contained NUL bytes under the inventory's binary heuristic; that is not a comprehensive file-format detector. No tracked native VM binary or vendored runtime was established. [X]

Subsystems: frontend grammar/AST and optional types; compiler/symbol/optimizer; VM and Python compilation fast path; runtime modules/cache/scheduler/continuations/policy; orchestration graph/state/lowering; services for host/agent/memory/server; CLI/LSP/DAP/testing; standard .nd facades; bundled workflow/schema Python packages. Root cli/task_graph/package_manager shims and src public facade preserve entry points. [I: E03–E19/E22–E29/E47–E60/E74–E78]

`packages/` contains ten immediate scaffold directories, not ten proven published products. Production companion APIs are primarily separate repositories. The installed distribution discovers all src packages and ships .nd stdlib, machine-readable docs, examples and staged-flip metadata. [I: E01/E55/E56; D: E57]

Current history is non-comparatively investigated at this commit; 1,017 HEAD-reachable commits were counted. The first commit is license-only, and the next introduces an existing language tree. Thus first public source history already follows some unobserved experimentation. [H/X: history.tsv, roots.txt]
