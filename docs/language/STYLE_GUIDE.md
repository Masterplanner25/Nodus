# Nodus Style Guide

**Last reviewed:** 2026-12-02, against 6.1.0: every block was parsed, the
runnable ones run, and the ones shown as house style checked against `nodus fmt`.
Recommendations for humans; the
mechanical rules `nodus fmt` enforces are `FORMAT.md`. §12 deliberately points at
the formatter rather than restating its rules, which is why the two have not
drifted.

This document defines the recommended coding style for Nodus programs.

The goals of the style guide are:

- readability
- consistency
- predictable formatting
- easier collaboration

Where possible, formatting should be handled automatically using the built-in formatter:

```
nodus fmt
```

The formatter enforces most structural rules described here.

## 1. General Philosophy

Nodus code should prioritize clarity over cleverness.

Preferred characteristics:

- short functions
- descriptive names
- explicit control flow
- minimal nesting
- consistent formatting

Programs should be easy to read even for someone unfamiliar with the project.

## 2. File Organization

Typical file structure:

- imports
- constants
- records/types
- helper functions
- main logic

Example:

```nd
import "std:strings" as strings
import "std:collections" as collections

fn normalize_name(name) {
    return strings.trim(strings.lower(name))
}

fn main() {
    let name = normalize_name(" Alice ")
    print(name)
}
```

## 3. Naming Conventions

### Variables

Use lower_snake_case.

```
user_name
task_count
current_index
```

Avoid single-letter names except in short loops.

### Functions

Use lower_snake_case.

```
parse_input
load_config
run_workflow
```

Function names should describe actions.

### Records / Structured Data

Use lower_snake_case for fields.

```nd
let user = record {name: "Alice", age: 30, is_active: true}
```

Bare-identifier keys make a record; `nodus fmt` writes it with the `record`
keyword and on one line, as above.

### Constants

Use UPPER_SNAKE_CASE for values intended to remain constant.

```
MAX_RETRIES = 3
DEFAULT_TIMEOUT = 10
```

## 4. Indentation

Indentation uses four spaces.

Do not use tabs.

Example:

```nd
fn example() {
    let x = 1
    let y = 2
    return x + y
}
```

## 5. Line Length

Recommended maximum line length: 100 characters.

Shorten a long expression by naming its parts, not by breaking it across lines.
A newline ends a statement, so `let result =` at the end of a line, or a
trailing `+`, is a syntax error (`expression is incomplete`). An expression
wrapped in parentheses may continue onto the next line, but `nodus fmt` joins it
back onto one. A call's arguments and a list literal must stay on one line.

Example:

```nd
let first = compute_value(a, b, c)
let second = compute_value(d, e, f)
let result = first + second
```

## 6. Spacing Rules

Spaces should appear around binary operators.

Good:

```
a + b
x == y
count * 10
```

Avoid:

```
a+b
x==y
count*10
```

## 7. Function Style

Functions should remain short and focused.

Example:

```nd
fn is_even(n) {
    return n % 2 == 0
}
```

Avoid large multi-purpose functions.

Break complex logic into helper functions.

## 8. Control Flow

Prefer explicit control flow.

**Parentheses around the condition are required**, not stylistic. `if count > 0 {`
is a syntax error: `Expected '(', got identifier ('count')`. The same applies to
`while`.

Example:

```nd
let count = 3
if (count > 0) {
    print("has items")
}
```

Avoid nested conditionals when possible.

Prefer early returns.

Example:

```nd
fn process(value) {
    if (value == nil) {
        return
    }
    print(value)
}
```

Use `break` and `continue` rather than a flag variable threaded through the loop
condition:

```nd
// preferred
for n in [1i, 2i, 3i, 4i, 5i] {
    if (n == 2i) {
        continue
    }
    if (n == 4i) {
        break
    }
    print(n)
}
```

