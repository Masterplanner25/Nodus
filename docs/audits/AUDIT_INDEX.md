# Audit Prompt Index

Reusable evaluation prompts for auditing a language runtime. Each prompt is
language-agnostic — applicable to any compiled, embeddable runtime — but
written with the specific concerns of production language runtimes in mind.

Run these periodically (pre-release, post-major-refactor, or when onboarding
a new contributor who will evaluate the system from the outside).

## The audits

| Prompt | What it answers |
|--------|----------------|
| [AUDIT_ARCHITECTURE.md](AUDIT_ARCHITECTURE.md) | Does the end-to-end pipeline work correctly and are the layer boundaries real? |
| [AUDIT_RUNTIME_READINESS.md](AUDIT_RUNTIME_READINESS.md) | Is this a complete, self-sufficient runtime? Includes bootstrap readiness stage. |
| [AUDIT_BOUNDARY_INTEGRITY.md](AUDIT_BOUNDARY_INTEGRITY.md) | Is the core contaminated with domain/product logic that belongs in the application layer? |
| [AUDIT_USER_REALITY.md](AUDIT_USER_REALITY.md) | What can the three user types actually do today, and where do they hit the first blocker? |
| [AUDIT_CAPABILITY.md](AUDIT_CAPABILITY.md) | What class of system is this, scored across five axes including bootstrap readiness? |
| [AUDIT_LIMITS.md](AUDIT_LIMITS.md) | Where does the runtime stop being useful, and what is the single highest-leverage extension? |
| [AUDIT_SECURITY_MODEL.md](AUDIT_SECURITY_MODEL.md) | Where does security enforcement live, is it consistent, and what are the gaps? |
| [AUDIT_INFINITY_RUNTIME.md](AUDIT_INFINITY_RUNTIME.md) | Does the runtime observe, store, and recall — or does it only execute? |
| [AUDIT_REAL_WORLD_CAPABILITY.md](AUDIT_REAL_WORLD_CAPABILITY.md) | What kinds of real systems can credibly be built today, and what is the right application domain? |

## When to run each

| Trigger | Audits to run |
|---------|--------------|
| Pre-release | Architecture, Runtime Readiness, Security Model |
| Post-major-refactor | Boundary Integrity, Architecture |
| Evaluating adoption readiness | User Reality, Capability, Limits |
| Bootstrap milestone planning | Runtime Readiness (§Bootstrap), Capability (Axis 5) |
| Security incident or report | Security Model, Architecture (§Embedding API, §Failure Handling) |
| Planning self-improvement features | Infinity Runtime |
| Evaluating application domain fit | Real-World Capability |

## Stored results

Completed audit results live in `docs/evals/` alongside the creator validation
and independent eval results. Name them: `docs/evals/vX.Y.Z/AUDIT_<NAME>.md`.

## Audits run *against* us

The prompts above are the ones we run ourselves. Audits performed by an outside
reader are recorded separately in
**[EXTERNAL_AUDIT_LEDGER.md](../governance/EXTERNAL_AUDIT_LEDGER.md)**, which gives every
finding a verdict — confirmed, wrong, partly wrong, or reframed — with the
command or code reference that settled it.

Verify before acting. The first audit in that series was directionally sound and
factually wrong in five places, every one of them a negative finding of the form
*"Nodus does not have X"* where X existed in a file the auditor did not open. An
unverified negative finding costs either work you did not need or a doc
correction that makes the docs worse.

### Codex repository audit, 2026-12-30

An audit of 6.7.0, kept as delivered. Start with the executive summary. The ledger
says which findings have been checked.

