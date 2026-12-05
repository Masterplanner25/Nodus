"""Output formatting for nodus_gate (pretty, plain, JSON)."""

from __future__ import annotations

import json
import os
import sys
from typing import Any


def _is_tty() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


_RED = "\033[31m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_BOLD = "\033[1m"
_RESET = "\033[0m"


def _c(text: str, code: str, *, use_color: bool) -> str:
    return f"{code}{text}{_RESET}" if use_color else text


def _rel(path: str, root: str) -> str:
    try:
        return os.path.relpath(path, root)
    except ValueError:
        return path


# -- Static phase output ------------------------------------------------------

def format_static(result, root: str, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    lines = []
    if not quiet:
        lines.append(f"Scanned {result.scanned_files} document(s), found {result.total_symbols} symbol(s)")
        lines.append("")

    for f in result.findings:
        rel = _rel(f.file_path, root)
        lines.append(_c(f"FAIL {rel}:{f.line}", _RED, use_color=use_color))
        lines.append(f"  {f.message}")
        lines.append("")

    n_fail = len(result.findings)
    n_ok = result.total_symbols - n_fail
    if not quiet:
        status = _c("PASS", _GREEN, use_color=use_color) if n_fail == 0 else _c("FAIL", _RED, use_color=use_color)
        lines.append(f"Static: {status} — {n_fail} failure(s), {n_ok}/{result.total_symbols} symbols valid")
    return "\n".join(lines)


def format_runtime(result, root: str, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    lines = []
    if not quiet:
        lines.append(f"Scanned {result.scanned_files} document(s), ran {result.total_blocks} block(s)")
        lines.append("")

    for f in result.findings:
        rel = _rel(f.file_path, root)
        lines.append(_c(f"FAIL {rel}:{f.start_line}", _RED, use_color=use_color))
        lines.append(f"  {f.message}")
        if f.actual_output or f.expected_output:
            if f.expected_output:
                lines.append("  Expected:")
                for ln in f.expected_output.splitlines():
                    lines.append(f"    {ln}")
            if f.actual_output:
                lines.append("  Actual:")
                for ln in f.actual_output.splitlines()[:20]:
                    lines.append(f"    {ln}")
        lines.append("")

    n_fail = len(result.findings)
    if not quiet:
        status = _c("PASS", _GREEN, use_color=use_color) if n_fail == 0 else _c("FAIL", _RED, use_color=use_color)
        lines.append(f"Runtime: {status} — {n_fail} failure(s), {result.passed}/{result.total_blocks} blocks passed")
    return "\n".join(lines)


def format_closed_issues(result, root: str, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    lines = []
    if result.installed_error:
        sym = _c("FAIL", _RED, use_color=use_color)
        lines.append(f"Closed-issues: {sym} — installed run refused: {result.installed_error}")
        return "\n".join(lines)
    if result.installed_from and not quiet:
        lines.append("Testing the installed packages:")
        for name, where in result.installed_from.items():
            lines.append(f"  {name}: {where}")
        lines.append("")
    if not quiet:
        lines.append(f"Scanning CHANGELOG [{result.scanned_section}] section")
        lines.append(f"Found {len(result.issues)} issue reference(s)")
        lines.append("")

    for iss in result.issues:
        if iss.test_path is None:
            sym = _c("?", _YELLOW, use_color=use_color)
            lines.append(f"  {sym} #{iss.issue_number}: no test found")
            lines.append(f"    {iss.error_msg}")
        elif iss.passed is True:
            sym = _c("PASS", _GREEN, use_color=use_color)
            rel = _rel(iss.test_path, root)
            lines.append(f"  {sym} #{iss.issue_number}: {rel}")
        elif iss.passed is False:
            sym = _c("FAIL", _RED, use_color=use_color)
            rel = _rel(iss.test_path, root)
            lines.append(f"  {sym} #{iss.issue_number}: {rel}")
            for err_line in iss.error_msg.splitlines()[:5]:
                lines.append(f"    {err_line}")
        lines.append("")

    if not quiet:
        n_miss = result.missing_tests
        n_fail = result.failed
        n_ok = result.passed
        total = len(result.issues)
        status_ok = (n_miss == 0 and n_fail == 0)
        status = _c("PASS", _GREEN, use_color=use_color) if status_ok else _c("FAIL", _RED, use_color=use_color)
        lines.append(
            f"Closed-issues: {status} — {n_ok} passed, {n_fail} failed, {n_miss} missing"
            f" (of {total} referenced issues)"
        )
    return "\n".join(lines)


def format_contracts(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    lines = []
    if not quiet:
        lines.append(f"Ran {result.checks_run} contract infrastructure check(s)")
        lines.append("")

    for f in result.findings:
        lines.append(_c(f"FAIL {f.message}", _RED, use_color=use_color))
        if f.detail:
            lines.append(f"  {f.detail}")
        lines.append("")

    if not quiet:
        n_fail = len(result.findings)
        status = _c("PASS", _GREEN, use_color=use_color) if n_fail == 0 else _c("FAIL", _RED, use_color=use_color)
        lines.append(f"Contracts: {status} — {result.passed}/{result.checks_run} checks passed")
    return "\n".join(lines)


def format_shapes(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """New shapes loudly; known ones only when asked.

    The baseline is large by design, so reprinting all of it every run would
    train the reader to skip the section — which is how this phase would quietly
    stop working. A clean run says one line.
    """
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        return "\n".join(lines)

    if not quiet:
        lines.append(f"Scanned {result.scanned} module(s) for the recurring bug shape")
        lines.append("")

    for finding in result.new:
        mark = _c("[NEW]", _YELLOW, use_color=use_color)
        lines.append(f"  {mark} {finding.species}: {finding.summary}")
        for detail in finding.detail:
            lines.append(f"        {detail}")
        lines.append("        Decide: one question answered twice, or two questions "
                     "sharing a name?")
        lines.append(f"        Then record it: {finding.key}")
        lines.append("")

    if verbose:
        for finding in result.known:
            colour = _GREEN if finding.verdict == "intentional" else _YELLOW
            mark = _c("[ok]" if finding.verdict == "intentional" else "[--]",
                      colour, use_color=use_color)
            lines.append(f"  {mark} {finding.species}: {finding.summary}")
            if finding.why:
                lines.append(f"        {finding.why}")
        if result.known:
            lines.append("")

    for finding in result.grown:
        mark = _c("[NEW]", _YELLOW, use_color=use_color)
        lines.append(f"  {mark} {finding.species}: {finding.summary} — was "
                     f"{finding.recorded_sites}, now {finding.sites}")
        for detail in finding.detail:
            lines.append(f"        {detail}")
        lines.append("        A duplication already recorded has gained another copy. "
                     "Bump `sites` only after")
        lines.append(f"        deciding the new one is acceptable: {finding.key}")
        lines.append("")

    for key in result.stale_entries:
        mark = _c("[--]", _YELLOW, use_color=use_color)
        lines.append(f"  {mark} manifest entry matches nothing now: {key}")
        lines.append("        The debt was paid or the code moved — delete the entry "
                     "so it stops claiming something untrue.")
        lines.append("")

    if not quiet:
        tracked = [f for f in result.known if f.verdict == "tracked"]
        n_new = len(result.new) + len(result.grown)
        if n_new == 0 and not result.stale_entries:
            status = _c("PASS", _GREEN, use_color=use_color)
            lines.append(f"Shapes: {status} — {len(result.findings)} known "
                         f"({len(tracked)} tracked as debt), 0 new")
        else:
            status = _c("NEW", _YELLOW, use_color=use_color)
            lines.append(f"Shapes: {status} — {n_new} unrecorded, "
                         f"{len(result.findings)} known ({len(tracked)} tracked as debt) "
                         f"(advisory; --strict to fail)")
    return "\n".join(lines)


def format_consumers(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """A tick per consumer, and what to do about the ones that do not have one."""
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        return "\n".join(lines)

    if not quiet:
        lines.append(f"Checked {result.checks_run} non-PyPI consumer(s) against this tree")
        lines.append("")

    for s_ in result.statuses:
        if s_.in_step:
            mark = _c("[ok]", _GREEN, use_color=use_color)
            lines.append(f"  {mark} {s_.name} ({s_.published}) — {s_.tracks} unchanged")
            if verbose:
                lines.append(f"       {s_.kind}")
        else:
            mark = _c("[--]", _YELLOW, use_color=use_color)
            lines.append(f"  {mark} {s_.name} ({s_.published}) — NEEDS REPUBLISH")
            lines.append(f"       {s_.tracks} moved: {s_.expected} -> {s_.actual}")
            if s_.why:
                lines.append(f"       {s_.why}")
            if s_.republish:
                lines.append(f"       how: {s_.republish}")
        lines.append("")

    if not quiet:
        n_stale = len(result.stale)
        if n_stale == 0:
            status = _c("PASS", _GREEN, use_color=use_color)
            lines.append(f"Consumers: {status} — {result.passed}/{result.checks_run} in step")
        else:
            status = _c("STALE", _YELLOW, use_color=use_color)
            lines.append(
                f"Consumers: {status} — {result.passed}/{result.checks_run} in step, "
                f"{n_stale} need republishing (advisory; --strict to fail)"
            )
    return "\n".join(lines)


def format_open_claims(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """Each document calling a closed issue open, with the line to fix."""
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        lines.append("     regenerate it: python -m tools.refresh_issue_states")
        return "\n".join(lines)

    if not quiet:
        lines.append(
            f"Checked {result.files_scanned} document(s) for present-tense open-issue "
            f"claims (issue states refreshed {result.refreshed})"
        )
        lines.append("")

    for c in result.stale:
        mark = _c("[--]", _YELLOW, use_color=use_color)
        lines.append(f"  {mark} {c.path}:{c.line} — calls #{c.issue} open; it is closed")
        lines.append(f"       {c.source[:160]}")
        lines.append(f"       allow (only if this is history): {c.allow_key}")
    for entry in result.dead_allow:
        mark = _c("[--]", _YELLOW, use_color=use_color)
        lines.append(f"  {mark} .nodusgate-allow: {entry} matches no claim; remove it")
    for c in result.unknown:
        mark = _c("[??]", _YELLOW, use_color=use_color)
        lines.append(
            f"  {mark} {c.path}:{c.line} — #{c.issue} is not in the cache "
            "(a PR, or filed since the refresh); not judged"
        )
    if verbose:
        for c in result.allowed:
            lines.append(f"  [allowed] {c.path}:{c.line} #{c.issue}")
    if result.stale or result.dead_allow or result.unknown:
        lines.append("")

    if not quiet:
        n_bad = len(result.stale) + len(result.dead_allow)
        summary = (f"{len(result.claims)} claim(s), {len(result.stale)} stale, "
                   f"{len(result.allowed)} allowed, {len(result.unknown)} unknown")
        if n_bad == 0:
            status = _c("PASS", _GREEN, use_color=use_color)
            lines.append(f"Open-claims: {status} — {summary}")
        else:
            status = _c("STALE", _YELLOW, use_color=use_color)
            dead = f", {len(result.dead_allow)} dead allowlist entr" + (
                "y" if len(result.dead_allow) == 1 else "ies") if result.dead_allow else ""
            lines.append(f"Open-claims: {status} — {summary}{dead} "
                         "(advisory; --strict to fail)")
    return "\n".join(lines)


def format_invariants(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """The ledger's state in one line when clean, every break when not."""
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        return "\n".join(lines)

    if not quiet:
        lines.append(
            f"Checked {result.documented} documented invariant(s) against the coverage ledger"
        )
        lines.append("")

    for finding in result.findings:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(f"  {mark} {finding.message}")
        if finding.detail:
            lines.append(f"       {finding.detail}")

    if verbose:
        for advisory in result.advisories:
            mark = _c("[warn]", _YELLOW, use_color=use_color)
            lines.append(f"  {mark} {advisory.message}")
    elif result.advisories and not quiet:
        lines.append(
            f"  {len(result.advisories)} citation(s) in the document not in the ledger "
            "(--verbose to list)"
        )

    if not quiet:
        lines.append("")
        lines.append(
            f"  {result.with_tests} invariant(s) name a covering test, "
            f"{result.unrecorded} unrecorded"
        )

    ok = not result.findings
    status = _c("PASS", _GREEN, use_color=use_color) if ok else _c("FAIL", _RED, use_color=use_color)
    lines.append("")
    lines.append(
        f"Invariants: {status} — {result.passed}/{result.checks_run} ledger checks passed"
    )
    return "\n".join(lines)


def format_versions(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """The sync pair, then each declared claim, then anything unregistered."""
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        return "\n".join(lines)

    sync = result.sync
    if sync.in_sync:
        mark = _c("[ok]", _GREEN, use_color=use_color)
        lines.append(f"  {mark} version files agree — {sync.version_py}")
    else:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(f"  {mark} version files disagree")
        lines.append(f"       src/nodus/support/version.py: {sync.version_py}")
        lines.append(f"       pyproject.toml:               {sync.pyproject}")
        lines.append("       Fix the mismatch before doing anything else.")
    lines.append("")

    for claim in result.claims:
        if claim.ok:
            if verbose:
                mark = _c("[ok]", _GREEN, use_color=use_color)
                lines.append(
                    f"  {mark} {claim.file}:{claim.line} — claims {claim.claimed}"
                )
            continue
        mark = _c("[FAIL]", _RED, use_color=use_color)
        if not claim.found:
            lines.append(f"  {mark} {claim.file} — claim pattern matched nothing")
            lines.append(f"       {claim.text}")
            lines.append(
                "       The sentence moved or was reworded. Re-anchor the pattern in "
                "tools/version_claims.json, or drop the entry if the claim is gone."
            )
        elif claim.dangling:
            lines.append(
                f"  {mark} {claim.file}:{claim.line} — points at a file that "
                f"does not exist: {claim.dangling}"
            )
            lines.append(f"       {claim.text}")
            lines.append(
                "       The version in the path is right; the document it names "
                "was never written. Write it, or point the claim elsewhere."
            )
            if claim.fix:
                lines.append(f"       fix: {claim.fix}")
            lines.append("")
            continue
        else:
            lines.append(
                f"  {mark} {claim.file}:{claim.line} — says {claim.claimed}, "
                f"expected {claim.expected}"
            )
            lines.append(f"       {claim.text}")
            if claim.why:
                lines.append(f"       {claim.why}")
            if claim.fix:
                lines.append(f"       fix: {claim.fix}")
        lines.append("")

    if result.unregistered:
        note = _c("[--]", _YELLOW, use_color=use_color)
        lines.append(
            f"  {note} {len(result.unregistered)} line(s) look like a currency claim "
            "and are not registered:"
        )
        for item in result.unregistered:
            lines.append(f"       {item.file}:{item.line}  ({item.marker})")
            lines.append(f"         {item.text[:100]}")
        lines.append(
            "       Register each in tools/version_claims.json, or reword it as an "
            "'as of' statement, which does not go stale."
        )
        lines.append("")

    if not quiet:
        n_fail = len(result.failures) + (0 if result.sync.in_sync else 1)
        if n_fail == 0:
            status = _c("PASS", _GREEN, use_color=use_color)
            suffix = ""
            if result.unregistered:
                suffix = f", {len(result.unregistered)} unregistered (advisory)"
            lines.append(
                f"Versions: {status} — {result.passed}/{result.checks_run} claims "
                f"agree with {result.sync.version_py}{suffix}"
            )
        else:
            status = _c("FAIL", _RED, use_color=use_color)
            lines.append(
                f"Versions: {status} — {n_fail} of {result.checks_run} claim(s) stale "
                f"or unlocatable"
            )
    return "\n".join(lines)


def format_opcodes(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    lines = []
    if not quiet:
        lines.append(
            f"Ran {result.checks_run} opcode inventory check(s) against "
            f"{result.dispatch_count} dispatched opcode(s), "
            f"BYTECODE_VERSION {result.bytecode_version}"
        )
        lines.append("")

    for f in result.findings:
        lines.append(_c(f"FAIL {f.message}", _RED, use_color=use_color))
        if f.detail:
            lines.append(f"  {f.detail}")
        lines.append("")

    if not quiet:
        n_fail = len(result.findings)
        status = _c("PASS", _GREEN, use_color=use_color) if n_fail == 0 else _c("FAIL", _RED, use_color=use_color)
        lines.append(f"Opcodes: {status} — {result.passed}/{result.checks_run} checks passed")
    return "\n".join(lines)


def format_json_results(
    static=None, runtime=None, closed=None, contracts=None, opcodes=None
) -> str:
    obj: dict[str, Any] = {"phases": {}}

    if static is not None:
        obj["phases"]["static"] = {
            "scanned_files": static.scanned_files,
            "total_symbols": static.total_symbols,
            "failures": len(static.findings),
            "findings": [
                {"kind": f.kind, "symbol": f.symbol,
                 "file": f.file_path, "line": f.line, "message": f.message}
                for f in static.findings
            ],
        }

    if runtime is not None:
        obj["phases"]["runtime"] = {
            "scanned_files": runtime.scanned_files,
            "total_blocks": runtime.total_blocks,
            "passed": runtime.passed,
            "failures": len(runtime.findings),
            "findings": [
                {"kind": f.kind, "file": f.file_path, "line": f.start_line,
                 "message": f.message, "actual": f.actual_output,
                 "expected": f.expected_output}
                for f in runtime.findings
            ],
        }

    if closed is not None:
        obj["phases"]["closed_issues"] = {
            "section": closed.scanned_section,
            "total": len(closed.issues),
            "passed": closed.passed,
            "failed": closed.failed,
            "missing": closed.missing_tests,
            "issues": [
                {"number": i.issue_number, "test": i.test_path,
                 "passed": i.passed, "error": i.error_msg}
                for i in closed.issues
            ],
        }

    if contracts is not None:
        obj["phases"]["contracts"] = {
            "checks_run": contracts.checks_run,
            "passed": contracts.passed,
            "failures": len(contracts.findings),
            "findings": [
                {"message": f.message, "detail": f.detail}
                for f in contracts.findings
            ],
        }

    if opcodes is not None:
        obj["phases"]["opcodes"] = {
            "checks_run": opcodes.checks_run,
            "passed": opcodes.passed,
            "dispatch_count": opcodes.dispatch_count,
            "bytecode_version": opcodes.bytecode_version,
            "failures": len(opcodes.findings),
            "findings": [
                {"message": f.message, "detail": f.detail}
                for f in opcodes.findings
            ],
        }

    total_failures = sum([
        len(static.findings) if static else 0,
        len(runtime.findings) if runtime else 0,
        (closed.failed + closed.missing_tests) if closed else 0,
        len(contracts.findings) if contracts else 0,
        len(opcodes.findings) if opcodes else 0,
    ])
    obj["total_failures"] = total_failures
    obj["passed"] = total_failures == 0
    return json.dumps(obj, indent=2) + "\n"


def format_flips(result, *, use_color: bool, verbose: bool, quiet: bool) -> str:
    """Unregistered promises first, then markers naming nothing, then stale entries."""
    lines = []
    if result.error:
        lines.append(_c(f"FAIL {result.error}", _RED, use_color=use_color))
        lines.append(
            "     A manifest that cannot be read is a failure, not a skip -- the "
            "check may not pass by being unable to run."
        )
        return "\n".join(lines)

    for entry in result.malformed:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(f"  {mark} {entry.flip}: {entry.problem}")

    for item in result.unattributed:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(
            f"  {mark} {item.file}:{item.line} promises {result.target} and no "
            "flip claims it"
        )
        lines.append(f"       {item.text}")
        lines.append(
            "       Add a `# v6-flip: <name>` marker above it and an entry in "
            "nodus/support/staged_flips.json."
        )

    for item in result.unknown:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(
            f"  {mark} {item.file}:{item.line} marks flip {item.flip!r}, which "
            "the manifest does not declare"
        )

    for item in result.counts:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(
            f"  {mark} {item.flip} declares {item.declared} site(s) and owns "
            f"{item.found}"
        )
        for site in item.sites:
            lines.append(f"       {site}")
        lines.append(
            "       A promise gained or lost inside an existing marker's window. "
            "Confirm it belongs to this flip, then update `sites`."
        )

    for item in result.stale:
        mark = _c("[FAIL]", _RED, use_color=use_color)
        lines.append(
            f"  {mark} {item.flip} (#{item.issue}) is declared and nothing in "
            "src/ promises it any more"
        )
        lines.append(f"       {item.summary}")
        lines.append(
            "       Either the flip was honoured -- delete the entry -- or the "
            "promise was retracted in silence, which is the case worth catching."
        )

    if verbose and not result.has_failure:
        for name, sites in sorted(result.marked.items()):
            entry = result.flips.get(name) or {}
            mark = _c("[ok]", _GREEN, use_color=use_color)
            lines.append(
                f"  {mark} {name} (#{entry.get('issue', '?')}) — {len(sites)} site(s)"
            )
            for site in sites:
                lines.append(f"       {site}")

    if not quiet:
        if result.has_failure:
            status = _c("Flips: FAIL", _RED, use_color=use_color)
        else:
            status = _c("Flips: PASS", _GREEN, use_color=use_color)
        # A flip whose warning nobody sees is not a deprecation by this
        # project's own rule, so the summary says how many are in that state
        # rather than leaving it to whoever reads the manifest.
        weak = [
            name for name, entry in sorted(result.flips.items())
            if str((entry or {}).get("signal", "")).lower().startswith(("none", "partial"))
        ]
        lines.append("")
        landed_sites = sum(len(result.marked.get(name, [])) for name in result.landed)
        lines.append(
            f"{status} — {len(result.flips)} flip(s) staged for {result.target}, "
            f"{len(result.landed)} landed, {result.mentions} promise site(s) attributed, "
            f"{landed_sites} landed site(s) counted"
        )
        if weak and not result.has_failure:
            lines.append(
                f"  note: {len(weak)} of them have no full CLI signal "
                f"({', '.join(weak)}) — see docs/history/plans/V6_0_PLAN.md G2"
            )
    return "\n".join(lines)
