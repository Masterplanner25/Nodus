# Types and Values

Nodus has a small, fixed set of value types. Understanding them — especially
the record/map distinction and the two numeric kinds — prevents most early
confusion. This file covers everything.

If you haven't installed Nodus yet, start with
[getting-started.md](getting-started.md).

---

## 1. Why Types Matter in Nodus

**Values are dynamically typed, and that is where most type errors surface** —
at runtime, when execution reaches the line. Knowing which type you are working
with, and what operations it supports, is the single most effective way to avoid
runtime surprises, and most of this page is about that.

But `nodus check` is **not** syntax-only, and an earlier version of this page
said it was. **Where you write annotations, it checks them** (§9.1). Annotations
are optional and static-only: they do not change what runs.

---

## 2. Type Overview

| Type | Literal syntax | Common source | Key operations |
|------|---------------|---------------|----------------|
| `nil` | `nil` | Default, absent values | `== nil`, truthiness check |
| `bool` | `true`, `false` | Comparisons, logical ops | `&&`, `\|\|`, `!` |
| `float` | `42`, `3.14`, `1e3` | Arithmetic, literals | `+ - * / %`, comparisons |
| `int` | `42i`, `0i` | Integer literals, `math.parse_int` | `+ - * %`, comparisons; int/int division yields `int` |
| `string` | `"hello"` | Literals, `str(x)` | `+` (concat), std:strings |
| `list` | `[1, 2, 3]` | Literals, push/pop | `[i]`, `len()`, for-in |
| `map` | `{ "k": v }` | Literals, `json.parse()` | `["k"]`, `has_key()`, `keys()`, `values()` |
| `record` | `record { k: v }` or `{ k: v }` | `record` keyword or bare-key literal | `.field`, `.method()` |
| `function` | `fn(x) { ... }` | `fn` keyword | `f(args)` |

Use `type(x)` to inspect any value at runtime:

```nd
print(type(nil))
print(type(true))
print(type(42))
print(type(42i))
print(type("hello"))
print(type([1, 2, 3]))
print(type({ "a": 1 }))
print(type(record { a: 1 }))
print(type(fn(x) { return x }))
```

Output:

```
nil
bool
float
int
string
list
map
record
function
```

A record built by the standard library can report its own kind instead of
`record`: `type()` of a `std:time` value is `"datetime"` or `"duration"`.

---

## 3. Numbers: float by default, integer opt-in

Nodus has two numeric kinds.

**`float`** — the default. Every numeric literal without an `i` suffix
is a 64-bit float (IEEE 754 double). `type()` returns `"float"`.

**`int`** — arbitrary-precision integer. Write the `i` suffix on any integer
literal: `42i`, `0i`, `-7i`. `type()` returns `"int"`.

```nd
print(type(42))    // "float"
print(type(42i))   // "int"
print(42)          // 42.0
print(42i)         // 42
```

Output:

```
float
int
42.0
42
```

### Float arithmetic

```nd
print(10 / 2)
print(7 / 2)
print(3 + 4)
print(len([1, 2, 3]))
```

Output:

```
5.0
3.5
7.0
3
```

`10 / 2` is `5.0`, not `5`. `len()` is the exception: it returns an `int`
(`3`). A count you build yourself from float literals (`let count = 0`, then
`count = count + 1`) is a float, so `"Total: " + str(count)` gives
`"Total: 3.0"`. Use `math.to_int` or integer literals when you need exact
integer output.

### Integer arithmetic

```nd
print(1i + 1i)    // int + int → int
print(5i - 3i)    // int - int → int
print(3i * 4i)    // int * int → int
print(7i % 3i)    // int % int → int
print(4i / 2i)    // int / int → int (integer floor division)
print(1i + 1.0)   // int + float → float (promotes to float)
```

Output:

```
2
2
12
1
2
2.0
```

Integer `/` returns an `int` when both operands are `int` (floor division, so
`-7i / 2i` is `-4`). For truncation toward zero instead of floor, use
`math.idiv` (`math.idiv(-7i, 2i)` is `-3`). If either operand is a float, `/`
returns a float: `1i / 2` is `0.5`.

### Large integers stay exact

