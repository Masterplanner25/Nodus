import pathlib,json,csv,hashlib,subprocess,re
ROOT=pathlib.Path('C:/dev/Coding Language');OUT=pathlib.Path(__file__).parent;ART=OUT/'artifacts'
SHA=json.loads((ART/'inventory.json').read_text())['commit']
E={}
def ev(key,path,claim,lo=1,hi=None):
 lines=(ROOT/path).read_text(encoding='utf-8-sig',errors='replace').splitlines();hi=min(hi or len(lines),len(lines));E[key]=(path,lo,hi,claim)
for row in [
('E01','pyproject.toml','Distribution, dependencies and packaging'),('E02','README.md','Current identity and self-hosting claims'),('E03','src/nodus/frontend/lexer.py','Regex tokenizer and keywords'),('E04','src/nodus/frontend/parser.py','Parser and declaration dependency checking',1008,1048),('E05','src/nodus/frontend/ast/ast_nodes.py','Canonical AST forms'),('E06','src/nodus/compiler/compiler.py','Program/function compilation and annotation lowering',540,775),('E07','src/nodus/compiler/symbol_table.py','Symbols, local slots and upvalues'),('E08','src/nodus/frontend/type_system.py','Annotation vocabulary and ANY'),('E09','src/nodus/tooling/analyzer.py','Optional static analysis'),('E10','src/nodus/runtime/module_loader.py','Cache identity, compilation and module loading',330,585),('E11','src/nodus/compiler/optimizer.py','Bytecode optimization and address remapping'),('E12','src/nodus/runtime/module.py','ModuleBytecode version and serialized FunctionInfo',1,145),('E13','src/nodus/vm/vm.py','Permissive low-level VM constructor and initialization',200,430),('E14','src/nodus/vm/vm.py','Shared builtin policy/rebuild chokepoint',3624,3698),('E15','src/nodus/vm/vm.py','Instruction dispatch and execute/run',5440,5820),('E16','src/nodus/vm/types.py','Cells, closures, cross-module proxy and records',1,120),('E17','src/nodus/vm/pycompile.py','Bytecode-to-Python fast execution, eligibility and policy routing',1,120),('E18','src/nodus/runtime/embedding.py','Embedded constructor defaults',283,380),('E19','src/nodus/runtime/embedding.py','run_source and central VM configuration',1104,1485),('E20','src/nodus/runtime/bytecode_cache.py','Path/mtime key, content/compiler validation and shared temp writer'),('E21','src/nodus/runtime/dependency_graph.py','Persistent module import graph'),('E22','src/nodus/orchestration/workflow_lowering.py','Workflow/goal AST to map/closures and inferred edges',105,365),('E23','src/nodus/orchestration/workflow_lowering.py','Runtime workflow-to-graph conversion',899,1067),('E24','src/nodus/orchestration/task_graph.py','Runtime dispatcher and cycle admission',907,1055),('E25','src/nodus/orchestration/workflow_state.py','Tracked state, cloning and merge policies'),('E26','src/nodus/frontend/goal_validation.py','Syntactic and conservative stopping-condition validation'),('E27','src/nodus/runtime/coroutine.py','Continuation fields and blocked-reason vocabulary'),('E28','src/nodus/runtime/scheduler.py','Cooperative ready/timer queues and clocks',1,115),('E29','src/nodus/runtime/time_source.py','Host versus virtual time'),('E30','src/nodus/runtime/continuation.py','Capture/restore format, code identity and trusted-storage caveat',1,260),('E31','src/nodus/runtime/durability.py','Serialization suitability and explicit obstacles',1,110),('E32','src/nodus/runtime/durable.py','Durable launch, claims, checkpoint persistence and clock restoration'),('E33','src/nodus/runtime/rebuild_effects.py','Refuse/warn/allow policy for source reconstruction'),('E34','src/nodus_lang_workflow/store.py','SQLite process-exclusive claims and transaction methods',1331,1660),('E35','src/nodus_lang_workflow/store.py','JSON local store and lock/write paths',690,1055),('E36','src/nodus_lang_workflow/runner.py','Workflow framework orchestration and persistence owner'),('E37','src/nodus/runtime/capability.py','Capability vocabulary, floor and policy'),('E38','src/nodus/runtime/capability.py','Central child authority/budget inheritance',1034,1184),('E39','src/nodus/services/agent_runtime.py','Host handler registry and abandoned-call behavior',1,150),('E40','src/nodus/services/memory_runtime.py','Copying memory store and process fallback'),('E41','src/nodus/builtins/effects_module.py','Effect bookkeeping and optional companion fallback'),('E42','src/nodus/stdlib/agent.nd','Thin standard facade for host agent dispatch'),('E43','src/nodus/stdlib/effects.nd','Thin effect-store standard facade'),('E44','tools/selfhost_check.py','Compiler equivalence harness, exact equality and unsupported disposition'),('E45','examples/selfhost/compiler.nd','Nodus-authored compiler reference'),('E46','examples/selfhost/parser.nd','Nodus-authored parser reference'),('E47','src/nodus/testing/runner.py','Native test result, hooks and async error attribution',1,130),('E48','src/nodus/testing/coverage.py','Source-line observation and location-derived denominator',1,120),('E49','tests/eval/release_claims_probe.py','Behavior/prose release probes and independent installed-path checks',1,100),('E50','.github/workflows/ci.yml','CI source and installed-wheel validation'),('E51','tools/check_dependent_suites.py','Downstream suite gate'),('E52','docs/governance/LANGUAGE_STABILITY_INDEX.md','Per-surface declared stability'),('E53','docs/governance/COMPATIBILITY_MODEL.md','Declared compatibility model'),('E54','SECURITY.md','Security reporting policy'),('E55','packages/README.md','Incubator explicitly distinct from published products'),('E56','packages/nodus-http/pyproject.toml','Example Python-first incubator spec package'),('E57','docs/ecosystem/COMPANION_REPOS.md','Companion repository ownership/catalog evidence only'),('E58','src/nodus/cli/cli.py','CLI dispatch integration',1,100),('E59','src/nodus/lsp/server.py','Minimal stdio LSP implementation',1,100),('E60','src/nodus/tooling/formatter.py','Formatter implementation'),('E61','tests/test_continuation_roundtrip.py','Continuation and cross-process regression design',1,95),('E62','tests/test_durable_spawn.py','Real-crash regression design',1,95),('E63','tests/test_bytecode_cache.py','Cache regression coverage',1,100),('E64','tests/test_pycompile.py','Alternative engine regression tests',1,90),('E65','CLAUDE.md','Agent/development workflow, historical validation hazards'),('E66','src/nodus_lang_workflow/CLAUDE.md','Documented store migration and operational limitations'),('E67','src/nodus/support/run_output.py','Per-run output attribution'),('E68','src/nodus/services/server.py','Service host execution boundary',1,130),('E69','src/nodus/runtime/sessions.py','Session runtime state'),('E70','docs/language/LANGUAGE_SPEC.md','Specification and dynamic annotation semantics'),('E71','CHANGELOG.md','Historical release claims; independently checked only where stated',1,160),('E72','tests/CLAUDE.md','Testing environment and flake methodology'),('E73','tools/CLAUDE.md','Installed and consumer gates'),('E74','src/nodus/tooling/runner.py','CLI/tool execution helpers',1,115),('E75','src/nodus/__init__.py','Public Python facade'),('E76','src/nodus/builtins/nodus_builtins.py','Reserved compiler builtin prefix',1,90),('E77','sitecustomize.py','Source-shadowing development hook'),('E78','src/nodus_lang_schema/contracts.py','Bundled schema/host contract layer')]:ev(*row)
HEADER=f'''Target: Masterplanner25/Nodus, commit `{SHA}`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

'''
def write(name,title,text):
 (OUT/(name+'.md')).write_text('# '+title+chr(10)*2+HEADER+text.strip()+chr(10),encoding='utf-8')
