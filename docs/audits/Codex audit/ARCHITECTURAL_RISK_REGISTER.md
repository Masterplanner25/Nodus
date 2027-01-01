# Architectural risk register

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

No numerical likelihood is justified by this bounded audit. Priorities apply when a consumer relies on the guarantee named. Detailed cause/mitigation/classification are in the referenced debt entries.

| Risk | Priority | Trigger and consequence | Mitigation / stronger evidence |
|---|---|---|---|
| R01 policy-path divergence | High | Low-level/child/optimized dispatch omits host policy | Central factory/inheritance/chokepoint; adversarial all-path policy tests; TD02/12 |
| R02 repeated effects | High for irreversible operations | Crash after effect before checkpoint/complete | Provider idempotency and fenced transactions; real-crash log validates repetition; TD04/05 |
| R03 stale holder effect | High | Lease expires while blocking callback continues | Store claims protect record mutation, not remote effects; provider fencing needed; TD03/04 |
| R04 untrusted saved control | High | Attacker edits cache/continuation storage | Controlled storage, permissions, provenance; fingerprints alone insufficient; TD07 |
| R05 reconstruction drift | High for durable users | Source/config/host handler differs at restore | Refuse incompatible state, pin/import/handler contracts, replay campaigns; TD06/08 |
| R06 cache race | Medium, impact unquantified | Parallel compiles share temp/deps paths | Atomic final replace helps; concurrent publication/error tests needed; TD09 |
| R07 same-version stale compiler | Medium | Development compiler changed without cache identity bump | Clear/disable cache; content-bound compiler identity; TD10 |
| R08 parity overclaim | Medium–high | Supported-only green corpus described as complete | Publish skip/unsupported/refused counts and corpus; TD11 |
| R09 type-contract assumption | High when used for validation | Host treats optional annotations as enforced | Runtime schemas/explicit checks; TD01 |
| R10 host thread/resource leakage | High under uncooperative providers | Timed-out handler keeps running | Process isolation/limits and provider cancellation; TD03 |
| R11 shared memory/output | High for multi-tenant hosts | Global fallback or missing session/run identity | Session locks/context attribution, concurrency tests and auth boundary; TD13 |
| R12 package/source false positive | High release consequence | Gate imports checkout while validating installed wheel | --require-installed from outside CWD and exact artifact receipts; TD14 |
| R13 companion drift | Medium–high | API changes not exercised by installed downstreams | Independent installed suites/publication probes; TD15 |

No claim of an exploitable security bypass, cryptographic weakness or complete confinement is made. Capability checks constrain guest dispatch; trusted Python handlers, OS privileges and storage access remain in the deployment's trusted base. Durability's supported subset and type-checker optionality are intentional contracts, not defects by themselves.
