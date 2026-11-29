"""Check the self-hosted Nodus frontend and compiler against the Python ones, and measure them (#173).

`examples/selfhost/` holds a lexer, a parser and a bytecode compiler written in
Nodus. This runs them over every tracked `.nd` file in the repository, compares
their output to `nodus.frontend.lexer.tokenize`, `nodus.frontend.parser.Parser`
and `nodus.compiler.compiler.Compiler`, and reports how many VM instructions each
phase cost.

The comparison is exact. Tokens must agree on kind, value, line and column.
The AST is compared as nested lists, `[NodeName, field, ...]`, with fields in
dataclass order and the private fields (`_comments`, `_module`) left out. A
node the parser marked with a token (`_tok`) ends with its position,
`{line, col}`. The Nodus parser builds that shape directly.

The bytecode is what `Compiler.compile_program` returns, driven as the module
loader drives it: the instructions, every function's `FunctionInfo` fields,
the resets the optimizer may drop, and each instruction's source position
(`code_locs`). Then what `optimize_bytecode` makes of it, which is what the
loader runs. Both are compared type for type, so a float constant `0.0` and an
int `0` differ, and so do `0.0` and `-0.0`. A
program the Python compiler refuses must be refused by the Nodus one with the
same message, line and column. One the module loader refuses before compiling
is skipped. A program using a construct the Nodus compiler does not handle yet
is reported as unsupported, naming the construct, and is not counted as a
disagreement.

    python -m tools.selfhost_check                  # every tracked .nd file
    python -m tools.selfhost_check FILE ...         # just these
    python -m tools.selfhost_check --frontend-only  # skip the compiler
    python -m tools.selfhost_check --json           # machine-readable summary

Exit status is 1 if any file disagrees.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import subprocess
import sys
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SELFHOST = _REPO_ROOT / "examples" / "selfhost"

if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from nodus.builtins.nodus_builtins import BUILTIN_NAMES  # noqa: E402
from nodus.compiler.compiler import Compiler  # noqa: E402
from nodus.compiler.optimizer import optimize_bytecode  # noqa: E402
from nodus.frontend.lexer import tokenize  # noqa: E402
from nodus.frontend.parser import Parser  # noqa: E402
from nodus.runtime.diagnostics import LangSyntaxError  # noqa: E402
from nodus.runtime.module_loader import collect_module_info, set_module_on_tree  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402

# Each phase is a separate run, so a phase's cost is the difference between
# two instruction counts rather than a reading taken mid-run.
#
# Every program imports all four modules, so the import cost is the same in each
# and cancels out of the differences. The imports are relative: `run_source`
# resolves them against `filename`, which points into `examples/selfhost/`.
_IMPORTS = (
    'import "./lexer.nd" as lexer\nimport "./parser.nd" as parser\n'
    'import "./compiler.nd" as compiler\nimport "./optimizer.nd" as optimizer\n'
)
# A host function receives a whole-number float as a Python int (the embedding
# guide's F31), and JSON drops the distinction too. A bytecode constant has no
# node name to carry its type, so floats cross tagged, as text so that `-0.0`
# keeps its sign (`str` writes a float as Python's `repr` does), and `untag`
# restores them.
_TAG = (
    "fn tag(v) {\n"
    "    let t = type(v)\n"
    '    if (t == "float") {\n'
    '        return {"__float": str(v)}\n'
    "    }\n"
    '    if (t == "list") {\n'
    "        let out = []\n"
    "        for x in v {\n"
    "            push(out, tag(x))\n"
    "        }\n"
    "        return out\n"
    "    }\n"
    '    if (t == "map") {\n'
    "        let out = {}\n"
    "        for k in keys(v) {\n"
    "            out[k] = tag(v[k])\n"
    "        }\n"
    "        return out\n"
    "    }\n"
    "    return v\n"
    "}\n"
)
_PROGRAMS = {
    "base": _IMPORTS + "let src = host_source()\n",
    "lex": _IMPORTS + "let toks = lexer.tokenize(host_source())\n",
    "parse": _IMPORTS + "let ast = parser.parse_source(host_source())\n",
    "compile": (
        _IMPORTS
        + "let out = compiler.compile_program(parser.parse_source(host_source()), \"<selfhost>\", host_builtins())\n"
    ),
    "optimize": (
        _IMPORTS
        + "let out = optimizer.optimize(compiler.compile_program(parser.parse_source(host_source()), "
        + "\"<selfhost>\", host_builtins()))\n"
    ),
    # Both results: the compiler's, and the optimizer's from it.
    "bytecode": (
        _IMPORTS
        + _TAG
        + "let raw = compiler.compile_program(parser.parse_source(host_source()), \"<selfhost>\", host_builtins())\n"
        + "host_emit(tag([raw, optimizer.optimize(raw)]))\n"
    ),
    "tokens": (
        _IMPORTS
        + "let rows = []\n"
        + "for t in lexer.tokenize(host_source()) {\n"
        + "    push(rows, [t.kind, t.val, t.line, t.col])\n"
        + "}\n"
        + "host_emit(json_stringify(rows))\n"
    ),
    "ast": _IMPORTS + "host_emit(json_stringify(parser.parse_source(host_source())))\n",
}


def tracked_nd_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "*.nd"], cwd=_REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [_REPO_ROOT / line for line in out.splitlines() if line.strip()]


def python_tokens(src: str) -> list:
    return [[t.kind, t.val, t.line, t.col] for t in tokenize(src)]


def to_lists(value):
    """A Python AST as `[NodeName, field, ...]`, the shape the Nodus parser builds.

    A node the parser marked with a token (`_tok`) ends with its position,
    `{"line": ..., "col": ...}`, after its fields; parser.nd's `mark` appends
    the same thing as a record. An unmarked node has none.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        out = [type(value).__name__] + [
            to_lists(getattr(value, f.name))
            for f in dataclasses.fields(value)
            if not f.name.startswith("_")
        ]
        tok = getattr(value, "_tok", None)
        if tok is not None:
            out.append({"line": tok.line, "col": tok.col})
        return out
    if isinstance(value, (list, tuple)):
        return [to_lists(v) for v in value]
    return value


