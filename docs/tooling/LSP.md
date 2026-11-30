# Nodus Language Server

**Last reviewed:** 2026-11-29, against 6.0.2

Nodus includes a Language Server Protocol implementation for editor integration.

## Capabilities

The server supports:

- `initialize`
- `initialized` (accepted, no action)
- `shutdown`
- `exit`
- `textDocument/didOpen`
- `textDocument/didChange`
- `textDocument/completion`
- `textDocument/hover`
- `textDocument/definition`

Diagnostics are produced from the existing parser, compiler, and tooling analysis pipeline, so editor errors stay aligned with the runtime/tooling architecture instead of duplicating compiler logic inside the LSP server.

## Diagnostics

Diagnostics are published with `textDocument/publishDiagnostics`.

Each diagnostic includes:

- `range` — the standard LSP `{start, end}` with **zero-based** `line` and
  `character`
- `message`
- `severity`
- `source` — always `"nodus"`
- `file`
- `line` — **one-based**, matching CLI error output
- `column` — **one-based**
- optional `relatedInformation`

`range` is what editors use to underline; `file`/`line`/`column` are Nodus
extras that mirror the CLI diagnostic format. Note the two are offset by one:
a syntax error at CLI `1:9` publishes `range.start` as `{line: 0, character: 8}`.

### Diagnostic Categories

The current server publishes:

- syntax errors
- import/export resolution errors
- undefined variable errors
- undefined import errors
- invalid module member errors
- warnings for unused variables
- warnings for shadowed variables
- warnings for unreachable code

Warnings are editor-only diagnostics and do not change runtime execution semantics.

### Cross-Module Diagnostics

Diagnostics are dependency-aware:

- opening or editing a module analyzes that module plus imported modules reachable from it
- syntax/import failures in imported modules are published to the imported file URI directly
- dependent modules are re-analyzed when one of their dependencies changes

This keeps editor state accurate for multi-file projects without moving compilation logic into the LSP layer.

### Incremental Updates

`textDocument/didChange` uses the existing module dependency graph to limit work.

Instead of re-analyzing the whole project, the server refreshes:

- the changed module
- reverse dependents discovered from `.nodus/deps.json` / in-memory dependency graph updates
- imported modules needed to validate those affected modules

Diagnostics are cleared automatically by publishing an empty list when a previously reported issue is fixed.

Completions currently include:

- Nodus keywords
- local variables
- function names
- imported module aliases and imported symbols

Hover currently shows:

- variable types when they can be inferred from annotations or simple expressions
- function signatures
- module names for import aliases

Definition lookup currently supports:

- local variables and function names
- imported symbols
- module members accessed through import aliases

## Starting The Server

Run the server over stdio:

```bash
nodus lsp
```

The server speaks standard JSON-RPC with `Content-Length` framing on stdin/stdout.

## VS Code

The [Nodus extension](https://marketplace.visualstudio.com/items?itemName=MasterplanInfiniteWeave.nodus-lang)
starts the server itself when a `.nd` file opens. Two settings control which
server it starts:

```json
{
  "nodus.executablePath": "nodus",
  "nodus.lspCommand": []
}
```

With `nodus.lspCommand` empty, the extension runs `nodus.executablePath` with the
argument `lsp`. Set `nodus.lspCommand` to run something else, for example a
development checkout: `["python", "/path/to/nodus.py", "lsp"]`.

The extension starts the **installed** `nodus`, so a change to this server
reaches VS Code only through a nodus-lang release or an `lspCommand` pointing at
a checkout.

For another editor's generic LSP client, the command is:

```json
{
  "command": "nodus",
  "args": ["lsp"]
}
```

## Design Notes

- The implementation reuses the existing lexer, parser, compiler, import resolver, and lightweight type analysis helpers.
- The server keeps open documents in memory and reparses on each `didOpen` and `didChange`.
- Workspace diagnostics are computed in tooling/runtime analysis code; the LSP server only coordinates affected modules and publishes results.
- Text synchronization is currently full-document sync (`textDocumentSync: 1`).
- `textDocument/didClose` is not handled, so a closed document stays in the
  server's memory for the rest of the session. Any other request gets an error
  response; other notifications are ignored.

## Current Limitations

- Incremental refresh is dependency-aware, but still re-parses each affected module rather than diffing AST nodes.
- Scope analysis is intentionally lightweight, so some completion and definition cases in deeply nested code may be approximate.
- Hover type information is best-effort and does not attempt full semantic inference across module boundaries.