```nd
print(9007199254740993i)           // exact — would lose precision as float
print(9007199254740992i + 1i)      // still exact
```

Output:

```
9007199254740993
9007199254740993
```

Floats cannot represent integers beyond 2^53 (9,007,199,254,740,992) exactly:

```nd
print(9007199254740993)   // float — loses precision
```

Output:

```
9007199254740992.0
```

### Boolean coercion for integers

`0i` is falsy; any non-zero integer is truthy.

```nd
if (0i) { print("truthy") } else { print("falsy") }
if (1i) { print("truthy") } else { print("falsy") }
```

Output:

```
falsy
truthy
```

### Integer functions in std:math

| Function | Signature | Returns | Description |
|----------|-----------|---------|-------------|
| `math.parse_int(s)` | `(string)` | `int` or error | Parse a decimal string as an integer |
| `math.to_int(n)` | `(number)` | `int` | Truncate a float to integer (toward zero) |
| `math.to_float(n)` | `(int)` | `number` | Convert an integer to float |
| `math.is_int(x)` | `(any)` | `bool` | `true` if `x` is an `int` value |
| `math.idiv(a, b)` | `(int, int)` | `int` or error | Integer division, truncating toward zero |

```nd
import "std:math" as math

print(math.to_int(3.7))      // 3   (truncates toward zero)
print(math.to_int(-3.7))     // -3
print(math.to_float(5i))     // 5.0
print(math.is_int(3i))       // true
print(math.is_int(3.0))      // false
print(math.idiv(7i, 2i))     // 3   (truncates toward zero)
print(math.parse_int("42"))  // 42
print(math.parse_int("-5"))  // -5
```

Output:

```
3
-3
5.0
true
false
3
42
-5
```

`math.parse_int` returns an error record when the string is not a valid integer:

```nd
import "std:math" as math

let r = math.parse_int("not_a_number")
print(r.kind)
print(r.message)
```

Output:

```
parse_error
not an integer: "not_a_number"
```

### Comparison across int and float

`1i == 1` is `true`. Integers and floats coerce for comparison:

```nd
print(1i == 1)     // true
print(1i == 1.0)   // true
print(2i > 1)      // true
```

Output:

```
true
true
true
```

---

## 4. Strings

String literals use double quotes. Escape sequences:

| Escape | Meaning |
|--------|---------|
| `\\` | Backslash |
| `\"` | Double quote |
| `\n` | Newline |
| `\t` | Tab |
| `\r` | Carriage return |
| `\0` | Null byte |
| `\xHH` | Hex byte (e.g. `\x41` → `A`) |
| `\uXXXX` | Unicode code point (e.g. `\u03B1` → `α`) |

Concatenation with `+`:

```nd
let first = "Hello"
let last = "Nodus"
print(first + ", " + last + "!")
```

Output:

```
Hello, Nodus!
```

### std:strings highlights

```nd
import "std:strings" as strings

print(strings.trim("  hello  "))
print(strings.upper("nodus"))
print(strings.lower("HELLO"))
print(strings.contains("hello world", "world"))
print(strings.replace("foo bar foo", "foo", "baz"))
print(strings.split("a,b,c", ","))
print(strings.join(["x", "y", "z"], "-"))
print(strings.repeat("ab", 3))
```

Output:

```
hello
NODUS
hello
true
baz bar baz
["a", "b", "c"]
x-y-z
ababab
```

For the complete stdlib reference, see
[standard-library.md](standard-library.md).

---

## 5. Lists

```nd
let nums = [10, 20, 30, 40]
print(len(nums))
print(nums[0])
print(nums[3])

for n in nums {
    print(n)
}
```

Output:

```
4
10.0
40.0
10.0
20.0
30.0
40.0
```

Lists are zero-indexed. `len()` returns an `int`. Accessing an index out of
range raises an index error at runtime (`List index out of range: 5`).

The `std:collections` module provides `map`, `filter`, `reduce`, `push`,
and `pop`:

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

---

## 6. Records vs Maps — The Distinction

This is the most important section in this file.

Records and maps both hold key-value data, but they work differently and
you cannot mix up their access patterns. The error messages when you do
are intentional:

- Use dot-access on a map → `Field access is only supported on records`
- Use bracket-access on a record → `Indexing is only supported on lists, maps, and strings`