| Report | Title |
|---|---|
| [ARCHITECTURAL_RISK_REGISTER.md](<Codex audit/ARCHITECTURAL_RISK_REGISTER.md>) | Architectural risk register |
| [AUDIT_COVERAGE.md](<Codex audit/AUDIT_COVERAGE.md>) | Audit coverage and limitations |
| [AUDIT_SCOPE.md](<Codex audit/AUDIT_SCOPE.md>) | Nodus audit |
| [CLAIMS_VS_IMPLEMENTATION.md](<Codex audit/CLAIMS_VS_IMPLEMENTATION.md>) | Claims versus implementation |
| [COMPILER_ARCHITECTURE.md](<Codex audit/COMPILER_ARCHITECTURE.md>) | Compiler architecture |
| [Comprehensive Architectural and Engineering Audit.md](<Codex audit/Comprehensive Architectural and Engineering Audit.md>) | The prompt that produced this audit |
| [DEVELOPMENT_HISTORY.md](<Codex audit/DEVELOPMENT_HISTORY.md>) | Development history |
| [EMPIRICAL_VALIDATION_REPORT.md](<Codex audit/EMPIRICAL_VALIDATION_REPORT.md>) | Empirical validation report |
| [EVIDENCE_LEDGER.md](<Codex audit/EVIDENCE_LEDGER.md>) | Evidence ledger |
| [EXECUTIVE_SUMMARY.md](<Codex audit/EXECUTIVE_SUMMARY.md>) | Executive summary |
| [FINAL_ARCHITECTURAL_ASSESSMENT.md](<Codex audit/FINAL_ARCHITECTURAL_ASSESSMENT.md>) | Final architectural assessment |
| [INCREMENTAL_VERIFICATION_AUDIT.md](<Codex audit/INCREMENTAL_VERIFICATION_AUDIT.md>) | Incremental compilation and verification reuse |
| [LANGUAGE_IDENTITY_AND_DESIGN.md](<Codex audit/LANGUAGE_IDENTITY_AND_DESIGN.md>) | Language identity and design |
| [RELEASE_AND_MATURITY_ASSESSMENT.md](<Codex audit/RELEASE_AND_MATURITY_ASSESSMENT.md>) | Release engineering and operational maturity |
| [REPOSITORY_INVENTORY.md](<Codex audit/REPOSITORY_INVENTORY.md>) | Repository inventory |
| [RUNTIME_ARCHITECTURE.md](<Codex audit/RUNTIME_ARCHITECTURE.md>) | Runtime and execution architecture |
| [SELF_HOSTING_AND_BOOTSTRAP_AUDIT.md](<Codex audit/SELF_HOSTING_AND_BOOTSTRAP_AUDIT.md>) | Self-hosting and bootstrap audit |
| [STANDARD_LIBRARY_AND_ECOSYSTEM.md](<Codex audit/STANDARD_LIBRARY_AND_ECOSYSTEM.md>) | Standard library and ecosystem |
| [TECHNICAL_DEBT_REGISTER.md](<Codex audit/TECHNICAL_DEBT_REGISTER.md>) | Technical debt register |
| [TESTING_AND_FORMAL_VERIFICATION.md](<Codex audit/TESTING_AND_FORMAL_VERIFICATION.md>) | Testing and verification infrastructure |
| [TOOLING_AND_AGENT_INTEGRATION.md](<Codex audit/TOOLING_AND_AGENT_INTEGRATION.md>) | Tooling, developer experience and agent integration |

## Capability jail audit

| Report | What it answers |
|---|---|
| [NODUS_CAPABILITY_JAIL_AUDIT.md](NODUS_CAPABILITY_JAIL_AUDIT.md) | What a Nodus program can do alone, what needs a grant, and how that is enforced (6.8.0, 2027-01-01) |

## Bootstrap readiness

Two audits track the bootstrap milestone independently:

- **AUDIT_RUNTIME_READINESS.md** §Bootstrap Readiness — stage classification
  (Stage 0–5) and gap analysis for the next stage
- **AUDIT_CAPABILITY.md** Axis 5 — single-score summary for the capability profile

Both must be updated when a new language feature changes the bootstrap stage.