write('EXECUTIVE_SUMMARY','Executive summary','''Nodus is a distinct, dynamically typed scripting language and an embedded orchestration runtime implemented primarily in Python. It has its own grammar, AST, lexical closures, bytecode compiler and stack VM. Workflow/goal syntax adds checked declaration structure and compiler lowering; most orchestration semantics live in Python runtime libraries. It is neither merely a Python API nor an autonomous reasoning engine. [I: E03–E19/E22–E28; X: experiments.json]

Its practical purpose is to let a host express and supervise multi-step work without rebuilding its own language front end, coroutine scheduler, workflow persistence, continuation encoding and execution-policy wiring. Agent selection/reasoning and external effects remain host responsibilities. A new language enables early rejection of malformed dependency names, syntax-directed state rewriting and controlled dispatch. It also introduces compiler/runtime maintenance and interoperation costs. [I: E04/E06/E22/E37–E43; A: design assessment]

Positive evidence is substantial: raw-source hashes supplement timestamp cache keys; import resolution is rechecked; child VM authority and consumable bounds have central inheritance mechanisms; checkpoint restoration refuses unsupported state; SQLite claims are transactional; rebuild effects default to refusal. The self-hosted compiler is a genuine alternative source implementation while the host VM remains required. [I: E10/E20/E30–E38/E44–E46]

Executed validation confirms basic evaluation, closures, optional rather than enforced runtime annotations, unknown workflow-dependency rejection, embedded environment denial, direct cache invalidation, virtual-clock advancement, and a small self-hosted compiler parity sample. A real child process was terminated after a persisted checkpoint: restart produced `before, between, between, after`. This establishes at-least-once post-checkpoint behavior for that case and demonstrates repeated external effects. [X: experiments.json, durable-experiment.json, selfhost-experiment.json]

The strongest adoption case is **Python-hosted, policy-mediated scripting and durable orchestration over registered handlers**, where the application accepts the runtime's supported continuation subset and manages idempotency and storage. The strongest unresolved concerns are policy parity across execution paths, external-effect fencing, cache publication concurrency, representation/serialization consistency, historical drift between implementations, and the operational burden of the companion ecosystem. [I/A: E17–E41/E55–E57]

Maturity is mixed: published releases, stability classifications and installed-artifact probes exist, but experimental annotations, goal pursuit, continuations and host dependencies remain. Version 6.7.0 does not establish production isolation, universal deterministic outcomes or distributed exactly-once effects. No full suite, installed PyPI artifact, external companion repositories or complete VM correctness proof was validated in this audit. Read AUDIT_COVERAGE.md for precise depth and omissions.''')
inv=json.loads((ART/'inventory.json').read_text())
table=chr(10).join('| '+k+' | '+str(v['files'])+' | '+f"{v['physical_lines']:,}"+' | '+f"{v['nonblank_lines']:,}"+' |' for k,v in inv['by_subsystem'].items() if v['files']>1)
write('REPOSITORY_INVENTORY','Repository inventory',f'''The tracked inventory contains **1,243 files**, **295,823 physical text lines** and **243,953 nonblank lines**. Python accounts for **695 files / 167,374 physical lines**; Nodus source accounts for **101 files / 10,011 physical lines**. These include tests, examples, generated mirrors and data; they are not production implementation counts. All paths, bytes and SHA-256 baselines are retained in artifacts/files.csv. [X]

| Boundary | Tracked files | Physical lines | Nonblank lines |
|---|---:|---:|---:|
{table}

The three production src packages together contain **60,773 physical lines**: nodus 55,938, nodus_lang_workflow 4,143 and nodus_lang_schema 692. The test classifier identifies 494 files and 100,055 lines, including package-local tests. Documentation dominates several aggregate counts; the changelog alone is 11,392 lines. Numbers measure maintained bytes, not architectural quality. [X]

The inventory uses Git-tracked paths, decoded UTF-8 with replacement, splitlines and nonblank counting. It does not pretend docstrings, embedded ND snippets, Python tables and executable statements can be separated by subtracting comment prefixes. Exact logical SLOC and handwritten origin remain U. Header-positive generated files are listed; generated package examples and llms copies are declared in packaging comments. [X/D: E01]

The working directory also contains ignored venvs, wheel/build directories, cached state, output files and other local artifacts. They were enumerated as environment context but excluded from source totals and not treated as releases or trustworthy dependencies. No tracked file contained NUL bytes under the inventory's binary heuristic; that is not a comprehensive file-format detector. No tracked native VM binary or vendored runtime was established. [X]

Subsystems: frontend grammar/AST and optional types; compiler/symbol/optimizer; VM and Python compilation fast path; runtime modules/cache/scheduler/continuations/policy; orchestration graph/state/lowering; services for host/agent/memory/server; CLI/LSP/DAP/testing; standard .nd facades; bundled workflow/schema Python packages. Root cli/task_graph/package_manager shims and src public facade preserve entry points. [I: E03–E19/E22–E29/E47–E60/E74–E78]

`packages/` contains ten immediate scaffold directories, not ten proven published products. Production companion APIs are primarily separate repositories. The installed distribution discovers all src packages and ships .nd stdlib, machine-readable docs, examples and staged-flip metadata. [I: E01/E55/E56; D: E57]

Current history is non-comparatively investigated at this commit; 1,017 HEAD-reachable commits were counted. The first commit is license-only, and the next introduces an existing language tree. Thus first public source history already follows some unobserved experimentation. [H/X: history.tsv, roots.txt]''')
write('LANGUAGE_IDENTITY_AND_DESIGN','Language identity and design','''Nodus is a dynamic, imperative, expression-capable scripting language with functions, lexical closures, mutable aggregate values, imports/exports, exceptions and cooperative coroutines. Optional annotations support a separate analyzer; execution does not enforce function annotation contracts. The audit's `fn f(x: int) -> int { return x }` accepted a string, while analyze_program rejected a statically mismatched annotated binding. This agrees with the specification, not a newly discovered type-safety defect. [I: E03–E09/E16/E70; X]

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

The current README explicitly excludes core LLM inference and assigns MCP/A2A protocols to companions. Claims that deterministic structure prevents models controlling sequencing require qualification: models/handlers can return data used by guards and dynamic paths; the runtime governs admissible scheduling, not the semantic correctness of every returned value. [I/D: E02/E23/E39/E42; A]''')
write('COMPILER_ARCHITECTURE','Compiler architecture','''The production entry is a Python package/CLI; the embedding entry is NodusRuntime.run_source. ModuleLoader orchestrates source identity, parsing, imports, metadata, compilation, optimization, bytecode caching and module execution. Compiler.compile_program creates a jump over function bodies, precompiles functions, emits top-level statements and HALT. This is a bytecode pipeline, not native code generation. [I: E01/E06/E10/E19/E58/E75]

```mermaid
flowchart TD
 A[CLI / REPL / embedding / server] --> B[ModuleLoader source and import resolution]
 B --> C[Regex lexer: Tok with positions]
 C --> D[Parser: AST and declaration validation]
 D --> T[Optional Analyzer via check/tooling]
 D --> E[Compiler: symbols, slots and upvalues]
 E --> F[Workflow/goal AST to maps and closures]
 F --> G[Tuple instruction stream + FunctionInfo + locations]
 G --> H[Optional bytecode optimizer]
 H --> J[VM stack/frame dispatch]
 H --> K[Eligible function compilation to Python]
 K --> L[Shared builtin/host dispatch policy]
 J --> L
 L --> M[Scheduler / task graph / workflow framework]
 M --> N[State / SQLite claims / checkpoints]
 B <--> Q[Module bytecode cache + dependency graph]
```

The Analyzer arrow is optional, not an execution prerequisite. The map/closure lowering is compiler work; scheduling and persistence are runtime work. The alternative Python path consumes bytecode and returns to the same policy dispatch for capability-bearing builtins. [I: E06/E09–E17/E22–E38]

| Stage / data | Input and output | Failure boundary and regression evidence |
|---|---|---|
| tokenize / Tok | Source to tokens with line/column | Lexical errors; lexer/selfhost-front-end tests |
| Parser / AST | Tokens to statement/expression/flow nodes | SyntaxError, duplicate names/missing dependency; E04/E26 |
| Symbols | Lexical scopes to local slots/upvalue identities | Reserved builtin prefix and capture restrictions; E07/E76 |
| Analyzer | AST annotations/expressions to inferred checks | TypeAnalysisError; optional, ANY loses information; E08/E09 |
| Compiler | AST to tuple instructions, functions and code_locs | Unsupported/syntactically invalid context; E06 |
| Flow lowering | Flow nodes to marked maps, state-init/step closures | State access, fold/barrier and inferred-edge checks; E22/E23 |
| Optimizer | Instructions and metadata to remapped instructions | Must preserve all jump/exception/function addresses; E11 |
| Cache reconstruction | Encoded primitives to ModuleBytecode | Envelope/version/hash checks, not a proof-carrying IR; E12/E20 |
| VM | Instructions, stack and frames to values/effects | Runtime errors, budget/deadline and host failures; E13–E17 |
| Module execution | Loaded definitions/exports and top-level execution | LiveBinding, cycles, source/cache identity; E10/E12 |

The token/parser representation and code-location tables directly support diagnostics, debugging and language-native line coverage. Positions must remain correct after optimization and cache restoration, not merely on a fresh compiler path. [I: E03/E11/E12/E48]

Workflow declarations validate dependency names at parse time. Cyclic declarations in the probe were accepted as values; runtime graph admission detects the cycle before work executes. Printing the returned error value still yielded outer run_source ok=True, because guest program execution succeeded. Therefore ok=True is not proof that the workflow succeeded. [I: E04/E24; X]

Correctness is principally regression/parity tested. The optimizer deliberately evaluates constant folds using VM handlers, reducing one kind of drift but correlating its oracle with the implementation it validates. No independently verified compiler IR, static stack proof or whole-program correctness theorem was established. Module cache payload validation is permissive reconstruction plus metadata/version checks; stored bytecode and continuations must be trusted as executable artifacts. [I/A: E11/E12/E20/E30]

The Python-function fast path introduces eligibility, instruction accounting, error-location, recursion-cap and suspension boundaries. A single 50-iteration probe returned the same output under all four optimize/compile-functions flag combinations; that is narrow evidence and does not prove every eligible function actually used the fast path. [I: E17/E64; X]''')
write('SELF_HOSTING_AND_BOOTSTRAP_AUDIT','Self-hosting and bootstrap audit','''Nodus has lexer, parser, compiler and optimizer implementations written in .nd under examples/selfhost. They execute on the Python-hosted production runtime. The production compiler remains Python; there is no requirement to download a pinned Nodus-native seed executable to build the Python package. The VM is not self-hosted. [I: E01/E44–E46; D: E02]

The selfhost_check tool compiles source through Python, then runs Nodus-authored compiler modules with registered host_source/host_emit/host_builtins functions. It compares tokens, AST and raw/optimized bytecode, including locations and explicit handling of float identity. Exact comparison distinguishes bool/int and signed zero; a looser frontend comparison has intentionally different number rules. [I: E44]

A controlled 37-character function/call sample produced matching token/AST/compiler/optimizer results under this harness: 20 tokens, 14 emitted instructions and 11 optimized instructions, with no reported disagreement. This establishes operational alternative compilation for that sample. It does not establish that the full compiler compiles itself equivalently, that every production feature is covered, or that a Nodus-native VM exists. [X: selfhost-experiment.json]

The harness separately records compile_unsupported and skipped/refused inputs; unsupported cases are not necessarily counted as disagreements. Consequently its exit code alone must not be reported as universal language equivalence. A meaningful parity report needs corpus size, source rejection, unsupported/skipped cases and exact comparison fields. The complete source corpus and self-source generations were not run here. [I: E44; U: full parity]

README performance figures say the Python compiler stays default because the self-hosted pipeline is slower, and dates that decision 29 November 2026. Those are documented measurements/motivation, not timings remeasured by this audit. The inspected fast-path implementation contains separate threshold measurements; none are generalized to current hardware. [D: E02/E17]

The architecture gives a second source implementation as a feasibility and drift check while avoiding interpreter-inside-interpreter VM execution. It also imposes paired maintenance: parser forms, symbol/capture behavior, tuple instructions, optimization and position metadata must evolve together. Shared runtime, builtin semantics and bytecode oracle remain correlated foundations. It is more independent than retesting one compiler with itself, less independent than a separately implemented execution stack. [I: E44–E46; A]

Current self-hosting serves design pressure, demonstration and differential verification, not a production bootstrap dependency. Python remains necessary for execution, package installation, host services, garbage collection and the optimized path. The exact first private self-hosting experiment and complete original motivation are U. Public file history and declared decisions can establish later milestones without converting a README claim into an operational proof. [H: history.tsv; D: E02]''')
write('INCREMENTAL_VERIFICATION_AUDIT','Incremental compilation and verification reuse','''Implemented reuse is module-bytecode caching and import dependency tracking. No definition-addressed semantic store, function-level proof reuse, dependency-selected test runner or cached test verdict system was established. Workflow dependency graphs are execution graphs, not compiler verification graphs. [I: E10/E20/E21/E24/E47; U for unsupported broader capabilities]

The cache filename key is SHA-256 over absolute module path plus mtime. **Validity also checks raw source SHA-256, bytecode format version, exact Nodus compiler version, module path, mtime and optimization mode.** It would be wrong to characterize the implementation as timestamp-only. The source copy passed direct hit, same-mtime content-edit invalidation and corrupt-envelope miss probes. [I: E20; X]

The envelope uses magic, format version, unkeyed SHA-256 checksum and marshal primitive payloads. This detects accidental corruption; it is not authenticity against someone able to rewrite cache data and recompute a checksum. marshal removes pickle's ordinary object-construction behavior but does not turn untrusted bytes into safe executable code. Bounds/resource robustness and arbitrary bytecode validation were not independently established. [I: E12/E20; A]

ModuleLoader gates both reading and writing on the supplied source really being the labeled file and on absence of a statement filter. It records AST-derived metadata needed on cache hits, including top-level main calls and externs. Optimized compiles are stored; debug/no-opt compiles do not replace ordinary entries. [I: E10]

The persistent dependency graph records module import paths, original import strings, resolved targets and compilation mtimes. Staleness recursively follows imports and re-runs current resolution to detect a newly preferred target. Missing graph/spec evidence forces reprocessing. Same-mtime source validity is separately checked in bytecode loading; the graph alone is not a complete content-addressed dependency proof. [I: E10/E21]

Concurrent publication is a meaningful weakness: bytecode writers use a shared `<key>.nbc.tmp`, write without a per-key lock and os.replace; dependency graph save rewrites JSON in place. Two concurrent writers can contend or expose partial graph data. A forced-overlap probe observed FileNotFoundError once, but subsequent attempts did not consistently reproduce it; this audit treats the general publication issue as implementation-supported risk with limited reproduction, not a quantified frequent failure. Corrupt graph JSON generally falls back to an empty graph, sacrificing reuse. [I: E20/E21; X: preliminary experiment artifact; U: complete race behavior]

Compiler validity binds the release version string, not a content hash of the development compiler's source. A compiler fix made without changing that version can leave cached bytecode acceptable. This is a structural development-cache limitation unless callers invalidate their caches. The isolated experiment did not mutate compiler code to demonstrate a stale execution. Python/marshal-version compatibility and all host configuration fingerprints were not established as complete. [I: E20; A]

A source/hash time-of-check-time-of-use window also deserves testing: compilation reads source earlier while write_cached_bytecode hashes the live file later. The read/source identity gate narrows the window but does not provide a filesystem snapshot/transaction. No stale-bytecode counterexample was demonstrated. [I: E10/E20; A]

These mechanisms are performance optimizations with conservative misses at inspected gates, not incremental semantic verification guarantees. Direct cache tests do not substitute for end-to-end warm/cold import-shadowing, source-race, optimizer and malformed-metadata campaigns. No such full campaign was executed. [X/U]''')
write('TESTING_AND_FORMAL_VERIFICATION','Testing and verification infrastructure','''The test tree combines Python unittest/pytest regression and integration tests, issue-specific fixtures, Nodus-native std:test execution, optional asynchronous/service tests, self-hosted compiler parity and installed-release probes. The tracked inventory identifies 483 files under tests, not a count of executed test cases. Existing evaluation records were treated as project evidence rather than independently passed gates. [I: E44/E47–E51/E61–E64/E72/E73]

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

Audit mistakes are retained explicitly: initial probes lacked tzdata under -S, several used invalid print/while syntax, and one assumed a nonexistent store.close() during harness cleanup. These were corrected in audit-owned files. They are not Nodus failures or passing evidence; preliminary logs remain labeled separately.''')
write('RUNTIME_ARCHITECTURE','Runtime and execution architecture','''Nodus executes tuple instructions in a Python stack/frame VM. FunctionInfo records entry addresses, parameters, local slots and capture metadata; Closure holds upvalue Cells. Coroutine suspension saves execution state, and the scheduler restores it. The host owns memory management and external service execution. No native machine-code backend or host-independent execution runtime was established. [I: E06/E07/E12–E17/E27/E28]

Execution paths differ materially. The low-level VM constructor is permissive for subprocess/network/environment by default; NodusRuntime denies those services by default and centralizes configuration for ordinary and derived/sweep VMs. CLI execution uses lower-level machinery. Server behavior adds request/session lifetimes and policies. A security statement must name its entry point. [I: E13/E18/E19/E38/E58/E68/E69; X: embedded env denial]

The optimized path compiles eligible bytecode functions into Python. It excludes suspension-sensitive calls and shares invoke_builtin for capability/rebuild enforcement. Python recursion depth, host exceptions, budgets and source locations still need parity testing. VM instruction dispatch is not equivalent to process isolation: arbitrary host callbacks execute trusted Python and can touch things the guest cannot. [I: E14/E17/E39]

Scheduler structure is a ready deque plus timer heap with a per-slice step allowance. Channels and waits park coroutines for named reasons; cancellation must wake and retire those states consistently. VirtualTimeSource implements both now and wait, so idle waiting advances simulated time. Wall-time event timestamps intentionally remain distinct from scheduling time. The probe advanced virtual time from 100 to 900 ms with wait(.8); it did not exhaust possible schedules. [I: E27–E29; X]

TaskGraph owns execution dependencies, readiness, outcomes, workers and state merges. Workflow state uses tracked/cloned values and explicit merge/fold policies; conflict detection is not a proof that arbitrary mutable host objects are race-free. A worker declaration requires an actual dispatcher rather than silently running in a promised environment. Runtime graph cycle validation occurs at graph admission. Deterministic graph sequencing does not make host/network/agent results deterministic. [I: E23–E25/E38/E39]

There are two important persistence models: workflow-step reconstruction/reentry and bare durable coroutine continuation restoration. A bare coroutine checkpoint serializes supported stack/frames/locals and code identity; normal workflow-step durability uses its runner/state model. Shared module aliases, captured cells, blocked external resources, unsupported live values and cross-module frames can prevent capture. Refusing such continuations is safer than silently changing identity semantics. [I: E30–E36]

SQLite uses transactionally checked process-exclusive claims; durable bindings renew their lease before mutation and stop on loss. Checkpoint state is persisted before the scheduler requeues the coroutine. That protects the run record, not an external service already invoked by a stale holder. External-effect fencing/idempotency needs cooperation from the provider. [I: E32/E34; A]

The real-crash probe terminated with os._exit(23) after checkpoint a, then restarted after the claim TTL using the same source/key. The effect log was `before, between, between, after`; resume returned ok=True. This proves process-restart persistence for a simple supported coroutine, including repeated work since the checkpoint. It does not validate power loss, every frame form, concurrent lease takeover, interrupted commits or multi-host operation. [X: durable-experiment.json]

Rebuild reloads stored source to reconstruct definitions/globals. A shared effect policy defaults to refuse top-level external effects; allow/warn are explicit overrides. Re-reading configuration can still produce different application state. Exact code fingerprints reject program mismatches, but imported sources/configuration, registered handlers and remote systems require their own continuity story. Continuations are executable control data: their trusted-store requirement is explicit and their fingerprint is not authentication of jump intent. [I: E30/E33; A]

Agent handler deadlines may abandon Python threads that remain active after a timeout; diagnostics record that condition. Cancellation cannot forcibly undo a network request or terminate arbitrary Python code safely. Process/thread cleanup, mutable MemoryStore state, fallback globals and request attribution are therefore operational responsibilities. [I: E19/E39/E40/E67–E69]

The latest release addresses output/session cross-talk with ContextVar-based output routing and per-session execution locks. These are concrete improvements, not evidence that every host-created thread automatically inherits run context. Host threads intentionally need attribution or returned output; a session ID is not an entire deployment authentication model. [I: E67–E69; D/H: E71]''')
write('STANDARD_LIBRARY_AND_ECOSYSTEM','Standard library and ecosystem','''The shipped language distribution includes .nd standard modules and Python builtin implementations, plus nodus_lang_workflow and nodus_lang_schema discovered under src. Most standard modules are thin language facades over native builtins; substantial scheduling, persistence, host effects and validation live in Python. A Nodus-authored facade should not be counted as an independently implemented HTTP client or database. [I: E01/E39–E43/E75/E78]

| Category | In-tree implementation | Dependencies / maturity boundary |
|---|---|---|
| Core collections/math/strings/JSON | .nd functions plus VM/Python builtins | Python values/numeric behavior; no proof of universal compatibility |
| Filesystem/env/subprocess | Standard facades and gated host builtins | Python/OS services and configured path/command policy |
| Time/async/channel | Builtins, scheduler and virtual clock | Cooperative semantics; host I/O can remain blocking |
| Agent/tool | Registered host callables, schemas and facades | No core LLM inference or autonomous tool selection |
| Memory/identity/effects | Python-backed storage/clone and registry APIs | Process-local defaults and optional persistent host stores |
| Retry/circuit breaker | Facades and companion bridges/fallbacks | Optional nodus-retry; absence is not full companion validation |
| Workflow persistence | Bundled Python framework; JSON and SQLite | SQLite transactions; schema/claim/rebuild obligations |
| Schema/contracts | Bundled host schema package | Optional schema dependency and protocol/handler correctness |
| HTTP/server | Optional httpx/FastAPI/uvicorn extras and stdlib server path | Different execution paths require separate testing |
| MCP/A2A/SDK/UI integrations | Claimed separate first-party projects | Not language core; external repos not deeply inspected |
| packages scaffolds | Python-first incubator projects | Presence/version metadata does not establish publication |

References E01/E37–E43/E55–E57/E68/E78. Categories not traced line by line remain sampled, not certified.

`packages/README.md` explicitly describes proposed incubators and canonical Python contracts for future wrappers. The sample nodus-http folder declares distribution name nodus-http-spec, not a guarantee it is the published companion users install. Directory count, distribution count and independently usable library count must therefore remain separate. There are ten immediate scaffold directories; the README's historic list names fewer, itself an example of why filesystem and publication evidence must be checked. [I: E55/E56; X: inventory]

Current public project metadata describes 36 PyPI projects counting nodus-lang, although one sentence calls them 36 standalone companions. This audit verified the current nodus-lang package metadata/release page only; it did not install or inspect all 35 other projects. The full ecosystem claim remains D. No functionality from sibling workspaces or authenticated private tools was attributed to core. [D: E02/E57; external metadata URLs in ledger]

The dependency footprint is small by default: tzdata plus conditional tomli, with optional extras for HTTP, server, schema and retry. This is not dependency-free portability: the isolated -S runtime could not construct without the declared tzdata package on Windows. Copying the installed pure-data tzdata package restored execution. That is an installation dependency, not a compiler defect. [I: E01; X]

Duplication exists at boundaries rather than proving unnecessary copies: root compatibility shims, source/bundled examples, doc-index mirrors, production/reference compilers, and host/native-library adapters. Some are deliberate distribution surfaces; drift protection matters more than raw duplicate counts. No full dependency-minimization or license provenance review was performed. [I: E01/E44–E46/E75/E77; A]

Ecosystem breadth creates pressure on core API changes because companions subclass/embed runtime behavior and optional installations change test reach. Downstream suite and constraint gates mitigate it, but broad unbounded companion ranges shift compatibility detection to testing rather than making it disappear. External release trains and source-versus-wheel mismatches remain structural costs. [I/D: E51/E65/E73; A]''')
write('TOOLING_AND_AGENT_INTEGRATION','Tooling, developer experience and agent integration','''The CLI composes parsing/execution/checking, formatting, disassembly, debugger/LSP servers, profiling, package management and workflow operations. The public entrypoint is nodus.cli.cli:main; root shims and sitecustomize provide development-source access. A REPL shares execution/module state; embedding returns structured Result data. These are independent paths that need consistent policy, error and import behavior. [I: E01/E19/E58/E74/E75/E77]

LSP and DAP implementations are in-tree Python services; the LSP explicitly describes itself as minimal stdio. Editor packaging and extensions are separate consumers. This audit inspected their boundaries, not every completion/debug operation or actual client integration. Formatter implementation and round-trip regressions matter because syntax-preserving-looking edits can drop newly added AST fields. [I: E59/E60; D: E65/E73]

Optional static type checks and source linting are developer tools, not universal execution restrictions. `nodus check` can reject mismatches the runtime accepts; an annotation is not a security policy. A debugger can disable bytecode optimization to retain statement positions. API discovery includes llms indexes, language docs, skills and runtime reflection. Mirrors shipped inside the package require explicit synchronization. [I: E01/E08–E11/E58; X: static/dynamic type probes]

AI integration needs five separate meanings:

- Agents writing Nodus: explicit skills, machine-readable docs, agent instructions and evaluations support authoring. [I/D: E02/E65]
- Agents executing Nodus: host applications can embed the runtime as a constrained execution tool. [I: E18/E19]
- Nodus coordinating agents: action/agent builtins dispatch registered names and participate in workflows. [I: E22/E39/E42]
- Nodus implementing autonomy: no inference/reasoning core was established; a goal loop is bounded orchestration over predicates/actions. [I: E26/E39; D: E02]
- Nodus delegating intelligence: hosts supply handlers, models, tool selection and service semantics. [I: E39/E42]

Agent-oriented documentation and explicit evaluation gates establish architectural influence from agent usability. They do not establish per-file AI authorship, autonomous intelligence or the correctness of generated guest code. References to creator intent and earlier audits remain claims to reconcile against source. No private work facts were consulted or copied. [I/D: E65; A]

The installed-artifact/source distinction is especially consequential here. A working tree CWD can load nodus.py or sitecustomize, so a nominal wheel test can exercise local source. CI and release probes explicitly move outside the checkout and verify resolved package identity. That is good defensive test design. Our probes used -I -S -B and a disposable src copy, so they validate source execution rather than claiming installed-package validation. [I: E49/E50/E77; X]

Developer tooling includes doc-code claims gates, package consumer fingerprints, dependent suites, staged flips and issue reproductions. The process documents failures of earlier gate assumptions rather than hiding them; the records are useful historical evidence but cannot certify today's entire workflow. No publish, migration, destructive cleanup, external message or source fix was performed. [I/D: E51–E53/E65/E66/E73]

Untested: interactive editor experience, profiler attribution, package resolution against live registries, all migration routes, external coding-agent evaluations and actual wheel installation. No usability benchmark or ecosystem-wide compatibility score is claimed.''')
write('DEVELOPMENT_HISTORY','Development history','''The clone has 1,017 HEAD-reachable commits. Raw commit subjects/dates and tag refs are saved in history.tsv and tags.txt. The root commit babbf9a on 12 March 2026 is license-only. da88df9 on 13 March introduces an already populated language/runtime/docs tree. Public Git therefore documents substantial subsequent evolution but not the earliest experiments or the exact first successful execution. [H/X]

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

The history supports reconstructing public changes and regression motivations but cannot prove private chronology, original intent, absence of abandoned private implementations, or authoring process. Fast version progression and later governance scores were not used as maturity proxies. Source-level evidence and executed probes govern the present assessment.''')
debts=[
('TD01','Optional types are not execution contracts','Intentional limitation','E08/E09/E18/E70','Annotations are accepted and preserved, but ordinary run_source accepts a string through an int-annotated function.','Dynamic runtime plus separately invoked analyzer.','Documented experimental tier; check can infer/reject some mismatches.','Hosts expecting annotations to validate untrusted handler data can run ill-typed values.','Structural unless a mandatory checked mode is introduced; X confirms behavior.'),
('TD02','Confinement varies by entry point','Intentional security boundary / integration risk','E13/E18/E19/E38/E58','VM defaults are permissive while NodusRuntime denies environment/network/process.','CLI authoring and embedded untrusted execution use different trust defaults.','Central embedded VM configuration, child authority/bounds inheritance and policy registry.','An integration using the low-level VM can unintentionally omit expected confinement.','Structural; no universal sandbox claim is justified.'),
('TD03','Timeout cannot terminate arbitrary Python effects','Structural runtime limitation','E39','Timed-out agent callbacks may leave abandoned threads still running.','Python callbacks and external requests are outside cooperative bytecode preemption.','Deadline handling, abandoned-call counters and operator visibility.','Work/effects can continue after a timeout; resource consumption accumulates.','Structural host obligation; not evidence timeout reporting itself is broken.'),
('TD04','At-least-once crash replay repeats effects','Documented execution contract','E30–E36/E41','Real process termination after a checkpoint produced a repeated between marker.','Checkpoint and external effect are not one distributed transaction.','Persist-before-requeue, transactional claims and effect-store/idempotency APIs.','A non-idempotent API can charge/send/change twice after a crash.','Structural; X establishes this simple case, not a violation of the stated contract.'),
('TD05','Exactly-once naming exceeds the default scope if read literally','Misinterpretation risk','E06/E41','Annotation performs resolve/pending/body/complete and defaults to instance-local bookkeeping; it is not distributed atomicity.','Convenient source annotation wraps effect management.','Compiler scope warning and host-injectable persistent store.','Concurrent/restarted work or an effect before complete can escape deduplication expectations.','Structural external transactional/fencing obligation.'),
('TD06','Continuations have a deliberately restricted live-state subset','Architectural limitation','E30/E31','Captured cells, module-sharing aliases, blocked resources and unsupported frames can refuse serialization.','Identity/resource semantics cannot be recovered from JSON values alone.','Explicit assess/capture refusal and program fingerprint validation.','A valid ordinary coroutine can fail only when checkpointing; recovery surface is narrower than source language.','Structural subset; individual missing supported forms may be transitional.'),
('TD07','Persistent control data is trusted executable state','Security assumption','E20/E30','Continuation instruction pointers and cached bytecode are not authenticated semantic proofs.','Restoration needs saved control positions and avoids full recomputation.','Version/fingerprint/checksum and controlled store requirements.','An attacker controlling the store can redirect execution; checksum is not provenance.','Structural storage access/control obligation; no bypass was attempted.'),
('TD08','Rebuild can depend on changing external context','Unverified semantic risk','E10/E30/E33','Source reconstruction binds globals anew; read effects may be allowed and configuration can differ.','Whole-process globals and host resources are not entirely serialized.','Default refuse for effectful top-level calls; stored source and code identity.','A restored position can observe different config/handlers or imports.','Structural determinism boundary; comprehensive continuity testing remains U.'),
('TD09','Cache publication lacks same-key writer isolation','Implementation-supported concurrency risk','E20/E21','One .nbc.tmp filename per cache key and direct deps.json writes lack a visible per-key transaction.','Simple local performance cache design.','Atomic final cache replace and corrupt-cache misses; graph rebuild after parse error.','Writer errors, lost graph updates or repeated recompilation. One forced overlap failed; repeats were inconsistent.','Local implementation debt; quantify on real parallel compiles before severity escalation.'),
('TD10','Development compiler changes share a release-version cache identity','Cache limitation / inference','E20','Cache binds __version__, not production compiler source hash.','Release-oriented cache invalidation is cheaper and simpler.','Version changes invalidate; manual cache clear; source payload hashes.','Same-version compiler edits can leave old compiled artifacts eligible.','Structural key choice; no stale execution demonstrated here.'),
('TD11','Reference parity can exclude unsupported inputs','Verification-scope risk','E44–E46','Harness reports unsupported/skipped inputs separately from disagreements.','Reference implementation and production language evolve together.','Exact comparisons for supported cases; explicit unsupported reporting.','An all-green exit can be overstated as universal self-hosting equivalence.','Structural corpus/coverage obligation, not an assertion that observed matching bytecode is false.'),
('TD12','Multiple optimized execution paths multiply parity obligations','Accepted complexity','E11/E14/E15/E17/E64','VM handler table/fast dispatch and bytecode-to-Python execution coexist.','Runtime throughput and self-hosted compiler performance.','Shared builtin chokepoint, VM-based constant-fold semantics and engine tests.','Error/step/suspension/accounting divergence can affect both safety and observability.','Structural; individual mismatches are transitional.'),
('TD13','Mutable memory/session and output state need explicit concurrency ownership','Structural integration risk','E40/E67–E69','MemoryStore is mutable; global fallbacks exist; sessions use locks and output uses run context.','Embedders and concurrent server requests share a process.','Per-runtime store, per-session lock, ContextVar output routing, central host-state inheritance.','Cross-run attribution or lost updates if integrations bypass these owners.','Structural; current release fixes do not prove all sharing safe.'),
('TD14','Publication/source identity can invalidate a green gate','Known historical validation hazard','E01/E49/E50/E65/E77','Root shim and sitecustomize can make a wheel interpreter import working source.','Developer convenience and editable installations.','Outside-CWD --require-installed probes and isolated installed-suite copies.','Tests can certify source rather than the wheel users receive.','Transitional gate hardening plus structural packaging vigilance.'),
('TD15','Ecosystem claims exceed in-tree inspection','Evidence/ownership limitation','E55–E57','Ten incubator directories and separate companion publications represent different artifacts.','Python-first incubators precede/follow separate package releases.','Companion registry, dependent suites and consumer fingerprint gates.','Core users can attribute external or scaffold capabilities to the base language.','Structural cross-repo release coordination obligation.'),
('TD16','Stage-era comments and catalogs can drift from implementation','Documentation debt','E32/E55/E65/E66','durable.py still says clock continuity/sweeps are not yet present, while later functions/history implement them.','Staged delivery leaves phase-specific commentary behind.','Doc-code gates, release probes and history records.','Readers misclassify completed features or follow obsolete operational assumptions.','Transitional prose debt; instructions themselves are evidence to verify.'),
]
text='Entries separate confirmed behavior from inference. Priority is consequence-dependent, not inferred from TODO counts. No fixes, issues or PRs were created. Each entry includes issue, location/evidence, apparent cause, contributing choice, mitigation, consequence and classification.\n\n'
for key,title,kind,refs,issue,cause,mit,conseq,horizon in debts:
 text+=f'## {key}: {title}\n\n- Classification: {kind}.\n- Location/evidence: {refs}, resolved in EVIDENCE_LEDGER.md.\n- Issue: {issue}\n- Cause/contributing architecture: {cause}\n- Current mitigation: {mit}\n- Consequence: {conseq}\n- Horizon/evidence limit: {horizon}\n\n'
