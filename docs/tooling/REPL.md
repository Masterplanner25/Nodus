# Nodus REPL

**Last reviewed:** 2026-11-29, against 6.0.2

The Nodus REPL is an interactive shell for quick experiments, bytecode inspection, and small development loops.

> [!NOTE]
> **5.4.0 through 6.1.0 run only the first snippet of a session** (fixed after
> 6.1.0, [#1063](https://github.com/Masterplanner25/Nodus/issues/1063)). On
> those versions, every later input whose text differs fails with `Compile error
> at <repl>: module '<repl>' was already compiled from different source by this
> loader`, so a function defined at the prompt cannot then be called. The
> inspection commands (`:ast`, `:dis`, `:type`, `:modules`) were not affected.
> On an affected version, put multi-line experiments in a file and use
> `nodus run`.
>
> An error in an `import` now names the snippet it came from: `Import error at
> <repl:4>` is the session's fourth snippet.

Start it with:

```bash
nodus repl
```

## Multiline Editing

The REPL keeps reading when `{` and `}` braces are unbalanced.

Example:

```text
nodus> fn add(a, b) {
...     return a + b
... }
```

The primary prompt is `nodus> `. Inside a project — a directory containing
`nodus.toml` — it includes the project name: `nodus (myproject)> `. Continued
input uses `... `.

The REPL prints a banner on start, with the installed version in place of
`X.Y.Z`:

```text
X.Y.Z REPL (type 'exit', 'quit', or ':quit' to quit)
```

That version comes from the **installed** distribution (`importlib.metadata`),
while `nodus --version` reports the version of the **source** being executed.
They agree for a normal `pip install`; they diverge only in a development
checkout that shadows an older installed package via `PYTHONPATH`.

## Command History

When Python `readline` is available, the REPL loads persistent history from:

```text
~/.nodus_history
```

Behavior:

- history loads at startup
- history saves on exit
- arrow keys navigate command history

## Inspection Commands

REPL commands start with `:` and are handled by the shell instead of the VM.

```text
:ast <expr>    show AST
:dis <expr>    show bytecode
:type <expr>   show inferred type
:modules       list imported modules
:reload        restart REPL session
:help          show commands
:quit          exit REPL
```

Examples:

```text
nodus> :ast 1 + 2 * 3
Binary(+)
  Number(1)
  Binary(*)
    Number(2)
    Number(3)
```

```text
nodus> :dis 1 + 2
PUSH_CONST 1.0
PUSH_CONST 2.0
ADD
RETURN
```

```text
nodus> :type [1, 2, 3]
List<number>
```
