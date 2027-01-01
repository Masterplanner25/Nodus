# Tooling, developer experience and agent integration

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The CLI composes parsing/execution/checking, formatting, disassembly, debugger/LSP servers, profiling, package management and workflow operations. The public entrypoint is nodus.cli.cli:main; root shims and sitecustomize provide development-source access. A REPL shares execution/module state; embedding returns structured Result data. These are independent paths that need consistent policy, error and import behavior. [I: E01/E19/E58/E74/E75/E77]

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

Untested: interactive editor experience, profiler attribution, package resolution against live registries, all migration routes, external coding-agent evaluations and actual wheel installation. No usability benchmark or ecosystem-wide compatibility score is claimed.
