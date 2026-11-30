# Editor Support

**Last reviewed:** 2026-11-29, against 6.0.2

Editor support lives in the Nodus VS Code extension, not in this repository. It
provides syntax highlighting, snippets and language configuration for `.nd`
files, and it starts the language server (`nodus lsp`) and the debug adapter
(`nodus dap`) that nodus-lang ships.

## VS Code

The Nodus VS Code extension (`nodus-vscode`) is published on the
[VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=MasterplanInfiniteWeave.nodus-lang)
under publisher `MasterplanInfiniteWeave`. Install it by searching for "Nodus" in the
VS Code Extensions panel.

It adds three commands, **Nodus: Run File**, **Nodus: Format File** and
**Nodus: Debug File**, and three settings:

| Setting | Default | What it does |
|---|---|---|
| `nodus.executablePath` | `"nodus"` | The `nodus` it runs for every command, the language server and the debugger. Must be on `PATH` unless absolute |
| `nodus.lspCommand` | `[]` | Overrides the language-server command, e.g. `["python", "/path/to/nodus.py", "lsp"]` |
| `nodus.reuseTerminal` | `false` | Reuses one "Nodus Run" terminal instead of opening a new one per run |

The extension runs the **installed** `nodus`, so editor-side changes in a
nodus-lang release reach VS Code when that release is installed.

The extension source lives in its own repository,
[`Masterplanner25/nodus-vscode`](https://github.com/Masterplanner25/nodus-vscode).
To install from source:

1. Clone that repository and open it in VS Code.
2. Command palette: `Developer: Install Extension from Location...` and select the folder.
3. Open any `.nd` file and confirm the language mode is `Nodus`.

There used to be a second copy of the grammar in this repository under
`tools/vscode/`. It had drifted — neither copy was a superset of the other, and
the in-repo one was missing 17 of the 31 keywords the language had then — so it was removed
rather than reconciled ([#357](https://github.com/Masterplanner25/Nodus/issues/357)).
The published repository is the only grammar.

## Highlighting Coverage

The grammar highlights every keyword the language has, including contextual ones
like `match`, `break`, `continue`, `each` and `when` — plus:

- Literals: `true`, `false`, `nil`
- Numbers: integers and floats, including the `42i` integer suffix
- Strings: double-quoted, with `\()` interpolation
- Comments: `#` and `//` line comments
- Operators, punctuation, DSL blocks, built-in functions, and type annotations

**No count appears above on purpose.** The set grows with the language — it was
31 at the time of #357 and is larger now — and a hardcoded number is exactly the
hand-maintained copy this section otherwise avoids. Read it from the source:
`nodus.frontend.lexer.ALL_KEYWORDS`
is the source of truth, and `tests/test_keyword_coverage.py` fails when the
published grammar does not highlight every entry. That test needs both
repositories checked out, so it skips in this repository's CI and runs for
whoever publishes the extension.

> **`match`, `break` and `continue` were not highlighted in nodus-vscode v0.1.0.**
> They shipped in nodus-lang v4.1.0 and rendered as plain identifiers until
> v0.1.1 ([#357](https://github.com/Masterplanner25/Nodus/issues/357)). The code
> was always valid and ran; only the highlighting was missing.

Sample file:
- `examples/editor_support.nd` includes imports/exports, control flow, lists/maps, strings, and comments for quick validation.

## Snippets

VS Code snippets include common constructs for:
- functions (with and without a return type), `let`, and records
- imports (module and named)
- control flow: `if`, `if/else`, `while`, a counting `while`, and `for … in`
- `try/catch` and `try/catch/finally`
- workflows: `workflow` blocks, `step` (plain, with a dependency, with options),
  running a workflow, `goal` blocks and `goal … over`
- coroutines and channels: a `spawn` and a channel pattern
- `print` and a `check` helper

## Language Configuration

The VS Code configuration sets:
- line comment: `//`
- brackets: `{}`, `[]`, `()`
- auto-closing pairs: braces, brackets, parentheses, double quotes
- indentation after `{`, folding on braces, and `// ` continued on Enter inside a
  line comment

## Language Server

Diagnostics, completion, hover and go-to-definition come from the Nodus language
server, which the extension starts when a `.nd` file opens. Another editor can
run it directly:

- Start it with `nodus lsp`
- Documentation: [LSP.md](LSP.md)

The current implementation uses stdio JSON-RPC and reuses the existing parser/compiler/tooling pipeline for diagnostics.

Editor diagnostics now include:

- syntax and import/export failures
- cross-module diagnostics published to imported files
- dependency-aware incremental refresh on change
- warning diagnostics for unused variables, shadowed variables, and unreachable code

Diagnostics clear automatically after fixes when the server republishes an empty diagnostic list for the file.

## IDE Debugging

The extension registers the `nodus` debug type and starts the Nodus debug
adapter itself. Another client can run it directly:

- Start it with `nodus dap`
- Documentation: [DEBUGGING.md](DEBUGGING.md)

The adapter reuses the existing runtime debugger for breakpoints, stepping, stack traces, and variable inspection.

## Limitations

- VS Code only supports a single line-comment token in language configuration, so `//` is used there. The grammar still highlights `#` comments.
- The grammar is intentionally simple and does not attempt full parsing or semantic highlighting.

## Future Ideas

- Expand the LSP with richer semantic analysis.