def python_ast(src: str) -> list:
    return to_lists(Parser(tokenize(src)).parse())


class LoaderRejects(Exception):
    """The module loader refused the program before the compiler saw it."""


def compile_error_text(exc: LangSyntaxError) -> str:
    """A compile error as compiler.nd throws it: `compile error at LINE:COL: MESSAGE`."""
    def part(v):
        return "nil" if v is None else str(v)
    return f"compile error at {part(exc.line)}:{part(exc.col)}: {exc.msg}"


def python_bytecode(src: str, module_id: str = "<selfhost>", *, optimized: bool = False) -> list:
    """`[code, functions, uncaptured_resets, code_locs]` from the Python compiler, unoptimized.

    Driven as `ModuleLoader._compile_module` drives it: the tree carries its
    module, `qualified` maps each definition to itself, and the builtin names are
    the default set. `imports` is left empty, which only matters to the
    compiler's errors: an imported name is never reported as undefined. The
    Nodus compiler is given the same, so the two refuse the same programs.

    Raises `LoaderRejects` when `collect_module_info` refuses the program, which
    is the loader's check rather than the compiler's.
    """
    ast = Parser(tokenize(src)).parse()
    set_module_on_tree(ast, module_id)
    try:
        info = collect_module_info(ast, module_id, "")
    except LangSyntaxError as exc:
        raise LoaderRejects(str(exc)) from exc
    info.imports = {}
    info.qualified = {name: name for name in info.defs}
    compiler = Compiler(module_infos={module_id: info}, module_defs_index={},
                        builtin_names=set(BUILTIN_NAMES))
    code, functions, code_locs = compiler.compile_program(ast)
    if optimized:
        code, functions, code_locs = optimize_bytecode(
            code, functions, code_locs, removable=compiler.uncaptured_resets
        )
        return [_listed(code), _listed_functions(functions), _listed(code_locs)]
    return [_listed(code), _listed_functions(functions), sorted(compiler.uncaptured_resets), _listed(code_locs)]


def python_optimized(src: str, module_id: str = "<selfhost>") -> list:
    """`[code, functions, code_locs]` after `optimize_bytecode`, as the loader runs it."""
    return python_bytecode(src, module_id, optimized=True)