### When you get a record

Use the `record` keyword, or a **bare-identifier key literal** `{ key: value }`:

```nd
let user = record { name: "Alice", age: 30 }
print(type(user))
print(user.name)
print(user.age)
```

Output:

```
record
Alice
30.0
```

```nd
// v3.0: { key: value } with bare identifiers is a record literal
let cfg = { host: "localhost", port: 8080 }
print(type(cfg))
print(cfg.host)
```

Output:

```
record
localhost
```

Records support dot-access only. You can assign fields: `user.age = 31`.
You can define methods: `record { greet: fn(self) { return "Hi, " + self.name } }`.

### When you get a map

Use the `{ "key": value }` literal syntax with **quoted string keys**, or
call `json.parse()`:

```nd
let config = { "host": "localhost", "port": 8080 }
print(type(config))
print(config["host"])
print(config["port"])
print(has_key(config, "host"))
print(has_key(config, "timeout"))
print(keys(config))
print(values(config))
```

Output:

```
map
localhost
8080.0
true
false
["host", "port"]
["localhost", 8080.0]
```

Maps support bracket-access only. `has_key`, `keys`, and `values` work on
maps, not records.

> **v3.0 map literal disambiguation:** `{ "key": value }` with quoted string
> keys creates a map. `{ key: value }` with a bare identifier creates a
> **record**. To use a variable's value as a map key, wrap it in parens:
> `{ (mykey): value }`. Mixing quoted and bare keys in one literal is an error.

### Side-by-side comparison

Same conceptual data, one as record, one as map:

```nd
// Record: structured, known shape, dot-access
let person_rec = record { name: "Bob", age: 25 }
print(person_rec.name)
// person_rec["name"]  ← Type error: Indexing is only supported on lists, maps, and strings

// Map: dynamic, discovered shape, bracket-access
let person_map = { "name": "Bob", "age": 25 }
print(person_map["name"])
print(has_key(person_map, "email"))
// person_map.name  ← Type error: Field access is only supported on records
```

Output:

```
Bob
Bob
false
```

### Equality: records compare by value, like maps

```nd-expect=output
let a = record { x: 1i }
let b = record { x: 1i }
print(a == b)          // two records with identical fields
print(a == record { x: 2i })

let m1 = { "x": 1i }
let m2 = { "x": 1i }
print(m1 == m2)        // two maps with identical entries

print({ "r": a } == { "r": b })
```

Output:

```
true
false
true
true
```

