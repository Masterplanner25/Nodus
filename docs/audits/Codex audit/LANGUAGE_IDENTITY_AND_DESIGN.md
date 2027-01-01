# Language identity and design

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

Nodus is a dynamic, imperative, expression-capable scripting language with functions, lexical closures, mutable aggregate values, imports/exports, exceptions and cooperative coroutines. Optional annotations support a separate analyzer; execution does not enforce function annotation contracts. The audit's `fn f(x: int) -> int { return x }` accepted a string, while analyze_program rejected a statically mismatched annotated binding. This agrees with the specification, not a newly discovered type-safety defect. [I: E03–E09/E16/E70; X]

| Capability | Implemented layer | Enforceable boundary |
|---|---|---|
| let/fn/control flow/try/yield | Grammar, AST, compiler, bytecode/VM | Parser/compiler structure and VM semantics |
| Type annotations | AST plus optional analyzer | Not required before run_source; not runtime contracts |
| Closures | Symbol slots/upvalues, Cell/Closure, VM calls | Captured identity must survive normal execution |
| workflow/goal/step/after | Grammar and AST; map/closure lowering | Step names and missing dependencies checked at parse time |
| Workflow ordering | TaskGraph runtime/scheduler | Runtime admission, edge readiness and outcomes |
| Goal pursuit | Goal AST/validation plus runtime iteration/budgets | Predicate vocabulary is constrained; no reasoning engine |
| spawn/channel/send/recv | Builtins plus scheduler objects | Cooperative runtime behavior, not all new opcodes |
| Durable checkpoint | Contextual AST form, builtin suspension, runtime/store | Supported continuation subset and claims |
| action agent/tool | Lowered call and registered host handlers | Host supplies intelligence and effects |
| @exactly_once | Compiler wrapper plus effect store | Dedup bookkeeping; no atomic external transaction |
| Memory | Python-backed values and explicit MemoryStore service | Copying/host lifetime; no language ownership proof |

References: E04–E09/E16/E22–E43/E76. The classification is per capability; sharing a syntax keyword does not imply its runtime is compiler-enforced.

Scopes and higher-order functions have real implementations: the compiler creates local slots and upvalues and the VM uses shared Cells. Cross-module closure proxies preserve the defining bytecode context. Lists/maps/records are host-managed mutable objects; state cells have extra cloning/merge semantics distinct from ordinary variables. Python memory management, host stack limits, serialization and interoperability remain obligations. [I: E07/E16/E25/E27]

Why a language: declarative workflow syntax lets authors express dependencies near steps, avoids requiring callers to construct graph dictionaries correctly, and gives the compiler a place to rewrite state accesses and reserve machinery from guest shadowing. A host receives a common execution and diagnostics contract instead of interpreting arbitrary application conventions. This is meaningful practical expressive leverage; theoretical novelty is not required. [I: E04/E06/E22/E76; A]

A framework could implement the scheduler and durable stores, as this repository itself does. The language's justification is the constrained source surface, early structural validation and reusable execution boundary around that framework. It does not eliminate host code, tool-schema design, policy configuration, database operation, idempotency, trusted persistence or distributed failure handling. Adoption is compelling only when those benefits outweigh another language and its interop/debugging costs. [A]

The current README explicitly excludes core LLM inference and assigns MCP/A2A protocols to companions. Claims that deterministic structure prevents models controlling sequencing require qualification: models/handlers can return data used by guards and dynamic paths; the runtime governs admissible scheduling, not the semantic correctness of every returned value. [I/D: E02/E23/E39/E42; A]