def _listed(value):
    """Tuples as lists, all the way down: `ENTER` holds a tuple of names."""
    if isinstance(value, (list, tuple)):
        return [_listed(v) for v in value]
    return value


def _listed_functions(functions) -> dict:
    return {
        name: [f.name, list(f.params), f.addr, [[u.name, u.is_local, u.index] for u in f.upvalues],
               f.display_name, dict(f.local_slots), f.step_owner, list(f.param_types),
               f.return_type]
        for name, f in functions.items()
    }


def untag(value):
    """Undo `_TAG`: `{"__float": v}` becomes `float(v)`."""
    if isinstance(value, dict):
        if set(value) == {"__float"}:
            return float(value["__float"])  # text: repr, so the sign of -0.0 survives
        return {k: untag(v) for k, v in value.items()}
    if isinstance(value, list):
        return [untag(v) for v in value]
    return value


def exact_difference(expected, actual, path: str = "") -> str:
    """The first place two values differ, *including in type*: `0.0` is not `0`,
    and `1` is not `True`. Used for bytecode, where a constant's type is the
    only record of it."""
    if type(expected) is not type(actual):
        return (f"{path or '<root>'}: expected {expected!r} ({type(expected).__name__}), "
                f"got {actual!r} ({type(actual).__name__})")
    if isinstance(expected, list):
        for i, (e, a) in enumerate(zip(expected, actual)):
            found = exact_difference(e, a, f"{path}[{i}]")
            if found:
                return found
        if len(expected) != len(actual):
            return f"{path or '<root>'}: expected {len(expected)} items, got {len(actual)}"
        return ""
    if isinstance(expected, dict):
        if set(expected) != set(actual):
            only_e = sorted(set(expected) - set(actual))[:3]
            only_a = sorted(set(actual) - set(expected))[:3]
            return f"{path or '<root>'}: keys differ: missing {only_e}, unexpected {only_a}"
        for key in expected:
            found = exact_difference(expected[key], actual[key], f"{path}[{key!r}]")
            if found:
                return found
        return ""
    if isinstance(expected, float) and repr(expected) != repr(actual):
        # `==` calls 0.0 and -0.0 equal; the sign is what `1.0 / x` reports.
        return f"{path or '<root>'}: expected {expected!r}, got {actual!r}"
    if expected != actual:
        return f"{path or '<root>'}: expected {expected!r}, got {actual!r}"
    return ""


class SelfHosted:
    """Runs one of `_PROGRAMS` against a source text."""

    def __init__(self) -> None:
        self.source = ""
        self.emitted: object = None
        self.rt = NodusRuntime(max_steps=None, timeout_ms=None)
        self.rt.register_function("host_source", lambda: self.source, arity=0)
        self.rt.register_function("host_emit", self._emit, arity=1)
        # A map from each builtin name to true, the set compiler.nd takes. Built
        # here so building it is not counted as compiling.
        builtins = {name: True for name in sorted(BUILTIN_NAMES)}
        self.rt.register_function("host_builtins", lambda: dict(builtins), arity=0)

    def _emit(self, text):
        self.emitted = text
        return None

    def run(self, program: str, source: str) -> tuple[int, float, object, str | None]:
        """(instructions, seconds, emitted, error)."""
        self.source = source
        self.emitted = None
        started = time.perf_counter()
        result = self.rt.run_source(_PROGRAMS[program], filename=str(_SELFHOST / "README.md"))
        elapsed = time.perf_counter() - started
        instructions = self.rt.get_execution_stats()["instructions_executed"]
        error = None
        if not result.get("ok"):
            error = str((result.get("error") or {}).get("message") or result)
        return instructions, elapsed, self.emitted, error


def first_difference(expected, actual, path="") -> str:
    if type(expected) is not type(actual) and not (
        isinstance(expected, (int, float)) and isinstance(actual, (int, float))
        and not isinstance(expected, bool) and not isinstance(actual, bool)
    ):
        return f"{path or '<root>'}: expected {expected!r}, got {actual!r}"
    if isinstance(expected, list):
        # Recurse into every element rather than skipping those that compare
        # equal: Python's `1 == True` would let a bool stand in for an int.
        for i, (e, a) in enumerate(zip(expected, actual)):
            found = first_difference(e, a, f"{path}[{i}]")
            if found:
                return found
        if len(expected) != len(actual):
            return f"{path or '<root>'}: expected {len(expected)} items, got {len(actual)}"
        return ""
    if expected != actual:
        return f"{path or '<root>'}: expected {expected!r}, got {actual!r}"
    return ""


