"""The nodus command surface, as data.

`main()` in :mod:`nodus.cli.cli` used to declare each command's flags inline in
its own dispatch branch -- 47 `_parse_flags(...)` call sites, several with the
flag names written as bare literals at the call.  That is the recurring shape
described in `CLAUDE.md`: a correct declaration on one path, with siblings free
to drift.  It had already drifted.  `nodus publish` documented
`--project-root PATH` in its help text while its parse set was
`{"--registry", "--registry-token"}`, so the flag was silently swallowed as a
positional and publish always ran against `os.getcwd()` -- against a *registry*.

So the set is named once, here, and everything else is a projection of it:

* the global `nodus --help` listing        -> `render_help()`
* per-command `nodus <cmd> --help`         -> `command_help()`
* flag parsing in every dispatch branch    -> `flags_for()`
* how many positionals a command reads     -> `max_args` / `subcommand_args` (#1077)
* the `--help` guard registry (#353)       -> `KNOWN_COMMANDS`
* shell completion                         -> `nodus.cli.completion`

`tests/test_cli_command_table.py` asserts on the *source* of `cli.py` -- that no
dispatch branch declares its own flag literals again -- because a
behaviour-only test passes on whichever branch is already correct.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

# Group headings in `nodus --help`, in the order they are printed.  A command
# whose `group` is not in this tuple fails `tests/test_cli_command_table.py`.
GROUP_ORDER: tuple[str, ...] = (
    "Execution",
    "Project",
    "Inspection",
    "Orchestration",
    "Server",
    "Tooling",
    "Runtime API",
    "Registry",
    "Stability",
)

# Column the summary text starts at in the global help listing, minus the
# two-space indent.  Pinned by a byte-comparison test against the pre-table
# help output.
_SIGNATURE_WIDTH = 18


@dataclass(frozen=True)
class Command:
    """One entry in the command surface.

    `with_values` / `no_values` are the flag sets handed to `_parse_flags`.
    `subcommands` carries the same pair for commands that dispatch a second
    level (`workflow`, `graph`), keyed by subcommand name.
    """

    name: str
    signature: str
    summary: str
    group: str | None = None
    with_values: frozenset[str] = frozenset()
    no_values: frozenset[str] = frozenset()
    subcommands: Mapping[str, tuple[frozenset[str], frozenset[str]]] = field(
        default_factory=dict
    )
    #: Not listed in `nodus --help`.  These are the legacy long-form aliases
    #: (`workflow-run` for `workflow run`, `package-install` for `install`)
    #: kept working but not advertised.  Airflow's `ActionCommand.hide`.
    hidden: bool = False
    #: The most positional arguments the command reads; `None` for variadic
    #: (`fmt`).  More is refused centrally, before the branch runs (#1077):
    #: each branch read `positional[0]` and dropped the rest, so
    #: `nodus add pkg "^1.0.0"` lost its constraint and exited 0 (#1064).
    #: For a command with `subcommands`, this applies only when no subcommand
    #: is named (`graph x.nd`); `subcommand_args` applies when one is.
    max_args: int | None = 0
    #: `max_args` per subcommand, counting the words after the subcommand's
    #: name.  Keys must match `subcommands`; the table test checks they do.
    subcommand_args: Mapping[str, int | None] = field(default_factory=dict)

    @property
    def flags(self) -> tuple[frozenset[str], frozenset[str]]:
        return self.with_values, self.no_values


def _c(*args: object, **kwargs: object) -> Command:
    return Command(*args, **kwargs)  # type: ignore[arg-type]


# Repeated flag groups.  Named so a command opts into a set rather than
# restating it -- `--path` / `--project-root` alone appeared inline at ten
# separate call sites.
_PROJECT = frozenset({"--project-root"})
_PROJECT_OR_PATH = frozenset({"--path", "--project-root"})
_SERVER_CONN = frozenset({"--host", "--port", "--auth-token"})
#: ...for the ones whose request can name a session (#1210).
_SESSION_CONN = _SERVER_CONN | {"--session"}
_STORE = frozenset({"--path", "--project-root"})
#: The trace/optimizer switches. `check` declares these so it can refuse them
#: with a specific message rather than a generic unknown-flag error (#791), so
#: the *refusal* has to name this set rather than "everything `check` declares
#: without a value" -- which is what it used to do, and which would have made
#: `check --staged` refuse itself.
_TRACE_NO_VALUE = frozenset(
    {
        "--trace",
        "--trace-no-loc",
        "--trace-scheduler",
        "--trace-events",
        "--trace-json",
        "--no-opt",
    }
)


COMMANDS: dict[str, Command] = {
    # -- Execution ---------------------------------------------------------
    "run": _c(
        "run",
        "run [file]",
        "Run a Nodus script or project",
        max_args=1,
        group="Execution",
        with_values=frozenset(
            {
                "--trace-limit",
                "--trace-filter",
                "--trace-file",
                "--project-root",
                "--step-limit",
                "--time-limit",
                "--output-limit",
                "--allow-paths",
                "--writable-paths",
            }
        ),
        no_values=_TRACE_NO_VALUE
        | frozenset({"--trace-errors", "--dump-bytecode", "--strict", "--trace-imports",
                     "--compile", "--no-compile"}),
    ),
    "check": _c(
        "check",
        "check [file]",
        "Validate syntax and imports without executing",
        max_args=1,
        group="Execution",
        with_values=_PROJECT,
        # G3: `--staged` reports what in this project breaks at the next major.
        no_values=_TRACE_NO_VALUE | frozenset({"--staged"}),
    ),
    "fmt": _c(
        "fmt",
        "fmt <file> [more ...]",
        "Format source files in-place",
        max_args=None,
        group="Execution",
        no_values=frozenset({"--check", "--keep-trailing"}),
    ),
    "test": _c(
        "test",
        "test [path]",
        "Run .nd test files (files matching *_test.nd)",
        max_args=1,
        group="Execution",
        # Dispatched to `nodus.testing.cli.run_test_command` rather than
        # parsed in a branch of `cli.py`, but parsed from *this* set all the
        # same -- it used to carry its own copy of these names (#791).
        #
        # `--watch`, `--parallel`, `--seed` and `--coverage-per-test` were
        # declared and documented here and read by nothing (#794).  They are
        # gone rather than kept as a promise: `nodus test --watch` now says it
        # is not a flag, which is the truth, where before it ran once and
        # exited looking like a watcher that saw no changes.
        with_values=frozenset(
            {
                "--filter",
                "--format",
                "--coverage-output",
                "--coverage-format",
                "--coverage-min",
                "--coverage-include",
                "--coverage-exclude",
            }
        ),
        no_values=frozenset(
            {
                "--bail",
                "--verbose",
                "--quiet",
                "--coverage",
            }
        ),
    ),
    "repl": _c(
        "repl",
        "repl",
        "Start an interactive shell (REPL)",
        group="Execution",
    ),
    "status": _c(
        "status",
        "status",
        "Show the project and entry point for the current directory",
        group="Execution",
    ),
    # -- Project -----------------------------------------------------------
    "init": _c(
        "init",
        "init",
        "Create a new nodus.toml project",
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    "install": _c(
        "install",
        "install",
        "Install dependencies from nodus.toml",
        group="Project",
        with_values=_PROJECT_OR_PATH | frozenset({"--registry", "--registry-token"}),
    ),
    "update": _c(
        "update",
        "update",
        "Update dependencies to latest compatible versions",
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    "add": _c(
        "add",
        "add <pkg> [range]",
        "Add a dependency to the project",
        max_args=2,
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    "remove": _c(
        "remove",
        "remove <pkg>",
        "Remove a dependency from the project",
        max_args=1,
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    "deps": _c(
        "deps",
        "deps",
        "Show the dependency graph",
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    # #1145: hidden as a "legacy" command, but the only one that lists packages
    # (`deps` prints the module graph).
    "package-list": _c(
        "package-list",
        "package-list",
        "List the project's dependencies and where each resolves",
        group="Project",
        with_values=_PROJECT_OR_PATH,
    ),
    "cache": _c(
        "cache",
        "cache clear",
        "Clear the bytecode cache",
        max_args=None,
        subcommand_args={"clear": 0},
        group="Project",
        with_values=_PROJECT_OR_PATH,
        subcommands={"clear": (_PROJECT_OR_PATH, frozenset())},
    ),
    # -- Inspection --------------------------------------------------------
    "ast": _c(
        "ast",
        "ast <file>",
        "Print the abstract syntax tree",
        max_args=1,
        group="Inspection",
        no_values=frozenset({"--compact"}),
    ),
    "dis": _c(
        "dis",
        "dis <file>",
        "Disassemble to bytecode listing",
        max_args=1,
        group="Inspection",
        with_values=_PROJECT,
        no_values=frozenset({"--loc"}),
    ),
    "debug": _c(
        "debug",
        "debug <file>",
        "Run under the interactive step debugger",
        max_args=1,
        group="Inspection",
        with_values=_PROJECT,
    ),
    "profile": _c(
        "profile",
        "profile <file>",
        "Profile script execution",
        max_args=1,
        group="Inspection",
        with_values=_PROJECT
        | frozenset({"--step-limit", "--time-limit", "--output-limit", "--allow-paths",
                     "--writable-paths"}),
        no_values=frozenset({"--json", "--no-opt"}),
    ),
    # -- Orchestration -----------------------------------------------------
    "workflow": _c(
        "workflow",
        "workflow <cmd>",
        "Manage workflows (run, plan, list, resume, cleanup)",
        max_args=None,
        subcommand_args={
            "run": 1,
            "list": 0,
            "resume": 1,
            # #1145: had only the hidden `workflow-plan` / `workflow-checkpoints`.
            "plan": 1,
            "checkpoints": 1,
            "dead-letters": 0,
            "runs": 0,
            "inspect": 1,
            # `--key` instead of a run id is fine; both is refused in the branch.
            "cancel": 1,
            "replay": 1,
            "migrate-state": 0,
            "sweep": 0,
            "deliver": 1,
            "migrate-store": 0,
            "cleanup": 0,
        },
        group="Orchestration",
        subcommands={
            "run": (frozenset({"--workflow", "--project-root", "--time-limit"}), frozenset()),
            "list": (_STORE, frozenset()),
            "resume": (_STORE | frozenset({"--checkpoint"}), frozenset()),
            "plan": (frozenset({"--workflow", "--project-root"}), frozenset()),
            "checkpoints": (frozenset(), frozenset()),
            "dead-letters": (_STORE, frozenset()),
            "runs": (
                _STORE
                | frozenset(
                    {
                        "--status",
                        "--workflow",
                        "--execution-kind",
                        "--updated-after-ms",
                        "--updated-before-ms",
                        "--has-retry",
                        "--has-wait",
                        "--replay-count-min",
                        "--limit",
                        "--offset",
                        "--cursor",
                    }
                ),
                frozenset(),
            ),
            "inspect": (_STORE, frozenset()),
            # #395 SS7: stop a run. Cross-process this marks the record and the
            # owning runner observes it at its next step boundary.
            # #912: `--key` names a durable coroutine by the key it was spawned with.
            "cancel": (_STORE | frozenset({"--key"}), frozenset()),
            "replay": (
                _STORE | frozenset({"--checkpoint"}),
                frozenset({"--rearm-only"}),
            ),
            "migrate-state": (_STORE | frozenset({"--graph-id"}), frozenset()),
            # #174: copies run records between store backends. Distinct from
            # `migrate-state`, which rewrites graph *snapshots* -- the two were
            # confused in the issue, and the gap between them is what blocked
            # making SQLite the default.
            # #176: one shot of the sweep `nodus serve` runs in the background,
            # so an external cron can drive resumption without host code.
            # #917: --rebuild-effects warn|refuse|allow, for a run whose stored
            # program has a top-level effect.
            "sweep": (_STORE | frozenset({"--min-idle-ms", "--rebuild-effects"}), frozenset()),
            # #181: the lookup a dispatcher could not do. `resume` needs a
            # graph_id; a webhook receiver has an event type. Same explicit-call
            # boundary as `sweep` -- this closes the lookup, not the boundary.
            "deliver": (
                _STORE | frozenset({"--correlation-key", "--payload"}),
                frozenset({"--all"}),
            ),
            "migrate-store": (
                _STORE | frozenset({"--to", "--from", "--store-path"}),
                frozenset({"--dry-run", "--overwrite"}),
            ),
            "cleanup": (
                _STORE | frozenset({"--retention-seconds"}),
                frozenset({"--force"}),
            ),
        },
    ),
    "goal-run": _c(
        "goal-run",
        "goal-run <file>",
        "Run a goal",
        max_args=1,
        group="Orchestration",
        with_values=frozenset({"--goal", "--project-root", "--time-limit"}),
    ),
    # #1145: hidden until 6.1.0 although nothing else plans or resumes a goal,
    # and the guide told users to run them.
    "goal-plan": _c(
        "goal-plan",
        "goal-plan <file>",
        "Plan a goal without running it",
        max_args=1,
        group="Orchestration",
        with_values=frozenset({"--goal", "--project-root"}),
    ),
    "goal-resume": _c(
        "goal-resume",
        "goal-resume <graph_id>",
        "Resume a goal run",
        max_args=1,
        group="Orchestration",
        with_values=frozenset({"--checkpoint"}),
    ),
    "graph": _c(
        "graph",
        "graph run <file>",
        "Execute a task graph",
        max_args=1,
        subcommand_args={"run": 1, "show": 1},
        group="Orchestration",
        with_values=_PROJECT | frozenset({"--format", "--output"}),
        subcommands={
            "run": (_PROJECT, frozenset({"--execute"})),
            "show": (_PROJECT | frozenset({"--format", "--output"}), frozenset({"--execute"})),
        },
    ),
    # -- Server ------------------------------------------------------------
    "serve": _c(
        "serve",
        "serve",
        "Start the Nodus HTTP API server",
        group="Server",
        with_values=frozenset(
            {
                "--host",
                "--port",
                "--worker-sweep-interval-ms",
                "--allow-paths",
                "--writable-paths",
                "--auth-token",
                "--workflow-store-backend",
                "--workflow-store-path",
                # #754: submitted source runs denied unless granted here.
                "--allowed-commands",
                "--allowed-hosts",
                # #857: the budget submitted programs run under. Seconds, like
                # `run`. Without it every request ran at the 200 ms default and
                # a real HTTP call fit or not by instruction count.
                "--time-limit",
            }
        ),
        no_values=frozenset({
            "--trace",
            "--allow-input",
            "--allow-subprocess",
            "--allow-network",
            "--allow-env",
        }),
    ),
    "worker": _c(
        "worker",
        "worker",
        "Register a worker with a running server",
        group="Server",
        with_values=_SERVER_CONN,
    ),
    "snapshot": _c(
        "snapshot",
        "snapshot <session>",
        "Save a running session snapshot",
        max_args=1,
        group="Server",
        with_values=_SERVER_CONN,
    ),
    "snapshots": _c(
        "snapshots",
        "snapshots",
        "List available session snapshots",
        group="Server",
        with_values=_SERVER_CONN,
    ),
    "restore": _c(
        "restore",
        "restore <snapshot>",
        "Restore a session from a snapshot",
        max_args=1,
        group="Server",
        with_values=_SERVER_CONN,
    ),
    # -- Tooling -----------------------------------------------------------
    "lsp": _c(
        "lsp",
        "lsp",
        "Start the Language Server Protocol server",
        group="Tooling",
    ),
    "dap": _c(
        "dap",
        "dap",
        "Start the Debug Adapter Protocol server",
        group="Tooling",
    ),
    "docs": _c(
        "docs",
        "docs [--json]",
        "Where the guide, the machine-readable index and the agent skills live",
        group="Tooling",
        no_values=frozenset({"--json"}),
    ),
    "doctor": _c(
        "doctor",
        "doctor",
        "Check the environment and report what nodus resolves to",
        group="Tooling",
        no_values=frozenset({"--json"}),
    ),
    # #1145: hidden, though llms.txt points users at it to check an install.
    "test-examples": _c(
        "test-examples",
        "test-examples",
        "Run the example scripts bundled with the package",
        group="Tooling",
    ),
    "completion": _c(
        "completion",
        "completion <shell>",
        "Emit a completion script (bash|zsh|fish|powershell)",
        max_args=1,
        group="Tooling",
    ),
    # -- Runtime API -------------------------------------------------------
    # Clients of a running `nodus serve` (#1141). They acted on this process's
    # own store and registries, which die with it, so nothing a command wrote
    # was there for the next one.
    "tool-call": _c(
        "tool-call",
        "tool-call <tool> --json <payload>",
        "Invoke a tool registered on a running server",
        max_args=1,
        group="Runtime API",
        with_values=_SESSION_CONN | {"--json"},
    ),
    "agent-call": _c(
        "agent-call",
        "agent-call <agent> --json <payload>",
        "Invoke an agent registered on a running server",
        max_args=1,
        group="Runtime API",
        with_values=_SESSION_CONN | {"--json"},
    ),
    "memory-get": _c(
        "memory-get",
        "memory-get <key>",
        "Read a value from a running server's memory store",
        max_args=1,
        group="Runtime API",
        with_values=_SESSION_CONN,
    ),
    "memory-put": _c(
        "memory-put",
        "memory-put <key> --json <value>",
        "Write a value to a running server's memory store",
        max_args=1,
        group="Runtime API",
        with_values=_SESSION_CONN | {"--json"},
    ),
    "memory-delete": _c(
        "memory-delete",
        "memory-delete <key>",
        "Delete a value from a running server's memory store",
        max_args=1,
        group="Runtime API",
        with_values=_SESSION_CONN,
    ),
    "memory-keys": _c(
        "memory-keys",
        "memory-keys",
        "List the keys in a running server's memory store",
        group="Runtime API",
        with_values=_SESSION_CONN,
    ),
    # -- Registry ----------------------------------------------------------
    "login": _c(
        "login",
        "login",
        "Save a registry authentication token",
        group="Registry",
        with_values=frozenset({"--registry"}),
    ),
    "logout": _c(
        "logout",
        "logout",
        "Remove a saved registry token",
        group="Registry",
        with_values=frozenset({"--registry"}),
    ),
    "publish": _c(
        "publish",
        "publish",
        "Publish a package to the registry",
        group="Registry",
        # `--project-root` is here because the help text has always documented
        # it.  It was missing from the parse set, so it was swallowed as a
        # positional and publish ran against the process CWD instead.
        with_values=frozenset({"--registry", "--registry-token", "--project-root"}),
    ),
    # -- Stability ---------------------------------------------------------
    "stability": _c(
        "stability",
        "stability",
        "Show which language surfaces are stable vs experimental",
        group="Stability",
    ),
    # -- Hidden: legacy long-form aliases ---------------------------------
    # Each one here has a visible form that does the same thing (#1145).
    "workflow-run": _c(
        "workflow-run",
        "workflow-run <file>",
        "Run a workflow (legacy form of 'workflow run')",
        max_args=1,
        hidden=True,
        with_values=frozenset({"--workflow", "--project-root", "--time-limit"}),
    ),
    "workflow-plan": _c(
        "workflow-plan",
        "workflow-plan <file>",
        "Plan a workflow (legacy form of 'workflow plan')",
        max_args=1,
        hidden=True,
        with_values=frozenset({"--workflow", "--project-root"}),
    ),
    "workflow-resume": _c(
        "workflow-resume",
        "workflow-resume <graph_id>",
        "Resume a workflow (legacy form of 'workflow resume')",
        max_args=1,
        hidden=True,
        with_values=frozenset({"--checkpoint"}),
    ),
    "workflow-checkpoints": _c(
        "workflow-checkpoints",
        "workflow-checkpoints <graph_id>",
        "List a workflow run's checkpoints (legacy form of 'workflow checkpoints')",
        max_args=1,
        hidden=True,
    ),
    "package-init": _c(
        "package-init",
        "package-init",
        "Create a new nodus.toml project (legacy form of 'init')",
        hidden=True,
        with_values=_PROJECT_OR_PATH,
    ),
    "package-install": _c(
        "package-install",
        "package-install",
        "Install dependencies (legacy form of 'install')",
        hidden=True,
        with_values=_PROJECT_OR_PATH | frozenset({"--registry", "--registry-token"}),
    ),
    "package-update": _c(
        "package-update",
        "package-update",
        "Update dependencies (legacy form of 'update')",
        hidden=True,
        with_values=_PROJECT_OR_PATH,
    ),
}


# Kept as a name because the #353 `--help` guard and its tests dispatch off it.
# It is derived now rather than maintained beside the table, so a command that
# exists cannot fail to be guarded.
KNOWN_COMMANDS = frozenset(COMMANDS)

#: What `nodus check` refuses, by name. Read by the dispatch branch so the
#: refusal cannot silently widen to every valueless flag `check` gains.
CHECK_UNSUPPORTED_FLAGS = _TRACE_NO_VALUE


def flags_for(command: str, subcommand: str | None = None) -> tuple[set[str], set[str]]:
    """Flag sets for a dispatch branch.

    Returns mutable copies: `_parse_flags` takes `set[str]`, and a caller that
    mutates its result must not be able to reach back into the table.
    """
    entry = COMMANDS[command]
    if subcommand is not None:
        with_values, no_values = entry.subcommands[subcommand]
    else:
        with_values, no_values = entry.flags
    return set(with_values), set(no_values)


def command_summary(command: str) -> tuple[str, str] | None:
    """`(signature, summary)` for a command listed in the global help.

    `None` for a hidden command, matching the behaviour of the help-scraping
    implementation this replaced.
    """
    entry = COMMANDS.get(command)
    if entry is None or entry.hidden:
        return None
    return entry.signature, entry.summary


# Hand-written per-command help.  Moved verbatim from cli.py; the entries
# are prose, so they stay a literal rather than being generated from the
# table.  `tests/test_cli_command_table.py` cross-checks the flags each
# entry documents against the flags its command actually parses.
_DETAILED_HELP: dict[str, str] = {
    "run": "\n".join([
        "Usage: nodus run [<file|project-dir>] [options]",
        "",
        "Run a Nodus script file or project. Without a file argument, discovers and",
        "runs the project in the current directory.",
        "",
        "Options:",
        "  --trace                    Print each VM instruction to stderr as it executes (high-volume)",
        "  --trace-no-loc             Omit line-number annotations from trace output",
        "  --trace-limit N            Stop tracing after N instructions",
        "  --trace-filter STR         Only show trace lines containing STR",
        "  --trace-scheduler          Include scheduler events in trace output",
        "  --trace-events             Include runtime event bus entries in trace output",
        "  --trace-json               Write runtime events to stdout as JSON lines",
        "  --trace-file PATH          Write runtime events to PATH (JSON lines unless only --trace-events is given)",
        "  --dump-bytecode            Print compiled bytecode before executing",
        "  --no-opt                   Disable the bytecode optimizer",
        "  --no-compile               Run every function interpreted (compiling hot ones to Python is the default, #173)",
        "  --compile                  Compile hot functions to Python: the default, accepted; refused with --no-compile",
        "  --project-root PATH        Override the project root directory",
        "  --step-limit N             Abort after N VM instructions",
        "  --time-limit SECS          Abort after SECS seconds of wall time",
        "  --output-limit N           Fail the run once stdout passes N characters",
        "  --allow-paths PATHS        Restrict file I/O to these paths (';' on Windows, ':' elsewhere)",
        "  --writable-paths PATHS     Subset of those that may be written (default: all)",
        "  --strict                   Require an explicit file path; disable project auto-discovery",
        "  --trace-imports            Print each resolved import path to stderr (marked when read from the bytecode cache)",
        "  --trace-errors             Print Python exception details to stderr for stdlib errors (also: NODUS_TRACE_ERRORS=1)",
        "",
        "Examples:",
        "  nodus run main.nd",
        "  nodus run                  (runs project from current directory)",
        "  nodus run src/",
        "  nodus run main.nd --trace",
    ]),
    "repl": "\n".join([
        "Usage: nodus repl",
        "",
        "Start an interactive Nodus REPL (read-eval-print loop).",
        "Type expressions or statements at the prompt; results are printed automatically.",
        "Built-in REPL commands: :help, :quit, :clear, :reset",
        "",
        "Examples:",
        "  nodus repl",
        "  nodus repl    # at the prompt: let x = 42; print(x * 2)",
    ]),
    "init": "\n".join([
        "Usage: nodus init [--path PATH]",
        "",
        "Initialize a new Nodus project in the current directory (or the given path).",
        "Creates a nodus.toml manifest and a src/main.nd entry file.",
        "",
        "Options:",
        "  --path PATH    Directory to initialize (default: current directory)",
        "  --project-root PATH  Alias for --path",
        "",
        "Examples:",
        "  nodus init",
        "  nodus init --path ./my-project",
    ]),
    "check": "\n".join([
        "Usage: nodus check [<file|project-dir>] [options]",
        "",
        "Parse and validate a Nodus script or project without executing it.",
        "Exits 0 if no errors are found, 1 otherwise.",
        "",
        "What it catches: syntax errors; import resolution failures; type",
        "annotation violations (function bodies, call sites, and workflow step",
        "bodies — #401); workflow structure (dependency cycles #396, duplicate",
        "steps, unknown deps, goal waypoints #409/#500, step guards #471); and",
        "names that are defined somewhere but unreachable from the use site.",
        "",
        "A call to a name defined nowhere passes by default: a host-registered",
        "function is indistinguishable from a typo, and rejecting it would",
        "reject every embedded program. Declare the host surface to opt in --",
        "a file with any `extern` gets strict name resolution, so an undeclared",
        "unknown name is reported as the typo it is (#489):",
        "",
        "  extern delegate(who: string, task: string) -> string",
        "",
        "`nodus lsp` diagnostics are stricter regardless (undefined/unused",
        "variables, unreachable code, step bodies included).",
        "",
        "Options:",
        "  --project-root PATH    Override the project root directory",
        "  --staged               Report what breaks at the next major instead",
        "                         of checking syntax. Every staged change is",
        "                         listed, including the one that cannot be",
        "                         answered from source -- so a clean run means",
        "                         \"nothing found in what was checked\", never",
        "                         \"ready\". Exits 0; it reports, it does not gate.",
        "",
        "Examples:",
        "  nodus check main.nd",
        "  nodus check            (checks project in current directory)",
        "  nodus check --staged   (what breaks at the next major)",
    ]),
    "status": "\n".join([
        "Usage: nodus status",
        "",
        "Show the project that would run if `nodus run` were called from the current directory.",
        "Prints the project root, entry file, and current working directory.",
        "Exits 0 whether or not a project is found.",
        "",
        "Examples:",
        "  nodus status",
        "  nodus status    # from a directory with no nodus.toml",
    ]),
    "fmt": "\n".join([
        "Usage: nodus fmt <file> [more ...] [options]",
        "",
        "Format Nodus source files in-place according to the standard style.",
        "Every file named is formatted; the exit status is 1 if any failed.",
        "",
        "Options:",
        "  --check           Check formatting without modifying files (exits 1 if any is unformatted)",
        "  --keep-trailing   Preserve trailing comments in their original positions",
        "",
        "Examples:",
        "  nodus fmt main.nd",
        "  nodus fmt main.nd --check",
        "  nodus fmt src/*.nd",
    ]),
    "debug": "\n".join([
        "Usage: nodus debug <script.nd> [--project-root PATH]",
        "",
        "Run a Nodus script under the interactive step debugger.",
        "",
        "Debugger commands (entered at the (nodus-dbg) prompt):",
        "  step        Execute the next instruction and pause",
        "  next        Execute the next statement (steps over calls)",
        "  continue    Resume until the next breakpoint or end of program",
        "  break <n>   Set a breakpoint at line n",
        "  print <x>   Evaluate expression x and print the result",
        "  locals      Show all local variables in the current frame",
        "  stack       Show the current call stack",
        "  quit        Exit the debugger",
        "",
        "Options:",
        "  --project-root PATH   Override the project root directory",
        "",
        "Examples:",
        "  nodus debug main.nd",
    ]),
    "serve": "\n".join([
        "Usage: nodus serve [options]",
        "",
        "Start the Nodus HTTP server. Exposes a REST API for running scripts,",
        "managing sessions, and coordinating workflow/graph execution.",
        "",
        "Submitted code is confined: subprocess, network and environment access",
        "are denied unless granted below. `nodus run` is deliberately different --",
        "a script you wrote and chose to run is not code arriving over a socket.",
        "",
        "Options:",
        "  --host HOST                      Bind address (default: 127.0.0.1)",
        "  --port PORT                      Port to listen on (default: 7331)",
        "  --auth-token TOKEN               Require this token on all requests (required for non-local hosts)",
        "  --allow-paths PATHS              Paths the runtime may access (';' on Windows, ':' elsewhere)",
        "  --writable-paths PATHS           Subset of those that may be written (default: all)",
        "  --allow-input                    Allow scripts to read from stdin",
        "  --allow-subprocess               Allow submitted code to run subprocesses (denied by default)",
        "  --allow-network                  Allow submitted code to make network calls (denied by default)",
        "  --allow-env                      Allow submitted code to read the process environment (denied by default)",
        "  --allowed-commands NAMES         Comma-separated executables permitted when --allow-subprocess is set",
        "  --allowed-hosts HOSTS            Comma-separated hosts permitted when --allow-network is set",
        "  --trace                          Log each VM instruction to stderr",
        "  --worker-sweep-interval-ms N     How often to sweep for dead workers (default: 500)",
        "  --workflow-store-backend BACKEND Workflow store backend: local or sqlite (default: sqlite)",
        "  --workflow-store-path PATH       SQLite file for the workflow store",
        "  --time-limit SECS                Wall-clock budget for each submitted program (default: 0.2);",
        "                                   a request may ask for less with a timeout_ms key, never more",
        "",
        "Each --allow-* flag also reads an environment variable, for a server",
        "started by a supervisor that owns the command line: NODUS_SERVER_ALLOW_SUBPROCESS,",
        "NODUS_SERVER_ALLOW_NETWORK, NODUS_SERVER_ALLOW_ENV, NODUS_SERVER_ALLOWED_COMMANDS,",
        "NODUS_SERVER_ALLOWED_HOSTS.",
        "",
        "Examples:",
        "  nodus serve",
        "  nodus serve --host 0.0.0.0 --port 8080 --auth-token mysecret",
        "  nodus serve --allow-network --allowed-hosts api.example.com",
    ]),
    "worker": "\n".join([
        "Usage: nodus worker [options]",
        "",
        "Connect to a running Nodus server as a remote worker.",
        "The worker registers with the server, polls for jobs, and executes them locally.",
        "Requires a server started with `nodus serve`.",
        "",
        "Options:",
        "  --host HOST        Server host to connect to (default: 127.0.0.1)",
        "  --port PORT        Server port (default: 7477)",
        "  --auth-token TOKEN Auth token to present to the server",
        "",
        "Examples:",
        "  nodus worker",
        "  nodus worker --host 10.0.0.1 --port 8080 --auth-token mysecret",
    ]),
    "ast": "\n".join([
        "Usage: nodus ast <script.nd> [--compact]",
        "",
        "Print the abstract syntax tree for a source file.",
        "",
        "Options:",
        "  --compact    Print without indentation",
    ]),
    "profile": "\n".join([
        "Usage: nodus profile <script.nd> [options]",
        "",
        "Run a script and report time and call counts per function, and how often",
        "each opcode ran. Code in imported modules is included. Hot functions are",
        "not compiled to Python while profiling, so every call is measured.",
        "",
        "Options:",
        "  --json                     Print the report as JSON; the program's own",
        "                             output goes in its \"stdout\" field",
        "  --no-opt                   Disable the bytecode optimizer",
        "  --project-root PATH        Override the project root directory",
        "  --step-limit N             Abort after N VM instructions",
        "  --time-limit SECS          Abort after SECS seconds of wall time (default: 0.2)",
        "  --output-limit N           Fail the run once stdout passes N characters",
        "  --allow-paths PATHS        Restrict file I/O to these paths (';' on Windows, ':' elsewhere)",
        "  --writable-paths PATHS     Subset of those that may be written (default: all)",
    ]),
    "dis": "\n".join([
        "Usage: nodus dis <script.nd> [--loc] [--project-root PATH]",
        "",
        "Disassemble a source file to a bytecode listing.",
        "",
        "Options:",
        "  --loc                  Annotate each instruction with its source location",
        "  --project-root PATH    Override the project root directory",
    ]),
    "test": "\n".join([
        "Usage: nodus test [path] [options]",
        "",
        "Run .nd test files. Discovers files matching *_test.nd under the given",
        "path (default: ./tests). A file named test_thing.nd is NOT a test file",
        "and is not discovered, even when named on the command line.",
        "",
        "Options:",
        "  --filter PATTERN           Only run tests whose name contains PATTERN",
        "  --format FMT               Output format: pretty, plain, json (JSON lines), auto (default: auto)",
        "  --bail                     Stop after the first failing test",
        "  --verbose                  Show each test as it runs",
        "  --quiet                    Show only the summary line",
        "  --coverage                 Collect coverage while running",
        "  --coverage-output PATH     Coverage output directory (default: ./coverage)",
        "  --coverage-format FMTS     Comma-separated: json,html (default: json,html)",
        "  --coverage-min PCT         Fail if total coverage is below PCT",
        "  --coverage-include GLOB    Restrict coverage to matching files",
        "  --coverage-exclude GLOB    Exclude matching files from coverage",
        "",
        "Examples:",
        "  nodus test",
        "  nodus test ./tests --bail --verbose",
        "  nodus test --coverage --coverage-min 80",
    ]),
    "install": "\n".join([
        "Usage: nodus install [options]",
        "",
        "Install the dependencies listed in nodus.toml.",
        "",
        "Options:",
        "  --project-root PATH     Project directory (default: current directory)",
        "  --path PATH             Alias for --project-root",
        "  --registry URL          Registry to install from",
        "  --registry-token TOKEN  Token for a private registry",
        "",
        "Examples:",
        "  nodus install",
        "  nodus install --project-root ./my-project",
    ]),
    "update": "\n".join([
        "Usage: nodus update [options]",
        "",
        "Update dependencies to the latest versions allowed by nodus.toml.",
        "",
        "Options:",
        "  --project-root PATH    Project directory (default: current directory)",
        "  --path PATH            Alias for --project-root",
        "",
        "Examples:",
        "  nodus update",
    ]),
    "add": "\n".join([
        "Usage: nodus add <package> [<constraint>] [options]",
        "",
        "Add a dependency to nodus.toml and install it, from the local registry",
        "(.nodus/registry.toml). With a constraint, it is written to nodus.toml as",
        "given and the newest version it admits is installed; a constraint no",
        "version satisfies is refused. Without one, the latest version is pinned.",
        "",
        "Options:",
        "  --project-root PATH    Project directory (default: current directory)",
        "  --path PATH            Alias for --project-root",
        "",
        "Examples:",
        "  nodus add nodus-http",
        "  nodus add nodus-http \"^1.0.0\"",
    ]),
    "remove": "\n".join([
        "Usage: nodus remove <package> [options]",
        "",
        "Remove a dependency from nodus.toml.",
        "",
        "Options:",
        "  --project-root PATH    Project directory (default: current directory)",
        "  --path PATH            Alias for --project-root",
        "",
        "Examples:",
        "  nodus remove nodus-http",
    ]),
    "deps": "\n".join([
        "Usage: nodus deps [options]",
        "",
        "Print the resolved dependency graph as JSON.",
        "",
        "Options:",
        "  --project-root PATH    Project directory (default: current directory)",
        "  --path PATH            Alias for --project-root",
        "",
        "Examples:",
        "  nodus deps",
    ]),
    "cache": "\n".join([
        "Usage: nodus cache clear [options]",
        "",
        "Clear the project's bytecode cache (.nodus/cache/).",
        "",
        "Options:",
        "  --project-root PATH    Project directory (default: current directory)",
        "  --path PATH            Alias for --project-root",
        "",
        "Examples:",
        "  nodus cache clear",
    ]),
    "login": "\n".join([
        "Usage: nodus login [--registry URL]",
        "",
        "Save a registry authentication token to ~/.nodus/config.toml.",
        "Prompts for the token on stdin.",
        "",
        "Options:",
        "  --registry URL    Registry the token belongs to",
        "",
        "Examples:",
        "  nodus login",
        "  nodus login --registry https://registry.example.com",
    ]),
    "logout": "\n".join([
        "Usage: nodus logout [--registry URL]",
        "",
        "Remove the saved registry token from ~/.nodus/config.toml.",
        "This deletes the stored credential; there is no confirmation prompt.",
        "",
        "Options:",
        "  --registry URL    Registry whose token should be removed",
        "",
        "Examples:",
        "  nodus logout",
    ]),
    # `graph` and `workflow` carried these blocks inline in their dispatch
    # branches, where the central #353 `--help` guard made them unreachable --
    # both commands printed the generic "no detailed help" stub instead.  Same
    # shape as the bug #353 fixed: centralising the guard left the per-command
    # text stranded in branches that no longer run.
    "graph": "\n".join([
        "Usage: nodus graph <subcommand | file> [options]",
        "",
        "Subcommands:",
        "  run <file> [--project-root PATH] [--execute]",
        "             Analyze and plan the task graph defined in <file>.",
        "             Equivalent to: nodus graph <file>",
        "  show <file> [--format FMT] [--output FILE] [--project-root PATH] [--execute]",
        "             Render the planned graph as a diagram instead of JSON.",
        "",
        "Options:",
        "  --format FMT       mermaid (default) or dot",
        "  --output FILE      Write to FILE instead of stdout",
        "  --project-root PATH  Project directory used to resolve imports",
        "  --execute          Run the file to obtain the plan (old behaviour).",
        "                     Needed only for graphs constructed at runtime",
        "                     (task() / run_graph, or a dynamically chosen flow).",
        "",
        "By default the file is NOT executed (#400): the plan is built from the",
        "workflow/goal declarations alone -- the last one declared -- so",
        "inspecting an untrusted or LLM-generated file runs none of its code.",
        "",
        "Direct usage (backward-compatible):",
        "  nodus graph <file> [--project-root PATH]",
        "",
        "An edge means 'B depends on A'. A conditional edge is drawn as such:",
        "a non-default `on: [...]` filter labels the edge, and a `when` guard",
        "draws it dashed. An unlabelled solid arrow is the default, `completed`.",
        "",
        "Examples:",
        "  nodus graph tasks.nd",
        "  nodus graph run tasks.nd",
        "  nodus graph show tasks.nd",
        "  nodus graph show tasks.nd --format dot --output graph.dot",
    ]),
    "workflow": "\n".join([
        "Usage: nodus workflow <subcommand> [options]",
        "",
        "Subcommands:",
        "  run <file> [--workflow NAME] [--project-root PATH] [--time-limit SECS]",
        "             Run the workflow defined in <file>. --time-limit raises the",
        "             200 ms default budget, as it does for `nodus run`.",
        "  list [--project-root PATH]",
        "             List saved workflow graph snapshots.",
        "  resume <graph_id> [--checkpoint LABEL] [--project-root PATH]",
        "             Resume a previously saved workflow.",
        "  plan <file> [--workflow NAME] [--project-root PATH]",
        "             Print the workflow's execution plan without running it.",
        "  checkpoints <graph_id>",
        "             List the checkpoints recorded for a workflow run.",
        "  dead-letters [--project-root PATH]",
        "             List dead-lettered workflow runs.",
        "  runs [--status STATUS] [--workflow NAME] [--execution-kind KIND]",
        "       [--updated-after-ms MS] [--updated-before-ms MS] [--has-retry BOOL]",
        "       [--has-wait BOOL] [--replay-count-min N] [--limit N] [--offset N]",
        "       [--cursor CURSOR] [--project-root PATH]",
        "             List workflow framework runs with optional filtering. BOOL is",
        "             true/false (also 1/0, yes/no, on/off).",
        "  inspect <graph_id> [--project-root PATH]",
        "             Show a workflow framework run record.",
        "  cancel <graph_id> | --key KEY [--project-root PATH]",
        "             Cancel a run. Marks it cancelled (terminal); a run owned by",
        "             another process stops at its next step boundary. --key names",
        "             a durable coroutine by the key it was spawned with (#912).",
        "  replay <graph_id> [--checkpoint LABEL] [--rearm-only] [--project-root PATH]",
        "             Replay or rearm a dead-lettered workflow run.",
        "  migrate-state [--graph-id ID] [--project-root PATH]",
        "             Rewrite persisted workflow state into the normalized format.",
        "  sweep [--min-idle-ms N] [--rebuild-effects warn|refuse|allow] [--project-root PATH]",
        "             Expire due waits, resume due retries, and adopt orphaned runs",
        "             once. The same sweep `nodus serve` runs in the background --",
        "             point a cron at this to resume work across process lifetimes.",
        "             Rehydration is deliberately explicit: a run record carries the",
        "             program's source, so this compiles and runs it (#499).",
        "             --rebuild-effects decides a top-level effect met while",
        "             rebuilding a stored program (#917).",
        "  deliver EVENT_TYPE [--correlation-key K] [--payload JSON] [--all]",
        "                     [--project-root PATH]",
        "             Deliver an external event to the run(s) waiting for it, by",
        "             event type rather than by graph id -- the lookup a webhook",
        "             receiver cannot do for itself. Refuses when more than one run",
        "             matches and no --correlation-key names one; --all fans out.",
        "             Matching nothing is reported, not an error: the event may have",
        "             arrived before the run parked or after it finished.",
        "  migrate-store --to {local|sqlite} [--from BACKEND] [--store-path PATH]",
        "                [--dry-run] [--overwrite] [--project-root PATH]",
        "             Copy run records to another store backend, timestamps intact.",
        "             The source is never modified, and a re-run skips what already",
        "             arrived. Reports how many *waiting* runs were carried --",
        "             those are the ones a backend switch would strand.",
        "  cleanup [--retention-seconds N] [--force] [--project-root PATH]",
        "             Remove old workflow snapshots and their run records.",
        "             Default retention: terminal runs older than 30 days",
        "             (NODUS_WORKFLOW_RETENTION_SECONDS overrides; 0 disables,",
        "             leaving only --force). Children are removed with their",
        "             parent. Snapshots include the run's program source (#499).",
        "             There is no dry run: --dry-run belongs to migrate-store",
        "             and is refused here (#791). Count first to preview.",
        "",
        "Every subcommand that takes --project-root also takes --path as an alias.",
        "",
        "Examples:",
        "  nodus workflow run pipeline.nd",
        "  nodus workflow run pipeline.nd --workflow publish",
        "  nodus workflow list",
        "  nodus workflow resume g_abc123 --checkpoint step2",
        "  nodus workflow dead-letters",
        "  nodus workflow runs --status waiting,retry_scheduled",
        "  nodus workflow runs --workflow demo --limit 10",
        "  nodus workflow runs --has-wait true --updated-after-ms 0 --cursor o:10",
        "  nodus workflow replay g_abc123 --rearm-only",
        '  nodus workflow deliver order.paid --correlation-key cust-42',
        '  nodus workflow deliver order.paid --payload \'{"amount": 4200}\' --all',
        "  nodus workflow migrate-state --graph-id g_abc123",
    ]),
    "publish": "\n".join([
        "Usage: nodus publish [options]",
        "",
        "Publish the current package to a registry. Reads nodus.toml from the project",
        "root and uploads the built package.",
        "",
        "Options:",
        "  --registry URL          Registry to publish to",
        "  --registry-token TOKEN  Token to authenticate with (overrides the saved one)",
        "  --project-root PATH     Project directory (default: current directory)",
        "",
        "Examples:",
        "  nodus publish",
        "  nodus publish --registry https://registry.example.com",
    ]),
}


def command_help(command: str) -> str:
    """Help text for a subcommand.

    Commands with no hand-written entry still get usage and a pointer -- the
    point of handling ``--help`` centrally is that a command never *runs*
    because nobody wrote its help yet (#353).
    """
    detailed = _DETAILED_HELP.get(command)
    if detailed is not None:
        return detailed
    summary = command_summary(command)
    if summary is None:
        return "\n".join(
            [
                f"Usage: nodus {command} [options]",
                "",
                "No detailed help has been written for this command.",
                "Run 'nodus --help' for the full command list.",
            ]
        )
    signature, description = summary
    lines = [f"Usage: nodus {signature}", "", description + "."]
    # #1116: the flags come from the table the parser reads, so a command
    # without hand-written help still lists every option it accepts. It said
    # only that no option help had been written, hiding them.
    options = _table_options(command)
    if options:
        lines += ["", "Options (from the command table; no descriptions yet):"]
        lines += [f"  {option}" for option in options]
    lines += ["", "Run 'nodus --help' for the full command list."]
    return "\n".join(lines)


def _table_options(command: str) -> list[str]:
    """Each flag `command` parses, `--flag VALUE` for one that takes a value."""
    entry = COMMANDS[command]
    with_values, no_values = set(entry.with_values), set(entry.no_values)
    for sub_with, sub_no in entry.subcommands.values():
        with_values |= set(sub_with)
        no_values |= set(sub_no)
    return [f"{flag} VALUE" if flag in with_values else flag
            for flag in sorted(with_values | no_values)]


def render_help() -> str:
    """The global `nodus --help` listing, projected from `COMMANDS`."""
    lines = ["Usage: nodus <command> [options] [file]", ""]
    for group in GROUP_ORDER:
        lines.append(f"{group}:")
        entries = [e for e in COMMANDS.values() if not e.hidden and e.group == group]
        # The column fits the group's longest signature (#1144: signatures that
        # name their required `--json` are wider than the default), so a group
        # stays aligned; two spaces always separate signature and summary.
        width = max([_SIGNATURE_WIDTH - 2] + [len(e.signature) for e in entries]) + 2
        for entry in entries:
            lines.append(f"  {entry.signature.ljust(width)}{entry.summary}")
        lines.append("")
    lines.extend(
        [
            "Global options:",
            "  --version         Print the Nodus version and exit",
            "  --help            Show this help message",
            "",
            # #1143: two summary lines used to stand here, a copy of the index
            # that had drifted (orchestration has been Mostly Stable since
            # 4.0.5). `nodus stability` is held to the index by a test, so
            # point at it rather than restate it.
            "Stability tiers: Stable | Mostly Stable | Experimental | Internal",
            "  Run 'nodus stability' for which surface is which.",
            "",
            "Use 'nodus <command> --help' for options and examples.",
        ]
    )
    return "\n".join(lines)
