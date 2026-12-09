# Debugging

**Last reviewed:** 2026-11-29, against 6.0.2

Nodus exposes two debugging entrypoints built on the same runtime debugger:

- `nodus debug <script.nd>` for the built-in interactive debugger
- `nodus dap` for IDE clients that speak the Debug Adapter Protocol

The debug adapter reuses the existing runtime debugger hooks in `src/nodus/runtime/debugger.py`. It does not implement a second debugger or duplicate stepping and breakpoint logic in a separate execution engine.

## Interactive Debugger

Run:

```bash
nodus debug script.nd
```

The interactive debugger starts paused before the program's first instruction,
at a `(nodusdb)` prompt. Imports load first, and an imported module's top-level
code runs before that stop. Through 6.4.0 the stop came on the first imported
module's first instruction instead (#1179).

Supported commands:

- `step`
- `next`
- `out` / `stepout`
- `continue` / `run`
- `break <line>`
- `break <file>:<line>`
- `print <variable>`
- `stack`
- `locals`
- `quit`

Notes:

- Breakpoints are line-based and module-aware.
- Pauses use compiler-provided source locations.
- `locals` shows function locals or top-level globals when no function frame is active.

## Debug Adapter Protocol

Run the adapter over stdio:

```bash
nodus dap
```

The adapter uses standard DAP `Content-Length` framing on stdin/stdout.

### Supported Requests

- `initialize`
- `launch`
- `disconnect`
- `setBreakpoints`
- `continue`
- `pause`
- `next`
- `stepIn`
- `stepOut`
- `stackTrace`
- `scopes`
- `variables`
- `evaluate` — added in v4.0.4 ([#106](https://github.com/Masterplanner25/Nodus/issues/106)).
  Takes `expression`, `frameId`, and `context` (defaults to `"repl"`), and
  responds with `result` and `type`. Evaluation errors come back as a DAP error
  response rather than a thrown adapter exception, so a bad expression in a
  watch window cannot kill the session.

### Launch Arguments

The `launch` request accepts:

- `program`: path to the `.nd` file to debug
- `projectRoot`: optional project root for runtime import resolution

Execution starts paused at entry so the client can register breakpoints before continuing.
The program is loaded the way `nodus run` loads it: imports are resolved and bound, and
each imported module's top level runs, before that entry stop. A program that does not
compile, or whose import cannot be found, fails the `launch` request with the error.
Through 6.4.0 the adapter compiled the program alone, so any program with an import
failed at the first use of an imported name with `Undefined variable` (#1179).

### Data Exposed To Editors

- Breakpoints are mapped by source path and line number.
- Stack traces come from VM/runtime debugger frame information.
- Variables expose function arguments and locals as name/value pairs.
- Script stdout and stderr are forwarded as DAP `output` events.

### VS Code

The [Nodus extension](https://marketplace.visualstudio.com/items?itemName=MasterplanInfiniteWeave.nodus-lang)
registers the `nodus` debug type and starts `nodus dap` itself, using the
`nodus.executablePath` setting (default `nodus`, which must be on `PATH`). Its
**Nodus: Debug File** command debugs the open file with no configuration. For a
`launch.json` entry:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "type": "nodus",
      "request": "launch",
      "name": "Debug Nodus File",
      "program": "${file}"
    }
  ]
}
```

Add `"projectRoot"` when imports should resolve from a directory other than the
program's.

For another client that starts a stdio adapter from a command:

```json
{
  "command": "nodus",
  "args": ["dap"]
}
```

## Current Limitations

- The adapter is single-session and single-threaded.
- Any request not listed under Supported Requests, `threads` and
  `configurationDone` included, gets an error response reading
  `Unsupported command: <name>`. `initialize` reports
  `supportsConfigurationDoneRequest: false`.
- Variable inspection is shallow; values are rendered to strings and are not yet expandable.
- Exception stop events and richer launch/attach flows are not implemented yet.
