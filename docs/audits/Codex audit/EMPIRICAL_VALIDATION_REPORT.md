# Empirical validation report

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

All experiments used commit 6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c / source version 6.7.0. Host: Windows AMD64, build 26100, CPython 3.11.9. Raw commands, exits, stdout/stderr and full result objects are in artifacts/experiments.json, durable-experiment.json and selfhost-experiment.json. Scripts and exact guest source are retained beside this report.

Isolation: only tracked src/selfhost sources were copied into artifacts/disposable; target implementation files were never imported directly. Children ran with -I -S -B, outside the repository root, on an explicit environment allowlist, relocated HOME/temp/state and no inherited cloud/GitHub/agent credentials. The basic probe installs a Python audit hook rejecting socket bind/connect and subprocess/system execution. This is controlled source-copy/process isolation, **not** an OS-level hostile-code sandbox or a security proof. The durable probe intentionally invokes only its own registered marker/crash callbacks. No remote code/dependency/installer was downloaded or run.

The declared tzdata dependency was copied from the existing installed pure-data package (2026.2/IANA 2026b) after inspecting its initializer. Reproduction requires this package under disposable/src/tzdata before running the children; the source-copy driver deliberately does not run pip. Repeating the crash experiment requires a fresh SQLite/log fixture or a new run key, because its retained record is now terminal. Without it, -S construction raised ZoneInfoNotFoundError for UTC; this is a dependency-availability result. Other local companion packages and venv startup hooks were excluded.

| Probe | Command / expected behavior | Actual result and limit |
|---|---|---|
| Inventory | `python -I audit.py inventory`; enumerate tracked content | 1,243 files, baseline hashes/history saved |
| Basic execution | `python -I -B run_probes.py`; arithmetic/closure evaluate | 14.0 and 11.0; no general arithmetic or closure proof |
| Name diagnosis | Same command; undefined variable rejected | execute-stage name error with line/column |
| Annotation execution | Same; distinguish optional annotation from contract | String accepted by int-annotated function; aligns with spec |
| Static annotation | Same; analyzer rejects known mismatch | TypeAnalysisError: expected int but got string |
| Workflow dependency | Same; `after missing` rejected | parse-stage Unknown workflow dependency |
| Workflow cycle | Same; distinguish declaration and execution | Declaration succeeds; run_workflow produces cycle error value; outer run_source ok=True |
| Environment policy | Same; default embedded env read denied | sandbox error naming allow_env; no variable value exposed |
| Four execution configurations | Same; optimize/functions flags preserve sample output | All four returned 50.0; eligibility/fast-path use not instrumented |
| Cache validity | Same; hit, same-mtime edit miss, corrupt-envelope miss | All three predicates true; direct cache API only |
| Cache concurrent writes | Same; force publication overlap | One earlier overlap produced FileNotFoundError, later repeats both succeeded; insufficient for frequency or deterministic reproduction |
| Virtual clock | Same; wait advances virtual time | 100 to 900.0 after wait(.8); scheduler completeness not tested |
| Durable process crash | `python -I -B run_durable_probe.py`; terminate after checkpoint and resume | First child exit 23, second exit 0/ok=True; before/between/between/after |
| Selfhost sample | `python -I -B run_selfhost_probe.py`; compare front end and bytecode | No disagreement reported for 37-char sample; 20 tokens, 14 instructions, 11 optimized |
| Integrity | `python -I -B validate_audit.py`; compare tracked hashes/HEAD | Final artifact records exact outcome |

The durable test used SQLite with a 100 ms claim TTL and 300 ms parent wait before restart. It exercises process death via os._exit, not a machine power cut. It demonstrates external marker repetition in the post-checkpoint segment; no claim of universal no-repeat or exactly-once behavior follows. The generated database/logs remain isolated audit artifacts.

Audit-harness errors remain separately labeled: missing dependency in the first run; invalid print/while syntax in early probe strings; nonexistent store.close() cleanup assumption in the first durable harness. The malformed language snippets and cleanup mistake are not counted as product failures. The standalone cache API probe in the preliminary syntax log remains separate evidence of one writer error. The corrected probes and logs govern the other results.

Not run: full unittest/pytest suites, optional server/network/dependent suites, malicious-input sandbox escapes, clean wheel/PyPI install, reproducible builds, full self-compilation, full warm/cold import matrix, all continuation shapes, multi-host leases or real external-service transactions. They require additional controlled dependencies/time/platforms and were not represented as passing. Further repetition of passing basics was avoided; no timing figures from these probes were used as performance claims.