def check_file(
    sh: SelfHosted, path: Path, phases: tuple[str, ...], *, measure: bool = True
) -> dict:
    """Compare one file's tokens and AST, and with `measure`, count what each phase cost."""
    src = path.read_bytes().decode("utf-8")
    rel = path.relative_to(_REPO_ROOT).as_posix()
    row: dict = {"file": rel, "chars": len(src), "lines": src.count("\n") + 1}

    try:
        expected_tokens = python_tokens(src)
    except LangSyntaxError as exc:
        row["skipped"] = f"Python lexer rejects it: {exc}"
        return row
    row["tokens"] = len(expected_tokens)

    _, _, emitted, error = sh.run("tokens", src)
    if error is not None:
        row["lex_error"] = error
    else:
        diff = first_difference(expected_tokens, json.loads(emitted))
        if diff:
            row["lex_diff"] = diff

    if "parse" in phases:
        try:
            expected_ast = python_ast(src)
        except LangSyntaxError as exc:
            row["parse_skipped"] = f"Python parser rejects it: {exc}"
        else:
            _, _, emitted, error = sh.run("ast", src)
            if error is not None:
                row["parse_error"] = error
            else:
                diff = first_difference(expected_ast, json.loads(emitted))
                if diff:
                    row["parse_diff"] = diff

    if "compile" in phases and not any(k in row for k in ("parse_skipped", "parse_error", "parse_diff")):
        try:
            expected_code = python_bytecode(src)
        except LoaderRejects as exc:
            row["compile_skipped"] = f"the module loader rejects it: {exc}"
        except LangSyntaxError as exc:
            # The compiler's refusal is part of what it does, so it is compared.
            expected_error = compile_error_text(exc)
            _, _, emitted, error = sh.run("bytecode", src)
            if error is not None and error.startswith("unsupported: "):
                row["compile_unsupported"] = error.removeprefix("unsupported: ")
            elif error == expected_error:
                row["compile_refused"] = exc.msg
            elif error is None:
                row["compile_diff"] = f"the Python compiler refuses it ({expected_error}), the Nodus compiler does not"
            else:
                row["compile_diff"] = f"expected {expected_error!r}, got {error!r}"
        except Exception as exc:  # anything else is a fact about the file
            row["compile_skipped"] = f"Python compiler rejects it: {type(exc).__name__}: {exc}"
        else:
            row["instructions_emitted"] = len(expected_code[0])
            _, _, emitted, error = sh.run("bytecode", src)
            if error is not None and error.startswith("unsupported: "):
                row["compile_unsupported"] = error.removeprefix("unsupported: ")
            elif error is not None:
                row["compile_error"] = error
            else:
                raw, optimized = untag(emitted)
                diff = exact_difference(expected_code, _normalized(raw))
                if diff:
                    row["compile_diff"] = diff
                else:
                    expected_optimized = python_optimized(src)
                    row["instructions_optimized"] = len(expected_optimized[0])
                    diff = exact_difference(expected_optimized, optimized)
                    if diff:
                        row["optimize_diff"] = diff

    if not measure:
        return row
    base, base_s, _, _ = sh.run("base", src)
    lex, lex_s, _, _ = sh.run("lex", src)
    row["lex_instructions"] = lex - base
    row["lex_seconds"] = max(lex_s - base_s, 0.0)
    if "parse" in phases and "parse_skipped" not in row and "parse_error" not in row:
        parse, parse_s, _, _ = sh.run("parse", src)
        row["parse_instructions"] = parse - lex
        row["parse_seconds"] = max(parse_s - lex_s, 0.0)
        if "compile" in phases and "instructions_emitted" in row and not any(
            k in row for k in ("compile_unsupported", "compile_error")
        ):
            comp, comp_s, _, _ = sh.run("compile", src)
            row["compile_instructions"] = comp - parse
            row["compile_seconds"] = max(comp_s - parse_s, 0.0)
            if "instructions_optimized" in row:
                opt, opt_s, _, _ = sh.run("optimize", src)
                row["optimize_instructions"] = opt - comp
                row["optimize_seconds"] = max(opt_s - comp_s, 0.0)
    return row