When every branch tests the same value against constants, prefer `match` over a
stacked `if`/`else if` chain. It is an expression, so it reads as one assignment
rather than four:

```nd
let code = 404i
let label = match code {
    200i => "ok",
    404i => "not found",
    _ => "unknown",
}
print(label)
```

Keep `_` last — it is required to be, and a scrutinee matching no arm raises at
runtime.

## 9. Collections

Use lists for ordered collections.

```nd
let numbers = [1, 2, 3]
```

Use records for named fields (bare identifier keys), maps for dynamic key/value pairs (quoted keys).

```nd
let config = record {host: "localhost", port: 8080i}
let headers = {"Content-Type": "application/json"}
```

Avoid deeply nested data structures unless necessary.

## 10. Error Handling

Prefer clear error handling rather than deeply nested logic.

Example:

```nd
fn load_config(path) {
    if (!exists(path)) {
        throw "missing config"
    }
    return read_file(path)
}
```

Keep error paths obvious.

## 11. Comments

Use comments sparingly and only when they add clarity.

Good comments explain why, not what.

Good:

```nd
# retry because the external API occasionally fails
retry_request()
```

Avoid obvious comments:

```nd
# increment i
i = i + 1
```

## 12. Formatting

Use the built-in formatter whenever possible.

```
nodus fmt
```

The formatter ensures:

- consistent indentation
- normalized spacing
- stable formatting across codebases

Manual formatting should follow the same conventions.

## 13. Import Style

Imports should appear at the top of the file.

Example:

```nd
import "std:strings" as strings
import "std:collections" as collections
import "std:json" as json
```

Group imports logically if the file grows large.

## 14. Function Length

Recommended limit: 30–40 lines.

Longer functions should be broken into smaller helpers.

## 15. Avoid Clever Tricks

Readable code is preferred over clever code.

Avoid constructs that require readers to mentally simulate execution.

Example to avoid:

```
value = condition and compute_a() or compute_b()
```

Prefer explicit code:

```nd
let value = nil
if (condition) {
    value = compute_a()
} else {
    value = compute_b()
}
```

Declare `value` before the `if`: a `let` inside a branch is local to that
branch.

## 16. Tooling Integration

Tools that enforce or assist style:

```
nodus fmt      # formatting
nodus check    # validation
nodus ast      # inspect structure
nodus dis      # inspect bytecode
```

These tools support readable and maintainable programs.

## 17. Style Consistency

Consistency is more important than personal preference.

If a file already follows a style pattern, maintain that pattern when modifying it.

## 18. Retry, Backoff, and Recovery

Nodus orchestrates retries via workflows; it doesn't bake them into
every call. When you need to retry an HTTP call (or any other capability),
wrap it in a workflow construct rather than looking for a retry option.

Idiomatic — retries are a **step option**, declared with `with { … }`:

```nd
import "std:http" as http

workflow fetch_with_retry {
    step attempt with { retries: 3, retry_delay_ms: 1000 } {
        let r = http.get(url)
        if (type(r) == "error") {
            throw "fetch failed"
        }
        return r
    }
}
```

The step throws; the runtime retries it, and one `run_workflow()` call exhausts
the attempts. The exception is a run under `nodus serve`, where the retry is
deferred to the service's sweeper and `run_workflow()` returns
`status = "retry_scheduled"` with a `graph_id`. See
[workflows-and-tasks.md §5](../guide/workflows-and-tasks.md) for both cases.

> Earlier revisions of this guide showed `return retry(attempt, max_attempts: 3,
> delay_ms: 1000)`. That is not valid Nodus — there is no `retry` builtin and the
> language has no named arguments. It also used `or`, which is not an operator
> here; use `||`.

Not idiomatic, and not supported:

```nd
let r = http.get(url, {retries: 3, retry_delay_ms: 1000})
# No such options. Capability functions in std:http (and elsewhere
# in the stdlib) deliberately omit retry options.
```
