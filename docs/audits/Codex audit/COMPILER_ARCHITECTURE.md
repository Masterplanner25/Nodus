# Compiler architecture

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The production entry is a Python package/CLI; the embedding entry is NodusRuntime.run_source. ModuleLoader orchestrates source identity, parsing, imports, metadata, compilation, optimization, bytecode caching and module execution. Compiler.compile_program creates a jump over function bodies, precompiles functions, emits top-level statements and HALT. This is a bytecode pipeline, not native code generation. [I: E01/E06/E10/E19/E58/E75]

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

The Python-function fast path introduces eligibility, instruction accounting, error-location, recursion-cap and suspension boundaries. A single 50-iteration probe returned the same output under all four optimize/compile-functions flag combinations; that is narrow evidence and does not prove every eligible function actually used the fast path. [I: E17/E64; X]
