"""CLI handler for 'nodus test [path] [flags]'."""

from __future__ import annotations

import os
import sys
from typing import cast

from nodus.cli.commands import flags_for
from nodus.cli.flags import parse_flags
from nodus.support.console import write_stdout
from nodus.testing.discovery import (
    describe_test_patterns,
    discover_test_files,
    matches_filter,
)
from nodus.testing.runner import TestResult, TestRunner
from nodus.testing.formatter import format_text, format_json, format_junit, _is_tty


def _find_project_root(start_dir: str) -> str:
    """Walk up from start_dir until a directory containing nodus.toml is found."""
    current = start_dir
    while True:
        if os.path.isfile(os.path.join(current, "nodus.toml")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return start_dir


def run_test_command(cmd_args: list[str]) -> int:
    """Entry point for 'nodus test [path] [flags]'. Returns exit code.

    The flag set comes from `nodus.cli.commands`, and the parser from
    `nodus.cli.flags`, like every other command.  Both were written out again
    here -- a second copy of one question, in agreement but with nothing
    keeping it that way, and the copy that silently accepted an undeclared
    flag (#791).
    """
    positional, flags = parse_flags(cmd_args, *flags_for("test"))

    test_path = positional[0] if positional else "tests"
    filter_pattern = flags.get("--filter", "")
    output_format = flags.get("--format", "auto")
    bail = "--bail" in flags
    verbose = "--verbose" in flags
    quiet = "--quiet" in flags
    do_coverage = "--coverage" in flags
    coverage_output = flags.get("--coverage-output", "./coverage")
    coverage_min = float(flags.get("--coverage-min", 0))
    coverage_formats_str = str(flags.get("--coverage-format", "json,html"))
    coverage_formats = [f.strip() for f in coverage_formats_str.split(",")]
    coverage_exclude: str = str(flags.get("--coverage-exclude", ""))
    coverage_include: str = str(flags.get("--coverage-include", ""))

    # Discover test files
    test_files = discover_test_files(test_path)
    if not test_files:
        print(
            f"No {describe_test_patterns()} files found in: {test_path}",
            file=sys.stderr,
        )
        return 2

    # Determine output format
    if output_format == "auto":
        output_format = "pretty" if _is_tty() else "plain"
    use_color = output_format == "pretty"

    all_results: list[TestResult] = []
    failed_early = False

    # Set up coverage collector
    coverage_collector = None
    if do_coverage:
        from nodus.testing.coverage import CoverageCollector
        coverage_collector = CoverageCollector()

    for test_file in test_files:
        if failed_early:
            break
        file_results = _run_one_file(
            test_file,
            filter_pattern=cast(str, filter_pattern),
            coverage_collector=coverage_collector,
        )
        all_results.extend(file_results)
        if bail and any(r.status in ("fail", "error") for r in file_results):
            failed_early = True

    # Output results
    if output_format in ("pretty", "plain"):
        output = format_text(all_results, use_color=use_color, verbose=verbose, quiet=quiet)
        write_stdout(output)
    elif output_format == "json":
        write_stdout(format_json(all_results))
    elif output_format == "junit":
        write_stdout(format_junit(all_results))
    else:
        output = format_text(all_results, use_color=False, verbose=verbose, quiet=quiet)
        write_stdout(output)

    # Coverage reporting
    if do_coverage and coverage_collector is not None:
        exclude_pats = [coverage_exclude] if coverage_exclude else []
        include_pats = [coverage_include] if coverage_include else []
        cov_data = coverage_collector.build_report(
            exclude_patterns=exclude_pats or None,
            include_patterns=include_pats or None,
            test_command=f"nodus test {' '.join(cmd_args)}",
        )
        summary_text = coverage_collector.format_summary(cov_data)
        write_stdout(summary_text)
        coverage_collector.write_reports(cov_data, output_dir=cast(str, coverage_output),
                                         formats=coverage_formats)
        print(f"\nCoverage reports written to: {coverage_output}", file=sys.stderr)

        if coverage_min > 0:
            overall = cov_data["summary"]["overall_coverage_pct"]
            if overall < coverage_min:
                print(
                    f"Coverage {overall:.1f}% below minimum {coverage_min:.1f}%",
                    file=sys.stderr,
                )
                return 1

    # Determine exit code
    n_failed = sum(1 for r in all_results if r.status in ("fail", "error"))
    if n_failed > 0:
        return 1
    if not all_results:
        return 2
    return 0


def _run_one_file(
    path: str,
    *,
    filter_pattern: str = "",
    coverage_collector=None,
) -> list[TestResult]:
    """Load one test file, run its tests, return results."""
    import nodus
    from nodus.runtime.module_loader import ModuleLoader

    vm = nodus.VM([], {}, code_locs=[], source_path=path)

    # Attach coverage collector if active
    if coverage_collector is not None:
        coverage_collector.attach(vm)
    elif vm._pycompile is None:
        # Compile hot functions to Python, as `nodus run` does. Not with
        # coverage, which is an observer: it must see every line the
        # interpreter runs. `NODUS_COMPILE_FUNCTIONS=0` turns it off.
        from nodus.vm import pycompile
        if pycompile.enabled_for(True):
            pycompile.enable(vm)

    try:
        test_dir = os.path.dirname(os.path.abspath(path))
        project_root = _find_project_root(test_dir)
        loader = ModuleLoader(project_root=project_root, vm=vm)
        try:
            loader.load_module_from_path(path)
        except Exception as exc:
            from nodus.runtime.diagnostics import LangSyntaxError
            if isinstance(exc, (LangSyntaxError, SyntaxError)):
                err_msg = str(exc)
            else:
                err_msg = str(exc)
            return [TestResult(
                suite_path=["(file load error)"],
                case_name=os.path.basename(path),
                status="error",
                failure_message=err_msg,
                failure_kind="discovery_error",
                source_path=path,
            )]

        runner = TestRunner(vm, source_path=path)
        results = runner.run_all()

        # Apply filter
        if filter_pattern:
            results = [
                r for r in results
                if matches_filter(
                    " > ".join(r.suite_path + [r.case_name]),
                    filter_pattern,
                )
            ]

        # #1119: after the filter, which a failure outside every case would
        # otherwise never match.
        outside = runner.outside_case_failures()
        if outside is not None:
            results.append(outside)

        return results
    finally:
        if coverage_collector is not None:
            coverage_collector.detach(vm)


