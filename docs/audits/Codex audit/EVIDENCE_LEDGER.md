# Evidence ledger

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

Source ranges are pinned to the audited commit. Code excerpts establish mechanisms; policy/spec prose is D unless independently traced/executed. Whole-file citations mark subsystem owners, not a claim every line received manual review.

## E01

- Source: [pyproject.toml:1–115](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/pyproject.toml#L1-L115)
- Subject: Distribution, dependencies and packaging.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E02

- Source: [README.md:1–302](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/README.md#L1-L302)
- Subject: Current identity and self-hosting claims.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E03

- Source: [src/nodus/frontend/lexer.py:1–618](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/frontend/lexer.py#L1-L618)
- Subject: Regex tokenizer and keywords.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E04

- Source: [src/nodus/frontend/parser.py:1008–1048](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/frontend/parser.py#L1008-L1048)
- Subject: Parser and declaration dependency checking.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E05

- Source: [src/nodus/frontend/ast/ast_nodes.py:1–647](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/frontend/ast/ast_nodes.py#L1-L647)
- Subject: Canonical AST forms.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E06

- Source: [src/nodus/compiler/compiler.py:540–775](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/compiler/compiler.py#L540-L775)
- Subject: Program/function compilation and annotation lowering.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E07

- Source: [src/nodus/compiler/symbol_table.py:1–314](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/compiler/symbol_table.py#L1-L314)
- Subject: Symbols, local slots and upvalues.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E08

- Source: [src/nodus/frontend/type_system.py:1–117](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/frontend/type_system.py#L1-L117)
- Subject: Annotation vocabulary and ANY.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E09

- Source: [src/nodus/tooling/analyzer.py:1–363](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/tooling/analyzer.py#L1-L363)
- Subject: Optional static analysis.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E10

- Source: [src/nodus/runtime/module_loader.py:330–585](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/module_loader.py#L330-L585)
- Subject: Cache identity, compilation and module loading.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E11

- Source: [src/nodus/compiler/optimizer.py:1–555](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/compiler/optimizer.py#L1-L555)
- Subject: Bytecode optimization and address remapping.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E12

- Source: [src/nodus/runtime/module.py:1–145](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/module.py#L1-L145)
- Subject: ModuleBytecode version and serialized FunctionInfo.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E13

- Source: [src/nodus/vm/vm.py:200–430](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/vm/vm.py#L200-L430)
- Subject: Permissive low-level VM constructor and initialization.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E14

- Source: [src/nodus/vm/vm.py:3624–3698](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/vm/vm.py#L3624-L3698)
- Subject: Shared builtin policy/rebuild chokepoint.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E15

- Source: [src/nodus/vm/vm.py:5440–5820](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/vm/vm.py#L5440-L5820)
- Subject: Instruction dispatch and execute/run.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E16

- Source: [src/nodus/vm/types.py:1–120](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/vm/types.py#L1-L120)
- Subject: Cells, closures, cross-module proxy and records.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E17

- Source: [src/nodus/vm/pycompile.py:1–120](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/vm/pycompile.py#L1-L120)
- Subject: Bytecode-to-Python fast execution, eligibility and policy routing.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E18

- Source: [src/nodus/runtime/embedding.py:283–380](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/embedding.py#L283-L380)
- Subject: Embedded constructor defaults.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E19

- Source: [src/nodus/runtime/embedding.py:1104–1485](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/embedding.py#L1104-L1485)
- Subject: run_source and central VM configuration.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E20

- Source: [src/nodus/runtime/bytecode_cache.py:1–218](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/bytecode_cache.py#L1-L218)
- Subject: Path/mtime key, content/compiler validation and shared temp writer.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E21

- Source: [src/nodus/runtime/dependency_graph.py:1–115](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/dependency_graph.py#L1-L115)
- Subject: Persistent module import graph.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E22

- Source: [src/nodus/orchestration/workflow_lowering.py:105–365](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/orchestration/workflow_lowering.py#L105-L365)
- Subject: Workflow/goal AST to map/closures and inferred edges.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E23

- Source: [src/nodus/orchestration/workflow_lowering.py:899–1067](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/orchestration/workflow_lowering.py#L899-L1067)
- Subject: Runtime workflow-to-graph conversion.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E24

- Source: [src/nodus/orchestration/task_graph.py:907–1055](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/orchestration/task_graph.py#L907-L1055)
- Subject: Runtime dispatcher and cycle admission.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E25

- Source: [src/nodus/orchestration/workflow_state.py:1–588](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/orchestration/workflow_state.py#L1-L588)
- Subject: Tracked state, cloning and merge policies.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E26

- Source: [src/nodus/frontend/goal_validation.py:1–208](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/frontend/goal_validation.py#L1-L208)
- Subject: Syntactic and conservative stopping-condition validation.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E27

- Source: [src/nodus/runtime/coroutine.py:1–156](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/coroutine.py#L1-L156)
- Subject: Continuation fields and blocked-reason vocabulary.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E28

- Source: [src/nodus/runtime/scheduler.py:1–115](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/scheduler.py#L1-L115)
- Subject: Cooperative ready/timer queues and clocks.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E29

- Source: [src/nodus/runtime/time_source.py:1–130](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/time_source.py#L1-L130)
- Subject: Host versus virtual time.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E30

- Source: [src/nodus/runtime/continuation.py:1–260](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/continuation.py#L1-L260)
- Subject: Capture/restore format, code identity and trusted-storage caveat.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E31

- Source: [src/nodus/runtime/durability.py:1–110](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/durability.py#L1-L110)
- Subject: Serialization suitability and explicit obstacles.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E32

- Source: [src/nodus/runtime/durable.py:1–462](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/durable.py#L1-L462)
- Subject: Durable launch, claims, checkpoint persistence and clock restoration.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E33

- Source: [src/nodus/runtime/rebuild_effects.py:1–136](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/rebuild_effects.py#L1-L136)
- Subject: Refuse/warn/allow policy for source reconstruction.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E34

- Source: [src/nodus_lang_workflow/store.py:1331–1660](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus_lang_workflow/store.py#L1331-L1660)
- Subject: SQLite process-exclusive claims and transaction methods.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E35

- Source: [src/nodus_lang_workflow/store.py:690–1055](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus_lang_workflow/store.py#L690-L1055)
- Subject: JSON local store and lock/write paths.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E36

- Source: [src/nodus_lang_workflow/runner.py:1–1666](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus_lang_workflow/runner.py#L1-L1666)
- Subject: Workflow framework orchestration and persistence owner.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E37

- Source: [src/nodus/runtime/capability.py:1–1268](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/capability.py#L1-L1268)
- Subject: Capability vocabulary, floor and policy.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E38

- Source: [src/nodus/runtime/capability.py:1034–1184](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/capability.py#L1034-L1184)
- Subject: Central child authority/budget inheritance.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E39

- Source: [src/nodus/services/agent_runtime.py:1–150](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/services/agent_runtime.py#L1-L150)
- Subject: Host handler registry and abandoned-call behavior.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E40

- Source: [src/nodus/services/memory_runtime.py:1–155](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/services/memory_runtime.py#L1-L155)
- Subject: Copying memory store and process fallback.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E41

- Source: [src/nodus/builtins/effects_module.py:1–85](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/builtins/effects_module.py#L1-L85)
- Subject: Effect bookkeeping and optional companion fallback.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E42

- Source: [src/nodus/stdlib/agent.nd:1–15](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/stdlib/agent.nd#L1-L15)
- Subject: Thin standard facade for host agent dispatch.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E43

- Source: [src/nodus/stdlib/effects.nd:1–23](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/stdlib/effects.nd#L1-L23)
- Subject: Thin effect-store standard facade.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E44

- Source: [tools/selfhost_check.py:1–506](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tools/selfhost_check.py#L1-L506)
- Subject: Compiler equivalence harness, exact equality and unsupported disposition.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E45

- Source: [examples/selfhost/compiler.nd:1–2344](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/examples/selfhost/compiler.nd#L1-L2344)
- Subject: Nodus-authored compiler reference.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E46

- Source: [examples/selfhost/parser.nd:1–1466](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/examples/selfhost/parser.nd#L1-L1466)
- Subject: Nodus-authored parser reference.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E47

- Source: [src/nodus/testing/runner.py:1–130](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/testing/runner.py#L1-L130)
- Subject: Native test result, hooks and async error attribution.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E48

- Source: [src/nodus/testing/coverage.py:1–120](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/testing/coverage.py#L1-L120)
- Subject: Source-line observation and location-derived denominator.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E49

- Source: [tests/eval/release_claims_probe.py:1–100](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/eval/release_claims_probe.py#L1-L100)
- Subject: Behavior/prose release probes and independent installed-path checks.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E50

- Source: [.github/workflows/ci.yml:1–273](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/.github/workflows/ci.yml#L1-L273)
- Subject: CI source and installed-wheel validation.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E51

- Source: [tools/check_dependent_suites.py:1–359](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tools/check_dependent_suites.py#L1-L359)
- Subject: Downstream suite gate.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E52

- Source: [docs/governance/LANGUAGE_STABILITY_INDEX.md:1–328](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/docs/governance/LANGUAGE_STABILITY_INDEX.md#L1-L328)
- Subject: Per-surface declared stability.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E53

- Source: [docs/governance/COMPATIBILITY_MODEL.md:1–289](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/docs/governance/COMPATIBILITY_MODEL.md#L1-L289)
- Subject: Declared compatibility model.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E54

- Source: [SECURITY.md:1–72](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/SECURITY.md#L1-L72)
- Subject: Security reporting policy.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E55

- Source: [packages/README.md:1–18](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/packages/README.md#L1-L18)
- Subject: Incubator explicitly distinct from published products.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E56

- Source: [packages/nodus-http/pyproject.toml:1–32](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/packages/nodus-http/pyproject.toml#L1-L32)
- Subject: Example Python-first incubator spec package.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E57

- Source: [docs/ecosystem/COMPANION_REPOS.md:1–567](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/docs/ecosystem/COMPANION_REPOS.md#L1-L567)
- Subject: Companion repository ownership/catalog evidence only.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E58

- Source: [src/nodus/cli/cli.py:1–100](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/cli/cli.py#L1-L100)
- Subject: CLI dispatch integration.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E59

- Source: [src/nodus/lsp/server.py:1–100](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/lsp/server.py#L1-L100)
- Subject: Minimal stdio LSP implementation.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E60

- Source: [src/nodus/tooling/formatter.py:1–927](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/tooling/formatter.py#L1-L927)
- Subject: Formatter implementation.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E61

- Source: [tests/test_continuation_roundtrip.py:1–95](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/test_continuation_roundtrip.py#L1-L95)
- Subject: Continuation and cross-process regression design.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E62

- Source: [tests/test_durable_spawn.py:1–95](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/test_durable_spawn.py#L1-L95)
- Subject: Real-crash regression design.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E63

- Source: [tests/test_bytecode_cache.py:1–100](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/test_bytecode_cache.py#L1-L100)
- Subject: Cache regression coverage.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E64

- Source: [tests/test_pycompile.py:1–90](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/test_pycompile.py#L1-L90)
- Subject: Alternative engine regression tests.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E65

- Source: [CLAUDE.md:1–813](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/CLAUDE.md#L1-L813)
- Subject: Agent/development workflow, historical validation hazards.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E66

- Source: [src/nodus_lang_workflow/CLAUDE.md:1–113](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus_lang_workflow/CLAUDE.md#L1-L113)
- Subject: Documented store migration and operational limitations.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E67

- Source: [src/nodus/support/run_output.py:1–123](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/support/run_output.py#L1-L123)
- Subject: Per-run output attribution.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E68

- Source: [src/nodus/services/server.py:1–130](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/services/server.py#L1-L130)
- Subject: Service host execution boundary.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E69

- Source: [src/nodus/runtime/sessions.py:1–111](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/runtime/sessions.py#L1-L111)
- Subject: Session runtime state.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E70

- Source: [docs/language/LANGUAGE_SPEC.md:1–1210](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/docs/language/LANGUAGE_SPEC.md#L1-L1210)
- Subject: Specification and dynamic annotation semantics.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E71

- Source: [CHANGELOG.md:1–160](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/CHANGELOG.md#L1-L160)
- Subject: Historical release claims; independently checked only where stated.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E72

- Source: [tests/CLAUDE.md:1–213](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tests/CLAUDE.md#L1-L213)
- Subject: Testing environment and flake methodology.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E73

- Source: [tools/CLAUDE.md:1–242](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/tools/CLAUDE.md#L1-L242)
- Subject: Installed and consumer gates.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E74

- Source: [src/nodus/tooling/runner.py:1–115](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/tooling/runner.py#L1-L115)
- Subject: CLI/tool execution helpers.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E75

- Source: [src/nodus/__init__.py:1–63](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/__init__.py#L1-L63)
- Subject: Public Python facade.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E76

- Source: [src/nodus/builtins/nodus_builtins.py:1–90](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus/builtins/nodus_builtins.py#L1-L90)
- Subject: Reserved compiler builtin prefix.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E77

- Source: [sitecustomize.py:1–11](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/sitecustomize.py#L1-L11)
- Subject: Source-shadowing development hook.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## E78

- Source: [src/nodus_lang_schema/contracts.py:1–66](https://github.com/Masterplanner25/Nodus/blob/6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c/src/nodus_lang_schema/contracts.py#L1-L66)
- Subject: Bundled schema/host contract layer.
- Evidence class: I for named implementation mechanisms; D for documentary assertions. Specific report classifications take precedence.

## Execution and forensic artifacts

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
