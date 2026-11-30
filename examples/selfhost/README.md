# A Nodus frontend and compiler written in Nodus

`lexer.nd` and `parser.nd` are ports of `src/nodus/frontend/lexer.py` and
`src/nodus/frontend/parser.py`. `compiler.nd` ports the bytecode compiler,
`src/nodus/compiler/compiler.py`, with the annotation, workflow and goal
lowerings it calls, and `optimizer.nd` the optimizer the module loader runs
after it, `src/nodus/compiler/optimizer.py`.
They exist to answer one question for #173: what would it cost for Nodus to
compile itself? About 8 s on CPython, 10× the Python pipeline, and #173 closed
on that answer (2026-11-29). The same day it was decided that this pipeline does
not become the default compiler; it stays a proof and a check against the Python
one. The VM stays in Python too: a VM written in Nodus would be one interpreter
inside another.

## Nodus compiling itself

The four files here are lexed, parsed, compiled and optimized by themselves.
The bytecode is identical to what the module loader gets from Python, positions
included. On the development machine, CPython 3.11, nodus-lang 6.0.1:

| | Lines | Lex | Parse | Compile | Optimize | Total | Time |
|---|---|---|---|---|---|---|---|
| **Self-hosted, complete, 2026-11-29** | 4,817 | 6.25M | 3.91M | 3.05M | 12.95M | **26.2M** instructions | **9.75 s** |
| Self-hosted, interpreted (`NODUS_COMPILE_FUNCTIONS=0`) | 4,817 | | | | | 26.2M | 27.1 s |
| The Python frontend, compiler and optimizer | 4,817 | | | | | | 0.81 s |
| The same, without the optimizer | 4,817 | | | | | | 0.60 s |
| *Remeasured 2026-11-29, 1.3 GB free, best of 2:* self-hosted, compiled | 4,817 | | | | | 26.15M | 7.72 s |
| *the same, interpreted* | 4,817 | | | | | 26.15M | 20.8 s |
| *the same, PyPy 7.3, interpreted* | 4,817 | | | | | 26.15M | 8.48 s |
| *the same, PyPy 7.3, compile-to-Python on* | 4,817 | | | | | 26.15M | 11.7 s |
| *Everything but the optimizer, earlier the same day* | 4,178 | 5.47M | 3.44M | 2.66M | | 11.6M | 7.81 s |
| *the same, interpreted* | 4,178 | | | | | 11.6M | 19.6 s |
| *the same, the Python frontend and compiler* | 4,178 | | | | | | 0.40 s |
| *Before the annotations and compile errors, 2026-11-28* | 3,761 | 4.94M | 3.11M | 2.36M | | 10.4M | 6.53 s |
| *Before the lowering:* self-hosted, with positions | 2,952 | 3.83M | 2.42M | 1.83M | | 8.08M | 4.54 s |
| *the same files, before positions* | 2,952 | | | | | 7.49M | 3.88 s |
| *Before positions, 2.1 GB free* | 2,858 | 3.65M | 2.18M | 1.31M | | 7.14M | 2.70 s |

Each window's Nodus rows ran alternately, best of 3, with 1.6-2.5 GB of memory
free. Load does not slow every run alike. The Python compiler's time barely
moves, while the self-hosted runs hold far more memory and swing 1.4-2×
between windows, and within one: the complete run's three times were 9.75,
11.8 and 11.8 s. Ratios measured within one window hold; absolute times between
windows do not. So:
- **Self-hosted compilation runs 10-19× slower than Python's** on CPython,
  depending on load: 12× for the complete pipeline.
- **Compile-to-Python makes it 2.5-2.8× faster** than the interpreter.
- **Source positions cost 8% more instructions and 17% more time**, against
  the same input in one window. The parser marks each node, and the compiler
  reads each node's position.
- **The optimizer is half the instructions and a quarter of the time**: 50%,
  against lexing 24%, parsing 15% and compiling 12%. Its passes compile to
  Python well, so its share of the time is smaller (2.8 of 10.2 s in one
  `selfhost_check` run). Python's own optimizer adds a third to Python's
  time (0.60 to 0.81 s).

**The estimate was half the instructions and close on time.** Before the
optimizer was ported, this README projected about 13M instructions and about
9 s. The result is 26.2M instructions and 9.75-11.8 s. The instruction count
was wrong because the projection assumed the optimizer costs what the rest
does per line, and it costs far more: about 680 instructions for every
instruction it reads, over about a dozen passes, each a full walk of the code. The time was close
because those passes run compiled. The estimates before that said 5-8 s, and
before any code generation existed, 12-21M instructions and 11-19 s.

