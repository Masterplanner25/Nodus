"""CLI entrypoints for Nodus."""

from __future__ import annotations

import http.client
from importlib import metadata
import json
import urllib.parse
import os
import warnings
import sys
import time
import io
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from typing import Any, Callable

from nodus.runtime.diagnostics import LangSyntaxError
from nodus.runtime.errors import format_error_payload
from nodus.runtime.bytecode_cache import clear_bytecode_cache
from nodus.runtime.dependency_graph import DependencyGraph
from nodus.runtime.profiler import Profiler
from nodus.dap.server import run_stdio_server as run_dap_stdio_server
from nodus.lsp.server import run_stdio_server
from nodus.tooling.formatter import format_source
from nodus.tooling.repl import run_repl
from nodus.tooling import package_manager as _package_manager
from nodus.tooling.project import (
    MANIFEST_NAME,
    find_project_root,
    load_project,
    load_project_from,
    project_entry_path,
)
from nodus.orchestration import task_graph as _task_graph
from nodus.tooling.runner import (
    build_ast,
    check_source,
    debug_source,
    disassemble_source,
    format_disassembly_with_locs,
    format_disassembly_without_locs,
    plan_graph_code,
    plan_graph_static,
    plan_goal_code,
    plan_workflow_code,
    replay_workflow,
    resume_goal,
    resume_workflow,
    run_goal_code,
    run_source,
    run_workflow_code,
    workflow_checkpoints,
)
# `nodus.services.server` is imported lazily, inside `nodus serve`, the one
# command that needs it (#173); the server's clients speak HTTP through
# `_server_call` and import nothing from it (#1142). It pulls in FastAPI,
# uvicorn and pydantic, and importing it here made every `nodus run`, `nodus fmt` and `nodus check` pay for a server
# nobody asked for -- measured at roughly 1.1 s of the CLI's ~2.1 s startup on
# the developer box, and `nodus --version` alone cost 1.6 s.
#
# Same shape as CIRC-001 (#103), which made `vm.py`'s workflow-runner imports
# lazy and carries the same instruction: do not hoist these back to module
# scope.
from nodus.runtime.capability import SANDBOX_DEFAULT
from nodus.support.config import SERVER_HOST, SERVER_PORT, WORKER_SWEEP_INTERVAL_MS, MAX_STEPS, EXECUTION_TIMEOUT_MS, MAX_STDOUT_CHARS
from nodus.vm.vm import VM
from nodus.support.version import VERSION
from nodus.cli.commands import (
    CHECK_UNSUPPORTED_FLAGS,
    COMMANDS,
    KNOWN_COMMANDS,
    command_help as _command_help,
    flags_for,
    render_help as _render_help,
)
from nodus.cli.flags import CliUsageError, UnexpectedArgumentsError, parse_flags
from nodus.support.staging import StagedFlipWarning
from nodus_lang_workflow.runner import AutoSweepWarning, get_default_workflow_runner
from nodus_lang_workflow.store import StrandedRunsError, StrandedRunsWarning, WorkflowStoreConfigError
from nodus_lang_workflow.store import TERMINAL_RUN_STATUSES
from nodus.support.console import stdout_print, write_stdout


def _read_file(path: str) -> str:
    with open(path, "r", encoding="utf-8-sig") as handle:
        return handle.read()


def _write_file(path: str, contents: str) -> None:
    # newline="" disables newline translation so the formatter's LF line
    # endings are written verbatim (no platform CRLF rewrite on Windows),
    # keeping `fmt` output idempotent across platforms.
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(contents)


def _print_stderr(message: str) -> None:
    print(message, file=sys.stderr)


def _show_staged_flip_warnings() -> None:
    """Make staged-flip notices visible to a CLI user (#797, plan gate G2).

    Two things had to be true and only one was. The notice existed and was
    carefully written -- and it was a `DeprecationWarning` raised outside
    `__main__`, which Python's default filters discard. Measured at 5.11.0 with
    runs in the store: `nodus run` printed nothing about the store; the same
    command under `python -W always` printed the notice in full. So the flip
    that costs *state* rather than a build had a notice no CLI user had seen.

    Scoped to `StagedFlipWarning`, not to `DeprecationWarning`, on purpose: the
    CLI imports plenty of libraries and unsuppressing every deprecation would
    bury our own notice in theirs -- which is how a warning becomes noise and
    then becomes ignored.

    Rendered as `warning: ...` to match the CLI's other warnings rather than as
    Python's `file:line: Category: message`, which reads like a crash to
    someone who did not ask for a stack trace. Everything else keeps the display it had.
    """
    previous = warnings.showwarning

    def show(message, category, filename, lineno, file=None, line=None):
        # #797: the explicit-SQLite stranded-runs notice reads the same way, and
        # so does a failing background sweep.
        if issubclass(category, (StagedFlipWarning, StrandedRunsWarning, AutoSweepWarning)):
            print(f"warning: {message}", file=sys.stderr)
            return
        previous(message, category, filename, lineno, file, line)

    warnings.showwarning = show
    # "default" rather than "always": these are one-shot at their source, and a
    # repeat would mean the source guard failed, which is worth seeing once.
    warnings.filterwarnings("default", category=StagedFlipWarning)


def _project_root_from_env() -> str | None:
    value = os.environ.get("NODUS_PROJECT_ROOT")
    return value if value else None


def _allowed_paths_from_env() -> list[str] | None:
    raw = os.environ.get("NODUS_ALLOWED_PATHS")
    if raw is None:
        return None
    paths = [part.strip() for part in raw.split(os.pathsep) if part.strip()]
    return paths


def _resolve_writable_paths(value: object | None) -> list[str] | None:
    """`--writable-paths`, with no environment fallback.

    `NODUS_ALLOWED_PATHS` exists to replace the default read jail when the
    caller passed nothing. There is no default to replace here -- unset means "everything readable"
    -- so an env var could only narrow, and write confinement that moves with
    ambient state is how a program works locally and is refused in production
    with no difference in the code (#467).
    """
    if value is None or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return []
    return [part.strip() for part in raw.split(os.pathsep) if part.strip()]


def _resolve_allowed_paths(value: object | None) -> list[str] | None:
    if value is None:
        return _allowed_paths_from_env()
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return []
    parts = [part.strip() for part in raw.split(os.pathsep) if part.strip()]
    return parts


def _server_auth_token_from_env() -> str | None:
    value = os.environ.get("NODUS_SERVER_TOKEN")
    return value if value else None


def _workflow_store_backend_from_env() -> str | None:
    # Delegated, not duplicated (#174): the default runner reads the same two
    # variables, and `nodus serve` honouring a backend the embedded runner
    # ignored is what made this configurable in one half of the product only.
    # Imported lazily -- `nodus_lang_workflow` at module scope here is the
    # CIRC-001 shape.
    from nodus_lang_workflow.store import workflow_store_backend_from_env

    return workflow_store_backend_from_env()


def _workflow_store_path_from_env() -> str | None:
    from nodus_lang_workflow.store import workflow_store_path_from_env

    return workflow_store_path_from_env()


def _server_allow_input_from_env() -> bool:
    value = os.environ.get("NODUS_SERVER_ALLOW_INPUT")
    if value is None:
        return False
    return _truthy_env(value)


def _truthy_env(value: object | None) -> bool:
    """One reading of what a truthy environment variable looks like (#754).

    `_server_allow_input_from_env` spelled this inline, and the three capability
    switches below needed the same answer. Two spellings of "is this env var on"
    is a small instance of the shape that keeps costing this repo real bugs, and
    it is cheapest to refuse at the moment the second one would be written.
    """
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _server_capability_from_env(name: str) -> bool:
    """#754: `NODUS_SERVER_ALLOW_SUBPROCESS` and friends.

    A flag is unavailable to anyone running `nodus serve` from a supervisor,
    a container image or a systemd unit that owns the command line, which is
    most of the ways a server is actually started. Env fallbacks exist for
    `--auth-token`, `--allow-input` and the store flags already; these join them
    rather than inventing a second convention.
    """
    return _truthy_env(os.environ.get(f"NODUS_SERVER_ALLOW_{name.upper()}"))


