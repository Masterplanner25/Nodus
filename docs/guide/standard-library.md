# Standard Library Reference

This file covers the built-in functions you will use most and the `std:`
modules in Nodus 6.1. Built-ins require no import. Standard modules are imported
with `import "std:<name>" as <alias>`.

If you haven't read [types-and-values.md](types-and-values.md) yet, do that
first — every return type and error condition here assumes you understand the
record/map distinction and the two numeric kinds (`number` and `int`).

---

## Contents

1. [Built-in functions](#1-built-in-functions)
2. [std:strings](#2-stdstrings)
3. [std:collections](#3-stdcollections)
4. [std:json](#4-stdjson)
5. [std:math](#5-stdmath)
6. [std:fs](#6-stdfs)
7. [std:path](#7-stdpath)
8. [std:memory](#8-stdmemory)
9. [std:utils](#9-stdutils)
10. [std:runtime](#10-stdruntime)
11. [Experimental modules](#11-experimental-modules) — `std:async`, `std:loop`, `std:tools`, `std:agent`
12. [v4.0 standard library](#12-v40-standard-library-new-in-400) — `std:http`, `std:hash`,
    `std:encoding`, `std:secrets`, `std:subprocess`, `std:env`, `std:time`, `std:tool`,
    `std:test`, `std:bool`

The AI-native orchestration modules — `std:identity`, `std:effects`, `std:sys`,
`std:retry`, and `std:circuit_breaker` — are covered in
[ai-primitives.md](ai-primitives.md), not here.

---

## 1. Built-in functions

These functions are always available. No import needed.

### Type and conversion

| Function | Returns | Description |
|----------|---------|-------------|
| `type(x)` | `string` | Type name: `"nil"`, `"bool"`, `"float"`, `"int"`, `"string"`, `"list"`, `"map"`, `"record"`, `"function"`, `"coroutine"`, `"channel"`, `"task"`, `"graph"`. A record made by the stdlib reports its own kind: `"error"`, `"datetime"`, `"duration"`, `"hash"`, `"http_response"`, `"subprocess_result"` |
| `str(x)` | `string` | String representation of any value |
| `len(x)` | `int` | Length of a list, string or map. **Returns an `int`, not a float** — this changed in v4.0 (it returned a float in v3). |

```nd
print(type(42))
print(type(42i))
print(type("hello"))
print(type([1, 2, 3]))
print(str(3.14))
print(str(42i))
print(len([10, 20, 30]))
print(len("hello"))
```

Output:

```
float
int
string
list
3.14
42
3
5
```

`type(x)` returns `"float"` for floating-point values and `"int"` for integer values.
`type(x)` returns `"error"` for err records returned by stdlib functions.

`len` returns an `int` (e.g., `len([1, 2, 3])` → `3`). It returned a float in
v3; the v4.0 change is why older examples show `3.0`. `math.floor` and
`math.ceil` return `int` for the same reason. `str(42i)` returns `"42"` (no
`.0`); `str(10.0)` returns `"10.0"`. Use integer literals or `math.to_int` to
get whole-number output without the `.0`.

`print(42i)` displays `42` (not `42i` — the `i` suffix is source syntax only,
not part of the runtime representation).

### Output

| Function | Returns | Description |
|----------|---------|-------------|
| `print(x)` | `nil` | Prints the string representation of `x` followed by a newline |

`print` accepts exactly one argument. To print multiple values, concatenate
them: `print("x=" + str(x))`.

### Map operations

| Function | Returns | Description |
|----------|---------|-------------|
| `has_key(map, key)` | `bool` | `true` if `key` is present in `map` (O(1)) |
| `keys(map)` | `list` | List of all string keys in `map` |
| `values(map)` | `list` | List of all values in `map` (same order as `keys`) |

```nd
let cfg = { "host": "localhost", "port": 8080 }
print(has_key(cfg, "host"))
print(has_key(cfg, "timeout"))
print(keys(cfg))
print(values(cfg))
```

Output:

```
true
false
["host", "port"]
["localhost", 8080.0]
```

`has_key`, `keys`, and `values` operate on maps only. Calling them on a record
raises a type error at runtime. Use `has_key` before accessing a map key that
might be absent — accessing a missing key raises a `Key error` rather than
returning `nil`.

> `std:collections` also exports a `has_key` function. It calls the same
> builtin, so there is no reason to import it for this.

### List mutation

| Function | Returns | Description |
|----------|---------|-------------|
| `list_push(list, value)` | `list` | Appends `value` to `list` in place; returns the list |
| `list_pop(list)` | value | Removes and returns the last element; error on empty list |
| `copy(value)` | same kind | Deep copy of a list, map or record; refuses a value holding a function, method, channel, coroutine or task |

```nd
let nums = [1, 2, 3]
list_push(nums, 4)
print(nums)
let last = list_pop(nums)
print(last)
print(nums)
```

Output:

```
[1.0, 2.0, 3.0, 4.0]
4.0
[1.0, 2.0, 3.0]
```

`list_push` and `list_pop` mutate the list in place. `list_pop` on an empty
list raises `Index error: Cannot pop from an empty list`.

**`list_push` returns the list it was given, not a new one**, so
`xs = list_push(xs, v)` and a bare `list_push(xs, v)` do the same thing. Prefer
the bare form: the reassignment reads like a functional API and there isn't one
here, which is the wrong model to carry into `let b = a` (see
[types-and-values.md §6](types-and-values.md)).

The return value is there for chaining, and for reading the length of a list you
are building in one expression:

```nd-expect=output
let ys = list_push(list_push([], "a"), "b")
print(ys)

let zs = [1, 2]
let same = list_push(zs, 3)
same[0] = 99
print(zs[0])
```

Output:

```
["a", "b"]
99.0
```

The second half is the point: `same` is `zs`, not a copy of it. If you want one,
use `copy`.

### Other list and string helpers

| Function | Returns | Description |
|----------|---------|-------------|
| `range(n)` / `range(start, end)` / `range(start, end, step)` | `list` | Integers from `start` (default 0) up to, not including, `end`: `range(3)` is `[0, 1, 2]` |
| `count(xs, value)` | `int` | How many times `value` occurs in a list, or a substring in a string |
| `index_of(xs, value)` | `int` or `nil` | First position of `value` in a list or string; `nil` if absent |
| `last_index_of(xs, value)` | `int` or `nil` | Last position of `value` |
| `substring(s, start, end)` | `string` | Characters from `start` up to, not including, `end` |
| `chr(n)` / `ord(s)` | `string` / `int` | Character for a code point (`n` must be an `int`: `chr(97i)`), and back |
| `input(prompt)` | `string` | Print `prompt`, read one line from stdin |

### Timing

| Function | Returns | Description |
|----------|---------|-------------|
| `clock()` | `float` | **Seconds** since the Unix epoch, with a fractional part |

```nd
let t0 = clock()
let sum = 0
let i = 0
while (i < 1000) {
    sum = sum + i
    i = i + 1
}
let elapsed = clock() - t0
print("elapsed s: " + str(elapsed))
```

For durations inside a program, `rt.time_ms()` (§10) is milliseconds on a
monotonic clock.

---

## 2. std:strings

```nd
import "std:strings" as strings
```

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `upper` | `(s)` | `string` | Uppercase |
| `lower` | `(s)` | `string` | Lowercase |
| `trim` | `(s)` | `string` | Strip leading/trailing whitespace (spaces, tabs, newlines) |
| `split` | `(s, delimiter)` | `list` | Split `s` by `delimiter`; returns list of strings |
| `contains` | `(s, substring)` | `bool` | `true` if `substring` appears in `s` |
| `replace` | `(s, old, new)` | `string` | Replace **all** occurrences of `old` with `new` |
| `join` | `(items, sep)` | `string` | Join list items into a string; each item converted via `str()` |
| `repeat` | `(s, n)` | `string` | Repeat `s` exactly `n` times; `n=0` returns `""` |
| `is_blank` | `(s)` | `bool` | `true` if the string is empty or contains only whitespace |
| `starts_with` | `(s, prefix)` | `bool` | `true` if `s` begins with `prefix` |
| `ends_with` | `(s, suffix)` | `bool` | `true` if `s` ends with `suffix` |
| `substring` | `(s, start, end)` | `string` | Characters from `start` up to, not including, `end` (the length if omitted). Out-of-range bounds raise an `index` error, they are not clamped |
| `span` | `(s, start, chars)` | `int` | Index where the run of characters in `chars`, starting at `start`, ends: `span("abc123", 3i, "0123456789")` is `6` |
| `span_until` | `(s, start, chars)` | `int` | Index of the first character from `start` that is in `chars`, or the length |

```nd
import "std:strings" as strings

print(strings.upper("hello"))
print(strings.lower("WORLD"))
print(strings.trim("  hi there  "))
print(strings.split("a,b,c", ","))
print(strings.contains("hello world", "world"))
print(strings.replace("foo bar foo", "foo", "baz"))
print(strings.join(["x", "y", "z"], " | "))
print(strings.repeat("ab", 3))
print(strings.is_blank(""))
print(strings.is_blank("   "))
```

Output:

```
HELLO
world
hi there
["a", "b", "c"]
true
baz bar baz
x | y | z
ababab
true
true
```

`is_blank` returns `true` for empty strings and whitespace-only strings (spaces, tabs, newlines).

---

## 3. std:collections

```nd
import "std:collections" as col
```

### Higher-order list operations

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `map` | `(list, fn)` | `list` | New list: each element transformed by `fn(item)` |
| `filter` | `(list, fn)` | `list` | New list: elements where `fn(item)` is truthy |
| `reduce` | `(list, fn, initial)` | value | Accumulates: `fn(acc, item)` applied left to right starting from `initial` |

```nd
import "std:collections" as col

fn double(x) { return x * 2 }
fn is_even(x) { return x % 2 == 0 }

let nums = [1, 2, 3, 4, 5]
print(col.map(nums, double))
print(col.filter(nums, is_even))
print(col.reduce(nums, fn(acc, x) { return acc + x }, 0))
```

Output:

```
[2.0, 4.0, 6.0, 8.0, 10.0]
[2.0, 4.0]
15.0
```

`map` and `filter` return new lists and do not modify the original.

### Mutating list operations

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `push` | `(list, value)` | `list` | Append `value` to `list` in place; returns the list |
| `pop` | `(list)` | value | Remove and return the last element |

Both `push` and `pop` mutate the list in place. They wrap the builtin
`list_push` and `list_pop`.

### List utilities

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `first` | `(list)` | value | First element (`list[0]`) |
| `last` | `(list)` | value | Last element (`list_last` is the same function) |
| `list_sum` | `(list)` | `number` | Sum of all numbers in the list |
| `len` | `(x)` | `int` | Same as the builtin `len` |

```nd
import "std:collections" as col

let nums = [10, 20, 30, 40]
print(col.first(nums))
print(col.last(nums))
print(col.list_sum(nums))
```

Output:

```
10.0
40.0
100.0
```

### Map check

`std:collections` exports a `has_key(map, key)`. It calls the builtin
`has_key`, so it is O(1) too; the builtin needs no import.

---

## 4. std:json

```nd
import "std:json" as json
```

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `parse` | `(s)` | `map`, `list`, or err record | Parse a JSON string; returns `parse_error` err record on invalid JSON |
| `stringify` | `(value)` | `string` or err record | Serialize a value to JSON; returns `type_error` err record for non-serializable values. `int` values are serialized as JSON numbers (e.g., `42i` → `42`). |
| `parse_int` | `(s)` | `int` or err record | Parse a decimal string as an arbitrary-precision integer |

`json.parse` always returns a **map** when the JSON root is an object, and a
**list** when the JSON root is an array. In v2.0.0, `parse` returned a record;
v2.1.0+ changed this to a map (breaking change). Code using dot-access on parsed
JSON — e.g. `data.name` — will fail with `Field access is only supported on
records`. Use bracket-access: `data["name"]`.

```nd
import "std:json" as json

let raw = "{\"user\": \"alice\", \"score\": 99}"
let data = json.parse(raw)
print(type(data))
print(data["user"])
print(data["score"])
print(has_key(data, "user"))
print(has_key(data, "missing"))
```

Output:

```
map
alice
99.0
true
false
```

```nd
import "std:json" as json

let m = { "name": "bob", "active": true }
print(json.stringify(m))

let arr = [1, 2, 3]
print(json.stringify(arr))
```

Output:

```
{"name": "bob", "active": true}
[1, 2, 3]
```

For optional field access patterns, use `has_key` before indexing:

```nd
import "std:json" as json

let data = json.parse("{\"name\": \"carol\"}")
if (has_key(data, "role")) {
    print("role: " + data["role"])
} else {
    print("no role set")
}
```

Output:

```
no role set
```

### json.parse errors

`json.parse` returns a `parse_error` err record on invalid JSON (it does not
throw). The error message is in Nodus voice with line and column:

```nd
import "std:json" as json

let r = json.parse("{bad json}")
print(type(r))
print(r.kind)
print(r.message)
```

Output:

```
error
parse_error
invalid JSON at line 1 column 2: expected property name
```

### json.parse_int — large integers without precision loss

`json.parse_int` parses a decimal integer string into an arbitrary-precision
`int`. Use it when you need to read JSON integer values that exceed float
precision (> 2^53):

```nd
import "std:json" as json

print(json.parse_int("9007199254740993"))
print(type(json.parse_int("42")))
```

Output:

```
9007199254740993
int
```

`json.parse_int` returns a `parse_error` err record for non-integer strings:

```nd
import "std:json" as json

let r = json.parse_int("1e9")
print(r.kind)
print(r.message)
```

Output:

```
parse_error
not an integer (scientific notation): "1e9"
```

---

## 5. std:math

```nd
import "std:math" as math
```

### Float operations

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `abs` | `(n)` | `number` | Absolute value |
| `min` | `(a, b)` | `number` | Smaller of two numbers |
| `max` | `(a, b)` | `number` | Larger of two numbers |
| `floor` | `(n)` | `int` | Round down. **Returns an `int`**, not a float |
| `ceil` | `(n)` | `int` | Round up. **Returns an `int`**, not a float |
| `sqrt` | `(n)` | `number` | Square root; returns `value_error` err if `n < 0` |
| `random` | `()` | `number` | Pseudo-random float in `[0, 1)` |

```nd
import "std:math" as math

print(math.abs(-7))
print(math.min(3, 9))
print(math.max(3, 9))
print(math.floor(3.9))
print(math.ceil(3.1))
print(math.sqrt(25))
```

Output:

```
7.0
3.0
9.0
3
4
5.0
```

`floor` and `ceil` return `int` (`3`, `4`), as the output shows. `abs`, `min`
and `max` return the kind they are given: `math.abs(-7i)` is the `int` `7`.
`sqrt` always returns a float.

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `round` | `(x)` | `int` | Round to nearest; a tie goes to the even neighbour: `round(2.5)` is `2`, `round(3.5)` is `4` |
| `pow` | `(base, exp)` | `number` | `base` to the power `exp`; a float even for two `int`s (`pow(2i, 10i)` is `1024.0`) |
| `log` | `(n, base)` | `number` | Logarithm; natural log when `base` is omitted |
| `is_float` | `(x)` | `bool` | `true` if `x` is a float |
| `is_numeric` | `(x)` | `bool` | `true` for an `int` or a float; `false` for a numeric string |
| `is_nan` / `is_inf` / `is_finite` | `(x)` | `bool` | Float classification |
| `nan`, `infinity`, `neg_infinity` | constants | `number` | Not functions: `math.infinity`, not `math.infinity()` |
| `bit_and`, `bit_or`, `bit_xor` | `(a, b)` | `int` | Bitwise operations on `int`s: `bit_and(12i, 10i)` is `8` |
| `bit_not` | `(a)` | `int` | Bitwise complement: `bit_not(0i)` is `-1` |
| `bit_lshift`, `bit_rshift` | `(a, n)` | `int` | Shift left or right by `n` bits |

### Integer operations

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `parse_int` | `(s)` | `int` or err | Parse a decimal string as arbitrary-precision integer |
| `to_int` | `(n)` | `int` | Truncate a float to integer (toward zero) |
| `to_float` | `(n)` | `number` | Convert an integer to float |
| `is_int` | `(x)` | `bool` | `true` if `x` is an `int` value |
| `idiv` | `(a, b)` | `int` or err | Integer division, truncating toward zero; both args must be `int` |

```nd
import "std:math" as math

print(math.parse_int("42"))       // 42
print(math.parse_int("-100"))     // -100
print(type(math.parse_int("5"))) // int
print(math.to_int(3.7))          // 3   (truncates toward zero)
print(math.to_int(-3.7))         // -3
print(math.to_float(5i))         // 5.0
print(math.is_int(3i))           // true
print(math.is_int(3.0))          // false
print(math.idiv(7i, 2i))         // 3
print(math.idiv(-7i, 2i))        // -3  (truncates toward zero, not floor)
```

Output:

```
42
-100
int
3
-3
5.0
true
false
3
-3
```

`math.parse_int` returns a `parse_error` err record when the string is not a
valid integer (including decimal strings or scientific notation). `math.idiv`
returns a `type_error` err if either argument is not an `int`, and a
`math_error` err for division by zero.

---

## 6. std:fs

```nd
import "std:fs" as fs
```

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `read` | `(path)` | `string` | Read entire file contents as a string |
| `write` | `(path, content)` | `nil` | Write (or overwrite) file with `content` |
| `append` | `(path, content)` | `nil` | Append `content` to file |
| `exists` | `(path)` | `bool` | `true` if path exists (file or directory). `exists_path` is the same function |
| `listdir` | `(path)` | `list` | List of filenames in directory |
| `ensure_dir` | `(path)` | `string` | Create directory (and parents) if it does not exist; returns `path` |
| `mkdir` | `(path)` | `nil` | Create directory (and parents); an `io_error` if it already exists: `path already exists: "/path"` |
| `delete` | `(path)` | `nil` | Delete a file |
| `read_bytes` | `(path)` | `list` | Read a file in binary mode as a list of integers 0–255 |
| `write_bytes` | `(path, bytes)` | `nil` | Write a list of integers 0–255 in binary mode |

```nd
import "std:fs" as fs

fs.write("notes.txt", "hello")
print(fs.exists("notes.txt"))
fs.append("notes.txt", " world")
print(fs.read("notes.txt"))

fs.ensure_dir("output")
print(fs.exists("output"))

let files = fs.listdir(".")
print(type(files))
```

Output:

```
true
hello world
true
list
```

All filesystem operations are subject to the VM's path-sandboxing policy.
Operations outside the allowed path raise a `sandbox` runtime error (thrown,
not returned as an err record).

### Binary files

`read` and `write` are UTF-8 text. A file containing bytes that are not valid
UTF-8 cannot be read as text at all — `read` returns an `io_error` rather than
mangling it — and text mode would translate newlines on write. `read_bytes` and
`write_bytes` are the binary pair, and **a byte sequence is an ordinary list of
integers 0–255**: there is no separate byte type, so lists index, slice,
concatenate and serialise as they always do.

```nd
import "std:fs" as fs

let png_header = [137i, 80i, 78i, 71i, 13i, 10i, 26i, 10i]
fs.write_bytes("header.bin", png_header)

let back = fs.read_bytes("header.bin")
print(back)
print(len(back))

let as_text = fs.read("header.bin")
print(as_text.kind)
```

Output:

```
[137, 80, 78, 71, 13, 10, 26, 10]
8
io_error
```

That last line is the point: the same file read as text is an error, because
`0x89` is not valid UTF-8. The `0x1A` byte in the middle is also why binary mode
matters on Windows, where text mode treats it as end-of-file.

`write_bytes` validates every element **before** opening the file, so a bad
element leaves no partial file behind. A value outside 0–255 raises a `value`
error naming its index; a non-integer — including `true`, which is not a byte
here — raises a `type` error. Both are thrown, not returned.

### fs error records

When a filesystem operation fails for an I/O reason, the function **returns**
an `io_error` err record. It does not throw. The message is in Nodus voice:

| Failure | err.message |
|---------|------------|
| File does not exist | `file not found: "/path"` |
| Permission denied | `permission denied: "/path"` |
| Path is a directory, not a file | `expected a file, got a directory: "/path"` (`fs.delete`: `cannot delete a directory with fs.delete: "/path"`). The same on every platform; through 6.1.0, `write`, `append`, `write_bytes` and `delete` said `permission denied` for a directory on Windows (#1114) |
| File is not valid UTF-8 | `file is not valid UTF-8: "/path"` |
| Directory does not exist | `directory not found: "/path"` |
| Path is a file, not a directory | `expected a directory, got a file: "/path"` |
| Parent directory missing on write | `cannot write file, parent directory does not exist: "/path"` |

```nd
import "std:fs" as fs

let content = fs.read("missing/file.txt")
print(type(content))    // error
print(content.kind)     // io_error
print(content.message)  // file not found: "missing/file.txt"
```

The path is relative on purpose. Under `nodus run`, an absolute path outside the
project root such as `/missing/file.txt` never reaches the file system: it
raises the `sandbox` error described above (`read_file(path) blocked: path
'/missing/file.txt' escapes the project root`), and the script stops.

---

## 7. std:path

```nd
import "std:path" as path
```

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `join` | `(parts)` | `string` | Join a list of path segments using the OS separator |
| `dirname` | `(path)` | `string` | Parent directory portion |
| `basename` | `(path)` | `string` | Filename including extension |
| `ext` | `(path)` | `string` | Extension including the leading dot (e.g. `".nd"`); `""` if none |
| `stem` | `(path)` | `string` | Filename without extension |
| `relative` | `(path, base)` | `string` | `path` relative to `base`: `relative("a/b/c.nd", "a")` is `b\c.nd` on Windows |
| `absolute` | `(path)` | `string` | Absolute form of `path`, resolved against the current directory |

```nd
import "std:path" as path

let p = "docs/guide/getting-started.md"
print(path.dirname(p))
print(path.basename(p))
print(path.ext(p))
print(path.stem(p))
print(path.join(["src", "main.nd"]))
print(path.join(["a", "b", "c"]))
```

Output:

```
docs/guide
getting-started.md
.md
getting-started
src\main.nd
a\b\c
```

One thing to note: `path.join` uses the OS path separator — backslash on
Windows, forward slash elsewhere.

---

## 8. std:memory

```nd
import "std:memory" as mem
```

`std:memory` is a simple key-value store that persists for the lifetime of
the running script. It is not shared between scripts or persisted to disk.

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `put` | `(key, value)` | value | Store `value` under string `key`; returns `value` |
| `get` | `(key)` | value | Retrieve value for `key`; returns `nil` if absent |
| `has` | `(key)` | `bool` | `true` if `key` is set |
| `delete` | `(key)` | `bool` | Remove `key`; `false` if it was not set. `forget` is the same function |
| `keys` | `()` | `list` | All stored keys, **sorted alphabetically** — not insertion order |
| `share` | `(ns, key, value)` | value | Store `value` under `key` in namespace `ns`; returns `value` |
| `recall_from` | `(ns, key)` | value | Read `key` from namespace `ns`; `nil` if absent |
| `recall_all` | `(ns)` | `list` | Every value stored in namespace `ns` |
| `tag` | `(key, tags)` | value | Store `tags` for `key`; returns `tags`. They are kept under the key `"__nodus_tags__:<key>"`, which `keys()` lists |

```nd
import "std:memory" as mem

mem.put("score", 42)
mem.put("name", "alice")
print(mem.get("score"))
print(mem.has("name"))
print(mem.has("missing"))
print(mem.keys())

mem.delete("score")
print(mem.has("score"))
print(mem.get("score"))
```

Output:

```
42.0
true
false
["name", "score"]
false
nil
```

---

## 9. std:utils

```nd
import "std:utils" as utils
```

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `clamp` | `(value, min, max)` | `number` | Clamp `value` to the range `[min, max]` |
| `coalesce` | `(a, b)` | value | Return `a` if it is not `nil`, otherwise `b` |
| `get` | `(map, key, default)` | value | Return `map[key]` if the key exists, otherwise `default` |

```nd
import "std:utils" as utils

print(utils.clamp(5, 0, 10))
print(utils.clamp(-3, 0, 10))
print(utils.clamp(15, 0, 10))

print(utils.coalesce(nil, "found"))
print(utils.coalesce(nil, nil))
print(utils.coalesce("first", "second"))
```

Output:

```
5.0
0.0
10.0
found
nil
first
```

**Tip:** `coalesce` evaluates both arguments eagerly — if the first argument is a map access for a key that may not exist, it raises before `coalesce` is ever called. Use `utils.get` to safely read from a map with a default:

```nd
import "std:utils" as utils
import "std:json" as json

let data = json.parse("{\"host\": \"prod.example.com\"}")
let host = utils.get(data, "host", "localhost")
let port = utils.get(data, "port", 8080)
print(host)
print(port)
```

Output:

```
prod.example.com
8080.0
```

---

## 10. std:runtime

```nd
import "std:runtime" as rt
```

`std:runtime` provides introspection into the running VM — function
metadata, record fields, type details, timing, and what the program is
currently allowed to do.

### What am I allowed to do?

`capabilities()` answers, per capability, before you try:

```nd
import "std:runtime" as rt

let caps = rt.capabilities()
print(caps["network"])
print(caps["fs.read"])
```

```
allow
allow
```

Every capability in the runtime's vocabulary is present — `subprocess`,
`network`, `env`, `fs.read`, `fs.write`, `tool.invoke`, `syscall`, `agent.call`,
`memory.read`, `memory.write` — each `"allow"`, `"deny"` or `"ask"`.

Under an embedded `NodusRuntime` the answers differ, because `subprocess`,
`network` and `env` deny by default there:

```
deny
allow
```

**`"ask"` means decided per call, not permitted.** A host policy sees a call's
arguments, so `http_get("https://internal/…")` can be refused where
`http_get("https://example.com")` is allowed — a question asked without arguments
cannot know which. Treat `"ask"` as "this may prompt", not as "this will work".

Asking costs nothing and grants nothing: `capabilities()` is itself ungated, so a
program that has been denied everything can still discover that.

### Function introspection

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `fn_name` | `(fn)` | `string` | Name of a function value |
| `fn_arity` | `(fn)` | `number` | Number of declared parameters (as a float) |
| `fn_module` | `(fn)` | `string` or `nil` | Absolute path of the module the function was defined in. For a function in the entry script this is that script's path, **not `nil`** |

```nd
import "std:runtime" as rt

fn add(a, b) { return a + b }

print(rt.fn_name(add))
print(rt.fn_arity(add))
print(type(rt.fn_module(add)))
```

Output:

```
add
2.0
string
```

`fn_arity` returns a float (`2.0`), not an int. `fn_module` returns the defining
module's **absolute path** — for a function declared in the entry script, that
script's own path, e.g. `/home/you/project/main.nd`. The example prints
`type(...)` instead of the value because the path varies by machine.

### Record introspection

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `fields` | `(record)` | `list` | List of field names for a record |
| `has` | `(record, name)` | `bool` | `true` if record has named field |
| `module_fields` | `(module)` | `list` | Names a module exports, **sorted**. Through 6.1.0 the order could differ between runs ([#1115](https://github.com/Masterplanner25/Nodus/issues/1115)) |

```nd
import "std:runtime" as rt

let p = record { name: "alice", age: 30 }
print(rt.fields(p))
print(rt.has(p, "name"))
print(rt.has(p, "email"))
```

Output:

```
["name", "age"]
true
false
```

### Type detail

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `typeof` | `(x)` | `string` | Detailed type name |

`rt.typeof` returns what the builtin `type()` returns, plus `"module"`:

| Value | `type(x)` | `rt.typeof(x)` | Notes |
|-------|-----------|----------------|-------|
| `42` (float) | `"float"` | `"float"` | Plain number literals are floats |
| `3.14` (float) | `"float"` | `"float"` | |
| `42i` (integer) | `"int"` | `"int"` | Integer literals have `i` suffix |
| `"hello"` | `"string"` | `"string"` | |
| `true` | `"bool"` | `"bool"` | |
| `nil` | `"nil"` | `"nil"` | |
| `[1, 2]` | `"list"` | `"list"` | |
| `{ "a": 1 }` | `"map"` | `"map"` | |

Both return `"float"` for every float, whole or not, and `"int"` for an
integer value. The one difference is that `rt.typeof()` also returns
`"module"` for a runtime module object, which `type()` does not name. Through
6.1.0, `rt.typeof()` returned `"int"` for a whole-number float such as `1.0`
or `42` (#1102).

### Timing and stack

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `time_ms` | `()` | `number` | Milliseconds on **the scheduler's clock** — see below |
| `stack_depth` | `()` | `number` | Current call stack depth |
| `stack_frame` | `(index)` | `record` | Stack frame info at given index: `name`, `module`, `path`, `line`, `column`. At top level there is no frame, and `stack_frame(0)` is an `index` error |

**`time_ms()` is not epoch time, and is not `clock()`.** It counts milliseconds
since *this process started*, monotonically, so it cannot go backwards when the
system clock is adjusted. `clock()` is Unix epoch time in **seconds**. This row
claimed the opposite of both facts until #182; a duration computed by mixing them
is not approximate, it is meaningless.

It reads the clock the **scheduler** runs on, which is what makes it the right
input to `sleep_until` (§ below) — a deadline must be on the clock it will be
compared against (#778). On the default host clock that is exactly
`runtime_time_ms()`; under an injected `VirtualTimeSource` it is virtual time, so
a program that sleeps 800 ms measures 800 ms whether or not any real time passed.

### Event and task inspection

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `events` | `()` | `list` | Runtime event log |
| `clear_events` | `()` | `nil` | Clear the event log |
| `tasks` | `()` | `list` | All active task graph tasks |
| `task` | `(id)` | `map` | Task info by ID |
| `scheduler` | `()` | `map` | Scheduler statistics |

---


## 11. Experimental modules

The following modules are classified as **experimental** in the
[stability policy](../governance/STABILITY.md). Their APIs may change
before they are stabilized. They are not the only ones:
[LANGUAGE_STABILITY_INDEX.md](../governance/LANGUAGE_STABILITY_INDEX.md), the
classification of record, also lists `std:memory`, `std:utils`, `std:runtime`
and every module in §12 as Experimental.

### std:async

```nd
import "std:async" as async
```

Coroutine and concurrency primitives.

| Function | Description |
|----------|-------------|
| `sleep(ms)` | Suspend current coroutine for `ms` milliseconds. Returns nil. Outside a coroutine it refuses as the builtin `sleep` does (`sleep(ms) outside coroutine — wrap your code in spawn(...)`); through 6.1.0 it said `Task yielded during graph execution` (#1112). |
| — | For an *absolute* deadline rather than a relative delay, see `sleep_until` under [std:loop](#stdloop) — a loop of relative sleeps drifts. |
| `queue()` | Takes **no arguments**; returns a new channel. A thin alias for `channel()`. |
| `parallel(tasks)` | Spawn every task in `tasks` and drive until each has settled. Returns nil, *not* a list of results. A failing task is reported and the others still run; `nodus run` then exits 1 (#1117). |
| `series(tasks)` | Spawn each task in turn, in order, and drive until it has settled before starting the next. Returns nil, *not* a list of results. |
| `worker_pool(worker, count)` | Start `count` workers reading from a jobs channel, each calling `worker(item)`. Returns the jobs channel. |
| `pipeline(stages)` | Chain `stages` through channels, each stage a function of one argument. Returns a record `{input, output}`. |
| `graph_run(tasks)` | Undocumented; delegates to `run_graph(graph(tasks))`. |

**Bounded channels exert backpressure** (#402). `channel(n)` caps the queue at
`n`; a `send` in a coroutine onto a full channel **blocks** until a `recv`
frees a slot, so a producer cannot outrun its consumer unboundedly. A blocked
sender with no possible receiver is reported as a deadlock, like the recv
mirror image. `close()` flushes any blocked senders' values into the queue
(still drainable by `recv` after close) and wakes them. Outside a coroutine
there is nothing to suspend, so a full-channel `send` at top level raises,
with guidance to wrap in `spawn(...)` + `run_loop()`.

**`parallel` and `series` drive their own tasks, not your scheduler** (#1021). Until 5.21.0 both
called `run_loop()`, which also ran every coroutine you had spawned and not yet
started. Now they stop as soon as their own tasks settle. Other queued coroutines
may still run in the meantime, since a task can depend on them, but nothing
guarantees they have finished when `parallel` returns. Drive those with your own
`run_loop()` or `wait(task)`.

`tasks` may hold either zero-argument functions or pre-built coroutines — both
forms work, and a task that calls `async.sleep()` suspends rather than blocking,
so the others keep running:

```nd
import "std:async" as async
async.parallel([fn() { async.sleep(30); print("slow") }, fn() { print("fast") }])
// -> fast, then slow
```

`worker_pool` starts `count` workers on a jobs channel and hands the channel
back. Send work to it, `close()` when done, and drive it with `run_loop()`:

```nd
import "std:async" as async
let jobs = async.worker_pool(fn(item) { print("job: \(item)") }, 2i)
send(jobs, "x")
send(jobs, "y")
close(jobs)
run_loop()
```

```
job: x
job: y
```

`pipeline` chains stages through channels and returns `{input, output}`. Read the
output from a coroutine — `recv()` outside one is an error:

```nd
import "std:async" as async
let p = async.pipeline([fn(x) { return x + 1i }, fn(x) { return x * 10i }])
spawn(coroutine(fn() {
    let v = recv(p.output)
    while (v != nil) {
        print("out: \(v)")
        v = recv(p.output)
    }
}))
send(p.input, 1i)
send(p.input, 2i)
close(p.input)
run_loop()
```

```
out: 20
out: 30
```

Closing the input closes the output once the last item is through, so a consumer
loop terminates. Workers and stages may call `async.sleep()` — they suspend and
the others keep running, like any other coroutine.

> Both were entirely non-functional through v4.1.1: they spawned onto the
> module's own scheduler, which nothing ran, so work was silently dropped — no
> error, no output ([issue 339](https://github.com/Masterplanner25/Nodus/issues/339)).
> On 4.1.1 or earlier, build the pool inline instead so the coroutines share your
> scheduler.

**Note:** `channel()`, `send()`, `recv()`, `close()`, `spawn()`, and
`coroutine()` are **VM builtins**, not exports of `std:async`. Use them
directly without an import — `async.channel()` will fail with "Missing module
export: channel". This is intentional: these primitives are always available
regardless of whether `std:async` is imported.

`spawn`, `coroutine` and `channel` are **Mostly Stable** — they graduated at
v4.0.5, and `LANGUAGE_STABILITY_INDEX.md` is the classification of record. (This
paragraph said "experimental" until #718; the graduation had not reached it.)

#### `spawn` takes a function or a coroutine

```nd
spawn(fn() { print("hello") })            // wraps and spawns
run_loop()
```

```
hello
```

The two-step form is unchanged and still correct — reach for it when you want the
coroutine before it is scheduled:

```nd
let c = coroutine(fn() { print("hello") })
spawn(c)
run_loop()
```

Through **5.9.0**, the two-step form was the only spelling and `spawn(fn(){...})`
raised `spawn(coroutine) expects a coroutine`. This brings `spawn` into line with
`async.parallel`, which has always accepted either.

The function must take **zero arguments**, in both forms — a coroutine has no
caller to supply them.

#### What `spawn` gives you, and what it does not

**A worker pool, not structured concurrency.** A spawned coroutine has no parent
and no enclosing scope: nothing joins it, nothing cancels it when a sibling
fails, and it does not keep the program alive.

It does give you a **handle** — `spawn` returns the coroutine itself, so
`coroutine_status(t)` and `cancel(t)` work on the value it returns:

```nd
let t = spawn(fn() { print("worker") })
print(coroutine_status(t))
run_loop()
print(coroutine_status(t))
```

```
created
worker
finished
```

(This section read "no parent, no handle, no scope" until #718. The handle
arrived with #395/#157 — before it, `spawn` returned `nil`, which is why
libraries reached for a channel to get a result back out.)

```nd
spawn(coroutine(fn() { throw "first fails" }))
spawn(coroutine(fn() { print("sibling ran anyway") }))
let errs = run_loop()
print("errors: \(errs)")
```

```
sibling ran anyway
errors: ["first fails"]
```

(The failing coroutine's stack trace also goes to stderr.) Four things to take
from that:

- **A failure does not stop its siblings.** The scheduler records it and carries
  on.
- **The program carries on, but the run fails.** `run_loop()` returns the
  failures, which is how the program itself sees them. When the program ends,
  `nodus run` prints `Error: 1 spawned coroutine failed (reported above).` and
  exits `1`, even if the program read that list (through 6.1.0 it exited `0`,
  #1117). To handle a failure so it does not count, catch it inside the
  coroutine, or `wait(t)` on the task and catch it there. Embedded,
  `result["ok"]` stays `true` and the failure is in `spawned_errors`.
- **Nothing is joined or cancelled for you.** `spawn` returns the coroutine, and
  `wait(t)` and `cancel(t)` act on it — but only where the program calls them.
  A scope ending does not wait for what it spawned, and a sibling failing does
  not cancel anything.
- **A spawned coroutine outlives the scope that created it.** Nothing binds its
  lifetime to the function that spawned it.

If you want "first failure stops the rest", that lives in the workflow DSL, which
has declared failure semantics (`with { allow_failure: true }`) and dynamic
fan-out (`step … each`) — see
[workflows-and-tasks.md](workflows-and-tasks.md). The full model is
`docs/runtime/FAILURE_AND_DEGRADATION_MODEL.md §9`.
[#395](https://github.com/Masterplanner25/Nodus/issues/395) added the explicit
`wait` and `cancel`; scope-bound tasks are not tracked by any open issue.

### std:loop

```nd
import "std:loop" as loop
```

Timers a Nodus program drives itself (#182). Written entirely in Nodus over
two global builtins and `runtime.time_ms()` — nothing in it calls into the host.

**The two builtins underneath**, usable without importing anything:

| Builtin | Signature | Description |
|---|---|---|
| `sleep_until` | `(deadline_ms)` | Suspend until the scheduler's clock reaches `deadline_ms`. The absolute counterpart to `sleep(ms)`. A deadline already past yields once rather than returning directly, so a loop that has fallen behind cannot starve its siblings. |
| `spawn_after` | `(ms, fn)` | Spawn `fn` as a coroutine, but not until `ms` have passed. Returns the coroutine. |

**The deadline is on the scheduler's clock — `runtime.time_ms()` — not epoch
time.** `clock()` is epoch *seconds*; the scheduler's clock is monotonic
*milliseconds since this process started*. Comparing across the two is not
approximate, it is meaningless (#778), so convert at the edge if a wall-clock
instant is what you have.

| Function | Description |
|----------|-------------|
| `now()` | The scheduler's clock, in milliseconds. The instant every other function here is relative to. |
| `deadline(ms)` | `now() + ms` — the instant `ms` from now, to hand to `at`. |
| `at(instant)` | Suspend until the clock reaches `instant`. Already past means yield once, not block forever. |
| `run_after(ms, body)` | Spawn `body` to run once, `ms` from now. Returns the coroutine. |
| `every(period_ms, count, body)` | Call `body(i)` `count` times on a fixed period. Returns `count`. |
| `until(instant, period_ms, body)` | Call `body(i)` on a fixed period until the clock reaches `instant`. Returns the number of iterations. |

**Why `every` rather than a loop around `sleep`.** A relative sleep adds
whatever happened before it to every period, so the loop drifts. Measured on a
virtual clock, five iterations of 30 ms of work:

```
sleep(30i); sleep(100i)   -> 650 ms total
every(100i, 5i, ...)      ->  500 ms total
```

`every` wakes at fixed instants, so a slow iteration is absorbed rather than
added. That is the only thing here you cannot write in one line with `sleep`.

**`run_after`, not `after`** — `after` is a reserved keyword (step
dependencies), so `loop.after(...)` does not parse. Contextual keywords such as
`each`, `over`, `when`, `state` and `until` *are* legal field names.

**There is deliberately no `tick()`.** #182 sketched one, on the picture of the
scheduler stepping Nodus timers forward. The `TimeSource` seam inverts that: the
scheduler's *waiting* is the replaceable part, so a program expresses timers over
it rather than driving it.

### std:tools

```nd
import "std:tools" as tools
```

The tools Nodus itself provides: `nodus_execute`, `nodus_check`, `nodus_ast`
and `nodus_dis` (run, check, parse and disassemble Nodus source). They are the
same tools `nodus serve` exposes. Nothing adds to this set. A tool that a
script or the host registers belongs to `std:tool`; use `tool.has` and
`tool.invoke` for it.

| Function | Description |
|----------|-------------|
| `execute(name, args)` | Call a named tool with the given args map. Returns a result map; check `r["ok"]` |
| `available()` | Takes **no arguments**; returns the list of tool names above |
| `has(name)` | `true` if `name` is one of the tools `available()` lists; `false` otherwise, including for a non-string |
| `describe(name)` | Returns the tool's description; `nil` for an unknown name |

`execute` on an unknown name does not raise: it returns a map with
`"ok": false` and an `"error"` map (`Unknown tool: <name>`). Through 6.1.0,
`has` checked the `std:tool` registry instead, so it could say yes to a name
`execute` called unknown, and no to `nodus_ast` (#1108).

### std:agent

```nd
import "std:agent" as agent
```

Adapter for registered runtime agent services.

| Function | Description |
|----------|-------------|
| `call(name, args)` | Call a named agent with the given args map |
| `call_async(name, args)` | Asynchronous form of `call` (added v4.1.0, #294) |
| `available()` | Takes **no arguments**; returns the list of registered agent names (`[]` under `nodus run`) |
| `describe(name)` | Returns the agent's description; `nil` for an unknown name |

---

## Quick reference: which module for what

| Need | Use |
|------|-----|
| Trim whitespace, split, join | `std:strings` |
| Transform or filter a list | `std:collections` |
| Parse / serialize JSON | `std:json` |
| Math operations | `std:math` |
| Read/write files | `std:fs` |
| Build file paths | `std:path` |
| Ephemeral key-value store | `std:memory` |
| Clamp or default a value | `std:utils` |
| Inspect functions or records | `std:runtime` |
| Check if a map key exists | builtin `has_key` (no import) |
| Append to a list | builtin `list_push` (no import) |

---

<!--
TESTED EXAMPLES (all code blocks with nd code verified):
1. type/str/len builtins — confirmed
2. print builtin — confirmed
3. has_key/keys/values — confirmed
4. list_push/list_pop — confirmed
5. clock timing pattern — structure confirmed (clock() returns number, confirmed)
6. std:strings full suite — confirmed (upper/lower/trim/split/contains/replace/join/repeat)
7. strings.is_blank — confirmed: true for "", false for "   " (checks len only)
   [NO LONGER TRUE: true for "   " too, see F7. Re-checked 2026-12-02.]
8. std:collections map/filter/reduce — confirmed
9. std:collections first/last/list_sum — confirmed
10. std:json parse — confirmed (returns map, bracket access)
11. std:json stringify — confirmed
12. std:json has_key guard pattern — confirmed
13. std:math abs/min/max/floor/ceil/sqrt — confirmed
14. std:fs write/exists/append/read/ensure_dir/listdir — confirmed
15. std:path dirname/basename/ext/stem/join — confirmed
16. std:memory put/get/has/delete/keys — confirmed
17. std:utils clamp — confirmed
18. std:utils coalesce — confirmed
19. std:utils coalesce-with-guard pattern — confirmed
20. std:runtime fn_name/fn_arity/fn_module — confirmed
21. std:runtime fields/has — confirmed
22. std:runtime typeof comparison table — confirmed (int vs float vs number)

BEHAVIORAL FINDINGS:
F7: strings.is_blank now checks whitespace-only strings via trim (fixed BUG-035).
F8: std:collections.has_key is now O(1) via map_has_key alias (fixed BUG-033).
F9: path.join now accepts a list of segments: path.join(["a","b","c"]) (fixed BUG-036).
F10: path.ext now returns extension with leading dot (".nd" not "nd") (fixed BUG-037).
F11: path.join uses OS separator (backslash on Windows).
F12: rt.typeof returned "int" for whole-number floats, "float" for fractional.
     Fixed after 6.1.0 (#1102): it now agrees with type(), "float" for every float.
F13: list_push mutates in place. col.push wraps list_push (same semantics).
F14: coalesce evaluates both args eagerly. Use utils.get(map, key, default) for
     safe map access with a default (fixed BUG-034: get() added to std:utils).
F15: std:utils is not documented in LANGUAGE_SPEC.md.
-->

---

## 12. v4.0 Standard Library (New in 4.0.0)

The following modules were added in nodus-lang 4.0.0 and are not covered in the
sections above. For all modules, import with `import "std:<name>" as <alias>`.

> **Note:** Sections 1–11 were originally written for v3.0 and revised for v4.x;
> this section documents the 4.0 additions. Coverage here is API shapes and
> non-obvious behaviors rather than exhaustive signatures — see
> [ai-primitives.md](ai-primitives.md) for the AI-native modules and `llms.txt`
> for the machine-readable index.

---

### std:http

HTTP client (sync and async). Returns `http_response` records on success,
`error` records on failure — never throws.

```nd
import "std:http" as http

let resp = http.get("https://example.com/api/data")
if (type(resp) == "error") {
    print(resp.message)
} else {
    print(resp.status)      // integer status code
    print(resp.body)        // response body as string
}
```

Key functions: `http.get(url)`, `http.post(url)`, `http.put(url)`,
`http.delete(url)`, `http.patch(url)`, `http.head(url)`, `http.options(url)`,
`http.request(method, url)`. Each accepts an optional options map as its last
argument: `{headers: {"Authorization": "Bearer tok"}, timeout_ms: 5000}`.
**The request body goes in that map too**, under one of `json`, `text`,
`form`, `bytes` or `multipart`: `http.post(url, {"json": {"a": 1}})`. A bare
string in second place is not a body; it returns an error record, `http options
must be a map`.

Each also has an `_async` form (`get_async`, `post_async`, ...), plus
`stream` and `sse` for streaming responses.

---

### std:hash

Hashing (SHA-256, SHA-512, BLAKE2b, SHA-1, MD5), HMAC, constant-time comparison.
**Important:** `hash.sha256(data)` returns a **hash record**, not a hex string.
Call `.to_hex()` on the result:

```nd
import "std:hash" as hash

let digest = hash.sha256("hello world")
// digest is a hash record — NOT a plain string
print(digest.to_hex())          // lowercase hex
print(digest.to_hex_upper())    // uppercase hex
print(digest.to_base64())       // base64
print(digest.algorithm)         // "sha256"
print(digest.length)            // 32  (bytes)
```

Other functions: `hash.sha512(data)`, `hash.blake2b(data)`, `hash.sha1(data)`,
`hash.md5(data)`, `hash.hmac_sha256(key, message)`, `hash.compare(a, b)`.
Each algorithm also has a `_builder` form (incremental hashing) and a `_file`
form (`hash.sha256_file(path)`), and there are `hmac_sha512`, `hmac_blake2b`,
`hmac_sha1` and `hmac_md5`.

---

### std:encoding

Base64, hex, and URL encoding.

```nd
import "std:encoding" as enc

let b64 = enc.base64_encode("hello world")   // "aGVsbG8gd29ybGQ="
let raw = enc.base64_decode(b64)             // "hello world"
let hex = enc.hex_encode("AB")               // "4142"
let url = enc.url_encode("hello world")      // "hello%20world"
```

Also: `base64_url_encode` / `base64_url_decode`, `hex_encode_upper`,
`hex_decode` (returns a `bytes` value, not a string), `url_decode`, and `url_encode_form(map)` /
`url_decode_form(s)`, which is the form that writes a space as `+`:
`enc.url_encode_form({"q": "hello world"})` is `"q=hello+world"`.

---

### std:secrets

Cryptographically secure random values.

```nd
import "std:secrets" as secrets

let tok = secrets.token_hex(16)      // 32-char hex string (16 random bytes)
let b64 = secrets.token_base64(16)   // standard base64, with padding
let n   = secrets.randbelow(100)     // secure random int [0, 100)
```

For a URL-safe token use `secrets.token_urlsafe(16)`. Also:
`random_int(lo, hi)`, `random_bytes(n)`, `token_alphanumeric(n)`, `uuid_v4()`,
`uuid_v7()`.

---

### std:subprocess

Process execution. No shell by default; opt in with `shell`.

```nd
import "std:subprocess" as sp

let result = sp.run(["echo", "hello"])
print(result.stdout)      // "hello\n"
print(result.exit_code)   // 0

// With shell (opt-in):
let r2 = sp.shell("echo hello && echo world")
print(r2.stdout)
```

Returns a `subprocess_result` record with `stdout`, `stderr`, `exit_code`. Errors
(process not found, permission denied) return an error record of kind
`subprocess_error` instead of throwing.

Also: `run_async`, `shell_async`, `spawn`, `spawn_shell`, and `shell_quote(s)`.

---

### std:env

Environment variables.

```nd
import "std:env" as env

let home = env.get("HOME")           // nil if not set
let path = env.get_or("PATH", "")    // default if not set
env.set("MY_VAR", "value")
env.delete("MY_VAR")
let all = env.list()                 // map of all env vars
```

Also: `env.has(name)`, `env.list_keys()`, and `env.unset(name)`, which is the
same function as `env.delete`. Under an embedded `NodusRuntime` these are
denied unless the host grants `allow_env`.

---

### std:time

Datetime, durations, and timezones.

```nd
import "std:time" as time

let now = time.now()                  // datetime record
print(now.year)
print(now.month)
print(now.day)
print(now.hour)
print(now.epoch_ms)                   // Unix timestamp in ms (integer)

let dt = time.parse("2026-01-15", "yyyy-MM-dd")
let diff = time.diff(dt, now)         // duration record: total_ms, total_seconds, ...
```

Also exported: `now_in`, `from_epoch_ms`, `at`, `from_iso8601`,
`from_http_date`, the duration builders `ms`, `seconds`, `minutes`, `hours`,
`days`, `weeks`, plus `duration_between`, `add`, `subtract`, `add_days`,
`add_months`, `add_years`, `start_of_day`, `end_of_day`, `start_of_week`,
`start_of_month`, `start_of_year`, `to_zone`, `to_utc`, `format`,
`to_iso8601`, `to_http_date`, `to_epoch_ms`.

---

### std:tool

Dynamic tool registry. AI/MCP adapter pattern. **Tool names must use dotted
namespacing** — `"myapp.tool_name"`, not `"tool_name"` — or `register` returns
an error record.

```nd
import "std:tool" as tool

let reg = tool.register({
    name: "myapp.greet",
    description: "Greet someone",
    handler: fn(args) { return "Hello " + args.name }
})
if (type(reg) == "error") {
    print(reg.message)    // e.g., "tool name must use dotted namespacing"
}

print(tool.has("myapp.greet"))          // true
let result = tool.invoke("myapp.greet", {name: "World"})
print(result)                           // "Hello World"
let all = tool.list_tools({})           // list of tool records
```

Also: `unregister(name)`, `lookup(name)`, and three aliases — `call` and
`execute` are `invoke`, `available(name)` is `has`.

---

### std:test

Test framework. Test files must end in `_test.nd`. Run with `nodus test <path>`.

```nd
import "std:test" as test

test.suite("my feature", fn() {
    test.case("basic addition", fn() {
        test.assert_eq(1 + 1, 2)
    })
    test.case("string interpolation", fn() {
        let x = 42i
        test.assert_eq("\(x)", "42")
    })
})
```

11 assertions: `assert`, `assert_eq`, `assert_neq`, `assert_err`, `assert_ok`,
`assert_kind`, `assert_throws`, `assert_close`, `assert_contains`,
`assert_has_key`, `assert_in_range`.

Also: `case_async`, `skip`, `before_all`, `after_all`, `before_each`,
`after_each`, `fixture`, `cleanup`, `parameterize`, and the clock helpers
`advance_clock` and `flush_async`.

CLI: `nodus test [path] [--filter pattern] [--coverage] [--bail]`.


---

### std:bool

Boolean helpers for strict equality comparisons.

```nd
import "std:bool" as b

// In v4.0, 0i == false is false (equality coercion narrowed).
// Use bool.equal() for explicit bool checks:
let is_true = b.equal(some_value, true)
let is_false = b.equal(some_value, false)
```

Also available as the top-level `bool_equal(value, bool_value)` builtin.

---

### Python-side: NodusRuntime.tool_registry

When embedding Nodus in Python, register tools via `runtime.tool_registry`:

```python
from nodus import NodusRuntime

runtime = NodusRuntime()
runtime.tool_registry.register({
    "name": "myapp.greet",          # dotted namespace required
    "description": "Greet someone",
    "handler": lambda args: f"Hello, {args.get('name', 'world')}!",
})
```

`tool_registry` methods: `register({...})`, `unregister(name)`, `invoke(name, args)`,
`lookup(name)`, `list_tools(filter?)`, `has(name)`.

A guest sees a host tool in `std:tool` unless the runtime withholds the `tool`
group: under `NodusRuntime(extensions=[])` (or any list without `"tool"`),
`tool.list_tools` omits it, `tool.has` is `false`, `tool.lookup` and
`tool.unregister` report it not registered, and `tool.invoke` is refused. A
record the guest receives never includes the `handler`.

<!--
RE-VERIFIED 2026-08-05 against nodus-lang 4.1.1 — every nd block executed and
its documented output diffed against actual: 44 run, 21 output-verified, 0
mismatches after the fixes below.

F-LEN (FIXED): `len()` documented as returning a float, with 3.0/5.0 output.
  Returns an int since v4.0. Table row and prose corrected.
F-FLOOR (FIXED): math.floor/math.ceil documented as returning
  "integer-valued float" with 3.0/4.0 output. Both return int. math.sqrt/abs/min
  do return floats — verified individually rather than assumed.
F-KEYS (FIXED): mem.keys() documented as returning insertion order
  (["score", "name"]). It returns keys SORTED alphabetically.
F-FNMOD (FIXED): rt.fn_module() documented as returning nil for a function in
  the entry script. It returns that script's ABSOLUTE PATH. Example now prints
  type() since the value is machine-specific.

ADDED 2026-08-30 against 5.7.1 (dev source) — "What `spawn` gives you, and what
it does not", run verbatim; stdout matches the documented block exactly, and the
failing coroutine's stack trace goes to stderr.

F-SPAWN-EXIT: through 6.1.0 a script whose spawned coroutines ALL failed still
  exited 0. That was recorded as the worker-pool model (issue 395,
  docs/design/v5/04-cancellation.md); the maintainer reversed it on 2026-12-02
  (#1117): `nodus run` now exits 1 on an unjoined coroutine failure. An embedded
  result["ok"] is still true, with the failure in spawned_errors.

F-WORKERPOOL (FIXED elsewhere): LANGUAGE_SPEC.md said worker_pool and pipeline
  were "currently non-functional" citing #339, three releases after that was
  fixed; this file already had it in the past tense. Both verified working by
  running them; the spec was corrected, not this file.
-->

<!--
RE-VERIFIED 2026-12-02 against 6.1.0 (main, dev source, Windows). Every nd block
run under `nodus run`; all 25 blocks with a shown output matched verbatim.
Every module's top-level names compared with src/nodus/stdlib/*.nd; missing
ones added (strings, collections, math, fs, path, memory, runtime, tools,
agent; a one-line "Also" list for the §12 modules).

F-CLOCK (FIXED): clock() was documented as epoch MILLISECONDS. It returns epoch
  SECONDS as a float (printed 1796243759.44). §10 already said so; §1 disagreed.
F-COLHAS (FIXED): std:collections.has_key was described in two places as an O(n)
  scan. It calls map_has_key, the same builtin as has_key (F8 says so).
F-MATHKIND (FIXED): prose said floor/ceil return floats 3.0/4.0, contradicting
  the table and the output above it. Also: abs/min/max return an int for an int.
F-ROUND: math.round(2.5) is 2 and round(3.5) is 4 (round half to even), as int.
F-FSROOT (FIXED): the fs error example read "/missing/file.txt". Under
  `nodus run` that is a sandbox error (path escapes the project root) and the
  script stops, so it never showed io_error. Example now uses a relative path.
F-FSDIR: fs.ensure_dir returns the path, not nil (docstring says so too).
F-MEMRET (FIXED): mem.put returns the value; mem.delete returns a bool.
F-TOOLS (FIXED): std:tools/std:agent `available` take no arguments and return a
  list of names, not a bool. tools.execute on an unknown name returns a result
  map with ok=false; it does not raise.
F-HTTP (FIXED): http.post/put/patch were documented as (url, body). The second
  argument is the options map; the body is a key in it (json/text/form/...).
F-URLENC (FIXED): url_encode("hello world") is "hello%20world", not "hello+world".
F-B64 (FIXED): secrets.token_base64 is standard base64 with padding, not base64url.
F-SHELL (FIXED): the subprocess opt-in is `shell`, not `shell_run`.
F-STACKFRAME (FIXED): rt.stack_frame returns a record, not a map.
F-MODFIELDS: rt.module_fields order differed between runs (a set, ordered by
  the hash seed). Fixed in #1115: exports are built sorted.
F-STAB (FIXED): §11 implied only async/loop/tools/agent are Experimental; the
  stability index also lists memory, utils, runtime and all §12 modules.
-->