## The compiler


`compiler.nd` takes the tree `parser.nd` builds and returns what
`Compiler.compile_program` returns before the optimizer runs: the instructions,
each function's `FunctionInfo` fields, the resets the optimizer may remove, and
each instruction's source position (`code_locs`, which error messages,
tracebacks and coverage read). `python -m tools.selfhost_check` holds all four
to the Python compiler's over
every tracked file, **type for type**. A float constant `0.0` and an int `0` are
different bytecode, and the AST comparison cannot tell them apart: it trusts the
node name (`Int` or `Num`), and JSON writes `0.0` as `0`. So the harness tags
floats before they cross to Python. A host function would get `0.0` as an int
too (the embedding guide's finding F31).

Over the corpus on 2026-11-29:

| Result | Files |
|---|---|
| Bytecode identical, positions included | 92 |
| Refused with the Python compiler's error, line and column | 1 |
| Different | 0 |
| Unsupported | 0 |
| Refused by the module loader, before compiling | 6 |

The one refused is `tests/fixtures/selfhost/constructs.nd`, whose workflow
writes a `merge:` cell with `=`. The six are formatter fixtures that export
undefined names, which `collect_module_info` refuses; that check is the
loader's, not the compiler's, and is not ported.
`tests/fixtures/selfhost/compile_constructs.nd` reaches every branch
the compiler has. Ten deliberate defects in the compiler were each caught by it,
at the first value that differs:
- a float index emitted as an int;
- #949's parameter rule dropped;
- a chained upvalue marked local;
- `||` pushing false;
- a `break` leaving its iterator on the stack;
- the removable resets never recorded;
- a statement's location not put back after it (#1018);
- a call's location left at its last argument (#921);
- the closing `HALT` keeping a line (#1018);
- a function's implicit `return nil` at its body's last line (#1018).

`tests/test_selfhost_compiler.py` runs a sample in the suite.

Compiling costs about 87 instructions per token, or 158 per instruction
emitted, against 109 per token for parsing. The compile errors added about 4%
(it was 84 and 154), and before positions it was 61 and 115.

### Compile errors

A program the Python compiler refuses is refused by `compiler.nd` too, with the
same message, line and column, thrown as `compile error at LINE:COL: MESSAGE`.
The harness compares that text with the `LangSyntaxError` Python raises. That
covers every error `compile_program` can raise in the module loader's driving:
- a name beginning with the compiler's `__nodus_builtin__` prefix (#411);
- a name used where it is not visible but defined elsewhere, and the clearer
  message for a closure that cannot capture a top-level block's local (#416);
- `break` or `continue` outside a loop or across a `try` boundary, `yield`
  outside a function, and an `import` that is not at top level;
- a duplicate function and an unknown annotation;
- the lowering's: a computed `merge:` or a `barrier:` that is not `true`, a
  `merge:` cell written with `=`, an operator other than `+=` or a container
  write, a barrier writer that may not write, a cycle the inferred edges close,
  and a fold read before all its contributors (#485, #578, #722).

The checks that need the loader's view of other modules, private names and
module aliases, cannot fire in that driving: `module_defs_index` is empty and
aliases never reach the runtime loader's path. A name never defined anywhere is
left to the VM in both compilers. One difference from the real loader remains:
it passes the names a module imports, which are never reported as undefined.
`compiler.nd` takes no imports, and the harness gives Python none either, so
the two agree on what they are given.

Only the first error is reported, so each needs a program of its own:
`tests/test_selfhost_compiler.py` holds 26, one per error and message variant.
Twelve deliberate defects were each caught, by those programs or by the
fixtures, which must still compile:
- an error keeping the previous location instead of the node's;
- builtin names reported as undefined;
- a call's name checked before its arguments, which can define it;
- the capture diagnosis, the `try` boundary or the duplicate check dropped;
- a lowering error at 0:0;
- missing contributors listed unsorted, or a cycle printed forwards;
- fold reads ignoring the edges a barrier inferred;
- a nested write to a barrier cell counted as conditional;
- a field write to a `merge:` cell allowed.

### The lowering

A `workflow` or `goal` compiles to an ordinary map literal. Each step body
becomes a function literal whose state-cell reads and writes go through a
map, so no opcode is special to workflows. The lowering is the port of the
compile-time half of `workflow_lowering.py`. It covers:
- the state rewriter, with shadowing locals, `merge:` folds that contribute
  rather than read, and `state_open_for_write` for indexed and field writes
  (#822);
- `barrier:` cells, with the reader edges inferred from a learning pass;
- `each`, `compensates`, `when`, flow parameters and actions;
- goals and goal pursuits.

Like the Python rewriter, it does not enter a `match` expression or a `yield`.
Its errors are covered under "Compile errors" above.

`tests/fixtures/selfhost/lower_constructs.nd` reaches every branch. Eight
deliberate defects were each caught by it:
- a state read left unrewritten;
- barrier edges dropped;
- a fold's `+=` lowered as a read-modify-write;
- the step prelude out of order;
- a step owner missing its flow's name;
- a trailing action not returned;
- an indexed write that does not open the cell;
- shadowing ignored.

**It is a section of `compiler.nd`, not its own module, on purpose.** As
`lowering.nd`, it was reached by one call in `compile_stmt_body`. A module call
is a `CALL_METHOD`, and compile-to-Python treats every function that can reach
one as dynamic: compiled only when no coroutine is current. Reached through a
module call itself, `compiler.nd` always has one (#1050). So the compiler's
whole recursive core ran interpreted, 23% slower, on input with no workflow in
it. In one module, all 97 of its functions compile, and the difference against
the compiler before the lowering is 3.7%.

Writing the lowering's fixture also found #1048: `nodus fmt` dropped a
workflow's parameters, which turned the fixture into a different program.

### The annotations

`@retry(...)` and `@exactly_once` rewrite the function before it compiles, as
`Compiler._lower_annotations` does. `@retry` wraps the body in a function
literal passed to `retry_call` with the arguments as a map. `@exactly_once`
resolves an action id from the function's name and arguments, returns the
cached result when that action is done, and otherwise runs the body and records
what it returned. Stacked annotations apply in the order written. An unknown
annotation is refused with Python's message.

`tests/fixtures/selfhost/annotation_constructs.nd` reaches every branch. Eight
deliberate defects were each caught by it:
- the rewritten function losing its position;
- `@retry`'s arguments dropped, or reordered;
- a trailing expression popped instead of returned;
- the action id built without the arguments, or under the wrong scope;
- the cached-result check dropped;
- stacked annotations applied in reverse.

Writing that fixture found #1052: `nodus fmt` deleted every annotation, so the
format hook would have deleted the constructs the fixture exists to test.

### Positions

The Python parser marks a node with a token (`mark(node, tok)` sets `_tok`),
and the compiler reads it back to give each instruction a location. `parser.nd`
marks the same nodes with the same tokens, in 76 calls to Python's 83, because
it merges branches Python writes twice (`return` with `yield`, say). A marked
node ends with its position, a
`record {line, col}`, after its fields. No field of any node is a record, so
the position cannot be mistaken for one, and no field moves. The AST comparison
includes positions, so every tracked file holds `parser.nd` to the Python
parser's marks, and three deliberate mismarkings were each caught.

## The optimizer

`optimizer.nd` takes `compile_program`'s result and returns what
`optimize_bytecode` returns, which is what the module loader runs. The passes
are Python's, in Python's order. First the resets no closure captures are
dropped. Then four passes repeat until nothing changes: constants are folded,
stack no-ops removed, jumps threaded and unreachable code removed. Last, three
common sequences are fused into one instruction each (`JUMP_IF_LOCAL_NE_CONST`,
`LOAD_LOCAL_FIELD`, `ENTER`). `python -m tools.selfhost_check` compares the
result over every tracked file, as it compares the compiler's, and on
2026-11-29 all 94 agreed.

Three choices are worth knowing:
- **A fold runs the operation itself.** Python folds by running the VM's
  handler on a scratch VM, so a constant expression folds to exactly what the
  VM computes, and one the VM rejects (`1i / 0i`, `"x" + 1i`) is left for run
  time. `optimizer.nd` already runs on that VM, so it writes `a + b` inside a
  `try`.
- **The `try` stays out of the folding pass.** Compile-to-Python does not
  compile a function with a `try`, and a function that calls one it does not
  compile stays interpreted as well: it calls only builtins and other compiled
  functions (`docs/design/throughput/01-compile-to-python.md`). With the `try`
  called from the pass, the whole pass ran interpreted. So one compiled pass
  lists every fold that could be tried, the driver evaluates them, and a
  second compiled pass applies the results in Python's order. That cut the
  pass's time by 58%.
- **`canonicalize_constants` is left out.** It makes equal constants share one
  Python object. That changes no value, and a round in which it alone changed
  something leaves the code as it was.

Floats now cross the host boundary as text, so `-0.0` keeps its sign, and the
comparison checks a float's `repr`, since `0.0 == -0.0`.

`tests/fixtures/selfhost/optimize_constructs.nd` reaches every pass. Folds the
VM rejects or that make a NaN are left alone, and an infinity is folded. The
`false` an `&&` pushes on failure sits at a jump target, so it is not folded
with what follows, and one fold needs a second round. Twelve deliberate defects
were each caught by it:
- a fold across a jump target, a NaN folded, a failed fold folded to nil;
- a fold keeping the wrong location;
- `ENTER` listing parameters in `STORE_ARG` order;
- removed addresses not mapped forward, or functions not treated as roots;
- `LOAD_LOCAL_IDX; POP` dropped without its store;
- the resets kept, jumps not threaded, `TO_BOOL` folded as `NOT`;
- only one round.

Three more guard shapes the compiler never emits, so no source reaches them:
a `SETUP_TRY` whose `finally` is 0 or nil, a fusable pair whose second
instruction is a jump target, and a list constant before a compare. Each
survived the whole corpus. A test hands both optimizers built bytecode with
those shapes, and catches all three.

Making the passes cheaper without changing what they produce took the cost
from 980 to 680 instructions per instruction read. A pass that will change
nothing now returns before rebuilding anything, the address mapping is a
list built as the pass goes, and an opcode is checked before a helper is
called. What remains is the same linear work Python does, at what each step
costs in Nodus.

## The frontend

`python -m tools.selfhost_check` runs both over every tracked `.nd` file. It
checks the results against the Python frontend, token for token and node for
node, and reports the VM instructions each phase took. Its result is exact
agreement on all of them, including the three files here and
`tests/fixtures/selfhost/constructs.nd`, which uses every construct the parser
has a branch for. `tests/test_selfhost_frontend.py` holds a sample of that in
the suite.

The parser builds each node as a list, `[NodeName, field, ...]`, with the fields
in the Python dataclass's order. Two things are not ported, and neither changes
the tree:
- the checks that run after parsing, `validate_goal_pursuits` and
  `validate_step_guards`;
- the warnings for unknown type names.

## What it costs

Measured 2026-11-21 on the development machine, CPython 3.11, after the parser
restructure described below and the VM work in #965-#967 and #970. The VM's own
instruction counter is reliable since the module-call bounds fix: before it,
instructions run inside an imported module were not counted at all.

| Input | Lines | Lex | Parse | Per line | Time |
|---|---|---|---|---|---|
| Every tracked `.nd` file (95) | 6,401 | 6.9M (36.9/char) | 4.0M (102/token) | 1,710 | 9.7 s |
| The stdlib (28 files) | 1,470 | 1.1M | 0.6M | 1,210 | 1.5 s |
| `lexer.nd` + `parser.nd` | 1,839 | 2.4M | 1.4M | 2,060 | 3.2 s |

Lines are `wc -l`. An earlier version of this table gave the corpus as 4,488
lines, and so 3,540 instructions per line. The tree held 95 files totalling
about 6,400 lines then too, so that figure was about 40% too high. The other two
rows were right.

Before the VM work the corpus row was 8.8M + 5.4M instructions in 11.8 s. Of
the difference:
- **fewer instructions** came from the optimizer, which runs again since #966:
  - assignment statements no longer read back what they stored;
  - uncaptured slots are no longer reset (#967);
  - three common sequences are fused into one instruction each (#970, the
    provisional opcodes proposed in #969): 8.2M + 5.0M became 6.9M + 4.0M;
- **cheaper instructions** came from the opcode handlers (#965).

A fused instruction does the work of several, so its time falls by less than its
instruction count. Over this corpus the fused instructions cut instructions by
16-20%. Time fell 8-9% when the frontend parsed `parser.nd` on `main` and on
#970 alternately in one window; single runs on this machine swing about 10%,
so the table's times are not a measurement of that difference.

- **Throughput is about 1.1M instructions/s.** The count is lower than before
  the fused instructions, because each now does more.
- **The Python frontend does the whole corpus in about 0.41 s** (best of 3 on
  2026-11-21), so the Nodus one is about 24× slower. This README used to say
  0.28 s and 40×; that time did not reproduce.
- **Under PyPy** this check is about **2.1–2.3× faster** than on CPython. CI
  runs it in both the `pypy` and the `test` job (#973). On 2026-11-21 the whole
  corpus took 1.84 s and 3.22 s under PyPy, against 4.31 s and 6.81 s on CPython,
  in two runs. The jobs run on different runners, so the ratio is approximate.
  PyPy's usual ~16× (`docs/language/LANGUAGE_VISION.md`) is for one long run.
  This check is 190 short ones, averaging about 57k instructions each, and most
  end before the JIT pays off. This README said Application Control blocked
  the local PyPy interpreter; on 2026-11-29 `.venv-pypy` ran the complete
  self-compile (table at the top). **PyPy does not reach its ~16× there
  either:** 2.4× over interpreted CPython, and slower than CPython with
  compile-to-Python, because each file is its own run of about 6.5M
  instructions and compile-to-Python's generated code runs slower on PyPy.

*(Superseded 2026-11-28 by the measurement at the top of this file. This
projection was made before `compiler.nd` existed, and before compile-to-Python.)*

**For #173 this replaces an estimate.** A self-hosted compiler would also need
code generation and optimisation, and it would be several thousand lines. At
roughly 1,200-2,100 instructions per line for the frontend, and perhaps twice
that end to end, compiling it would take on the order of **12-21M
instructions**: about 11-19 s on CPython today.
- The first estimate was 100-300M instructions.
- The first measurement said 30-50M, with the line-count error above.
- After the parser restructure it was 15-30M.
- After the VM work in #965-#967 it was 15-25M.

Self-hosting is slow but practical without a faster VM. It also makes it a heavy
dependency on the VM's speed for anyone running it.

## Where the instructions go

- **Lexing is the larger share, and the cost is the scan, not the text.** This
  section first said that a builtin returning `src[a:b]` would remove most of
  the per-character work. That was a prediction, and it was wrong.
  `substring` now exists, and the lexer uses it to cut each token out in one
  call. Lexing went from 76.6 to 73.1 instructions per character, about 5%.
  The rest was the scanning loop: every character went through one or two
  function calls (`char_at`, `is_digit`, `is_ident_char`) and several
  comparisons. `str_span` and `str_span_until` now find where a run ends in
  one call. With them, each identifier, number, comment, whitespace run and
  plain stretch of a string literal costs two builtin calls, whatever its
  length. Lexing went from 73.1 to **47.4** instructions per character, 35%
  fewer, and 10.8 s to 7.6 s over the corpus. What remains is per token, not
  per character: the dispatch in `scan_token`, the keyword lookup and building
  each token record.
- **Parsing went from 267 to 136 instructions per token, 49% fewer**, and from
  9.3 s to 4.4 s over the corpus. The cost was the parser's design, not the VM.
  A profile of parsing `parser.nd` showed `peek` and `at` taking 55% of it:
  78,000 peeks for about 10,000 tokens. Each one stepped over comments by
  reading the parser record, and each level of the expression ladder called
  `at` once per operator it knew. Three changes:
  - **Comments come out of the token list once**, in `new_parser`. Each is kept
    against the token it precedes and handled when the cursor reaches that
    token. That is when the Python parser's `peek` would have stepped over it,
    so the same `last_tok` decides where it belongs, and the trees still agree.
    The current token is then a field, `p.tok`.
  - **Each expression level reads the token kind once** and compares the local.
  - **The five binary levels are one precedence loop**, `parse_binary`. That is
    five calls fewer for every operand.

  What remains is spread out. The largest single piece is `eat`, at about 42
  instructions per call, most of them field reads and writes on the parser
  record. Lexing is the larger phase again.

## Found by writing it

Writing about 1,900 lines of real Nodus turned up four defects, all filed:
- **#949:** a local named like a parameter makes the parameter `nil` from the
  start of the function. `tokenize(text)` with a later `let text` received `nil`.
  Now fixed, and `tokenize` is back to taking `text`.
- **#952:** a `return` inside a `for ... in` loop leaves the iterator on the
  caller's stack, shifting the caller's pending operands. Now fixed.
  `tests/test_return_stack_depth.py` holds it. The self-host check used to
  cover it too, through a `return` inside a `for` loop in `parse_assignment`;
  the restructure removed that loop.
- **#950:** `nodus fmt` crashed on every `else if`.
- Instructions run inside an imported module were never counted or bounded.
  Fixed in the same series.