def _split_list_flag(value: object | None) -> list[str] | None:
    """Comma-separated allowlist entries (#754).

    Comma rather than `os.pathsep`, which `--allow-paths` uses: these are
    executable names and hostnames, not paths, and `os.pathsep` is `;` on
    Windows — where a semicolon in a command allowlist reads as a shell
    separator and invites exactly the wrong mental model.

    An empty value yields `[]`, not `None`. The two mean opposite things at the
    VM: `None` is "no allowlist, any command permitted (subject to the capability
    flag)", `[]` is "an allowlist naming nothing". Collapsing them would turn
    `--allowed-commands ""` into a grant.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    return [part.strip() for part in value.split(",") if part.strip()]


def _server_list_from_env(name: str) -> list[str] | None:
    raw = os.environ.get(f"NODUS_SERVER_{name.upper()}")
    if raw is None:
        return None
    items = [part.strip() for part in str(raw).split(",") if part.strip()]
    return items or None


def _resolve_project_root(path: object | None) -> tuple[str | None, str | None]:
    root = str(path) if path is not None else None
    root = root or _project_root_from_env()
    if root is None:
        return None, None
    if not os.path.isdir(root):
        return None, f"Invalid project root: {root}"
    return root, None


@contextmanager
def _project_root_context(path: str | None):
    if path:
        original = os.getcwd()
        os.chdir(path)
        try:
            yield
        finally:
            os.chdir(original)
    else:
        yield


def _resolve_run_target(path: str | None, project_root: str | None) -> tuple[str | None, str | None, str | None]:
    if path is None:
        try:
            project = load_project_from(os.getcwd())
        except Exception as _e:
            return None, project_root, str(_e)
        if project is None:
            return None, project_root, "Usage: nodus run <script.nd | project-dir>"
        try:
            entry = project_entry_path(project)
        except Exception as _e:
            return None, project_root, str(_e)
        return entry, project_root or project.root, None
    if os.path.isdir(path):
        # #807: a directory argument is treated as a project root, and
        # `load_project` opens its manifest unconditionally -- so pointing at a
        # directory that simply is not one handed the user a raw
        # `FileNotFoundError` naming a `nodus.toml` that was never there.
        # Correct exit code, Python internals as the message, for an ordinary
        # mistake.
        #
        # Checked here rather than by catching `FileNotFoundError` below,
        # because the other things that raise there -- a malformed manifest, a
        # missing entry point -- already carry messages written for a reader,
        # and widening the catch would flatten those into one generic sentence.
        if not os.path.isfile(os.path.join(path, MANIFEST_NAME)):
            return None, project_root, _no_project_here(path)
        try:
            project = load_project(path)
            entry = project_entry_path(project)
        except Exception as _e:
            return None, project_root, str(_e)
        return entry, project_root or project.root, None
    return path, project_root, None


def _no_project_here(path: str) -> str:
    """Why this directory is not a project, and what the caller probably meant.

    The common shape is `nodus check src` typed from inside a real project, so
    the root is usually a parent and worth naming -- `find_project_root` already
    walks up, and a message that says where the project *is* saves the guess.
    """
    lines = [f"No Nodus project in '{path}': no {MANIFEST_NAME}."]
    root = find_project_root(path)
    if root and os.path.abspath(root) != os.path.abspath(path):
        lines.append(
            f"The project root is '{root}' — run this from there, or name a "
            f"file directly."
        )
    else:
        lines.append(
            f"Name a file directly, or create a {MANIFEST_NAME} to make this a "
            f"project."
        )
    return " ".join(lines)


#: The parser lives in `nodus.cli.flags` so `nodus test` -- which dispatches
#: through `nodus.testing.cli` rather than through a branch below -- can use
#: the same one.  It had its own copy, with its own flag literals beside it
#: (#791).  Re-bound under the old private name: tests and the release probe
#: import it from here.
_parse_flags = parse_flags


def _parse_int(value: str, flag: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"Invalid integer for {flag}: {value}") from exc


def _parse_float(value: str, flag: str) -> float:
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"Invalid number for {flag}: {value}") from exc


def _parse_bool_flag(value: str, flag: str) -> bool:
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Invalid boolean for {flag}: {value}")


_HELP_FLAGS = ("--help", "-h")


def _print_result_output(result: dict) -> None:
    stdout = result.get("stdout") or ""
    stderr = result.get("stderr") or ""
    if stdout:
        write_stdout(stdout)
    if stderr:
        _print_stderr(stderr)


def _print_error(result: dict, *, path: str | None = None) -> None:
    payload = result.get("error")
    if isinstance(payload, dict):
        _print_stderr(format_error_payload(payload))
        return
    err = result.get("errors")
    if isinstance(err, list) and err:
        _print_stderr(format_error_payload(err[0]))
        return
    if "message" in result:
        _print_stderr(str(result["message"]))
        return
    if path:
        _print_stderr(f"Error in {path}")


def _spawned_failure_exit(vm) -> int:
    """Exit 1 when a coroutine the program spawned failed unjoined (#1117).

    Each failure was already printed to stderr as it happened, and the program
    then finished, so `nodus run` exited 0 and a script or CI step read the
    failure as success. `Scheduler.spawned_failures()` decides which count: not
    a joined one, and not a workflow step's, which `run_workflow` returned.
    """
    failed = vm.scheduler.spawned_failures()
    if not failed:
        return 0
    noun = "coroutine" if len(failed) == 1 else "coroutines"
    _print_stderr(f"Error: {len(failed)} spawned {noun} failed (reported above).")
    return 1


def run_file(
    path: str | None,
    *,
    trace: bool = False,
    trace_no_loc: bool = False,
    trace_limit: int | None = None,
    trace_filter: str | None = None,
    trace_scheduler: bool = False,
    trace_events: bool = False,
    trace_json: bool = False,
    trace_file: str | None = None,
    trace_imports: bool = False,
    trace_errors: bool = False,
    optimize: bool = True,
    dump_bytecode: bool = False,
    project_root: str | None = None,
    max_steps: int | None = None,
    timeout_ms: int | None = None,
    max_stdout_chars: int | None = None,
    allowed_paths: list[str] | None = None,
    writable_paths: list[str] | None = None,
    compile_functions: bool = False,
) -> int:
    is_project_run = path is None or (path is not None and os.path.isdir(str(path)))
    resolved_path, project_root, err = _resolve_run_target(path, project_root)
    if err:
        _print_stderr(err)
        return 1
    if resolved_path is None or not os.path.isfile(resolved_path):
        _print_stderr(f"File not found: {resolved_path or path}")
        return 1
    path = resolved_path
    if is_project_run and project_root:
        abs_root = os.path.abspath(project_root)
        _print_stderr(f"Running project from: {abs_root}")
        _print_stderr(f"Entry: {os.path.relpath(path, abs_root)}")
    if path.endswith(".tl"):
        # D2: `.tl` warned from 1.x and is refused since the major. Refused here,
        # by name, rather than run as any other file would be: the import
        # resolver no longer looks for `.tl`, so a `.tl` program that imports
        # a `.tl` module would fail later with a less useful message.
        _print_stderr(
            f"Error: .tl source files are no longer supported. Rename "
            f"{os.path.basename(path)} to "
            f"{os.path.splitext(os.path.basename(path))[0]}.nd."
        )
        return 1
    code = _read_file(path)
    # #342: errors that carry their own path already report a resolved one. This
    # is the fallback used by errors that carry none — a sandbox limit, say —
    # and echoing the path as typed there was the last way the same command
    # could print two path conventions depending on how it failed.
    result, _vm = run_source(
        code,
        filename=os.path.abspath(path),
        trace=trace,
        trace_no_loc=trace_no_loc,
        trace_limit=trace_limit,
        trace_filter=trace_filter,
        trace_scheduler=trace_scheduler,
        trace_events=trace_events,
        trace_json=trace_json,
        trace_file=trace_file,
        trace_imports=trace_imports,
        trace_errors=trace_errors,
        optimize=optimize,
        dump_bytecode=dump_bytecode,
        compile_functions=compile_functions,
        project_root=project_root,
        max_steps=MAX_STEPS if max_steps is None else max_steps,
        timeout_ms=EXECUTION_TIMEOUT_MS if timeout_ms is None else timeout_ms,
        max_stdout_chars=MAX_STDOUT_CHARS if max_stdout_chars is None else max_stdout_chars,
        allowed_paths=allowed_paths,
        writable_paths=writable_paths,
        # #907: output appears as the program writes it. Not with
        # --dump-bytecode, which prints its disassembly before the program's
        # output and would otherwise print it after.
        stream_output=not dump_bytecode,
    )
    if dump_bytecode and result.get("disassembly"):
        stdout_print(result["disassembly"])
    _print_result_output(result)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    return _spawned_failure_exit(_vm)


def _format_profile_report(report: dict, *, max_functions: int = 10, max_opcodes: int = 10) -> str:
    total_ms = report.get("total_time_ms", 0.0)
    functions = report.get("functions", [])
    opcodes = report.get("opcode_counts", {})

    lines = [
        "Nodus Profiling Report",
        "----------------------",
        "",
        f"Total runtime: {total_ms:.3f} ms",
        "",
        "Top Functions:",
        "",
    ]

    if functions:
        func_rows = sorted(
            functions,
            key=lambda item: (-float(item.get("time_ms", 0.0)), -int(item.get("calls", 0)), str(item.get("name", ""))),
        )[:max_functions]
        name_width = max(len(str(item.get("name", ""))) for item in func_rows)
        for item in func_rows:
            name = str(item.get("name", "")).ljust(name_width)
            calls = int(item.get("calls", 0))
            time_ms = float(item.get("time_ms", 0.0))
            lines.append(f"{name}  {calls} call{'s' if calls != 1 else ''}  {time_ms:.3f} ms")
    else:
        lines.append("<none>")

    lines.extend(["", "Top Opcodes:", ""])

    if opcodes:
        opcode_rows = sorted(opcodes.items(), key=lambda item: (-item[1], item[0]))[:max_opcodes]
        name_width = max(len(name) for name, _count in opcode_rows)
        for name, count in opcode_rows:
            lines.append(f"{name.ljust(name_width)}  {count}")
    else:
        lines.append("<none>")

    return "\n".join(lines)


def profile_file(
    path: str,
    *,
    project_root: str | None = None,
    json_output: bool = False,
    optimize: bool = True,
    max_steps: int | None = None,
    timeout_ms: int | None = None,
    max_stdout_chars: int | None = None,
    allowed_paths: list[str] | None = None,
    writable_paths: list[str] | None = None,
) -> int:
    resolved_path, project_root, err = _resolve_run_target(path, project_root)
    if err:
        _print_stderr(err)
        return 1
    if resolved_path is None or not os.path.isfile(resolved_path):
        _print_stderr(f"File not found: {resolved_path or path}")
        return 1
    path = resolved_path
    code = _read_file(path)
    profiler = Profiler()
    profiler.start()
    try:
        result, _vm = run_source(
            code,
            filename=path,
            optimize=optimize,
            project_root=project_root,
            max_steps=MAX_STEPS if max_steps is None else max_steps,
            timeout_ms=EXECUTION_TIMEOUT_MS if timeout_ms is None else timeout_ms,
            max_stdout_chars=MAX_STDOUT_CHARS if max_stdout_chars is None else max_stdout_chars,
            profiler=profiler,
            allowed_paths=allowed_paths,
            writable_paths=writable_paths,
        )
    finally:
        profiler.stop()

    if not result.get("ok", False):
        if not json_output:
            _print_result_output(result)
        _print_error(result, path=path)
        return 1

    if not json_output:
        _print_result_output(result)
        stdout_print(_format_profile_report(profiler.report()))
        return _spawned_failure_exit(_vm)

    report = profiler.report()
    payload = {
        "runtime_ms": float(report.get("total_time_ms", 0.0)),
        "functions": report.get("functions", []),
        "opcodes": report.get("opcode_counts", {}),
        # #1084: the program's own output was dropped. Printing it before the
        # report would make stdout unparseable, so it travels in the payload.
        "stdout": result.get("stdout", ""),
    }
    _json_print(payload)
    return _spawned_failure_exit(_vm)


def _report_staged(
    path: str, *, project_root: str | None, imports: list | None = None,
) -> int:
    """`nodus check --staged`: what breaks at the next major (plan gate G3).

    Reports every staged flip in the register, including any that nothing
    looked at. That is R4 of `docs/design/v6/01-readiness.md`: a bare "no
    issues" over a flip nobody checked would be the comfortable lie #797
    already taught this project to distrust.
    """
    from nodus.tooling.staged_readiness import scan

    sources = []
    try:
        sources.append((os.path.abspath(path), _read_file(path)))
    except OSError as exc:
        _print_stderr(f"Could not read {path}: {exc}")
        return 1
    # #1022: what the entry file imports is scanned too, as the report says.
    # The entry stays first: `scan` treats every later file as a library.
    for imported in imports or []:
        try:
            sources.append((imported, _read_file(imported)))
        except OSError:
            continue

    report = scan(
        sources=sources,
        project_root=project_root,
    )
    # A report from earlier runs upgrades the flips nothing static can reach.
    # Nothing to configure when it is absent: the scan is the static half.
    if report.error:
        _print_stderr(f"Error: {report.error}")
        return 1

    checked = report.roots[0] if report.roots else path
    if len(report.roots) > 1:
        checked += f" and {len(report.roots) - 1} file(s) it imports"
    stdout_print(f"Staged for {report.target} — checked {checked}")
    stdout_print(
        "  (the entry file and what it imports; a file nothing imports is not "
        "compiled, so it cannot fail at the major)"
    )
    stdout_print("")
    host_flips = [flip for flip in report.flips if flip.host_api]
    if not report.source_flips:
        for flip in host_flips:
            stdout_print(f"  [host API]    {flip.name} (#{flip.issue})")
            stdout_print(f"                {flip.host_api}")
        if host_flips:
            stdout_print("")
        # Every flip has landed and left the register's `flips` section. Say
        # that, rather than "nothing found in the 0 flip(s) checked", which
        # reads as a scan that ran and passed. Landed flips' scans run under
        # plain `nodus check`.
        stdout_print(
            f"No behaviour changes are staged for {report.target}"
            + (" in .nd source; the host API change(s) above affect embedders" if host_flips else "")
            + ". Plain `nodus check` reports what the landed ones find."
        )
        return 0
    total = 0
    for flip in report.flips:
        label = f"{flip.name} (#{flip.issue})"
        if flip.host_api:
            stdout_print(f"  [host API]    {label}")
            stdout_print(f"                {flip.host_api}")
            continue
        if flip.observed:
            label += "  [from a run]"
        if not flip.checked:
            stdout_print(f"  [not checked] {label}")
            stdout_print(f"                {flip.reason}")
            continue
        if not flip.findings:
            stdout_print(f"  [ok]          {label}")
            continue
        total += len(flip.findings)
        stdout_print(f"  [{len(flip.findings):>2} found]   {label}")
        for finding in flip.findings:
            stdout_print(f"                {finding.render()}")
    stdout_print("")
    unchecked = len(report.unchecked)
    if total:
        summary = f"{total} thing(s) to fix before {report.target}"
    else:
        summary = f"nothing found in the {len(report.source_flips) - unchecked} flip(s) checked"
    if unchecked:
        summary += f"; {unchecked} could not be checked from source"
    stdout_print(summary)
    if unchecked and not report.observed_report:
        stdout_print(
            "  For the rest, run your program or tests with "
            "NODUS_STAGED_FLIP_REPORT=<path> set, then re-run this."
        )
    # Exit 0 either way. This reports what is coming; it is not a gate, and a
    # project mid-migration should not have its build broken by the tool that
    # exists to help it migrate.
    return 0


def check_file(
    path: str, *, project_root: str | None = None, staged: bool = False
) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    # #342: report the resolved path, matching `nodus run` and every other error
    # site. `check` parses the entry file itself rather than through the module
    # loader, so it was the last place a syntax error echoed the path as typed
    # while the same error from `run` — or from any imported module — printed an
    # absolute one. The success line below still echoes what the user typed; it
    # is not an error location.
    result = check_source(code, filename=os.path.abspath(path), project_root=project_root)
    if not result.get("ok", False):
        _print_error(result, path=os.path.abspath(path))
        return 1
    # v6-flip: unknown-type-name
    # Warnings do not fail the check. An unknown type name was one (#609) until
    # 6.0.0 made it a syntax error, which the `ok` check above reports.
    warnings = result.get("warnings") or []
    if staged:
        return _report_staged(path, project_root=project_root,
                              imports=result.get("imports"))
    for warning in warnings:
        _print_stderr(
            f"{os.path.abspath(path)}:{warning['line']}:{warning['column']}: "
            f"warning: {warning['message']}"
        )
    # A landed flip's scan (the register's `landed` section): code that now
    # fails at run time, found before it runs, in the entry and its imports.
    from nodus.tooling.staged_readiness import landed_findings

    sources = [(os.path.abspath(path), code)]
    for imported in result.get("imports") or []:
        try:
            sources.append((imported, _read_file(imported)))
        except OSError:
            continue
    errors = 0
    for severity, finding in landed_findings(sources):
        errors += severity == "error"
        if severity == "warning":
            warnings.append(finding)
        _print_stderr(f"{finding.render().replace(': ', f': {severity}: ', 1)}")
    if errors:
        _print_stderr(f"{path}: {errors} error(s)")
        return 1
    stdout_print(f"{path}: OK" + (f" ({len(warnings)} warning(s))" if warnings else ""))
    return 0


def ast_file(path: str, *, compact: bool = False) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result = build_ast(code, filename=path, compact=compact)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    pretty = result.get("ast_pretty", "")
    stdout_print(pretty)
    return 0


def dis_file(path: str, *, include_locs: bool = False, project_root: str | None = None) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result = disassemble_source(code, filename=path, project_root=project_root)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    text = "\n".join(result.get("dis_pretty", []))
    if include_locs:
        text = format_disassembly_with_locs(text)
    else:
        # #1083: locations were printed whether or not `--loc` was given.
        text = format_disassembly_without_locs(text)
    stdout_print(text)
    return 0


def debug_file(
    path: str,
    *,
    project_root: str | None = None,
    debugger_input: Callable[[str], str] = input,
    debugger_output: Callable[[str], None] = print,
) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result, _vm = debug_source(
        code,
        filename=path,
        project_root=project_root,
        debugger_input=debugger_input,
        debugger_output=debugger_output,
    )
    _print_result_output(result)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    return _spawned_failure_exit(_vm)


def _json_print(payload) -> None:
    stdout_print(json.dumps(payload))


def _json_load(value: str):
    return json.loads(value)


def _resolve_installed_version() -> str:
    try:
        return metadata.version("nodus-lang")
    except Exception:
        return "dev"


def _resolve_server_host_port(flags: dict) -> tuple[str, int] | tuple[None, None]:
    host = flags.get("--host") or SERVER_HOST
    port = flags.get("--port") or SERVER_PORT
    try:
        return str(host), int(port)
    except ValueError:
        _print_stderr(f"Invalid port: {port}")
        return None, None


_BAD_FLAG = object()


def _parse_time_limit(flags: dict):
    """`--time-limit SECS` as milliseconds, None when absent, `_BAD_FLAG` after
    printing the parse error (#857). One definition of the unit: `serve`,
    `workflow run`, `goal-run` and the legacy `workflow-run` all read it here,
    so no command can take seconds while another takes milliseconds again."""
    if "--time-limit" not in flags:
        return None
    try:
        return _parse_int(str(flags["--time-limit"]), "--time-limit") * 1000
    except ValueError as exc:
        _print_stderr(str(exc))
        return _BAD_FLAG


def _run_workflow(
    path: str,
    workflow_name: str | None = None,
    *,
    project_root: str | None = None,
    time_limit_ms: int | None = None,
) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result, _vm = run_workflow_code(
        VM([], {}, code_locs=[], source_path=None),
        code,
        filename=path,
        workflow_name=workflow_name,
        project_root=project_root,
        timeout_ms=EXECUTION_TIMEOUT_MS if time_limit_ms is None else time_limit_ms,
    )
    _print_result_output(result)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    _json_print(result.get("result"))
    return 0


def _plan_workflow(path: str, workflow_name: str | None = None, *, project_root: str | None = None) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result, _vm = plan_workflow_code(VM([], {}, code_locs=[], source_path=None), code, filename=path, workflow_name=workflow_name, project_root=project_root)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    _json_print(result.get("result"))
    return 0


def _run_goal(
    path: str,
    goal_name: str | None = None,
    *,
    project_root: str | None = None,
    time_limit_ms: int | None = None,
) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result, _vm = run_goal_code(
        VM([], {}, code_locs=[], source_path=None),
        code,
        filename=path,
        goal_name=goal_name,
        project_root=project_root,
        timeout_ms=EXECUTION_TIMEOUT_MS if time_limit_ms is None else time_limit_ms,
    )
    _print_result_output(result)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    _json_print(result.get("result"))
    return 0


def _plan_goal(path: str, goal_name: str | None = None, *, project_root: str | None = None) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    result, _vm = plan_goal_code(VM([], {}, code_locs=[], source_path=None), code, filename=path, goal_name=goal_name, project_root=project_root)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    _json_print(result.get("result"))
    return 0


def _print_runner_answer(result: dict) -> int:
    """Print what a resume or replay *answered*, and exit by it (#920).

    These commands get a two-level result. The outer one says whether the
    command executed; the inner `result["result"]` is the workflow runner's own
    answer -- and a run that does not exist, cannot be claimed or is not a
    workflow comes back as an inner `{"ok": false, ...}` with the outer one fine.
    Exiting by the outer level alone printed the failure and returned 0, so a
    script or cron job checking the exit code was told it worked. The JSON is
    printed either way; it is the report.

    One function for every command of that shape (resume, goal resume,
    replay), so the check cannot be added to one and missed by another.

    #1110: the runner now decides that itself -- a refused answer makes its
    outer `ok` false, with the answer kept under `result` -- so this exits by
    the outer `ok` alone and prints the answer whenever there is one.
    """
    answer = result.get("result")
    if isinstance(answer, dict):
        _json_print(answer)
        return 0 if result.get("ok", False) else 1
    if not result.get("ok", False):
        _print_error(result)
        return 1
    _json_print(answer)
    return 0


def _run_resume_workflow(graph_id: str, checkpoint: str | None) -> int:
    result, _vm = resume_workflow(graph_id, checkpoint)
    return _print_runner_answer(result)


def _run_resume_goal(graph_id: str, checkpoint: str | None) -> int:
    result, _vm = resume_goal(graph_id, checkpoint)
    return _print_runner_answer(result)


# #499: `nodus workflow cleanup` with no retention configured used to remove
# nothing at all -- unset meant *forever*, so the store (which persists every
# run's whole program source) grew without bound unless an operator both knew
# about the env var and set it. A finite default makes the explicit cleanup
# command meaningful out of the box; nothing prunes automatically -- cleanup
# still only runs when invoked. 30 days, matching the store's
# `terminal_max_age_days`. `NODUS_WORKFLOW_RETENTION_SECONDS=0` disables
# retention-based removal (only `--force` removes then); an invalid or
# negative value falls back to the default rather than silently disabling.
DEFAULT_WORKFLOW_RETENTION_SECONDS = 30 * 24 * 60 * 60


def _default_retention_seconds() -> int:
    raw = os.environ.get("NODUS_WORKFLOW_RETENTION_SECONDS")
    if raw is None:
        return DEFAULT_WORKFLOW_RETENTION_SECONDS
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_WORKFLOW_RETENTION_SECONDS
    if value < 0:
        return DEFAULT_WORKFLOW_RETENTION_SECONDS
    return value


def _workflow_list(project_root: str | None) -> int:
    with _project_root_context(project_root):
        snapshots = _task_graph.list_graph_snapshots_info()
    _json_print(snapshots)
    return 0


def _workflow_resume_cli(graph_id: str, checkpoint: str | None, project_root: str | None) -> int:
    with _project_root_context(project_root):
        return _run_resume_workflow(graph_id, checkpoint)


def _workflow_dead_letters(project_root: str | None) -> int:
    with _project_root_context(project_root):
        runs = [record.to_dict() for record in get_default_workflow_runner().list_dead_lettered_runs()]
    _json_print(runs)
    return 0


def _workflow_runs(
    project_root: str | None,
    statuses: list[str] | None = None,
    *,
    workflow_name: str | None = None,
    execution_kind: str | None = None,
    updated_after_ms: float | None = None,
    updated_before_ms: float | None = None,
    has_retry: bool | None = None,
    has_wait: bool | None = None,
    replay_count_min: int | None = None,
    limit: int | None = None,
    offset: int = 0,
    cursor: str | None = None,
) -> int:
    with _project_root_context(project_root):
        normalized = {status.strip() for status in (statuses or []) if isinstance(status, str) and status.strip()}
        runner = get_default_workflow_runner()
        payload = runner.run_inventory(
            statuses=normalized or None,
            workflow_name=workflow_name,
            execution_kind=execution_kind,
            updated_after_ms=updated_after_ms,
            updated_before_ms=updated_before_ms,
            has_retry=has_retry,
            has_wait=has_wait,
            replay_count_min=replay_count_min,
            limit=limit,
            offset=offset,
            cursor=cursor,
        )
    _json_print(payload)
    return 0


def _workflow_inspect(graph_id: str, project_root: str | None) -> int:
    with _project_root_context(project_root):
        record = get_default_workflow_runner().get_run(graph_id)
    if record is None:
        _print_stderr(f"Workflow run not found: {graph_id}")
        return 1
    _json_print(record.to_dict())
    return 0


def _workflow_cancel_cli(run_id: str, project_root: str | None) -> int:
    """`nodus workflow cancel <graph_id>` (#395 SS7).

    Marks the record cancelled. This is the cross-process half, and it is
    **cooperative**: the CLI cannot reach into the scheduler of whichever process
    owns a running run, so it marks the store and that process stops at its next
    step boundary. The message says so, because a cancel that silently does
    nothing until a long agent call returns is worse than one that admits it.
    """
    with _project_root_context(project_root):
        runner = get_default_workflow_runner()
        before = runner.get_run(run_id)
        result = runner.cancel_run(run_id)
    if not result.get("ok"):
        reason = result.get("reason", "could not cancel")
        if result.get("status"):
            reason = f"{reason} (status: {result['status']})"
        _print_stderr(f"Not cancelled: {run_id} -- {reason}")
        return 1
    stdout_print(f"Cancelled {run_id} (was {result.get('cancelled_from')})")
    from nodus.orchestration.workflow_state import EXECUTION_KIND_COROUTINE
    if before is not None and before.execution_kind == EXECUTION_KIND_COROUTINE:
        # #912: where a durable coroutine notices is not a step boundary.
        stdout_print("A durable coroutine running in another process stops at its next "
              "checkpoint or claim renewal, after running its finally blocks.")
    else:
        stdout_print("A run owned by another process stops at its next step boundary.")
    return 0


def _workflow_replay_cli(
    graph_id: str,
    checkpoint: str | None,
    project_root: str | None,
    *,
    rearm_only: bool = False,
) -> int:
    with _project_root_context(project_root):
        result, _vm = replay_workflow(graph_id, checkpoint, rearm_only=rearm_only)
    return _print_runner_answer(result)


def _workflow_migrate_state(project_root: str | None, graph_id: str | None = None) -> int:
    with _project_root_context(project_root):
        payload: Any
        if graph_id:
            payload = _task_graph.migrate_graph_snapshot(graph_id)
        else:
            payload = _task_graph.migrate_all_graph_snapshots()
    _json_print(payload)
    return 0


def _workflow_sweep(project_root: str | None, *, min_idle_ms: float,
                    rebuild_effects: str | None = None) -> int:
    """Drive one sweep without a server: expire waits, resume retries, adopt orphans (#176).

    `WorkflowFrameworkRunner.sweep()` has always done all three, and until now the
    only thing that called it was `nodus serve`'s background loop. So *"all
    automation that spans process boundaries requires host code"* was true for a
    narrow reason: the mechanism existed and had no door onto it. An external cron
    calling this command is the missing half of self-scheduling — and the run's
    own `deadline_ms` decides what is due, so the cron's period only bounds
    latency, not correctness.

    **Rehydration is explicit, and that is a security decision, not an
    ergonomics one.** The issue asks for a `rehydrate_runs()` call in the default
    runner's constructor. Since #499 a run record carries the whole program
    source, and `.nodus/` is CWD-relative — so auto-rehydration on construction
    would mean that entering a directory someone else prepared compiles and runs
    their program, at import time, with nobody having asked. `SECURITY_POSTURE.md
    §6b` already treats the stored source as sensitive; executing it
    automatically would turn a confidentiality note into an execution boundary.
    Requiring the operator to type this is the whole guard.

    `min_idle_ms` gates the adoption half only. A background sweeper cannot tell
    an orphan from a run someone is in the middle of, so it should pass one; a
    one-shot invocation defaults to 0 and adopts immediately, matching `sweep()`'s
    own default.
    """
    with _project_root_context(project_root):
        runner = get_default_workflow_runner()

        def _vm_factory(_record):
            # The same shape `nodus serve` builds (#390): a bare VM that carries
            # *this* runner, so rehydration reads the store the caller meant and
            # not whatever module state happened to be set.
            vm = VM([], {}, code_locs=[], source_path=None)
            vm.workflow_runner = runner
            if rebuild_effects is not None:
                vm.rebuild_effects = rebuild_effects  # #917, set only when asked
            return vm

        # A resumed workflow runs *here*, so its `print`s land on this process's
        # stdout -- ahead of the JSON, breaking the one contract this command has
        # with the cron that calls it. Captured and carried in the report instead:
        # nothing is lost, and the output stays parseable. Found by scheduling a
        # step that prints (#176).
        program_output = io.StringIO()
        with redirect_stdout(program_output):
            report = runner.sweep(_vm_factory, min_idle_ms=min_idle_ms)
    captured = program_output.getvalue()
    if captured:
        report["stdout"] = captured
    _json_print(report)

    def _failures(value: object) -> list[object]:
        # `sweep()` returns `dict[str, object]`, so each bucket has to be narrowed
        # before it can be walked. Written out rather than indexed blindly because
        # mypy on CI reads the working tree's annotation while a local run reads
        # the *installed* nodus_lang_workflow -- the gap CLAUDE.md documents, here
        # reaching a consumer in `src/nodus/` rather than the package itself.
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict) and item.get("ok") is False]

    # A run that was adopted and then failed to resume is the case an operator
    # must not miss: it is no longer waiting, and nothing else will pick it up.
    failed = (_failures(report.get("rehydrated_runs")) + _failures(report.get("resumed_retries"))
              # #180 stage 4c: a durable coroutine that could not be resumed is
              # the same case -- unfinished, and nothing else will pick it up.
              + _failures(report.get("resumed_coroutines")))
    return 1 if failed else 0


def _workflow_deliver(
    project_root: str | None,
    event_type: str,
    *,
    correlation_key: str | None,
    payload_json: str | None,
    all_matching: bool,
) -> int:
    """Deliver an external event to the run(s) waiting for it (#181).

    `resume` needs a graph id. A webhook receiver has an event type and no id,
    and nothing could turn one into the other — a wait records its `event_type`
    durably, but the only queries taking one already required the run. So the
    host had to `list_runs()` and reach into `record.wait`, which is not a
    published surface.

    **Explicit, for the same reason `sweep` is.** A run record carries the whole
    program source (#499) and `.nodus/` is CWD-relative, so anything that
    re-entered runs on its own would compile and execute a program somebody else
    left in a directory. This closes the lookup and leaves the boundary alone.
    """
    payload: dict[str, object] | None = None
    if payload_json is not None:
        try:
            parsed = json.loads(payload_json)
        except json.JSONDecodeError as err:
            print(f"error: --payload is not valid JSON: {err}", file=sys.stderr)
            return 2
        if not isinstance(parsed, dict):
            # The wait's schema (#472) describes an object, and `resume_payload`
            # is merged as one. A bare list or string would be accepted here and
            # fail further in, naming the step rather than the flag.
            print(
                f"error: --payload must be a JSON object, got "
                f"{type(parsed).__name__}",
                file=sys.stderr,
            )
            return 2
        payload = parsed

    with _project_root_context(project_root):
        runner = get_default_workflow_runner()

        def _vm_factory(_record):
            # Same shape as the sweep's (#390): a bare VM carrying *this* runner,
            # so the resume reads the store the caller meant.
            vm = VM([], {}, code_locs=[], source_path=None)
            vm.workflow_runner = runner
            return vm

        # A delivered run resumes *here*, so its `print`s would land ahead of the
        # JSON and break the contract with whatever called this. Same capture the
        # sweep does, and for the same reason.
        program_output = io.StringIO()
        with redirect_stdout(program_output):
            report = runner.deliver_event(
                _vm_factory,
                event_type,
                payload=payload,
                correlation_key=correlation_key,
                all_matching=all_matching,
            )
    captured = program_output.getvalue()
    if captured:
        report["stdout"] = captured
    _json_print(report)

    # Exit 2 for ambiguity, 1 for a delivery that failed, 0 otherwise --
    # including "nobody was waiting", which is not a failure: a dispatcher does
    # not control whether the event beats the run to the store. Distinguished so
    # a cron can retry a 1 and must not retry a 2.
    if report.get("category") == "ambiguous_delivery":
        return 2
    delivered = report.get("delivered")
    if isinstance(delivered, list) and any(
        isinstance(item, dict) and item.get("ok") is False for item in delivered
    ):
        return 1
    return 0


def _workflow_migrate_store(
    project_root: str | None,
    *,
    to_backend: str,
    from_backend: str | None,
    store_path: str | None,
    dry_run: bool,
    overwrite: bool,
) -> int:
    """Copy run records between store backends (#174).

    The source defaults to the *other* backend, so the common case, "I have been
    running on `local` and want `sqlite`", needs only `--to sqlite`.

    It used to default to the store the default runner was using. Now
    that is SQLite (#797), and building it refuses while the JSON store holds
    runs SQLite lacks, which is exactly the state this command repairs. So no
    store here is built through the refusing path: the migration is the remedy
    the refusal names, and it must be able to run.

    The target is the store the runtime will open afterwards: with no backend
    configured and `--to sqlite`, the default SQLite file beside the JSON store.
    """
    from nodus_lang_workflow.runner import default_store_root
    from nodus_lang_workflow.store import (
        DEFAULT_WORKFLOW_STORE_BACKEND,
        create_workflow_store,
        migrate_workflow_store,
        workflow_store_backend_from_env,
        workflow_store_path_from_env,
    )

    with _project_root_context(project_root):
        env_backend = workflow_store_backend_from_env()
        root = default_store_root()
        to_name = to_backend.strip().lower()
        from_name = from_backend or ("local" if to_name == "sqlite" else "sqlite")

        def _build(name: str, path: str | None = None):
            # The environment's path is the SQLite file, and one end of every
            # migration is the JSON store, which takes none (#1209).
            if path is None and name != "local":
                path = workflow_store_path_from_env()
            # The unchosen default resolves its path beside the JSON store; an
            # explicit backend keeps the meaning it had in 5.x.
            unchosen = name == DEFAULT_WORKFLOW_STORE_BACKEND and env_backend is None
            return create_workflow_store(
                backend=None if unchosen else name,
                root=root,
                path=path,
                refuse_stranded=False,
            )

        try:
            source = _build(from_name.strip().lower())
            target = _build(to_name, store_path or None)
        except ValueError as exc:
            _print_stderr(str(exc))
            return 1
        report = migrate_workflow_store(
            source, target, dry_run=dry_run, overwrite=overwrite
        )
    _json_print(report)
    # A record that could not be copied is the one case an operator must not
    # miss: the run still exists in the source and will not be in the new store.
    return 1 if report.get("failed_count") else 0


def _workflow_cleanup(project_root: str | None, retention_seconds: int | None, force: bool) -> int:
    now_ms = int(time.time() * 1000)
    threshold = retention_seconds if retention_seconds is not None else _default_retention_seconds()
    removed: list[str] = []
    records_removed: list[str] = []
    with _project_root_context(project_root):
        store = get_default_workflow_runner().store
        snapshots = _task_graph.list_graph_snapshots_info()
        for snapshot in snapshots:
            graph_id = snapshot.get("graph_id")
            if not graph_id:
                continue
            should_remove = False
            if force:
                should_remove = True
            elif threshold and snapshot.get("status") in ("completed", "failed", "dead_lettered"):
                # #499: age comes from the state file's mtime. `updated_at` was
                # `runtime_time_ms()` then -- monotonic milliseconds since
                # *process start* -- so comparing it against wall-clock `now_ms`
                # made every terminal run look ancient and any configured
                # retention removed everything regardless of age. Latent while
                # retention was opt-in-and-unset; load-bearing once there was a
                # default.
                #
                # **That field is wall-clock now** (#725), so the reason no
                # longer holds; the mtime is kept because it is the age of the
                # thing actually being deleted here, which is the graph state.
                # The record-driven pass below does read `updated_at`, and has
                # to check `is_store_time` for records written before #725.
                try:
                    mtime_ms = os.path.getmtime(_task_graph._graph_state_path(graph_id)) * 1000.0
                except OSError:
                    mtime_ms = 0.0
                if mtime_ms and now_ms - mtime_ms >= threshold * 1000:
                    should_remove = True
            if should_remove:
                _task_graph.delete_graph_state(graph_id)
                _task_graph.delete_checkpoint(graph_id)
                removed.append(graph_id)
                # #476: a run is one thing split across two stores; removing the
                # graph state while its run record survives leaves the store's
                # directory growing forever and `workflow runs` listing ghosts.
                # The record goes too -- unless it says the run is still live
                # (a waiting record over a completed snapshot is the
                # administrative `mark_waiting` shape, and live state is not
                # cleanup's to delete without --force).
                record = store.get_run(graph_id)
                if record is not None and (force or record.status in TERMINAL_RUN_STATUSES):
                    if store.delete_run(graph_id):
                        records_removed.append(graph_id)
        # #501: children go with their parent. A nested run records
        # `parent_graph_id`; a child whose parent was just removed is a record
        # nothing can attribute any more, so it cascades (and its children in
        # turn -- hence the fixpoint loop) regardless of its own age.
        removed_set = set(removed)
        progress = bool(removed_set)
        while progress:
            progress = False
            for snapshot in snapshots:
                graph_id = snapshot.get("graph_id")
                parent_id = snapshot.get("parent_graph_id")
                if not graph_id or graph_id in removed_set:
                    continue
                if isinstance(parent_id, str) and parent_id in removed_set:
                    _task_graph.delete_graph_state(graph_id)
                    _task_graph.delete_checkpoint(graph_id)
                    removed.append(graph_id)
                    removed_set.add(graph_id)
                    record = store.get_run(graph_id)
                    if record is not None and (force or record.status in TERMINAL_RUN_STATUSES):
                        if store.delete_run(graph_id):
                            records_removed.append(graph_id)
                    progress = True

        # #734: everything above walks *graphs*, so a run record that never had
        # one is invisible to it. A run is `pending` between `create_run` and the
        # flip to `running`, and the graph is written later still — so a process
        # that dies in that window leaves a record nothing can reach: rehydration
        # needs graph state to adopt it, and this command needs a snapshot to
        # find it. It leaked forever, and `LocalWorkflowStore.list_runs()` is
        # linear in the directory (#380), so leaked records keep costing.
        #
        # Retired here rather than by adding `pending` to `TERMINAL_RUN_STATUSES`,
        # which was the obvious move and does not work: cleanup would still never
        # iterate the record, and `cancel_run` refuses anything terminal with
        # "already finished" — which a run that never started plainly has not.
        # The sets answer "may this be resumed" and "is this finished"; whether
        # cleanup may retire something is a third question.
        records_removed.extend(
            _retire_graphless_pending_runs(
                store, snapshots, set(removed), now_ms, threshold, force
            )
        )
    _json_print(
        {
            "removed": removed,
            "run_records_removed": records_removed,
            "retention_seconds": threshold,
            "force": force,
        }
    )
    return 0


def _retire_graphless_pending_runs(
    store, snapshots, already_removed: set, now_ms: int, threshold: int | None, force: bool
) -> list[str]:
    """Delete `pending` run records that have no graph, once they are old (#734).

    Deliberately narrow. `pending` is the one status where "no graph" is certain
    rather than inferred — the graph is written after the run starts, and a
    pending run never did. A `running` or `waiting` record without a graph is the
    same leak by a different route, but rehydration *attempts* those and records
    why it failed (#399), so they are visible; these were not visible at all.

    Age comes from the record's own `updated_at`, which is wall-clock since #725
    — the reason the loop above reads a file mtime instead is a comment written
    when that field was still monotonic-since-process-start. A record predating
    that change carries an uncomparable number and is left alone; `--force`
    still takes it.
    """
    from nodus.runtime.runtime_stats import is_store_time
    from nodus_lang_workflow.models import RUN_STATUS_PENDING

    known_graphs = {
        snapshot.get("graph_id") for snapshot in snapshots if snapshot.get("graph_id")
    }
    retired: list[str] = []
    for record in store.list_runs():
        if record.status != RUN_STATUS_PENDING:
            continue
        if record.run_id in known_graphs or record.run_id in already_removed:
            continue
        if not force:
            if not threshold:
                continue
            updated_at = record.updated_at
            if not is_store_time(updated_at):
                continue
            if now_ms - float(updated_at) < threshold * 1000:
                continue
        if store.delete_run(record.run_id):
            retired.append(record.run_id)
    return retired


def _run_workflow_checkpoints(graph_id: str) -> int:
    payload = workflow_checkpoints(graph_id)
    if not payload.get("ok", False):
        _print_stderr(payload.get("error", "Workflow checkpoints failed"))
        return 1
    _json_print(payload.get("checkpoints"))
    return 0


def _plan_graph_file(path: str, *, project_root: str | None = None, execute: bool = False) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    # #400: an inspection command must not run its target. The plan comes from
    # the flow declarations alone unless --execute opts into the old behaviour
    # (needed only for graphs constructed at runtime).
    planner = plan_graph_code if execute else plan_graph_static
    result, _vm = planner(VM([], {}, code_locs=[], source_path=None), code, filename=path, project_root=project_root)
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    _json_print(result.get("result"))
    return 0


def _show_graph_file(
    path: str,
    *,
    fmt: str = "mermaid",
    output: str | None = None,
    project_root: str | None = None,
    execute: bool = False,
) -> int:
    """Render a plan as Mermaid or DOT rather than printing it as JSON.

    Same plan object `graph run` prints -- this only changes the projection.
    """
    from nodus.orchestration.graph_render import FORMATS, GraphRenderError, render

    if fmt not in FORMATS:
        _print_stderr(f"Unknown --format {fmt!r}. Expected one of: {', '.join(FORMATS)}")
        return 1
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    code = _read_file(path)
    planner = plan_graph_code if execute else plan_graph_static
    result, _vm = planner(
        VM([], {}, code_locs=[], source_path=None), code, filename=path, project_root=project_root
    )
    if not result.get("ok", False):
        _print_error(result, path=path)
        return 1
    plan = result.get("result")
    if not isinstance(plan, dict):
        _print_stderr(f"Graph error at {path}: plan was not a graph object")
        return 1
    try:
        rendered = render(plan, fmt)
    except GraphRenderError as exc:
        _print_stderr(f"Graph error at {path}: {exc}")
        return 1
    if output:
        try:
            _write_file(output, rendered + "\n")
        except OSError as exc:
            _print_stderr(f"Could not write {output}: {exc}")
            return 1
        stdout_print(f"Wrote {fmt} graph to {output}")
    else:
        stdout_print(rendered)
    return 0


def _run_server(
    *,
    host: str = SERVER_HOST,
    port: int = SERVER_PORT,
    trace: bool = False,
    worker_sweep_interval_ms: int = WORKER_SWEEP_INTERVAL_MS,
    allowed_paths: list[str] | None = SANDBOX_DEFAULT,  # type: ignore[assignment]
    writable_paths: list[str] | None = None,
    allow_input: bool = False,
    allow_subprocess: bool = False,
    allow_network: bool = False,
    allow_env: bool = False,
    allowed_commands: list[str] | None = None,
    allowed_hosts: list[str] | None = None,
    auth_token: str | None = None,
    workflow_store_backend: str | None = None,
    workflow_store_path: str | None = None,
    timeout_ms: int = EXECUTION_TIMEOUT_MS,
) -> int:
    try:
        from nodus.services.server import serve  # lazy: see the note at the top
        serve(
            host=host,
            port=port,
            trace=trace,
            timeout_ms=timeout_ms,
            worker_sweep_interval_ms=worker_sweep_interval_ms,
            allowed_paths=allowed_paths,
            writable_paths=writable_paths,
            allow_input=allow_input,
            allow_subprocess=allow_subprocess,
            allow_network=allow_network,
            allow_env=allow_env,
            allowed_commands=allowed_commands,
            allowed_hosts=allowed_hosts,
            auth_token=auth_token,
            workflow_store_backend=workflow_store_backend,
            workflow_store_path=workflow_store_path,
        )
    except ValueError as _e:
        _print_stderr(str(_e))
        return 1
    return 0


def _workflow_plan_cli(args: list, flags: tuple, usage: str) -> int:
    """`nodus workflow plan` and its legacy spelling `workflow-plan` (#1145)."""
    positional, parsed = _parse_flags(args, *flags)
    if not positional:
        _print_stderr(f"Usage: {usage} <script.nd> [--workflow <name>] [--project-root <path>]")
        return 1
    project_root, err = _resolve_project_root(parsed.get("--project-root"))
    if err:
        _print_stderr(err)
        return 1
    return _plan_workflow(positional[0], workflow_name=parsed.get("--workflow"), project_root=project_root)


def _workflow_checkpoints_cli(args: list, flags: tuple, usage: str) -> int:
    """`nodus workflow checkpoints` and its legacy spelling (#1145)."""
    positional, _parsed = _parse_flags(args, *flags)
    if not positional:
        _print_stderr(f"Usage: {usage} <graph_id>")
        return 1
    return _run_workflow_checkpoints(positional[0])


def _run_snapshot_client(method: str, path: str, server, payload=None) -> int:
    """`snapshot`, `snapshots`, `restore`: print the server's answer, exit 1 on
    an `error` in it, or on no answer at all (#1142)."""
    try:
        answer = _server_call(method, path, server, payload)
    except _ServerUnreachable as exc:
        _print_stderr(f"Error: {exc}")
        return 1
    _json_print(answer)
    return 0 if "error" not in answer else 1


def _run_snapshot(session_id: str, *, host: str, port: int, token: str | None = None) -> int:
    return _run_snapshot_client("POST", "/snapshot", (host, port, token), {"session": session_id})


def _run_snapshots(*, host: str, port: int, token: str | None = None) -> int:
    return _run_snapshot_client("GET", "/snapshots", (host, port, token))


def _run_restore(snapshot_id: str, *, host: str, port: int, token: str | None = None) -> int:
    return _run_snapshot_client("POST", "/restore", (host, port, token), {"snapshot": snapshot_id})


def _run_worker(host: str, port: int, *, poll_interval: float = 0.1, token: str | None = None) -> int:
    server = (host, port, token)
    try:
        register = _server_call("POST", "/worker/register", server, {"capabilities": []})
        worker_id = register.get("worker_id")
        if not worker_id:
            _print_stderr("Failed to register worker.")
            return 1
        stdout_print(f"worker_id={worker_id}")
        # A worker runs until stopped, so a block-buffered pipe (a supervisor,
        # a log collector) would not see its id until the buffer filled.
        if sys.stdout is not None:
            sys.stdout.flush()
        while True:
            job = _server_call("POST", "/worker/poll", server, {"worker_id": worker_id})
            job_id = job.get("job_id")
            if job_id:
                _server_call(
                    "POST",
                    "/worker/result",
                    server,
                    {"worker_id": worker_id, "job_id": job_id, "status": "execute"},
                )
                continue
            time.sleep(poll_interval)
    except _ServerUnreachable as exc:
        # #1142: no server at the start, or the server going away mid-poll,
        # printed a raw ConnectionRefusedError traceback.
        _print_stderr(f"Error: {exc}")
        return 1
    except KeyboardInterrupt:
        return 0


# #1141: these six commands are clients of a running `nodus serve`. They used to
# act on this process's own memory store, tool and agent registry, which die with
# the process: `memory-put k` then `memory-get k` printed `null`, and no CLI
# process could ever have an agent registered. The server holds the store and the
# registries for its lifetime, and already serves each operation.


class _ServerUnreachable(Exception):
    """A server-client command could not get an answer; the message says why."""


def _server_call(
    method: str, path: str, server: tuple[str, int, str | None], payload=None, *, session: str | None = None
) -> dict:
    """One request to a running server, as its JSON answer.

    `session` names the session the request is for; without it the server uses
    the memory it shares between requests that name none.

    Raises `_ServerUnreachable` with a one-line reason instead of a traceback
    when there is no server, it refuses the token, or it answers with no JSON.
    """
    host, port, token = server
    headers = {}
    body = None
    if session is not None:
        # In the body of a request that has one, in the URL of one that does
        # not: where `nodus serve` reads it (#1210).
        if payload is not None:
            payload = {**payload, "session": session}
        else:
            path += ("&" if "?" in path else "?") + "session=" + urllib.parse.quote(session, safe="")
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload)
    token = token or _server_auth_token_from_env()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        conn = http.client.HTTPConnection(host, port, timeout=30)
        try:
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
        finally:
            conn.close()
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise _ServerUnreachable(
            f"cannot reach a Nodus server at {host}:{port} ({reason}). "
            "Start one with `nodus serve`, or pass --host/--port."
        ) from None
    if resp.status == 401:
        raise _ServerUnreachable(
            f"the server at {host}:{port} refused the request as unauthorized. "
            "Pass --auth-token or set NODUS_SERVER_TOKEN."
        )
    try:
        return json.loads(data) if data else {}
    except json.JSONDecodeError:
        raise _ServerUnreachable(f"the server at {host}:{port} answered HTTP {resp.status} with no JSON body") from None


def _server_command(
    method: str, path: str, server, payload=None, *, session: str | None = None, whole: bool = False
) -> int:
    """Run one server-client command: print the answer, exit by its `ok`.

    `whole` prints the full result record (tool-call, agent-call); otherwise
    just its `result`, as the memory commands always have.
    """
    try:
        answer = _server_call(method, path, server, payload, session=session)
    except _ServerUnreachable as exc:
        _print_stderr(f"Error: {exc}")
        return 1
    if whole:
        _json_print(answer)
        return 0 if answer.get("ok", False) else 1
    if not answer.get("ok", False):
        _print_error(answer)
        return 1
    _json_print(answer.get("result"))
    return 0


def _json_arg(text: str, what: str):
    """The `--json` argument as `(value, True)`, or `(None, False)` after
    printing why it is not JSON."""
    try:
        return _json_load(text), True
    except json.JSONDecodeError as _e:
        _print_stderr(f"Invalid JSON {what}: {_e}")
        return None, False


_SERVER_CLIENT_COMMANDS = frozenset(
    {"tool-call", "agent-call", "memory-get", "memory-put", "memory-delete", "memory-keys"}
)

#: (usage, needs a key or name, needs --json)
_SERVER_CLIENT_USAGE = {
    "tool-call": ("nodus tool-call <tool> --json <payload>", True, True),
    "agent-call": ("nodus agent-call <agent> --json <payload>", True, True),
    "memory-get": ("nodus memory-get <key>", True, False),
    "memory-put": ("nodus memory-put <key> --json <value>", True, True),
    "memory-delete": ("nodus memory-delete <key>", True, False),
    "memory-keys": ("nodus memory-keys", False, False),
}


def _run_server_client(command: str, cmd_args: list) -> int:
    positional, flags = _parse_flags(cmd_args, *flags_for(command))
    usage, needs_name, needs_json = _SERVER_CLIENT_USAGE[command]
    if (needs_name and not positional) or (needs_json and "--json" not in flags):
        _print_stderr(f"Usage: {usage} [--session ID] [--host HOST] [--port PORT] [--auth-token TOKEN]")
        return 1
    session = str(flags["--session"]) if "--session" in flags else None
    if session == "":
        # The server reads an empty id as none, so `--session "$UNSET"` would
        # quietly use the shared memory instead.
        _print_stderr("Error: --session needs a session id.")
        return 1
    host, port = _resolve_server_host_port(flags)
    if host is None or port is None:
        return 1
    server = (host, port, str(flags["--auth-token"]) if "--auth-token" in flags else None)
    name = positional[0] if positional else ""
    payload = str(flags.get("--json", ""))
    if command == "tool-call":
        return _tool_call(name, payload, server, session)
    if command == "agent-call":
        return _agent_call(name, payload, server, session)
    if command == "memory-get":
        return _memory_get(name, server, session)
    if command == "memory-put":
        return _memory_put(name, payload, server, session)
    if command == "memory-delete":
        return _memory_delete(name, server, session)
    return _memory_keys(server, session)


def _tool_call(name: str, args_json: str, server, session: str | None) -> int:
    args, ok = _json_arg(args_json, "payload")
    if not ok:
        return 1
    return _server_command("POST", "/tool/call", server, {"name": name, "args": args}, session=session, whole=True)


def _agent_call(name: str, payload_json: str, server, session: str | None) -> int:
    payload, ok = _json_arg(payload_json, "payload")
    if not ok:
        return 1
    return _server_command("POST", "/agent/call", server, {"name": name, "payload": payload}, session=session, whole=True)


def _memory_get(key: str, server, session: str | None) -> int:
    return _server_command("GET", "/memory?key=" + urllib.parse.quote(key, safe=""), server, session=session)


def _memory_put(key: str, value_json: str, server, session: str | None) -> int:
    value, ok = _json_arg(value_json, "value")
    if not ok:
        return 1
    return _server_command("POST", "/memory", server, {"key": key, "value": value}, session=session)


def _memory_delete(key: str, server, session: str | None) -> int:
    return _server_command("DELETE", "/memory/" + urllib.parse.quote(key, safe=""), server, session=session)


def _memory_keys(server, session: str | None) -> int:
    return _server_command("GET", "/memory", server, session=session)


def _format_file(path: str, *, check_only: bool = False, keep_trailing: bool = False) -> int:
    if not os.path.isfile(path):
        _print_stderr(f"File not found: {path}")
        return 1
    original = _read_file(path)
    try:
        formatted = format_source(original, keep_trailing_comments=keep_trailing)
    except LangSyntaxError as e:
        location = path
        if e.line is not None and e.col is not None:
            location = f"{path}:{e.line}:{e.col}"
        elif e.line is not None:
            location = f"{path}:{e.line}"
        _print_stderr(f"Syntax error at {location}: {e}")
        return 1
    if check_only:
        if formatted != original.replace("\r\n", "\n").replace("\r", "\n"):
            _print_stderr(f"File not formatted: {path}")
            return 1
        return 0
    if formatted != original:
        _write_file(path, formatted)
    return 0


#: The examples `nodus test-examples` runs, relative to whichever copy is found.
#: `file_utils_demo.nd` was listed here until 2026-09-07 and had not existed
#: since it was pruned on 2026-05-25 -- thirty tagged releases, every one of them
#: announcing a missing example on stderr and exiting 0, because `_run_examples`
#: only failed on a *failing* example and never on an absent one.
EXAMPLE_FILES = (
    "hello.nd",
    "features_demo.nd",
    "import_demo.nd",
    "namespace_import_demo.nd",
    "relative_import_demo.nd",
    "stdlib_demo.nd",
    "std_selective_import_demo.nd",
    ("project_layout_demo", "main.nd"),
)


def _examples_dir() -> Path:
    """The packaged copy if there is one, else the repo's own `examples/`.

    Both have to work. In a checkout the repo copy is the source of truth and is
    what a contributor edits; from a wheel there is no repo, and until #605's
    sibling fix there was no packaged copy either -- so `nodus test-examples`
    looked under `<venv>/Lib/examples`, found nothing, and said so while
    returning success.
    """
    packaged = Path(__file__).resolve().parents[1] / "examples"
    if packaged.is_dir():
        return packaged
    return Path(__file__).resolve().parents[3] / "examples"


def _example_paths() -> list[str]:
    root = _examples_dir()
    return [
        str(root.joinpath(*name) if isinstance(name, tuple) else root / name)
        for name in EXAMPLE_FILES
    ]


#: The wall-clock limit `nodus test-examples` gives each example. The command
#: checks that the shipped examples run, not that they beat `nodus run`'s 200 ms
#: default: an import compiles inside that window, and under coverage the
#: heaviest examples took 75-83 ms cold on the development machine. With the
#: default, the command failed intermittently on CI -- through `test_examples_shipped`
#: (fixed in the test in #971) and then through `test_cli_compatibility`, which
#: runs the command itself. So the limit is set here, once, for every caller.
EXAMPLE_TIMEOUT_MS = 30_000


def _run_examples() -> int:
    failures: list[str] = []
    missing: list[str] = []
    for path in _example_paths():
        if not os.path.isfile(path):
            missing.append(path)
            continue
        exit_code = run_file(path, timeout_ms=EXAMPLE_TIMEOUT_MS)
        if exit_code != 0:
            failures.append(path)
    if missing:
        _print_stderr("Missing examples:")
        for path in missing:
            _print_stderr(f"  {path}")
    if failures:
        _print_stderr("Examples failed:")
        for path in failures:
            _print_stderr(f"  {path}")
    # An example that is not there is not an example that passed. This returned 0
    # on `missing` for thirty releases, so the one deleted in 2026-05-25 was
    # announced by CI on every run and failed nothing.
    if failures or missing:
        return 1
    return 0


def _print_stability() -> int:
    """Print the stability summary; `nodus.cli.stability` says why it is data (#1098)."""
    from nodus.cli.stability import render

    stdout_print(render())
    return 0


def _nodus_status() -> int:
    cwd = os.path.abspath(os.getcwd())
    project = load_project_from(cwd)
    if project is None:
        stdout_print("No project found in current directory")
        stdout_print(f"{'Working dir:':<14}{cwd}")
        return 0
    abs_root = os.path.abspath(project.root)
    entry = project_entry_path(project)
    rel_entry = os.path.relpath(entry, abs_root)
    stdout_print(f"{'Project root:':<14}{abs_root}")
    stdout_print(f"{'Entry:':<14}{rel_entry}")
    stdout_print(f"{'Working dir:':<14}{cwd}")
    return 0


def _package_init(path: str | None) -> int:
    root = path or os.getcwd()
    try:
        _package_manager.init_project(root)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    stdout_print(f"Initialized Nodus project at {os.path.abspath(root)}/")
    return 0


def _package_install(path: str | None, *, registry_url: str | None = None, registry_token: str | None = None) -> int:
    root = path or os.getcwd()
    try:
        _package_manager.install_dependencies_for_project(root, update=False, registry_url=registry_url, cli_token=registry_token)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    return 0


def _package_update(path: str | None) -> int:
    root = path or os.getcwd()
    try:
        _package_manager.install_dependencies_for_project(root, update=True)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    return 0


def _package_list(path: str | None) -> int:
    root = path or os.getcwd()
    try:
        deps = _package_manager.list_dependencies(root)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    for name, status in deps:
        stdout_print(f"{name}: {status}")
    return 0


def _package_add(package_name: str, constraint: str | None, path: str | None) -> int:
    root = path or os.getcwd()
    try:
        _package_manager.add_dependency(root, package_name, constraint)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    return 0


def _package_remove(package_name: str, path: str | None) -> int:
    root = path or os.getcwd()
    try:
        _package_manager.remove_dependency(root, package_name)
    except Exception as _e:
        _print_stderr(str(_e))
        return 1
    return 0


def _run_login(registry_url: str | None = None) -> int:
    import getpass
    from nodus.tooling.user_config import UserConfig
    try:
        token = getpass.getpass("Registry token: ")
    except (KeyboardInterrupt, EOFError):
        stdout_print("\nLogin cancelled.")
        return 1
    if not token.strip():
        stdout_print("Error: token cannot be empty.")
        return 1
    UserConfig().set_registry_token(token.strip(), registry_url=registry_url)
    config_path = str(Path.home() / ".nodus" / "config.toml")
    stdout_print(f"Token saved to {config_path}")
    return 0


def _run_logout(registry_url: str | None = None) -> int:
    from nodus.tooling.user_config import UserConfig
    UserConfig().clear_registry_token(registry_url=registry_url)
    config_path = str(Path.home() / ".nodus" / "config.toml")
    stdout_print(f"Token removed from {config_path}")
    return 0


def _print_dependency_graph(path: str | None) -> int:
    root = path or os.getcwd()
    graph = DependencyGraph.load(root)
    if graph is None:
        _print_stderr(f"Invalid project root: {root}")
        return 1
    stdout_print(json.dumps(graph.to_dict(), indent=2, sort_keys=True))
    return 0


def _cache_clear(path: str | None) -> int:
    root = path
    if root is None:
        project = load_project_from(os.getcwd())
        root = project.root if project is not None else os.getcwd()
    removed = clear_bytecode_cache(root)
    stdout_print(f"Cleared {removed} cache entr{'y' if removed == 1 else 'ies'} from {os.path.join(root, '.nodus', 'cache')}")
    return 0


def _reject_undeclared_arguments(command: str, cmd_args: list[str]) -> None:
    """Refuse a flag or positional the table does not give `command`, before its body runs.

    *Before* matters: `workflow cleanup` deleted and then printed, so a check
    anywhere later would still have destroyed the state it was asked to
    preview.

    When a subcommand is named this is its exact set; otherwise it is the union
    over the subcommands, because the branch has not chosen one yet. The union
    can only be too permissive, never too strict, and the branch's own
    `parse_flags` call narrows it -- `nodus graph x.nd --execute` is checked
    here against every `graph` subcommand and there against `graph run`.
    """
    entry = COMMANDS.get(command)
    if entry is None:
        return
    with_values, no_values = flags_for(command)
    if entry.subcommands:
        named = cmd_args[0] if cmd_args else None
        if named is not None and named in entry.subcommands:
            chosen = [entry.subcommands[named]]
        else:
            chosen = list(entry.subcommands.values())
        for sub_with, sub_no in chosen:
            with_values |= set(sub_with)
            no_values |= set(sub_no)
    # Walked rather than scanned, so a value that looks like a flag stays a
    # value: `nodus test --filter --x` passes `--x` to `--filter`.
    positional, _flags = parse_flags(cmd_args, with_values, no_values)

    # #1077: and a positional the command does not read is refused the same
    # way. Every branch read `positional[0]` (or nothing) and dropped the rest,
    # so `nodus install stray` and `nodus run a.nd stray` exited 0 as though
    # the word were not there -- and `nodus add pkg "^1.0.0"` pinned a version
    # outside the range it was given (#1064).
    named = positional[0] if positional else None
    if named is not None and named in entry.subcommands and cmd_args[0] == named:
        limit = entry.subcommand_args[named]
        operands = positional[1:]
        signature = None
    else:
        limit = entry.max_args
        operands = positional
        signature = entry.signature
    if limit is not None and len(operands) > limit:
        raise UnexpectedArgumentsError(operands[limit:], limit, signature)


def _command_label(args: list[str]) -> str:
    """`nodus workflow cleanup` for an argv, for a usage error's message.

    A projection of the table, like everything else that names the surface:
    the second word is part of the label only when the table says the command
    has a subcommand by that name.
    """
    if not args:
        return "nodus"
    entry = COMMANDS.get(args[0])
    if entry is None:
        # `nodus a.nd` is the backward-compatible form of `nodus run a.nd`;
        # an unknown word that is not a file never reaches a usage error.
        return "nodus run"
    if entry is not None and len(args) > 1 and args[1] in entry.subcommands:
        return f"nodus {args[0]} {args[1]}"
    return f"nodus {args[0]}"


def main(argv: list[str] | None = None) -> int:
    """Entry point.  `_dispatch` is the body; this is the usage-error boundary.

    A `ValueError` from flag parsing used to escape `main()` and reach the user
    as a Python traceback -- `nodus run --time-limit` printed a stack trace.
    Refusing an undeclared flag (#791) raises through the same path, so it is
    caught here, once, rather than by a guard per command.
    """
    args = list(argv) if argv is not None else list(sys.argv)
    _show_staged_flip_warnings()
    try:
        return _dispatch(args)
    except CliUsageError as exc:
        label = _command_label(args[1:])
        message = exc.message_for(label)
        # A "did you mean ...?" hint already ends the sentence.
        _print_stderr(f"Error: {message}" + ("" if message.endswith(("?", ".")) else "."))
        _print_stderr(f"Run '{label} --help' to see what it takes.")
        return 1
    except (StrandedRunsError, WorkflowStoreConfigError) as exc:
        # #797: any command that opens the default workflow store refuses while
        # the JSON store holds runs SQLite lacks. #1209: or when the store's
        # settings contradict each other or name no backend. One boundary here, rather than
        # a guard at each of the commands that build the runner.
        _print_stderr(f"Error: {exc}")
        return 1


def _dispatch(argv: list[str] | None = None) -> int:
    argv = list(argv) if argv is not None else sys.argv
    args = argv[1:]

    if not args:
        stdout_print(_render_help())
        return 0

    if args[0] in ("--help", "-h"):
        stdout_print(_render_help())
        return 0

    if "--version" in args:
        stdout_print(VERSION)
        return 0

    command = args[0]
    cmd_args = args[1:]

    # Backward compat: nodus <file>
    known_commands = KNOWN_COMMANDS

    if command not in known_commands:
        # If argv[0] is language, treat the rest as nodus args.
        if command.endswith(".nd") or command.endswith(".tl") or os.path.isfile(command):
            cmd_args = args
            command = "run"
        else:
            _print_stderr(f"Unknown command: {command}")
            _print_stderr("Use --help for usage.")
            return 1

    # #353: --help is handled here, centrally, before any subcommand body runs.
    # It used to be each command's own responsibility, so every new subcommand
    # shipped unguarded and the fixes landed one command at a time (#1/#2, then
    # #268, then #345, then the whole package-manager group). That was not a
    # cosmetic problem: `nodus logout --help` performed the logout and deleted
    # the saved registry token, `nodus publish --help` crashed with an unhandled
    # traceback, and `nodus login --help` blocked on stdin. --help must never
    # mutate state. Do not re-add per-command guards below; this one covers them.
    if any(flag in cmd_args for flag in _HELP_FLAGS):
        stdout_print(_command_help(command))
        return 0

    # #791: and an undeclared flag is refused here, centrally, for the same
    # reason. The branches below parse their own flags -- but six of them take
    # none and so never parse at all (`status`, `repl`, `lsp`, `dap`,
    # `stability`, `test-examples`), and `nodus test` dispatches out of this
    # module entirely. A check that lived only in `_parse_flags` would leave
    # every one of those silently accepting anything.
    _reject_undeclared_arguments(command, cmd_args)

    if command == "run":
        flags_with_values, flags_no_values = flags_for("run")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        script = positional[0] if positional else None
        # Compiling is the default since 5.19.0, so `--compile` alone asks for
        # what happens anyway and is accepted. With `--no-compile` it is a
        # contradiction, refused rather than settled silently (#490's rule).
        if "--compile" in flags and "--no-compile" in flags:
            _print_stderr("Error: --compile and --no-compile contradict each other; give one.")
            return 2
        if "--strict" in flags:
            if script is None:
                _print_stderr("Error: --strict mode requires an explicit file path.")
                _print_stderr("Usage: nodus run --strict main.nd")
                return 1
            if os.path.isdir(script):
                _print_stderr("Error: --strict mode requires an explicit file path, not a directory.")
                _print_stderr("Usage: nodus run --strict main.nd")
                return 1
        trace_limit = None
        if "--trace-limit" in flags:
            try:
                trace_limit = _parse_int(str(flags["--trace-limit"]), "--trace-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        step_limit = None
        if "--step-limit" in flags:
            try:
                step_limit = _parse_int(str(flags["--step-limit"]), "--step-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        time_limit = None
        if "--time-limit" in flags:
            try:
                time_limit = _parse_int(str(flags["--time-limit"]), "--time-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        output_limit = None
        if "--output-limit" in flags:
            try:
                output_limit = _parse_int(str(flags["--output-limit"]), "--output-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        allowed_paths = _resolve_allowed_paths(flags.get("--allow-paths"))
        writable_paths = _resolve_writable_paths(flags.get("--writable-paths"))
        trace_errors_env = str(os.environ.get("NODUS_TRACE_ERRORS", "")).strip().lower() in {"1", "true", "yes", "on"}
        return run_file(
            script,
            trace="--trace" in flags,
            trace_no_loc="--trace-no-loc" in flags,
            trace_limit=trace_limit,
            trace_filter=flags.get("--trace-filter"),
            trace_scheduler="--trace-scheduler" in flags,
            trace_events="--trace-events" in flags,
            trace_json="--trace-json" in flags,
            trace_file=flags.get("--trace-file"),
            trace_imports="--trace-imports" in flags,
            trace_errors="--trace-errors" in flags or trace_errors_env,
            optimize="--no-opt" not in flags,
            # On by default since 5.19.0; `--compile` asks for the default, and
            # both together were refused above.
            compile_functions="--no-compile" not in flags,
            dump_bytecode="--dump-bytecode" in flags,
            project_root=project_root,
            max_steps=step_limit,
            timeout_ms=None if time_limit is None else time_limit * 1000,
            max_stdout_chars=output_limit,
            allowed_paths=allowed_paths,
            writable_paths=writable_paths,
        )

    if command == "check":
        flags_with_values, flags_no_values = flags_for("check")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        # Named from the table rather than "everything valueless `check`
        # declares" -- which is what this was, and which would have made
        # `--staged` refuse itself the moment it was declared.
        if any(flag in flags for flag in CHECK_UNSUPPORTED_FLAGS):
            _print_stderr("Trace flags and --no-opt are not supported with `nodus check`.")
            return 2
        script = positional[0] if positional else None
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        script, project_root, err = _resolve_run_target(script, project_root)
        if err:
            if script is None and err == "Usage: nodus run <script.nd | project-dir>":
                err = "Usage: nodus check [<script.nd | project-dir>]"
            _print_stderr(err)
            return 1
        if script is None:
            _print_stderr("Usage: nodus check [<script.nd | project-dir>]")
            return 1
        return check_file(
            script, project_root=project_root, staged="--staged" in flags
        )

    if command == "fmt":
        flags_with_values, flags_no_values = flags_for("fmt")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus fmt <file.nd> [more.nd ...]")
            return 1
        # #954: every path, not the first. `positional[0]` formatted one file,
        # dropped the rest without a word, and exited 0, while the format
        # gate's own advice and CLAUDE.md both pass several. Each file is
        # handled even after one fails, so `--check` reports all of them.
        status = 0
        for script in positional:
            if _format_file(
                script,
                check_only="--check" in flags,
                keep_trailing="--keep-trailing" in flags,
            ) != 0:
                status = 1
        return status

    if command == "ast":
        flags_with_values, flags_no_values = flags_for("ast")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus ast <script.nd>")
            return 1
        script = positional[0]
        return ast_file(script, compact="--compact" in flags)

    if command == "dis":
        flags_with_values, flags_no_values = flags_for("dis")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus dis <script.nd>")
            return 1
        script = positional[0]
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        return dis_file(script, include_locs="--loc" in flags, project_root=project_root)

    if command == "debug":
        flags_with_values, flags_no_values = flags_for("debug")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus debug <script.nd> [--project-root <path>]")
            return 1
        script = positional[0]
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        return debug_file(script, project_root=project_root)

    if command == "profile":
        flags_with_values, flags_no_values = flags_for("profile")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus profile <script.nd> [--json] [--project-root <path>]")
            return 1
        script = positional[0]
        step_limit = None
        if "--step-limit" in flags:
            try:
                step_limit = _parse_int(str(flags["--step-limit"]), "--step-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        time_limit = None
        if "--time-limit" in flags:
            try:
                time_limit = _parse_int(str(flags["--time-limit"]), "--time-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        output_limit = None
        if "--output-limit" in flags:
            try:
                output_limit = _parse_int(str(flags["--output-limit"]), "--output-limit")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        allowed_paths = _resolve_allowed_paths(flags.get("--allow-paths"))
        writable_paths = _resolve_writable_paths(flags.get("--writable-paths"))
        return profile_file(
            script,
            json_output="--json" in flags,
            project_root=project_root,
            optimize="--no-opt" not in flags,
            max_steps=step_limit,
            timeout_ms=None if time_limit is None else time_limit * 1000,
            max_stdout_chars=output_limit,
            allowed_paths=allowed_paths,
            writable_paths=writable_paths,
        )

    if command == "test-examples":
        return _run_examples()

    if command == "graph":
        if cmd_args and cmd_args[0] == "show":
            positional, flags = _parse_flags(cmd_args[1:], *flags_for("graph", "show"))
            if not positional:
                _print_stderr(
                    "Usage: nodus graph show <script.nd> [--format mermaid|dot] [--output FILE]"
                )
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root"))
            if err:
                _print_stderr(err)
                return 1
            return _show_graph_file(
                positional[0],
                fmt=str(flags.get("--format") or "mermaid"),
                output=flags.get("--output"),  # type: ignore[arg-type]
                project_root=project_root,
                execute="--execute" in flags,
            )
        if cmd_args and cmd_args[0] == "run":
            if len(cmd_args) > 1 and cmd_args[1] in ("--help", "-h"):
                stdout_print("Usage: nodus graph run <script.nd> [--project-root PATH]")
                return 0
            positional, flags = _parse_flags(cmd_args[1:], *flags_for("graph", "run"))
            if not positional:
                _print_stderr("Usage: nodus graph run <script.nd> [--project-root PATH]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root"))
            if err:
                _print_stderr(err)
                return 1
            return _plan_graph_file(positional[0], project_root=project_root, execute="--execute" in flags)
        # Backward-compatible bare form: `nodus graph <file>` == `graph run <file>`.
        positional, flags = _parse_flags(cmd_args, *flags_for("graph", "run"))
        if not positional:
            _print_stderr("Usage: nodus graph <script.nd>")
            return 1
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        return _plan_graph_file(positional[0], project_root=project_root, execute="--execute" in flags)

    if command == "serve":
        flags_with_values, flags_no_values = flags_for("serve")
        _positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        host, port = _resolve_server_host_port(flags)
        if host is None or port is None:
            return 1
        sweep_ms = WORKER_SWEEP_INTERVAL_MS
        if "--worker-sweep-interval-ms" in flags:
            try:
                sweep_ms = _parse_int(str(flags["--worker-sweep-interval-ms"]), "--worker-sweep-interval-ms")
            except ValueError as _e:
                _print_stderr(str(_e))
                return 1
        # #843: absent means *the operator said nothing*, which for a network
        # endpoint is a jail, not "no jail". `_resolve_allowed_paths` collapses
        # absent and unset-env into `None`, and `None` is the explicit "no
        # restriction" value -- so the sentinel has to be passed through rather
        # than derived here. `nodus run` and `nodus profile` call the same helper
        # and are deliberately left alone: their permissiveness rests on the
        # developer having authored the script.
        serve_allowed_paths: object = (
            _resolve_allowed_paths(flags["--allow-paths"])
            if "--allow-paths" in flags
            else SANDBOX_DEFAULT
        )
        writable_paths = _resolve_writable_paths(flags.get("--writable-paths"))
        auth_token = str(flags["--auth-token"]) if "--auth-token" in flags else _server_auth_token_from_env()
        allow_input = "--allow-input" in flags or _server_allow_input_from_env()
        # #754: submitted source runs denied unless the operator grants it here.
        allow_subprocess = "--allow-subprocess" in flags or _server_capability_from_env("subprocess")
        allow_network = "--allow-network" in flags or _server_capability_from_env("network")
        allow_env = "--allow-env" in flags or _server_capability_from_env("env")
        allowed_commands = (
            _split_list_flag(flags["--allowed-commands"])
            if "--allowed-commands" in flags
            else _server_list_from_env("allowed_commands")
        )
        allowed_hosts = (
            _split_list_flag(flags["--allowed-hosts"])
            if "--allowed-hosts" in flags
            else _server_list_from_env("allowed_hosts")
        )
        workflow_store_backend = (
            str(flags["--workflow-store-backend"])
            if "--workflow-store-backend" in flags
            else _workflow_store_backend_from_env()
        )
        workflow_store_path = (
            str(flags["--workflow-store-path"])
            if "--workflow-store-path" in flags
            else _workflow_store_path_from_env()
        )
        serve_time_limit = _parse_time_limit(flags)
        if serve_time_limit is _BAD_FLAG:
            return 1
        return _run_server(
            host=host,
            port=port,
            trace="--trace" in flags,
            timeout_ms=EXECUTION_TIMEOUT_MS if serve_time_limit is None else serve_time_limit,
            worker_sweep_interval_ms=sweep_ms,
            allowed_paths=serve_allowed_paths,  # type: ignore[arg-type]
            writable_paths=writable_paths,
            allow_input=allow_input,
            allow_subprocess=allow_subprocess,
            allow_network=allow_network,
            allow_env=allow_env,
            allowed_commands=allowed_commands,
            allowed_hosts=allowed_hosts,
            auth_token=auth_token,
            workflow_store_backend=workflow_store_backend,
            workflow_store_path=workflow_store_path,
        )

    if command == "lsp":
        return run_stdio_server()

    if command == "repl":
        run_repl(_resolve_installed_version())
        return 0

    if command == "dap":
        return run_dap_stdio_server()

    if command == "snapshot":
        positional, flags = _parse_flags(cmd_args, *flags_for("snapshot"))
        if not positional:
            _print_stderr("Usage: nodus snapshot <session>")
            return 1
        host, port = _resolve_server_host_port(flags)
        if host is None or port is None:
            return 1
        token = str(flags["--auth-token"]) if "--auth-token" in flags else _server_auth_token_from_env()
        return _run_snapshot(positional[0], host=host, port=port, token=token)

    if command == "snapshots":
        _positional, flags = _parse_flags(cmd_args, *flags_for("snapshots"))
        host, port = _resolve_server_host_port(flags)
        if host is None or port is None:
            return 1
        token = str(flags["--auth-token"]) if "--auth-token" in flags else _server_auth_token_from_env()
        return _run_snapshots(host=host, port=port, token=token)

    if command == "restore":
        positional, flags = _parse_flags(cmd_args, *flags_for("restore"))
        if not positional:
            _print_stderr("Usage: nodus restore <snapshot>")
            return 1
        host, port = _resolve_server_host_port(flags)
        if host is None or port is None:
            return 1
        token = str(flags["--auth-token"]) if "--auth-token" in flags else _server_auth_token_from_env()
        return _run_restore(positional[0], host=host, port=port, token=token)

    if command == "worker":
        _positional, flags = _parse_flags(cmd_args, *flags_for("worker"))
        host, port = _resolve_server_host_port(flags)
        if host is None or port is None:
            return 1
        token = str(flags["--auth-token"]) if "--auth-token" in flags else _server_auth_token_from_env()
        return _run_worker(host, port, token=token)

    if command == "workflow":
        if not cmd_args:
            stdout_print(_command_help("workflow"))
            return 0
        subcommand = cmd_args[0]
        sub_args = cmd_args[1:]
        if subcommand == "run":
            if sub_args and sub_args[0] in ("--help", "-h"):
                stdout_print("Usage: nodus workflow run <script.nd> [--workflow NAME] [--project-root PATH]")
                return 0
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "run"))
            if not positional:
                _print_stderr("Usage: nodus workflow run <script.nd> [--workflow <name>]")
                return 1
            script = positional[0]
            if not os.path.isfile(script):
                _print_stderr(f"File not found: {script}")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root"))
            if err:
                _print_stderr(err)
                return 1
            time_limit = _parse_time_limit(flags)
            if time_limit is _BAD_FLAG:
                return 1
            return _run_workflow(script, workflow_name=flags.get("--workflow"), project_root=project_root, time_limit_ms=time_limit)
        # #1145: `plan` and `checkpoints` existed only as the hidden
        # `workflow-plan` / `workflow-checkpoints`; both spellings run this code.
        if subcommand == "plan":
            return _workflow_plan_cli(sub_args, flags_for("workflow", "plan"), "nodus workflow plan")
        if subcommand == "checkpoints":
            return _workflow_checkpoints_cli(sub_args, flags_for("workflow", "checkpoints"), "nodus workflow checkpoints")
        if subcommand == "list":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "list"))
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_list(project_root)
        if subcommand == "resume":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "resume"))
            if not positional:
                _print_stderr("Usage: nodus workflow resume <graph_id> [--checkpoint <label>] [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_resume_cli(positional[0], flags.get("--checkpoint"), project_root)
        if subcommand == "dead-letters":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "dead-letters"))
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_dead_letters(project_root)
        if subcommand == "runs":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "runs"))
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            statuses = None
            if "--status" in flags:
                statuses = [part.strip() for part in str(flags["--status"]).split(",") if part.strip()]
            limit = None
            if "--limit" in flags:
                try:
                    limit = _parse_int(str(flags["--limit"]), "--limit")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            offset = 0
            if "--offset" in flags:
                try:
                    offset = _parse_int(str(flags["--offset"]), "--offset")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            updated_after_ms = None
            if "--updated-after-ms" in flags:
                try:
                    updated_after_ms = _parse_float(str(flags["--updated-after-ms"]), "--updated-after-ms")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            updated_before_ms = None
            if "--updated-before-ms" in flags:
                try:
                    updated_before_ms = _parse_float(str(flags["--updated-before-ms"]), "--updated-before-ms")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            has_retry = None
            if "--has-retry" in flags:
                try:
                    has_retry = _parse_bool_flag(str(flags["--has-retry"]), "--has-retry")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            has_wait = None
            if "--has-wait" in flags:
                try:
                    has_wait = _parse_bool_flag(str(flags["--has-wait"]), "--has-wait")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            replay_count_min = None
            if "--replay-count-min" in flags:
                try:
                    replay_count_min = _parse_int(str(flags["--replay-count-min"]), "--replay-count-min")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            workflow_name = str(flags["--workflow"]) if "--workflow" in flags else None
            execution_kind = str(flags["--execution-kind"]) if "--execution-kind" in flags else None
            cursor = str(flags["--cursor"]) if "--cursor" in flags else None
            return _workflow_runs(
                project_root,
                statuses=statuses,
                workflow_name=workflow_name,
                execution_kind=execution_kind,
                updated_after_ms=updated_after_ms,
                updated_before_ms=updated_before_ms,
                has_retry=has_retry,
                has_wait=has_wait,
                replay_count_min=replay_count_min,
                limit=limit,
                offset=offset,
                cursor=cursor,
            )
        if subcommand == "inspect":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "inspect"))
            if not positional:
                _print_stderr("Usage: nodus workflow inspect <graph_id> [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_inspect(positional[0], project_root)
        if subcommand == "cancel":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "cancel"))
            key = flags.get("--key")
            if bool(positional) == bool(key):
                _print_stderr("Usage: nodus workflow cancel <graph_id> | --key <durable key> [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            if key:
                from nodus.runtime.durable import run_id_for
                return _workflow_cancel_cli(run_id_for(str(key)), project_root)
            return _workflow_cancel_cli(positional[0], project_root)
        if subcommand == "replay":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "replay"))
            if not positional:
                _print_stderr("Usage: nodus workflow replay <graph_id> [--checkpoint <label>] [--rearm-only] [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_replay_cli(
                positional[0],
                flags.get("--checkpoint"),
                project_root,
                rearm_only="--rearm-only" in flags,
            )
        if subcommand == "migrate-state":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "migrate-state"))
            if positional:
                _print_stderr("Usage: nodus workflow migrate-state [--graph-id <id>] [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            graph_id = str(flags["--graph-id"]) if "--graph-id" in flags else None
            return _workflow_migrate_state(project_root, graph_id)
        if subcommand == "sweep":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "sweep"))
            if positional:
                _print_stderr("Usage: nodus workflow sweep [--min-idle-ms N] [--rebuild-effects warn|refuse|allow] [--project-root <path>]")
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            min_idle_ms = 0.0
            if "--min-idle-ms" in flags:
                try:
                    min_idle_ms = float(_parse_int(str(flags["--min-idle-ms"]), "--min-idle-ms"))
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            rebuild_effects = flags.get("--rebuild-effects")
            if rebuild_effects is not None:
                from nodus.runtime.rebuild_effects import REBUILD_EFFECT_MODES
                if rebuild_effects not in REBUILD_EFFECT_MODES:
                    _print_stderr(f"--rebuild-effects must be one of {', '.join(REBUILD_EFFECT_MODES)}")
                    return 1
            return _workflow_sweep(project_root, min_idle_ms=min_idle_ms,
                                   rebuild_effects=rebuild_effects)
        if subcommand == "deliver":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "deliver"))
            if len(positional) != 1:
                _print_stderr(
                    "Usage: nodus workflow deliver EVENT_TYPE [--correlation-key K] "
                    "[--payload JSON] [--all] [--project-root <path>]"
                )
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            correlation_key = flags.get("--correlation-key")
            payload_json = flags.get("--payload")
            return _workflow_deliver(
                project_root,
                positional[0],
                correlation_key=str(correlation_key) if correlation_key is not None else None,
                payload_json=str(payload_json) if payload_json is not None else None,
                all_matching=bool(flags.get("--all")),
            )
        if subcommand == "migrate-store":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "migrate-store"))
            if positional or "--to" not in flags:
                _print_stderr(
                    "Usage: nodus workflow migrate-store --to {local|sqlite} "
                    "[--from BACKEND] [--store-path PATH] [--dry-run] [--overwrite]"
                )
                return 1
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            return _workflow_migrate_store(
                project_root,
                to_backend=str(flags["--to"]),
                from_backend=str(flags["--from"]) if "--from" in flags else None,
                store_path=str(flags["--store-path"]) if "--store-path" in flags else None,
                dry_run="--dry-run" in flags,
                overwrite="--overwrite" in flags,
            )
        if subcommand == "cleanup":
            positional, flags = _parse_flags(sub_args, *flags_for("workflow", "cleanup"))
            project_root, err = _resolve_project_root(flags.get("--project-root") or flags.get("--path"))
            if err:
                _print_stderr(err)
                return 1
            retention = None
            if "--retention-seconds" in flags:
                try:
                    retention = _parse_int(str(flags["--retention-seconds"]), "--retention-seconds")
                except ValueError as _e:
                    _print_stderr(str(_e))
                    return 1
            force = "--force" in flags
            return _workflow_cleanup(project_root, retention, force)
        _print_stderr(f"Unknown workflow command: {subcommand}")
        return 1

    if command == "workflow-run":
        flags_with_values, flags_no_values = flags_for("workflow-run")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus workflow-run <script.nd> [--workflow <name>] [--time-limit <ms>]")
            return 1
        script = positional[0]
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        # `--time-limit` was missing here while `run`, `check`, `debug` and
        # `profile` all had it, and #392 made that gap bite: step retries are now
        # taken in-process, so a `with { retries: N }` step spends the wall-clock
        # budget it used to defer out of. Three attempts of a trivial step cost
        # ~110 ms against the 200 ms default — measured, idle machine — so a real
        # step with real work exceeds it and there was no flag to raise it.
        time_limit = None
        if "--time-limit" in flags:
            try:
                time_limit = _parse_int(str(flags["--time-limit"]), "--time-limit")
            except ValueError as exc:
                _print_stderr(str(exc))
                return 1
        return _run_workflow(
            script,
            workflow_name=flags.get("--workflow"),
            project_root=project_root,
            # Seconds, like every other `--time-limit` (#857). This passed the
            # parsed value straight through as milliseconds, so `--time-limit 30`
            # was a 30 ms budget that timed out every real workflow.
            time_limit_ms=None if time_limit is None else time_limit * 1000,
        )

    if command == "workflow-plan":
        return _workflow_plan_cli(cmd_args, flags_for("workflow-plan"), "nodus workflow-plan")

    if command == "workflow-resume":
        flags_with_values, flags_no_values = flags_for("workflow-resume")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus workflow-resume <graph_id> [--checkpoint <label>]")
            return 1
        return _run_resume_workflow(positional[0], flags.get("--checkpoint"))

    if command == "workflow-checkpoints":
        return _workflow_checkpoints_cli(cmd_args, flags_for("workflow-checkpoints"), "nodus workflow-checkpoints")

    if command == "goal-run":
        flags_with_values, flags_no_values = flags_for("goal-run")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus goal-run <script.nd> [--goal <name>]")
            return 1
        script = positional[0]
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        time_limit = _parse_time_limit(flags)
        if time_limit is _BAD_FLAG:
            return 1
        return _run_goal(script, goal_name=flags.get("--goal"), project_root=project_root, time_limit_ms=time_limit)

    if command == "goal-plan":
        flags_with_values, flags_no_values = flags_for("goal-plan")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus goal-plan <script.nd> [--goal <name>]")
            return 1
        script = positional[0]
        project_root, err = _resolve_project_root(flags.get("--project-root"))
        if err:
            _print_stderr(err)
            return 1
        return _plan_goal(script, goal_name=flags.get("--goal"), project_root=project_root)

    if command == "goal-resume":
        flags_with_values, flags_no_values = flags_for("goal-resume")
        positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        if not positional:
            _print_stderr("Usage: nodus goal-resume <graph_id> [--checkpoint <label>]")
            return 1
        return _run_resume_goal(positional[0], flags.get("--checkpoint"))

    if command in _SERVER_CLIENT_COMMANDS:
        return _run_server_client(command, cmd_args)

    if command in {"package-init", "init"}:
        _positional, flags = _parse_flags(cmd_args, *flags_for("init"))
        path = flags.get("--project-root") or flags.get("--path")
        return _package_init(path)

    if command in {"package-install", "install"}:
        _positional, flags = _parse_flags(cmd_args, *flags_for("install"))
        path = flags.get("--project-root") or flags.get("--path")
        registry_url = flags.get("--registry") or None
        registry_token = flags.get("--registry-token") or None
        return _package_install(path, registry_url=registry_url, registry_token=registry_token)

    if command in {"package-update", "update"}:
        _positional, flags = _parse_flags(cmd_args, *flags_for("update"))
        path = flags.get("--project-root") or flags.get("--path")
        return _package_update(path)

    if command == "package-list":
        _positional, flags = _parse_flags(cmd_args, *flags_for("package-list"))
        path = flags.get("--project-root") or flags.get("--path")
        return _package_list(path)

    if command == "deps":
        _positional, flags = _parse_flags(cmd_args, *flags_for("deps"))
        path = flags.get("--project-root") or flags.get("--path")
        return _print_dependency_graph(path)

    if command == "add":
        positional, flags = _parse_flags(cmd_args, *flags_for("add"))
        if not positional:
            _print_stderr("Usage: nodus add <package> [<constraint>]")
            return 1
        # An argument past the constraint is refused centrally (#1064, #1077).
        path = flags.get("--project-root") or flags.get("--path")
        constraint = positional[1] if len(positional) > 1 else None
        return _package_add(positional[0], constraint, path)

    if command == "remove":
        positional, flags = _parse_flags(cmd_args, *flags_for("remove"))
        if not positional:
            _print_stderr("Usage: nodus remove <package>")
            return 1
        path = flags.get("--project-root") or flags.get("--path")
        return _package_remove(positional[0], path)

    if command == "cache":
        positional, flags = _parse_flags(cmd_args, *flags_for("cache"))
        if not positional or positional[0] != "clear":
            _print_stderr("Usage: nodus cache clear [--path <path>]")
            return 1
        path = flags.get("--project-root") or flags.get("--path")
        return _cache_clear(path)

    if command == "login":
        flags_with_values, flags_no_values = flags_for("login")
        _positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        registry_url = flags.get("--registry") or None
        return _run_login(registry_url=registry_url)

    if command == "logout":
        flags_with_values, flags_no_values = flags_for("logout")
        _positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        registry_url = flags.get("--registry") or None
        return _run_logout(registry_url=registry_url)

    if command == "publish":
        flags_with_values, flags_no_values = flags_for("publish")
        _positional, flags = _parse_flags(cmd_args, flags_with_values, flags_no_values)
        registry_url = flags.get("--registry") or None
        registry_token = flags.get("--registry-token") or None
        project_root = flags.get("--project-root") or os.getcwd()
        from nodus.tooling.package_manager import publish_package_to_registry
        return publish_package_to_registry(
            project_root,
            registry_url=registry_url,
            cli_token=registry_token,
        )

    if command == "completion":
        from nodus.cli.completion import SHELLS, CompletionError, generate

        positional, _flags = _parse_flags(cmd_args, *flags_for("completion"))
        if not positional:
            _print_stderr(f"Usage: nodus completion <{'|'.join(SHELLS)}>")
            return 1
        try:
            script = generate(positional[0])
        except CompletionError as exc:
            _print_stderr(f"Error: {exc}")
            return 1
        # Write bytes, not text. On Windows a text-mode stdout rewrites "\n"
        # as "\r\n", and `nodus completion bash > nodus.bash` then produces a
        # file bash rejects with `syntax error near unexpected token $'{\r'`.
        # The shell scripts must keep LF endings on every platform.
        buffer = getattr(sys.stdout, "buffer", None)
        if buffer is not None:
            buffer.write(script.encode("utf-8"))
            buffer.flush()
        else:  # a redirected/captured stdout with no byte layer
            sys.stdout.write(script)
        return 0

    if command == "docs":
        from nodus.cli.docs import format_report as format_docs, report as docs_report

        _positional, flags = _parse_flags(cmd_args, *flags_for("docs"))
        data = docs_report()
        if "--json" in flags:
            _json_print(data)
        else:
            stdout_print(format_docs(data))
        return 0

    if command == "doctor":
        from nodus.cli.doctor import format_report, run_checks, to_json

        _positional, flags = _parse_flags(cmd_args, *flags_for("doctor"))
        checks = run_checks()
        report = to_json(checks)
        if "--json" in flags:
            _json_print(report)
        else:
            stdout_print(format_report(checks))
        return 0 if report["ok"] else 1

    if command == "status":
        return _nodus_status()

    if command == "test":
        from nodus.testing.cli import run_test_command
        return run_test_command(cmd_args)

    if command == "stability":
        return _print_stability()

    _print_stderr(f"Unknown command: {command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
