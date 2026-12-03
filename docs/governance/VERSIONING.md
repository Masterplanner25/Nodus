# Nodus Versioning Policy

**Last reviewed:** 2026-12-03, against 6.1.0

The full semantic versioning policy — including what counts as a breaking
change, the v2.x exception, the strict-semver commitment from v3.0, pre-release
identifiers, and the Development Status classifier rule — is maintained in:

**[docs/release.md — Semantic Versioning](../release.md#semantic-versioning)**

## Quick reference

- **Patch** (x.y.Z): backward-compatible bug fixes and security patches
- **Minor** (x.Y.z): backward-compatible new functionality
- **Major** (X.y.z): incompatible API or language changes

**A release that adds a row to
[`docs/migration/what-can-stop-working.md`](../migration/what-can-stop-working.md)
is a minor, even with no feature.** A patch reads as safe to take blindly, and a
row says something that worked can stop. Decided by the maintainer at 5.15.0; the
rule and its history are in `.claude/commands/release-sequence.md`, "SemVer policy".

## Version source of truth

- Runtime version is defined in `src/nodus/support/version.py`
- CLI output (`nodus --version`) is derived from it
- `pyproject.toml` must be kept in sync; `nodus_gate --versions` checks that the two
  agree, and that every claim registered in `tools/version_claims.json` quotes them

## Release flow

Not restated here. The sequence — gates, bump, CHANGELOG cut, tag, Gate 10, PyPI,
and only then the GitHub release — is `.claude/commands/release-sequence.md`. The
four-step version this section used to hold omitted every gate and the PyPI upload.