def _normalized(emitted) -> list:
    """The Nodus compiler's result in `python_bytecode`'s order. The reset
    indices are a set in Python; Nodus lists them as it found them."""
    if isinstance(emitted, list) and len(emitted) == 4 and isinstance(emitted[2], list):
        return [emitted[0], emitted[1], sorted(emitted[2]), emitted[3]]
    return emitted


_FAILURES = ("lex_error", "lex_diff", "parse_error", "parse_diff", "compile_error", "compile_diff",
             "optimize_diff")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--lex-only", action="store_true", help="skip the parser and the compiler")
    ap.add_argument("--frontend-only", action="store_true", help="skip the compiler")
    ap.add_argument("--json", action="store_true", help="print the per-file rows as JSON")
    args = ap.parse_args(argv)

    files = [p.resolve() for p in args.files] if args.files else tracked_nd_files()
    if args.lex_only:
        phases: tuple[str, ...] = ("lex",)
    elif args.frontend_only:
        phases = ("lex", "parse")
    else:
        phases = ("lex", "parse", "compile")
    sh = SelfHosted()
    rows = [check_file(sh, p, phases) for p in files]

    failures = [r for r in rows if any(k in r for k in _FAILURES)]
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            for key in ("skipped", "parse_skipped", "compile_skipped", "compile_unsupported") + _FAILURES:
                if key in r:
                    print(f"{r['file']}: {key}: {r[key]}")
        checked = [r for r in rows if "skipped" not in r]
        chars = sum(r["chars"] for r in checked)
        toks = sum(r["tokens"] for r in checked)
        lex_i = sum(r["lex_instructions"] for r in checked)
        lex_s = sum(r["lex_seconds"] for r in checked)
        print(f"{len(checked)} files, {chars:,} chars, {toks:,} tokens")
        print(f"lex:   {lex_i:,} instructions ({lex_i / max(chars, 1):.1f}/char), {lex_s:.2f}s")
        parsed = [r for r in checked if "parse_instructions" in r]
        if parsed:
            par_i = sum(r["parse_instructions"] for r in parsed)
            par_s = sum(r["parse_seconds"] for r in parsed)
            par_t = sum(r["tokens"] for r in parsed)
            print(f"parse: {par_i:,} instructions ({par_i / max(par_t, 1):.1f}/token) over "
                  f"{len(parsed)} files, {par_s:.2f}s")
        if "compile" in phases:
            compiled = [r for r in checked if "compile_instructions" in r]
            unsupported = [r for r in checked if "compile_unsupported" in r]
            refused = [r for r in checked if "compile_refused" in r]
            skipped = [r for r in checked if "compile_skipped" in r]
            if compiled:
                com_i = sum(r["compile_instructions"] for r in compiled)
                com_s = sum(r["compile_seconds"] for r in compiled)
                com_t = sum(r["tokens"] for r in compiled)
                emitted = sum(r["instructions_emitted"] for r in compiled)
                print(f"compile: {com_i:,} instructions ({com_i / max(com_t, 1):.1f}/token, "
                      f"{com_i / max(emitted, 1):.1f} per instruction emitted) over "
                      f"{len(compiled)} files, {com_s:.2f}s")
            optimized = [r for r in compiled if "optimize_instructions" in r]
            if optimized:
                opt_i = sum(r["optimize_instructions"] for r in optimized)
                opt_s = sum(r["optimize_seconds"] for r in optimized)
                before = sum(r["instructions_emitted"] for r in optimized)
                after = sum(r["instructions_optimized"] for r in optimized)
                print(f"optimize: {opt_i:,} instructions ({opt_i / max(before, 1):.1f} per instruction "
                      f"in), {before:,} -> {after:,} instructions, over {len(optimized)} files, {opt_s:.2f}s")
            same = len([r for r in compiled if "compile_diff" not in r and "optimize_diff" not in r])
            print(f"bytecode: {same} identical, {len(refused)} refused with the same error, "
                  f"{len(unsupported)} unsupported, {len(skipped)} refused by the module loader")
        print(f"{len(failures)} file(s) disagree")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