write('TECHNICAL_DEBT_REGISTER','Technical debt register',text)
write('ARCHITECTURAL_RISK_REGISTER','Architectural risk register','''No numerical likelihood is justified by this bounded audit. Priorities apply when a consumer relies on the guarantee named. Detailed cause/mitigation/classification are in the referenced debt entries.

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

No claim of an exploitable security bypass, cryptographic weakness or complete confinement is made. Capability checks constrain guest dispatch; trusted Python handlers, OS privileges and storage access remain in the deployment's trusted base. Durability's supported subset and type-checker optionality are intentional contracts, not defects by themselves.''')
write('RELEASE_AND_MATURITY_ASSESSMENT','Release engineering and operational maturity','''The source distribution identifies version 6.7.0, Python >=3.10 and a Beta development classifier. The stability index separately labels core syntax Stable, many workflow features Mostly Stable, and annotations, durable coroutines, goal pursuit and other surfaces Experimental. A major version number therefore cannot be used as a blanket stable-language or stable-durable-format guarantee. [I/D: E01/E52/E53]

CI includes security tests, Python unit/integration gates, source-format/type/lint checks, wheel building, installed release-claims probes and a Python 3.10 floor smoke job. It pins action revisions. This is stronger operational evidence than source tests alone, but configuration is not a passing log for this exact commit. The complete target/version/extra matrix and all downstream installed suites were not executed here. [I: E50/E51]

Packaging ships stdlib ND files, examples, llms index and staged metadata. Missing package-data and source-shadowing hazards are explicitly guarded by installed-path checks. Independent validation must still hash/download the exact wheel, verify its metadata/import origin and execute the intended optional extras. Our source-copy probes cannot substitute for that artifact validation. [I: E01/E49/E50/E77; X/U]

The live project release page identifies v6.7.0 as an immutable security release addressing output/session attribution, and PyPI metadata describes the current package. These confirm public distribution claims at the metadata level; no archive download/signature/attestation check or clean PyPI installation was performed. A signed GitHub commit does not itself authenticate the built wheel's provenance. [External primary links in ledger; D/U]

Historical evolution includes staged breaking behaviors taking effect in 6.0.0, surface-level compatibility classifications, migration guides, issue-specific regressions and first-party dependent-suite checks. That supports meaningful operational learning rather than merely feature-count growth. Existing creator scores and release evaluations were not accepted as an independent maturity score. [I/D/H: E51–E53/E65/E66/E71/E73]

External guarantees reasonably supported: versioned package metadata, documented surface tiers, Python host execution, explicit embedded default denials, local module caching, supported-subset checkpoint recovery and structured diagnostics. Guarantees not established: hostile-code isolation equivalent to an OS sandbox, forced termination of host callbacks, deterministic external outcomes, complete compiler parity, full schema/type enforcement, distributed exactly-once side effects, universal continuation migration or audited production operation. [I/X/A: E13–E43]

Operational assessment: a usable published beta runtime with substantive recovery/policy infrastructure and a mixture of stable and experimental surfaces. It is a plausible dependency for controlled Python-hosted orchestration when operators test their exact workload and own idempotency/storage/handler isolation. No production incident baseline, independent security review or long-running multi-tenant reliability evidence was established; absence of such evidence here is not proof those activities never occurred. [A/U]''')
write('EMPIRICAL_VALIDATION_REPORT','Empirical validation report','''All experiments used commit 6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c / source version 6.7.0. Host: Windows AMD64, build 26100, CPython 3.11.9. Raw commands, exits, stdout/stderr and full result objects are in artifacts/experiments.json, durable-experiment.json and selfhost-experiment.json. Scripts and exact guest source are retained beside this report.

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

Not run: full unittest/pytest suites, optional server/network/dependent suites, malicious-input sandbox escapes, clean wheel/PyPI install, reproducible builds, full self-compilation, full warm/cold import matrix, all continuation shapes, multi-host leases or real external-service transactions. They require additional controlled dependencies/time/platforms and were not represented as passing. Further repetition of passing basics was avoided; no timing figures from these probes were used as performance claims.''')
write('CLAIMS_VS_IMPLEMENTATION','Claims versus implementation','''| Claim or interpretation | Classification | Evidence-based reconciliation |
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

Rows labeled C often reject a tempting interpretation rather than accusing the project of making it. The current README and stability/spec documents already qualify many of these boundaries. Those qualifications are preserved even where they make a simpler favorable or unfavorable verdict impossible.''')
write('AUDIT_COVERAGE','Audit coverage and limitations','''The investigation progressed from tracked inventory and boundaries through entry tracing, implementation sampling, dependency analysis, historical reconstruction, documentation reconciliation, test machinery review, risk registration, controlled execution and synthesis. Raw inventory/history and inspection excerpts were retained during the work. Full requested topic coverage means each topic receives an evidence disposition, not that every line was audited.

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

Important remaining evidence: exact-wheel isolated install, full mandatory+optional tests, all supported-construct selfhost parity, end-to-end cache mutation/import-shadowing histories, concurrent policy/claim takeover tests, continuation drift/refusal corpus, real provider idempotency/fencing tests, and sustained multi-tenant service operation. This audit provides an architectural map and bounded validation, not exhaustive assurance.''')
write('FINAL_ARCHITECTURAL_ASSESSMENT','Final architectural assessment','''Nodus is a Python-hosted language/runtime stack with real syntax, compilation, closures and VM execution around a larger orchestration framework. Its distinct language identity is justified by implementation: workflow/goal declarations are parsed and validated, rewritten into controlled state/step representations, and compiled into its own instruction model. Calling it only a library would miss that front end and execution semantics; calling all of its services language guarantees would miss the runtime/host boundaries. [I: E03–E28; X]

Why it appears built this way: the architecture moves sequencing, state, diagnostic structure and supervised execution into reusable machinery while leaving application intelligence and external capabilities with a host. A Python implementation makes integration and service adaptation straightforward; an ND reference compiler tests whether the language's abstraction level is expressive enough to implement its own frontend. These are supported engineering motives, not proof of every original private decision. [I/D: E02/E18/E22/E39/E44; A]

The practical language leverage is early structural checking plus standardized lowering and execution. Authors can declare dependent steps, manipulate lexical values, suspend coroutines, register tools and persist supported continuations without inventing their own syntax or scheduling API discipline. Missing dependency names become parse errors. Explicit compiler-reserved calls prevent guest names shadowing injected machinery. These are meaningful enforceable abstractions even though their constituent ideas are conventional. [I/X: E04/E06/E07/E22/E76]

The strongest engineering decisions are conservative refusal and centralized ownership: content-validated module caches; import resolution revalidation; one embedded VM factory; shared authority/budget inheritance; one optimized/interpreted builtin policy chokepoint; explicit continuation obstacles; transactional SQLite claims; persist-before-requeue checkpoints; and installed-artifact identity checks. Each directly addresses a failure boundary exposed by the system's architecture. [I: E10/E14/E19–E21/E30–E38/E49/E50]

The most consequential weaknesses are also architectural. Code/global reconstruction is sensitive to environment and host identity. Python callbacks cannot be fully preempted or rolled back. Several execution engines and representations must agree about policies, source locations, frames, budgets and errors. Persistent control data needs trusted storage. Companion packages and source/reference/installed artifacts create compatibility paths a single unit suite cannot certify. Caches currently have simple concurrent publication paths. [I/A: E11–E21/E30–E44/E55–E69]

What has genuinely been solved in bounded evidence: a working distinct language compiler/VM; basic closures/evaluation; optional analyzer checks; early unknown-dependency rejection; policy-mediated embedded execution; valid cache invalidation cases; a functional selfhost sample; and supported-subset checkpoint recovery after real process death. The latter is stronger than merely saving a status file: restored execution continued after the saved checkpoint. It also visibly repeated effects in the unsaved segment. [X: experiment artifacts]

What remains unsolved or unestablished: universal production/reference equivalence, independent compiler correctness, forced cancellation of arbitrary handlers, complete host isolation, durable capture of all language values, seamless reconstruction after arbitrary code/configuration changes, deterministic external outcomes and distributed exactly-once effects. Optional annotations and explicit experimental surfaces should not be promoted into stronger contracts. [I/D/U: E02/E08/E17/E30–E43/E52]

Complexity removed from applications includes parsing/checking a work description, common coroutine/channel/task scheduling, persistent run/claim/checkpoint bookkeeping and standardized diagnostics/policy dispatch. Complexity transferred rather than removed includes external idempotency, transaction/fencing design, trusted handler semantics, process isolation, host resource cleanup, authenticated storage, schema design and operational migrations. [A grounded in E18–E43]

Transitional debt includes stale stage commentary, individual dropped-field/parser/optimizer fixes, package-data defects and incomplete supported constructs. Structural obligations include dynamic-type validation where needed, multi-path policy parity, continuation identity, host callback cancellation, cache freshness/publication, selfhost maintenance and cross-repository compatibility. More features do not retire those obligations. [TD01–TD16]

Operational maturity is a published beta with explicitly mixed surface stability and substantive testing/recovery machinery. An external developer has a compelling adoption reason when they want a scriptable, supervised orchestration layer inside a Python host and can own the supported subset, effect idempotency and handler/storage operations. Adoption is less compelling when a stable universal type contract, hostile-code sandbox, host-independent binary or full distributed-execution guarantee is the primary requirement. [I/D/A: E01/E52/E53]

Stronger guarantees would require exact published-artifact execution, complete corpus/skip-aware parity reports, all-path policy and budget tests, concurrent cache/lease/fencing campaigns, adversarial continuation/corruption tests, explicit environment/handler pinning, independent downstream coverage and sustained operational evidence. Existing creator evaluations, version numbers and green internal gates cannot substitute for these. [A/U]

The central differentiator supported here is coherent integration of a small language with supervised and durable host execution. Claims of autonomous intelligence, universally deterministic applications, complete self-hosted independence or exactly-once external outcomes remain unsupported as broad guarantees. The architecture is useful on its own terms; its boundaries must remain part of the adoption decision.''')
ledger='# Evidence ledger\n\n'+HEADER+'Source ranges are pinned to the audited commit. Code excerpts establish mechanisms; policy/spec prose is D unless independently traced/executed. Whole-file citations mark subsystem owners, not a claim every line received manual review.\n\n'
ctx=[]
for key,(path,lo,hi,claim) in E.items():
 url=f'https://github.com/Masterplanner25/Nodus/blob/{SHA}/{path}#L{lo}-L{hi}'
 ledger+=f'## {key}\n\n- Source: [{path}:{lo}–{hi}]({url})\n- Subject: {claim}.\n- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.\n\n'
 lines=(ROOT/path).read_text(encoding='utf-8-sig',errors='replace').splitlines()
 ctx.append(f'## {key}: {path}:{lo}-{hi}\n'+chr(10).join(f'{i}: {lines[i-1]}' for i in range(lo,hi+1)))