**`==` on a record asks "do these hold the same data"**, the way it does for
maps, lists, numbers, strings and booleans, at any depth. Two records are equal
when their kind and their fields are, so a map or list holding records compares
equal when the records do. Changed in 6.0.0
([#545](https://github.com/Masterplanner25/Nodus/issues/545)); through 5.x,
records compared by identity, and two distinct records with equal fields were
not equal.

Three details:

- **`datetime` and `duration` compare by meaning.** A `datetime` compares by
  instant, ignoring its zone, so the same moment in two zones is equal. A
  `duration` compares by length.
- **A function-valued field compares by identity**, like functions everywhere
  else. A record whose methods are built for each instance is equal only to
  itself.
- **A record never equals a map**, even one with the same entries.

Equality is not copying: assignment still binds a reference (next section).
Records can be deduplicated now, so `state seen = [] with { merge: "union" }`
accepts a list of records. A record in a state cell still cannot be persisted,
so such a cell also needs `durable: false` (see
[workflows-and-tasks.md §4.0](workflows-and-tasks.md)).

### Assignment binds a reference — it does not copy

Lists, maps and records are **reference values**. `let b = a` gives you a second
name for one container, not a second container, so a change through either name
is visible through both:

```nd-expect=output
let a = [1i, 2i, 3i]
let b = a
b[0] = 999i
print(a[0])

let m1 = { "x": 1i }
let m2 = m1
m2["x"] = 999i
print(m1["x"])

let p = record { x: 1i }
let q = p
q.x = 999i
print(p.x)
```

Output:

```
999
999
999
```

All three container kinds behave the same way, at any depth, and the rule does
not change inside a function, a coroutine or a workflow step body.

**The two places it usually bites** are a container handed to a function, and a
container reached through another one:

```nd-expect=output
fn add_one(items) {
    list_push(items, 99i)
}

let xs = [1i]
add_one(xs)
print(len(xs))

let outer = { "inner": [1i, 2i] }
let ref = outer["inner"]
ref[0] = 88i
print(outer["inner"][0])
```

Output:

```
2
88
```

Neither is a copy. `add_one` appended to the caller's list, and `ref` is the same
list `outer` holds — not a piece of it that was extracted.

Note that `list_push` mutates in place and returns the same list, so
`xs = list_push(xs, v)` and a bare `list_push(xs, v)` do the same thing. The
first spelling reads like a functional API and is not one.

**Equality is a different question from binding, and the two answers differ.**
Maps, lists and records compare *structurally* while binding by reference
(records since 6.0.0; see the previous section). Structural equality does not
make a container a value: two records with equal fields are `==`, and two names
for one record still share every mutation.

#### Copying a container

`copy(value)` returns a deep copy of a list, map or record. No import — it is a
global, like `len` and `keys`:

```nd-expect=output
let original = { "inner": [1i, 2i] }
let snapshot = copy(original)
snapshot["inner"][0] = 999i
print(original["inner"][0])
print(snapshot["inner"][0])
```

Output:

```
1
999
```

**Deep, not shallow** — the nested list is copied too, which is the whole point:
a shallow copy of that map would still share `inner`, and that is exactly the
case you were trying to protect against.

**Shared structure is preserved rather than expanded.** Two fields pointing at
one list still point at one list in the copy, and a container that refers to
itself is copied without hanging.

**A value holding a live handle is refused**, and the error names where it is:

```nd-no-run
let r = record { name: "job", handler: fn(x) { return x } }
copy(r)
// Type error: copy(x) cannot copy the value at handler (function);
// a function, method, channel, coroutine or task has no meaningful copy
```

That is the same line the language already draws for a `state` cell, which
refuses a closure or a channel for the same reason. A function has no meaningful
copy, and returning one that shared the original would be a copy in name only.

If you want the shallow behaviour instead, both are still buildable by hand:

```nd-expect=output
import "std:collections" as col

let original = [1i, 2i, 3i]
let snapshot = col.map(original, fn(x) { return x })
snapshot[0] = 999i
print(original[0])
print(snapshot[0])

let m = { "x": 1i, "y": 2i }
let m_copy = {}
for k in keys(m) { m_copy[k] = m[k] }
m_copy["x"] = 999i
print(m["x"])
```

Output:

```
1
999
1
```

Both are shallow: a nested container inside the copy is still shared with the
original.

Note that a record still cannot be *rebuilt* generically — `keys()` accepts a
map and refuses a record, so its fields cannot be enumerated — which is why
`copy` is a builtin rather than something you could write in Nodus.

> **One exception: a workflow `state` cell owns its value**
> ([#822](https://github.com/Masterplanner25/Nodus/issues/822)). Writing a
> container into a cell stores a copy, and reading one hands back a copy, so a
> step cannot change a cell by mutating something it read or something it
> assigned from. `cell[i] = v` inside a step still writes the cell — that is a
> write, and it is recorded as one, so a concurrent write to the same cell is
> reported like any other. The cell is the boundary between steps; everywhere
> else the rule above holds.

### json.parse always returns a map

```nd
import "std:json" as json

let raw = "{\"name\": \"shawn\", \"count\": 5}"
let data = json.parse(raw)
print(type(data))
print(data["name"])
print(data["count"])
print(has_key(data, "count"))
print(has_key(data, "missing"))
print(keys(data))
```

Output:

```
map
shawn
5.0
true
false
["name", "count"]
```

### Migration note (v2.0.0 → v2.1.0)

In v2.0.0, `json.parse` returned a `record`. Code like `data.name` worked.
In v2.1.0+, `json.parse` returns a `map`. Any code using dot-access on parsed
JSON **will break** with `Field access is only supported on records`. Replace
`data.name` with `data["name"]`.

### Why two types?

Records are for structured, statically-known shapes — the keys are part of
the program's design. Maps are for dynamic, discovered shapes — the keys come
from external data like JSON, user input, or runtime computation.

Both coexist in the same program. A parsed JSON response is a map; the
application config object you define is likely a record. Use whichever fits
the data's origin.

---

## 7. nil and Falsy

`nil` is the absence of a value.

The following values are **falsy** in boolean context:

- `nil`
- `false`
- `0` (the float zero)
- `0i` (the integer zero)
- `""` (empty string)
- `[]` (empty list)
- `{}` (empty map)

Everything else is truthy: non-zero numbers, non-zero integers, non-empty
strings (including `"0"`), non-empty lists, non-empty maps, records (even
`record {}`), and functions.

```nd
let nothing = nil
if (nothing) {
    print("truthy")
} else {
    print("nil is falsy")
}

if (0) {
    print("truthy")
} else {
    print("0 is falsy")
}

if (0i) {
    print("truthy")
} else {
    print("0i is falsy")
}

if ([]) {
    print("truthy")
} else {
    print("empty list is falsy")
}
```

Output:

```
nil is falsy
0 is falsy
0i is falsy
empty list is falsy
```

### Numeric-boolean comparison (v4.0: no cross-family coercion)

In v4.0, comparisons between numbers and booleans always return `false`.
Cross-family coercion was removed as a breaking change from v3.x:

```nd
print(0 == false)
print(1 == true)
print(0i == false)
```

Output:

```
false
false
false
```

Use explicit type checks (`type(x) == "bool"`) or the `std:bool` helpers when
you need to distinguish numeric zero from boolean false.

---

## 8. Functions Are Values

Functions are first-class values. You can store them in variables, pass them
as arguments, and return them from other functions.

```nd
import "std:collections" as col

fn double(x) { return x * 2 }
fn is_even(x) { return x % 2 == 0 }

let nums = [1, 2, 3, 4, 5]
print(col.map(nums, double))
print(col.filter(nums, is_even))
print(col.reduce(nums, fn(acc, x) { return acc + x }, 0))

// Anonymous function stored in a variable
let square = fn(x) { return x * x }
print(square(7))
```

Output:

```
[2.0, 4.0, 6.0, 8.0, 10.0]
[2.0, 4.0]
15.0
49.0
```

The `fn(args) { body }` form creates an anonymous function. It can be
used inline as an argument or stored in a `let` binding.

---

## 9. Type Errors at Runtime

Without annotations (§9.1), nothing checks types before the program runs. A
type mismatch surfaces as a runtime error when the offending line executes.

```nd
let x = "hello"
let y = x + 42
```

Output:

```
Type error at script.nd:2:13: Cannot add string and float
Stack trace:
  at <main> (script.nd:2:13)
```

Accessing a missing map key:

```nd
let m = { "a": 1 }
print(m["missing"])
```

Output:

```
Key error at script.nd:2:9: Missing map key: "missing"
Stack trace:
  at <main> (script.nd:2:9)
```

Use `has_key(m, key)` before accessing a map key that might not exist:

```nd
let m = { "a": 1 }
if (has_key(m, "b")) {
    print(m["b"])
} else {
    print("key not present")
}
```

Output:

```
key not present
```

For patterns around catching and recovering from type errors, see
[error-handling.md](error-handling.md).

---

## 9.1 Type annotations and what `nodus check` does catch

Parameters, return types and `let` bindings take an optional annotation, and
**`nodus check` validates them** — both inside the function body and at every
call site.

```nd
fn greet(name: string, times: int) -> string {
    return name
}

fn main() {
    print(greet(42i, "not-an-int"))
}
```

```
$ nodus check greet.nd
Type error at greet.nd:6:17: expected string but got int
```

Annotations are **static-only**. They do not change what runs, they are not
enforced at runtime, and they are optional — an unannotated parameter is `any`
and is not checked:

```nd
fn greet(name) {
    return name
}

fn main() {
    print(greet(42i))
}
```

```
$ nodus check unannotated.nd
unannotated.nd: OK
```

### The type names

| Name | Matches |
|---|---|
| `any` | anything; the default when no annotation is given |
| `int` | integers (`42i`) |
| `float` | floats (`42.0`) — an `int` is accepted where a `float` is expected |
| `string` | strings |
| `bool` | `true` / `false` |
| `list` | lists |
| `map` | maps |
| `record` | records |
| `function` | functions |
| `nil` | `nil` |

**`map` and `record` are interchangeable to the checker today.** It infers
`record` for both map and record literals, so it cannot tell them apart; write
whichever you mean and the annotation still documents intent. The runtime
distinction between them is real and is §6 of this page.

### An unknown type name is a syntax error

A name that is not in the table above is refused where it is written. It used
to be ignored in silence, so one transposed letter disabled checking on a
parameter and nothing said so (#609). 5.6.0 through 5.21.0 warned; since 6.0.0
`nodus run`, `nodus check` and your editor all report it as a syntax error at
the annotation, naming the near miss (path shortened):

```
$ nodus check typo.nd
Syntax error at typo.nd:2:16: Unknown type name 'strng' -- did you mean 'string'? Known types: any, bool, float, function, int, list, map, nil, record, string.
```

---

## 10. What's Next

- **[working-with-maps.md](working-with-maps.md)** — deeper map patterns:
  accumulation, dynamic keys, building maps at runtime.
- **[working-with-json.md](working-with-json.md)** — json.parse, stringify,
  handling optional fields with has_key, `json.parse_int` for large integers.
- **[error-handling.md](error-handling.md)** — try/catch/finally, all err.kind
  values, throw patterns, stdlib error locations.
- **[standard-library.md](standard-library.md)** — complete function reference.
- **[LANGUAGE_SPEC.md](../language/LANGUAGE_SPEC.md)** — formal definitions
  for every type, operator, and builtin.

---

<!--
TESTED EXAMPLES (v3.0 — all code blocks verified)
1. type() on all types including int → confirmed
2. float arithmetic: 10/2=5.0, 7/2=3.5 — confirmed
3. integer arithmetic: 1i+1i=2, 4i/2i=2.0, 1i+1.0=2.0 — confirmed
4. large int precision — confirmed
5. int boolean coercion — confirmed
6. math.parse_int, to_int, to_float, is_int, idiv — confirmed
7. int == float coercion — confirmed
8. string concat confirmed
9. std:strings confirmed
10. list confirmed
11. std:collections confirmed
12. record literal with bare identifiers (v3.0) — confirmed
13. map literal with quoted keys — confirmed
14. json.parse returns map — confirmed
15. nil/falsy including 0i — confirmed
16. 0==false, 1==true, 0i==false — confirmed
17. functions as values — confirmed
18. type error runtime — confirmed
19. key error runtime — confirmed
20. has_key guard pattern — confirmed
-->

<!--
RE-VERIFIED 2026-08-05 against nodus-lang 4.1.1 — every nd block executed and
its documented output diffed against actual: 23 run, 23 output-verified, 0
mismatches after the fix below.

F-LEN (FIXED): two output blocks showed `len()` returning a float (3.0, 4.0).
  `len()` has returned an int since v4.0 — actual output is 3 and 4. These were
  v3-era outputs that survived the v4 rewrite.
-->

<!--
RE-VERIFIED 2026-12-02 against 6.1.0 (main). Every nd block run with
`nodus run` from a scratch dir; the three `nodus check` outputs re-run. In the
v3.0 list above, item 3's "4i/2i=2.0" is no longer true: it prints 2.

F1: Prose still said len() returns a float in two places (F-LEN fixed only the
    output blocks). Fixed.
F2: Adding a string and a float now says "Cannot add string and float", not
    "... and number".
F3: Bracket access on a record says "Indexing is only supported on lists, maps,
    and strings" (strings are indexable).
F4: `{}` (empty map) is falsy, like `[]` and `""`. `record {}` and "0" are truthy.
F5: int `/` floors: -7i / 2i is -4; math.idiv(-7i, 2i) is -3. 1i / 2 is 0.5.
F6: A record in a `state` cell with merge: "union" is deduplicated, but the run
    aborts at persist time unless the cell is also `durable: false`
    ("state cell 'seen' holds a Record, which the workflow store cannot
    serialize").
F7: type() of a std:time value is "datetime" / "duration", not "record".
    Datetimes in two zones at the same instant are ==; time.minutes(60) ==
    time.hours(1).
F8: The \uXXXX row had lost its backslash escape and read `α` -> `α`.
-->

