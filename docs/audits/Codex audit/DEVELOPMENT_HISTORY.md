# Development history

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The clone has 1,017 HEAD-reachable commits. Raw commit subjects/dates and tag refs are saved in history.tsv and tags.txt. The root commit babbf9a on 12 March 2026 is license-only. da88df9 on 13 March introduces an already populated language/runtime/docs tree. Public Git therefore documents substantial subsequent evolution but not the earliest experiments or the exact first successful execution. [H/X]

| Milestone | Evidence-supported dating | Limit |
|---|---|---|
| Initial experimentation | Before first source tree; U exact date | First source import is not development start |
| First available implementation | da88df9, 13 March 2026 | Existing source tree; not independently run historical interpreter |
| First tagged version in clone | v0.3.0, 13 March | Tag is not proof of package installation |
| Runtime infrastructure/modules | a97f27a and c245d31, 14 March | Later refactoring may move original paths |
| Project/dependency support | 45d2a27, 14 March | Package-manager functionality still needs execution |
| Persistence/CLI | 3ec98a7, 14 March | Does not imply current coroutine continuation model |
| v1.0 | 3d4f1ab/e2707f0, 15 March | Finally/opcode/version milestone; maturity not inferred |
| Embedding globals | 6af06fe, 21 March | Earlier embedding machinery already existed |
| Tool registry | ffd652d, 27 May | Host registry, not model reasoning |
| Runtime identity/memory/effects | 45aa6e6, 30 May | Current implementations must govern current claims |
| Durable coroutine spawn/checkpoint | c1cdc19, 10 November | SQLite/continuation stages preceded/continued it |
| Durable clock/sweeper | 8cbf3c6, same day | Confirms top-of-file 'not here yet' comments can be stale |
| Self-host front end | cc61b08, 20 November | Compiler/optimizer followed; exact full parity not assumed |
| Current published release | v6.7.0, public release page 10 December | Published tag and audited HEAD are distinct refs |

The exact first independently installable PyPI release was not established from an install/download of historical artifacts. Current package/release metadata is present, but the earliest local version tag cannot fill that gap. Likewise companion emergence is partially documented in repo history, while their independent operational histories require their own repositories. [U/D]

Identity evolved from a general scripting/runtime project toward capabilities, orchestration DSL and embedded agentic hosts. AGENTS explicitly records an obsolete educational-language description persisting until November; the current README explicitly corrects earlier task-graph positioning. These are documentary traces, not proof every implementation changed exactly with the prose. [D: E02/E65; H: history subjects]

Historical corrections reveal architectural transitions: execution/compatibility shims, registered tool/agent boundaries, type-vocabulary centralization, rebuild effect refusal, SQLite default state and output/session isolation. The November durable implementation distinguishes restoration of an instruction position from rerunning a workflow step. This is a substantive execution-model development, not merely a renamed API. [I/H: E30–E38/E67/E69]

The history supports reconstructing public changes and regression motivations but cannot prove private chronology, original intent, absence of abandoned private implementations, or authoring process. Fast version progression and later governance scores were not used as maturity proxies. Source-level evidence and executed probes govern the present assessment.