ledger+='''## Execution and forensic artifacts

- X01 inventory: artifacts/files.csv and inventory.json; script audit.py; original source hashes and exact tracked counts.
- X02 basic/cache/type/flow/policy/clock probes: artifacts/experiments.json; scripts probes.py/run_probes.py. Source copy, commands, version, output and limitations retained.
- X03 process-death recovery: artifacts/durable-experiment.json; scripts durable_probe.py/run_durable_probe.py; SQLite and host-effect log in artifacts/disposable.
- X04 selfhost sample: artifacts/selfhost-experiment.json; scripts selfhost_probe.py/run_selfhost_probe.py; harness copied from tracked tools/selfhost_check.py.
- X05 preliminary attempts: experiments-missing-tzdata.json and experiments-invalid-probe-syntax.json; durable-experiment-cleanup-error.json. Do not treat harness errors as product failures.
- X06 final tracked integrity and citation validation: artifacts/integrity-final.json; validate_audit.py.
- H01 full captured HEAD log: artifacts/history.tsv; roots.txt and tags.txt. Source first-tree and selected milestone commands are described in DEVELOPMENT_HISTORY.md; commit IDs resolve through this repository's Git history.

## Public external checks

- [PyPI core metadata](https://pypi.org/pypi/nodus-lang/json): current package/version and ecosystem claims, metadata only; no installation or all-companion verification.
- [GitHub releases](https://github.com/Masterplanner25/Nodus/releases): v6.7.0 public release/security provenance description, metadata only. An immutable release or signed commit does not prove wheel reproducibility.

External pages may change. All implementation conclusions are scoped to the pinned local source. No new GitHub issue, comment, release, PR or remote mutation was made. No cryptanalytic investigation was conducted.
'''
(OUT/'EVIDENCE_LEDGER.md').write_text(ledger,encoding='utf-8')
(ART/'cited-source-context.txt').write_text(chr(10).join(ctx),encoding='utf-8')
print('Wrote',len(list(OUT.glob('*.md'))),'Markdown files; ledger entries:',len(E))

