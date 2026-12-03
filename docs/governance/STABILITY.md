# Nodus Stability Policy

**Last reviewed:** 2026-12-03, against 6.1.0
**Status:** Pointer — `LANGUAGE_STABILITY_INDEX.md` is the governing classification
**Maintainer:** Shawn Knight (Masterplanner25)

> **The per-surface classification lives in
> [`LANGUAGE_STABILITY_INDEX.md`](./LANGUAGE_STABILITY_INDEX.md), and only there.**
> Do not restate it here. So do the definitions of the tiers.

---

## Stability levels

What each tier (Stable, Mostly Stable, Experimental, Internal) promises is
defined in `LANGUAGE_STABILITY_INDEX.md` § "Stability tiers", and `§10` there
states the criteria a surface must meet to graduate from one tier to the next.
`nodus stability` prints a summary of the index.

This section used to carry its own copy of the tier definitions, with three tiers
where the index has four, and a weaker wording of **Stable** ("expected to remain
compatible") than the index's ("breaking changes require a major version bump").
Removed 2026-12-03 for the reason the section below gives.

---

## Where to look

| Question | Document |
|---|---|
| What level is *this* surface at? | `LANGUAGE_STABILITY_INDEX.md` — syntax, stdlib, embedding API, bytecode, CLI, tooling servers, error shapes |
| What counts as a breaking change? | `COMPATIBILITY_MODEL.md` |
| What is deprecated, and what was removed? | `DEPRECATIONS.md` (`COMPATIBILITY.md` is a frozen record, #991) |
| Can upgrading break a setup that works? | `docs/migration/what-can-stop-working.md` |
| What is frozen at the bytecode layer? | `FREEZE_PROPOSAL.md`, and `nodus_gate --opcodes` enforces it |

---

## Why the flat lists that used to be here are gone

This document carried its own three-column list of Stable / Mostly Stable /
Experimental surfaces, written 2026-05-29 and never updated. Reviewed against the
tree on 2026-09-01, it was wrong in both directions on the surfaces users ask
about most:

- **`workflow` / `goal` / `step` were listed Experimental.** They graduated to
  **Mostly Stable** at v4.0.5. So did `spawn` / `coroutine` / `channel`, also
  listed Experimental here. Nine releases of understating a guarantee that had
  already been made.
- **`export` was listed Stable.** The index has it Mostly Stable — visibility
  rules may still be refined. That direction is worse: it promises more than the
  project intends to keep.
- **It named 47 stable opcodes.** There are **49**. `MOD` and `RESET_LOCAL_IDX`
  were added after the v1.0 freeze; a 2026-08-07 sweep corrected the count in
  `FREEZE_PROPOSAL.md` and `LANGUAGE_STABILITY_INDEX.md`, filed [#366](https://github.com/Masterplanner25/Nodus/issues/366),
  and missed this file. (52 since 5.17.0, with the three fused instructions of
  #969; `nodus_gate --opcodes` checks the count in the index.)
- **It was silent on everything shipped since**: `match`, `break` / `continue`,
  string interpolation, `yield`, compound assignment, the integer suffix, the
  explicit `record { … }` form, `goal … over …`.

Every surface it covered is covered by `LANGUAGE_STABILITY_INDEX.md` at finer
grain, including the two it held that looked unique — workflow persistence format
(§5) and the package manager (§6). So there was nothing to migrate, only a second
copy of one question to stop maintaining.

This is the repository's standing rule about duplicated enumerations, applied to
a document rather than to code: **name the set once.** A summary that restates a
classification will drift from it, and a governing document that has drifted is
worse than one that points somewhere.
