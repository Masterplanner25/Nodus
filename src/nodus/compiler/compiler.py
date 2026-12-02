"""Bytecode compiler for Nodus."""

from dataclasses import dataclass, field

from nodus.runtime.errors import BytecodeVersionError

from nodus.frontend.ast.ast_nodes import (
    Annotation,
    Assign,
    builtin_call,
    pattern_names,
    CompoundAssign,
    Attr,
    Bin,
    Block,
    Bool,
    Call,
    Comment,
    DestructureLet,
    ExprStmt,
    ExportList,
    ExportFrom,
    ExternDecl,
    FnDef,
    FnExpr,
    GoalDef,
    GoalPursuit,
    declared_flow_name,
    If,
    Import,
    Index,
    IndexAssign,
    Let,
    ListLit,
    ListPattern,
    MapLit,
    RecordLiteral,
    RecordPattern,
    ModuleAlias,
    ModuleInfo,
    Int,
    Nil,
    Num,
    Print,
    Return,
    Yield,
    InterpolatedString,
    InterpolationPart,
    StringLiteralPart,
    Str,
    Throw,
    TryCatch,
    Unary,
    Var,
    VarPattern,
    While,
    For,
    Break,
    Continue,
    Match,
    FieldAssign,
    ForEach,
    Param,
    WorkflowDef,
    CheckpointStmt,
)
from nodus.builtins.nodus_builtins import BUILTIN_CALL_PREFIX, BUILTIN_NAMES
from nodus.runtime.diagnostics import LangSyntaxError
from nodus.compiler.symbol_table import SymbolTable, Symbol, Upvalue
from nodus.orchestration.workflow_lowering import lower_goal_ast, lower_goal_pursuit_ast, lower_workflow_ast


from nodus.runtime.module import NODUS_BYTECODE_VERSION as BYTECODE_VERSION


def wrap_bytecode(
    instructions: list[tuple],
    *,
    module_name: str | None = None,
    exports: list[str] | None = None,
    constants: list[object] | None = None,
    metadata: dict[str, object] | None = None,
) -> dict:
    return {
        "bytecode_version": BYTECODE_VERSION,
        "module_name": module_name,
        "instructions": instructions,
        "constants": constants or [],
        "exports": exports or [],
        "metadata": metadata or {},
    }


def normalize_bytecode(bytecode: object) -> tuple[int, list[tuple]]:
    if isinstance(bytecode, dict):
        version = bytecode.get("bytecode_version")
        if version != BYTECODE_VERSION:
            raise BytecodeVersionError(f"Unsupported bytecode version: {version}")
        instructions = bytecode.get("instructions")
        if not isinstance(instructions, list):
            raise BytecodeVersionError("Invalid bytecode format: missing instructions list")
        return version, instructions
    if isinstance(bytecode, list):
        return BYTECODE_VERSION, bytecode
    raise BytecodeVersionError("Invalid bytecode format: expected list or dict")


@dataclass
class FunctionInfo:
    name: str
    params: list[str]
    addr: int
    upvalues: list[Upvalue]
    display_name: str
    local_slots: dict[str, int] = field(default_factory=dict)  # name → slot index
    # #394: set to "<flow>.<step>" for a workflow/goal step body, by the lowering
    # and nowhere else. There is no surface syntax that reaches this field, so a
    # guest program cannot mark a function -- nor, more importantly, unmark one:
    # `MAKE_CLOSURE` is compiler-emitted and no reflection builtin mutates a
    # FunctionInfo. `VM.guard_step_entry` refuses to enter a marked closure that
    # the graph runner did not authorize.
    step_owner: str | None = None
    # #479: the declared signature, carried rather than discarded.
    #
    # `params` above is names only, so nothing downstream could see what a
    # function *declared*. `tool.register` needs exactly that to derive a schema
    # from its handler, and it cannot get it from the frontend: `tool.register`
    # is an ordinary stdlib call (`stdlib/tool.nd` -> `tool_register`), not a
    # compiler lowering, so no frontend pass knows a registration is happening.
    # The issue's suggested "derive in the frontend, it is lowered from source
    # anyway" route does not exist.
    #
    # Static-only, exactly as before: nothing here is enforced at run time. It is
    # the *source* the derived schema is built from, and `None` means unannotated.
    param_types: list[str | None] = field(default_factory=list)
    return_type: str | None = None


class Compiler:
    def __init__(
        self,
        module_infos: dict[str, ModuleInfo] | None = None,
        module_defs_index: dict[str, set[str]] | None = None,
        builtin_names: set[str] | None = None,
    ):
        self.code: list[tuple] = []
        self.code_locs: list[tuple[str | None, int | None, int | None]] = []
        self.functions: dict[str, FunctionInfo] = {}
        self.current_loc: tuple[str | None, int | None, int | None] = (None, None, None)
        self.module_aliases: dict[str, dict[str, dict[str, str]]] = {}
        self.module_infos = module_infos or {}
        self.module_defs_index = module_defs_index or {}
        self.builtin_names = set(builtin_names or BUILTIN_NAMES)
        self.current_module: str | None = None
        self.symbol_tables: dict[str, SymbolTable] = {}
        self.symbols: SymbolTable | None = None
        self.fn_counter = 0
        #: Instruction indices of `RESET_LOCAL_IDX`s whose slot no closure in
        #: their function captures. A reset only detaches a `Cell`, and only a
        #: capture puts one in a slot, so these do nothing; the module loader
        #: hands them to `optimize_bytecode`, which removes them. They stay in
        #: the code when the optimizer is off, where they are harmless.
        self.uncaptured_resets: set[int] = set()
        # One entry per function being compiled, innermost last: the resets
        # it emitted as (index, slot), and the slots its closures capture.
        # None for the slots means unknown, which keeps every reset.
        self._reset_frames: list[tuple[list[tuple[int, int]], set[int] | None]] = []
        self.temp_counter = 0
        # Stack of loop-compilation frames for break/continue. Each frame is
        # {"breaks": [jump_idx], "continues": [jump_idx], "break_pops": bool,
        #  "try_depth": int}. break_pops is True for foreach loops, whose
        # iterator lives on the VM stack and must be popped when breaking out.
        self.loop_stack: list[dict] = []
        # Nesting depth of try/catch/finally regions, used to reject a
        # break/continue that would jump out across a try boundary (which would
        # strand the VM handler_stack). Compared against each loop frame's
        # captured depth so a loop nested *inside* a try still allows break.
        self.try_depth = 0

    def new_temp(self) -> str:
        self.temp_counter += 1
        return f"__destruct{self.temp_counter}"

    def _store_temp(self, name: str) -> None:
        """Pop the stack top into a fresh temp local/global (defining it)."""
        if self.symbols is not None:
            self.symbols.define(name)
        symbol = self.resolve_symbol(name) if self.symbols is not None else None
        if (symbol is not None and symbol.scope == "local"
                and self.in_function_scope() and symbol.index is not None):
            self.emit("STORE_LOCAL_IDX", symbol.index)
        else:
            self.emit("STORE", name)

    def _load_temp(self, name: str) -> None:
        """Push a previously-stored temp onto the stack."""
        symbol = self.resolve_symbol(name) if self.symbols is not None else None
        if (symbol is not None and symbol.scope == "local"
                and self.in_function_scope() and symbol.index is not None):
            self.emit("LOAD_LOCAL_IDX", symbol.index)
        else:
            self.emit("LOAD", name)

    def compile_match(self, expr: Match) -> None:
        """Compile a match expression, leaving the selected arm's value on the
        stack. The scrutinee is evaluated once into a temp; each non-wildcard
        arm compares it (==) against the arm pattern and jumps past on a miss.
        A wildcard arm `_` matches unconditionally. If no arm matches and there
        is no wildcard, a runtime error is thrown."""
        self.compile_expr(expr.scrutinee)
        temp = self.new_temp()
        self._store_temp(temp)
        end_jumps = []
        has_wildcard = False
        for arm in expr.arms:
            if arm.pattern is None:  # wildcard `_`
                self.compile_match_body(arm.body)
                end_jumps.append(self.emit("JUMP", None))
                has_wildcard = True
                break  # arms after the wildcard are unreachable
            self._load_temp(temp)
            self.compile_expr(arm.pattern)
            self.emit("EQ")
            skip = self.emit("JUMP_IF_FALSE", None)
            self.compile_match_body(arm.body)
            end_jumps.append(self.emit("JUMP", None))
            self.patch(skip, "JUMP_IF_FALSE", len(self.code))
        if not has_wildcard:
            # No arm matched and no catch-all: raise. THROW diverges, so this
            # path never reaches `end` and leaves no value.
            self.emit("PUSH_CONST", "match: no arm matched the value")
            self.emit("THROW")
        end = len(self.code)
        for idx in end_jumps:
            self.patch(idx, "JUMP", end)

    def compile_match_body(self, body) -> None:
        """Compile a match arm body so it leaves exactly one value on the stack.
        An expression body pushes its value directly; a block body runs its
        statements and yields its final expression's value (or nil)."""
        if isinstance(body, (Throw, Return)):
            # Diverges: compiles to THROW/RETURN and never falls through, so no
            # value is left. The unconditional JUMP the caller emits after this
            # is unreachable, and `end` only ever sees values from normal arms.
            self.compile_stmt(body)
            return
        if isinstance(body, Block):
            stmts = body.stmts
            if not stmts:
                self.emit("PUSH_CONST", None)
                return
            if self.symbols is not None:
                self.symbols.enter_scope("block")
            for s in stmts[:-1]:
                self.compile_stmt(s)
            last = stmts[-1]
            if isinstance(last, ExprStmt):
                self.compile_expr(last.expr)
            elif isinstance(last, (Throw, Return)):
                # Diverging final statement — no fall-through value needed.
                self.compile_stmt(last)
            else:
                # A non-expression, non-diverging final statement (e.g. let)
                # yields nil for the arm's value.
                self.compile_stmt(last)
                self.emit("PUSH_CONST", None)
            if self.symbols is not None:
                self.symbols.exit_scope()
            return
        self.compile_expr(body)

    def resolve_module_name(self, alias: str, name: str, node=None) -> str:
        module = self.current_module
        aliases = self.module_aliases.get(module or "", {})
        if alias not in aliases:
            self.raise_syntax(f"Unknown module alias: {alias}", node=node)
        exports = aliases[alias]
        if name not in exports:
            self.raise_syntax(f"Module '{alias}' has no member '{name}'", node=node)
        return exports[name]

    def set_current_module(self, node) -> None:
        mod = node._module
        if mod is not None:
            self.current_module = mod
            if mod not in self.symbol_tables:
                self.symbol_tables[mod] = SymbolTable()
            self.symbols = self.symbol_tables[mod]

    def current_module_info(self) -> ModuleInfo | None:
        if self.current_module is None:
            return None
        return self.module_infos.get(self.current_module)

    def in_function_scope(self) -> bool:
        if self.symbols is None:
            return False
        scope = self.symbols.current
        while scope:
            if scope.kind == "function":
                return True
            scope = scope.parent
        return False

    def _in_nested_scope(self) -> bool:
        """Return True when not at module root (inside a function, block, or loop body)."""
        if self.symbols is None:
            return False
        scope = self.symbols.current
        while scope:
            if scope.kind in ("function", "block"):
                return True
            scope = scope.parent
        return False

    def resolve_symbol(self, name: str) -> Symbol | None:
        if self.symbols is None:
            return None
        return self.symbols.resolve(name)

    def raise_syntax(self, message: str, node=None):
        self.set_current_loc(node) if node is not None else None
        _path, line, col = self.current_loc
        err = LangSyntaxError(message, line=line, col=col, path=self.current_module)
        raise err

    def reject_reserved_name(self, name: str, node=None) -> None:
        """Refuse any program that defines a name in the compiler's own namespace.

        `BUILTIN_CALL_PREFIX` is how a lowering reaches a builtin past whatever the
        program bound to that name (#411). Letting source define into that
        namespace would be confusing rather than dangerous — `_op_call` intercepts
        the prefix before the user-function lookup either way — but a namespace
        that is reserved in practice should say so, rather than silently ignoring
        the definition at the call site.
        """
        if isinstance(name, str) and name.startswith(BUILTIN_CALL_PREFIX):
            self.raise_syntax(
                f"'{name}' is reserved: names beginning with '{BUILTIN_CALL_PREFIX}' "
                "belong to the compiler and cannot be defined.",
                node=node,
            )

    def ensure_name_access(self, name: str, node=None) -> None:
        # Compiler-emitted builtin call sites resolve in the VM, not here: the whole
        # point is that they do not participate in name resolution (#411).
        if name.startswith(BUILTIN_CALL_PREFIX):
            return
        symbol = self.resolve_symbol(name)
        if symbol is not None:
            return
        module_info = self.current_module_info()
        if module_info is None:
            return
        if self.current_module in {"<repl>"}:
            return
        # #1101: before the module-defs check, which a shadowed global passes.
        if self.symbols is not None and self.symbols.is_uncapturable_top_level_local(name):
            self._raise_uncapturable(name, node)
        if name in module_info.defs:
            if self.symbols is None or self.symbols.is_defined_in_module(name):
                return
        if name in module_info.imports:
            return
        if name in self.builtin_names:
            return
        if name in self.module_defs_index:
            owners = sorted(self.module_defs_index[name])
            if module_info.path not in owners:
                owner_list = ", ".join(owners)
                self.raise_syntax(
                    f"Symbol '{name}' is private to module(s): {owner_list}. Import it to use it here.",
                    node=node,
                )

        if self.symbols is not None and self.symbols.is_defined_anywhere(name):
            # #416: a closure in a *top-level* loop or block body cannot capture
            # that body's locals -- capture reads an enclosing function frame,
            # and module-level blocks have none. "Undefined variable" for a name
            # declared on the line above is accurate about resolution and
            # misleading about the fix, so name the actual constraint.
            if self.symbols.is_uncapturable_top_level_local(name):
                self._raise_uncapturable(name, node)
            self.raise_syntax(f"Undefined variable: {name}", node=node)

    def _raise_uncapturable(self, name: str, node) -> None:
        self.raise_syntax(
            f"Cannot capture '{name}': it is declared inside a "
            f"top-level loop or block body, which a closure cannot "
            f"capture from. Move the loop into a function, or declare "
            f"'{name}' at module top level.",
            node=node,
        )

    def resolve_name(self, name: str) -> str:
        module_info = self.current_module_info()
        symbol = self.resolve_symbol(name)
        if symbol is not None and symbol.scope in {"local", "upvalue"}:
            return symbol.storage_name
        if module_info is None:
            return name
        if name in module_info.imports:
            return module_info.imports[name]
        if name in module_info.qualified:
            return module_info.qualified[name]
        return name

    def resolve_store_name(self, name: str) -> str:
        module_info = self.current_module_info()
        symbol = self.resolve_symbol(name)
        if symbol is not None and symbol.scope in {"local", "upvalue"}:
            return symbol.storage_name
        if module_info is None:
            return name
        if name in module_info.qualified:
            return module_info.qualified[name]
        return name

    def resolve_def_name(self, name: str) -> str:
        module_info = self.current_module_info()
        if module_info is None:
            return name
        return module_info.qualified.get(name, name)

    def set_current_loc(self, node) -> None:
        tok = node._tok
        if tok is not None:
            self.current_loc = (self.current_module, tok.line, tok.col)

    def set_call_loc(self, call) -> None:
        """Point the call instruction at the start of what is being called (#921).

        The instruction is emitted after the arguments are compiled, and each of
        those moved `current_loc`, so an error the call raised -- a builtin
        refusing its argument, say -- was reported at the *last argument*:
        `len(     42i     )` said column 18, not 9. Every call site sets this
        just before it emits, so none of them can be missed by the next.

        The start of the callee, not the `Call` node's own token, which is its
        `(`: walking left through `a.b` and `f()` lands on `fs` in
        `fs.write(...)`, which is where a reader's eye starts the call.
        """
        node = call.callee
        while isinstance(node, (Attr, Call, Index)):
            if isinstance(node, Attr):
                node = node.obj
            elif isinstance(node, Index):
                node = node.seq
            else:
                node = node.callee
        if getattr(node, "_tok", None) is not None:
            self.set_current_loc(node)
        else:
            self.set_current_loc(call)

    def emit(self, *instr):
        self.code.append(instr)
        self.code_locs.append(self.current_loc)
        return len(self.code) - 1

    def patch(self, index: int, *instr):
        self.code[index] = instr

    def _push_loop(self, *, break_pops: bool = False) -> dict:
        frame = {
            "breaks": [],
            "continues": [],
            "break_pops": break_pops,
            "try_depth": self.try_depth,
        }
        self.loop_stack.append(frame)
        return frame

    def _patch_loop(self, frame: dict, *, break_target: int, continue_target: int) -> None:
        for idx in frame["breaks"]:
            self.patch(idx, "JUMP", break_target)
        for idx in frame["continues"]:
            self.patch(idx, "JUMP", continue_target)

    def predeclare_module_scopes(self, stmts: list) -> None:
        for stmt in stmts:
            self.set_current_module(stmt)
            if self.symbols is None:
                continue
            if isinstance(stmt, Let):
                self.symbols.define(stmt.name)
                continue
            if isinstance(stmt, FnDef):
                self.symbols.define_function(stmt.name)
                continue
            flow_name = declared_flow_name(stmt)
            if flow_name is not None:
                self.symbols.define(flow_name)
                continue
            if isinstance(stmt, ExprStmt) and isinstance(stmt.expr, Assign):
                self.symbols.define(stmt.expr.name)
                continue

    def _emit_reset(self, slot: int) -> None:
        """Emit `RESET_LOCAL_IDX slot`, noting it for the capture check."""
        index = self.emit("RESET_LOCAL_IDX", slot)
        if self._reset_frames:
            self._reset_frames[-1][0].append((index, slot))

    def _close_reset_frame(self, upvalues) -> None:
        """Finish the capture check for the function just compiled.

        Its closures have all been compiled by now, so the slots they capture
        are known: each nested function's `is_local` upvalues name slots of
        this one, and they were added to this frame as each nested function
        closed. A reset of any other slot can go.

        Then this function's own `is_local` upvalues are slots of the function
        around it. An upvalue without an index is captured by name at run time
        (`VM.capture_local`), so the enclosing function keeps every reset.
        """
        resets, captured = self._reset_frames.pop()
        if captured is not None:
            for index, slot in resets:
                if slot not in captured:
                    self.uncaptured_resets.add(index)
        if not self._reset_frames:
            return
        outer_resets, outer_captured = self._reset_frames[-1]
        if outer_captured is None:
            return
        for upvalue in upvalues:
            if not upvalue.is_local:
                continue
            if upvalue.index is None:
                self._reset_frames[-1] = (outer_resets, None)
                return
            outer_captured.add(upvalue.index)

    def _is_frame_slot(self, symbol) -> bool:
        """Whether *symbol* lives in a slot of the current function's frame."""
        return (symbol is not None and symbol.scope == "local"
                and self.in_function_scope() and symbol.index is not None)

    def compile_program(self, stmts: list) -> tuple[list[tuple], dict[str, FunctionInfo], list[tuple[str | None, int | None, int | None]]]:
        jump_to_main = self.emit("JUMP", None)

        self.predeclare_module_scopes(stmts)

        for stmt in stmts:
            if isinstance(stmt, ModuleAlias):
                self.set_current_module(stmt)
                module = self.current_module or ""
                self.module_aliases.setdefault(module, {})[stmt.alias] = dict(stmt.exports)

        for stmt in stmts:
            if isinstance(stmt, FnDef):
                self.compile_fn_def(stmt)

        main_addr = len(self.code)
        self.patch(jump_to_main, "JUMP", main_addr)

        for stmt in stmts:
            if not isinstance(stmt, FnDef):
                self.compile_stmt(stmt)

        # #1018: the closing HALT is no statement's, so it has no line. It
        # borrowed the last one emitted, and loading a module that ends in an
        # uncalled function counted that function's last line as covered.
        self.current_loc = (self.current_loc[0], None, None)
        self.emit("HALT")
        return self.code, self.functions, self.code_locs

    # Every call a lowering emits goes through this (#411). Defined in the AST
    # module so the workflow lowering in `orchestration/` reaches the same helper —
    # it had the identical hole via `workflow_state()`.
    builtin_call = staticmethod(builtin_call)

    def _lower_retry(self, stmt: FnDef, ann: Annotation) -> FnDef:
        policy_items: list[tuple[object, object]] = [(Str(k), v) for k, v in (ann.args or [])]
        policy_map = MapLit(policy_items)
        inner = FnExpr([], stmt.body)
        new_body = Block([Return(self.builtin_call("retry_call", [inner, policy_map]))])
        return FnDef(stmt.name, stmt.params, new_body,
                     return_type=stmt.return_type, exported=stmt.exported,
                     _tok=stmt._tok, _module=stmt._module)

    def _lower_exactly_once(self, stmt: FnDef) -> FnDef:
        # SCOPE NOTE: @exactly_once deduplicates within a single NodusRuntime/VM instance only.
        # Two separate NodusRuntime() instances in the same process each have their own
        # InMemoryEffectStore and do NOT share idempotency state. Across process restarts,
        # state is also lost unless the host injects a persistent store via
        # runtime.set_effect_store(store). The annotation is NOT a distributed guarantee.
        payload_map = MapLit([(Str(p.name), Var(p.name)) for p in stmt.params])
        aid_call = self.builtin_call("effect_action_id", [Str(stmt.name), payload_map, Str("default")])
        aid = Var("__nodus_aid")
        st = Var("__nodus_st")
        res = Var("__nodus_res")
        # effect_resolve returns Record({"done": bool, "cached": Record({"result": val})}).
        # Unwrap one level: st.cached.result gives the original return value.
        done_guard = If(
            Attr(st, "done"),
            Block([Return(Attr(Attr(st, "cached"), "result"))]),
            None,
        )
        # Ensure the inner body has an explicit return so FnExpr propagates the value.
        # Without this, a bare last expression (ExprStmt) is popped and nil is returned.
        body_stmts = list(stmt.body.stmts) if isinstance(stmt.body, Block) else [stmt.body]
        if body_stmts and isinstance(body_stmts[-1], ExprStmt):
            body_stmts = body_stmts[:-1] + [Return(body_stmts[-1].expr)]
        returnable_body = Block(body_stmts)
        inner_call = Call(FnExpr([], returnable_body), [])
        new_body = Block([
            Let("__nodus_aid", aid_call),
            Let("__nodus_st", self.builtin_call("effect_resolve", [aid])),
            done_guard,
            ExprStmt(self.builtin_call("effect_pending", [aid, Str("")])),
            Let("__nodus_res", inner_call),
            ExprStmt(self.builtin_call(
                "effect_complete", [aid, Str("success"), MapLit([(Str("result"), res)])])),
            Return(res),
        ])
        return FnDef(stmt.name, stmt.params, new_body,
                     return_type=stmt.return_type, exported=stmt.exported,
                     _tok=stmt._tok, _module=stmt._module)

    def _lower_annotations(self, stmt: FnDef) -> FnDef:
        for ann in stmt.annotations:
            if ann.name == "retry":
                stmt = self._lower_retry(stmt, ann)
            elif ann.name == "exactly_once":
                stmt = self._lower_exactly_once(stmt)
            else:
                self.raise_syntax(f"Unknown annotation: @{ann.name}", node=stmt)
        return FnDef(stmt.name, stmt.params, stmt.body,
                     return_type=stmt.return_type, exported=stmt.exported,
                     _tok=stmt._tok, _module=stmt._module)

    def compile_fn_def(self, stmt: FnDef, *, is_nested: bool = False) -> str:
        if stmt.annotations:
            stmt = self._lower_annotations(stmt)
        self.set_current_module(stmt)
        self.set_current_loc(stmt)
        self.reject_reserved_name(stmt.name, node=stmt)
        for _param in self.param_names(stmt.params):
            self.reject_reserved_name(_param, node=stmt)
        if is_nested:
            self.fn_counter += 1
            fn_name = f"{self.resolve_def_name(stmt.name)}__fn{self.fn_counter}"
        else:
            fn_name = self.resolve_def_name(stmt.name)
        if fn_name in self.functions:
            self.raise_syntax(f"Function already defined: {stmt.name}", node=stmt)

        fn_addr = len(self.code)
        param_names = self.param_names(stmt.params)
        fn_info = FunctionInfo(fn_name, param_names, fn_addr, upvalues=[], display_name=stmt.name,
                               step_owner=getattr(stmt, "step_owner", None),
                               param_types=[getattr(p, "type_hint", None) for p in stmt.params],
                               return_type=getattr(stmt, "return_type", None))
        self.functions[fn_name] = fn_info

        if self.symbols is None:
            self.symbols = SymbolTable()
        self.symbols.enter_scope("function")
        self._reset_frames.append(([], set()))
        param_slots = {}
        for param in param_names:
            param_slots[param] = self.symbols.define(param).index
        # Emit FRAME_SIZE placeholder; will be patched with final slot count after body compile
        frame_size_idx = self.emit("FRAME_SIZE", 0)
        for param in reversed(param_names):
            self.emit("STORE_ARG", param)

        self.compile_stmt(stmt.body)
        fn_info.upvalues = self.symbols.current_function_upvalues()
        self._close_reset_frame(fn_info.upvalues)
        # Collect local slot assignments and patch FRAME_SIZE with final count
        func_scope = self.symbols._current_function_scope()
        if func_scope is not None:
            # Use all_local_slots which includes vars from nested block scopes
            local_slots = dict(func_scope.all_local_slots)
            # #949: the map is keyed by name, so a later local with a
            # parameter's name -- a `let`, a `for` variable, a `catch`
            # variable -- overwrote the parameter's entry. STORE_ARG binds
            # arguments through this map by name, so the argument went into the
            # later local's slot and the parameter read nil from function
            # entry. A parameter's name means the parameter.
            for param, slot in param_slots.items():
                if slot is not None:
                    local_slots[param] = slot
            fn_info.local_slots = local_slots
            self.patch(frame_size_idx, "FRAME_SIZE", func_scope.local_slot_counter)
        self.symbols.exit_scope()
        # #1018: the implicit `return nil` is the function's, so it carries
        # the `fn` line, which ran whenever the function was entered.
        self.set_current_loc(stmt)
        self.emit("PUSH_CONST", None)
        self.emit("RETURN")
        return fn_name

    def compile_stmt(self, stmt):
        self.set_current_module(stmt)
        self.set_current_loc(stmt)
        loc = self.current_loc
        self._compile_stmt(stmt)
        # #1018: what the enclosing statement emits next -- a loop's jump
        # back, an `if`'s jump past its `else`, a function's implicit
        # `return nil` -- belongs to that statement, not to the last line of
        # this one. It used to borrow that line, so coverage counted a line
        # that never ran: `fn f(x) { if (x) { g() } }` called with false
        # marked `g()` covered.
        self.current_loc = loc

    def _compile_stmt(self, stmt):
        if isinstance(stmt, Let):
            self.reject_reserved_name(stmt.name, node=stmt)
            # #957: `let` is lexical. The name means the outer binding until
            # this statement, so the initializer is compiled *before* the name
            # is defined -- `let x = x + 1i` reads the outer `x`, a parameter
            # included. It used to be defined first, so the initializer read
            # the new, empty slot and got nil.
            #
            # The one exception is a function literal, which may name itself:
            # `let fact = fn(n) { ... fact(n - 1i) ... }`. There the name is
            # defined first and its slot reset *before* the closure is made, so
            # MAKE_CLOSURE captures the fresh Cell and the store below fills
            # it. The reset used to come after, so the closure held the
            # previous Cell and saw nil.
            names_itself = isinstance(stmt.expr, FnExpr)
            if names_itself and self.symbols is not None:
                self.symbols.define(stmt.name)
                symbol = self.resolve_symbol(stmt.name)
                if self._is_frame_slot(symbol):
                    self._emit_reset(symbol.index)
                self.compile_expr(stmt.expr)
            else:
                self.compile_expr(stmt.expr)
                if self.symbols is not None:
                    self.symbols.define(stmt.name)
                symbol = self.resolve_symbol(stmt.name) if self.symbols is not None else None
                if self._is_frame_slot(symbol):
                    # Reset before storing so that inside loop bodies each
                    # `let` creates a fresh Cell on MAKE_CLOSURE rather than
                    # reusing the Cell left by the previous iteration.
                    self._emit_reset(symbol.index)
            if self._is_frame_slot(symbol):
                self.emit("STORE_LOCAL_IDX", symbol.index)
            else:
                self.emit("STORE", self.resolve_store_name(stmt.name))
            return

        if isinstance(stmt, WorkflowDef):
            if self.symbols is not None:
                self.symbols.define(stmt.name)
            # lower_workflow_ast rewrites the WorkflowDef AST into a MapLit
            # (via _StateRewriter) at compile time, so that state variable
            # access compiles to ordinary map-index bytecode — no special VM
            # opcodes are needed for workflow state.
            self.compile_expr(lower_workflow_ast(stmt))
            self.emit("STORE", self.resolve_store_name(stmt.name))
            return

        if isinstance(stmt, GoalDef):
            if self.symbols is not None:
                self.symbols.define(stmt.name)
            # Same as WorkflowDef above: goal steps are lowered to a MapLit
            # via _StateRewriter before bytecode compilation.
            self.compile_expr(lower_goal_ast(stmt))
            self.emit("STORE", self.resolve_store_name(stmt.name))
            return

        if isinstance(stmt, GoalPursuit):
            if self.symbols is not None:
                self.symbols.define(stmt.name)
            # #409: the stopping-condition form of `goal`. Lowers to a map whose
            # `until` is a nested predicate map rather than compiled code, so the
            # condition stays readable before the goal runs.
            self.compile_expr(lower_goal_pursuit_ast(stmt))
            self.emit("STORE", self.resolve_store_name(stmt.name))
            return

        if isinstance(stmt, DestructureLet):
            # #957: lexical, like `let` -- the value is compiled before the
            # pattern's names exist, so `let [a, b] = [b, a]` swaps.
            self.compile_expr(stmt.expr)
            if self.symbols is not None:
                for name in self.collect_pattern_names(stmt.pattern):
                    self.symbols.define(name)
            temp = self.new_temp()
            if self.symbols is not None:
                self.symbols.define(temp)
            destruct_temp_symbol = self.resolve_symbol(temp) if self.symbols is not None else None
            if destruct_temp_symbol is not None and destruct_temp_symbol.scope == "local" and self.in_function_scope() and destruct_temp_symbol.index is not None:
                self.emit("STORE_LOCAL_IDX", destruct_temp_symbol.index)
            else:
                self.emit("STORE", temp)
            self.destructure_from_name(stmt.pattern, temp)
            return

        if isinstance(stmt, Print):
            self.compile_expr(stmt.expr)
            # #921: the statement is the call; an error it raises (an output
            # limit, say) belongs to `print`, not to its argument.
            self.set_current_loc(stmt)
            self.emit("CALL", "print", 1)
            self.emit("POP")
            return

        if isinstance(stmt, ExprStmt):
            self.compile_expr(stmt.expr)
            self.emit("POP")
            return
        if isinstance(stmt, CheckpointStmt):
            self.compile_expr(stmt.label)
            # The call *is* the statement, so an error it raises points at the
            # `checkpoint` word, not at its label (#180, found writing the guide).
            self.set_current_loc(stmt)
            self.emit("CALL", "__workflow_checkpoint", 1)
            self.emit("POP")
            return

        if isinstance(stmt, Block):
            if self.symbols is not None:
                self.symbols.enter_scope("block")
            for s in stmt.stmts:
                self.compile_stmt(s)
            if self.symbols is not None:
                self.symbols.exit_scope()
            return

        if isinstance(stmt, If):
            self.compile_expr(stmt.cond)
            jmp_false = self.emit("JUMP_IF_FALSE", None)
            self.compile_stmt(stmt.then_branch)

            if stmt.else_branch is not None:
                jmp_end = self.emit("JUMP", None)
                self.patch(jmp_false, "JUMP_IF_FALSE", len(self.code))
                self.compile_stmt(stmt.else_branch)
                self.patch(jmp_end, "JUMP", len(self.code))
            else:
                self.patch(jmp_false, "JUMP_IF_FALSE", len(self.code))
            return

        if isinstance(stmt, While):
            loop_start = len(self.code)
            self.compile_expr(stmt.cond)
            jmp_false = self.emit("JUMP_IF_FALSE", None)
            frame = self._push_loop()
            self.compile_stmt(stmt.body)
            self.loop_stack.pop()
            self.emit("JUMP", loop_start)
            end = len(self.code)
            self.patch(jmp_false, "JUMP_IF_FALSE", end)
            self._patch_loop(frame, break_target=end, continue_target=loop_start)
            return

        if isinstance(stmt, For):
            if self.symbols is not None:
                self.symbols.enter_scope("block")
            if stmt.init is not None:
                self.compile_stmt(stmt.init)
            loop_start = len(self.code)
            loop_cond = stmt.cond if stmt.cond is not None else Bool(True)
            self.compile_expr(loop_cond)
            jmp_false = self.emit("JUMP_IF_FALSE", None)
            frame = self._push_loop()
            self.compile_stmt(stmt.body)
            self.loop_stack.pop()
            # `continue` re-runs the increment (C semantics), so it targets the
            # increment code, not the condition re-test directly.
            continue_target = len(self.code)
            if stmt.inc is not None:
                self.compile_expr(stmt.inc)
                self.emit("POP")
            self.emit("JUMP", loop_start)
            end = len(self.code)
            self.patch(jmp_false, "JUMP_IF_FALSE", end)
            self._patch_loop(frame, break_target=end, continue_target=continue_target)
            if self.symbols is not None:
                self.symbols.exit_scope()
            return

        if isinstance(stmt, ForEach):
            if self.symbols is not None:
                self.symbols.enter_scope("block")
                self.symbols.define(stmt.name)
            self.compile_expr(stmt.iterable)
            self.emit("GET_ITER")
            loop_start = len(self.code)
            iter_next = self.emit("ITER_NEXT", None)
            loop_var_symbol = self.resolve_symbol(stmt.name) if self.symbols is not None else None
            if loop_var_symbol is not None and loop_var_symbol.scope == "local" and self.in_function_scope() and loop_var_symbol.index is not None:
                # Reset the slot to a plain None before writing the new iteration
                # value. This detaches any Cell left by MAKE_CLOSURE in the
                # previous iteration so closures created in each iteration
                # capture an independent Cell (per-iteration binding semantics).
                self._emit_reset(loop_var_symbol.index)
                self.emit("STORE_LOCAL_IDX", loop_var_symbol.index)
            else:
                self.emit("STORE", self.resolve_store_name(stmt.name))
            # break must pop the live iterator (GET_ITER left it on the stack);
            # continue keeps it so the loop-start ITER_NEXT can advance.
            frame = self._push_loop(break_pops=True)
            self.compile_stmt(stmt.body)
            self.loop_stack.pop()
            self.emit("JUMP", loop_start)
            end = len(self.code)
            self.patch(iter_next, "ITER_NEXT", end)
            self._patch_loop(frame, break_target=end, continue_target=loop_start)
            if self.symbols is not None:
                self.symbols.exit_scope()
            return

        if isinstance(stmt, (Break, Continue)):
            kw = "break" if isinstance(stmt, Break) else "continue"
            if not self.loop_stack:
                self.raise_syntax(f"'{kw}' outside a loop", node=stmt)
            frame = self.loop_stack[-1]
            if self.try_depth > frame["try_depth"]:
                self.raise_syntax(
                    f"'{kw}' cannot cross a try/catch/finally boundary",
                    node=stmt,
                )
            if isinstance(stmt, Break):
                if frame["break_pops"]:
                    self.emit("POP")  # discard the live foreach iterator
                frame["breaks"].append(self.emit("JUMP", None))
            else:
                frame["continues"].append(self.emit("JUMP", None))
            return

        if isinstance(stmt, Return):
            if stmt.expr is None:
                self.emit("PUSH_CONST", None)
            else:
                self.compile_expr(stmt.expr)
            self.emit("RETURN")
            return

        if isinstance(stmt, Yield):
            if not self.in_function_scope():
                self.raise_syntax("yield outside function", node=stmt)
            if stmt.expr is None:
                self.emit("PUSH_CONST", None)
            else:
                self.compile_expr(stmt.expr)
            self.emit("YIELD")
            return

        if isinstance(stmt, TryCatch):
            if stmt.catch_block is None:
                # #415: `try { } finally { }` lowers to the rethrowing-catch
                # form -- catch the error into a hidden name and throw it again
                # -- so the VM's SETUP_TRY/FINALLY machinery is untouched and
                # the semantics are exactly the boilerplate the grammar no
                # longer demands. The hidden name is compiler-owned; a user
                # variable of the same name would shadow harmlessly in the
                # catch scope the block below enters.
                rethrow_var = "__finally_rethrow"
                rethrow = Throw(Var(rethrow_var))
                rethrow._tok = stmt._tok
                rethrow._module = stmt._module
                rethrow.expr._tok = stmt._tok
                rethrow.expr._module = stmt._module
                synthetic = Block([rethrow])
                synthetic._tok = stmt._tok
                synthetic._module = stmt._module
                stmt = TryCatch(stmt.try_block, rethrow_var, synthetic, stmt.finally_block)
                stmt._tok = synthetic._tok
                stmt._module = synthetic._module
            has_finally = stmt.finally_block is not None
            # Guard break/continue against jumping out across this boundary: an
            # unstructured JUMP would leave the VM handler_stack entry (and any
            # pending finally) stranded. See the Break/Continue compile guard.
            self.try_depth += 1
            if has_finally:
                setup_idx = self.emit("SETUP_TRY", None, None)
            else:
                setup_idx = self.emit("SETUP_TRY", None)
            self.compile_stmt(stmt.try_block)
            self.emit("POP_TRY")
            if not has_finally:
                jmp_end = self.emit("JUMP", None)
            handler_ip = len(self.code)
            if has_finally:
                self.patch(setup_idx, "SETUP_TRY", handler_ip, None)
            else:
                self.patch(setup_idx, "SETUP_TRY", handler_ip)
            if self.symbols is not None:
                self.symbols.enter_scope("block")
                self.symbols.define(stmt.catch_var)
            catch_var_symbol = self.resolve_symbol(stmt.catch_var) if self.symbols is not None else None
            if catch_var_symbol is not None and catch_var_symbol.scope == "local" and self.in_function_scope() and catch_var_symbol.index is not None:
                self.emit("STORE_LOCAL_IDX", catch_var_symbol.index)
            else:
                self.emit("STORE", self.resolve_store_name(stmt.catch_var))
            self.compile_stmt(stmt.catch_block)
            if self.symbols is not None:
                self.symbols.exit_scope()
            if has_finally:
                jmp_finally = self.emit("JUMP", None)
                finally_ip = len(self.code)
                self.patch(setup_idx, "SETUP_TRY", handler_ip, finally_ip)
                self.patch(jmp_finally, "JUMP", finally_ip)
                self.compile_stmt(stmt.finally_block)
                self.emit("FINALLY_END")
            else:
                self.patch(jmp_end, "JUMP", len(self.code))
            self.try_depth -= 1
            return

        if isinstance(stmt, Throw):
            self.compile_expr(stmt.expr)
            self.emit("THROW")
            return

        if isinstance(stmt, Import):
            if self._in_nested_scope():
                self.raise_syntax(
                    "import statements must be at the top level of a module; "
                    "move this import to the top of the file",
                    node=stmt,
                )
            return

        if isinstance(stmt, Comment):
            return

        if isinstance(stmt, ModuleAlias):
            module = self.current_module or ""
            self.module_aliases.setdefault(module, {})[stmt.alias] = dict(stmt.exports)
            for export_name, qualified_name in stmt.exports.items():
                self.emit("PUSH_CONST", export_name)
                self.emit("LOAD", qualified_name)
            self.emit("BUILD_MODULE", len(stmt.exports))
            self.emit("STORE", stmt.alias)
            return

        if isinstance(stmt, FnDef):
            if self.symbols is not None:
                self.symbols.define_function(stmt.name)
            jump_over = self.emit("JUMP", None)
            internal_name = self.compile_fn_def(stmt, is_nested=True)
            self.patch(jump_over, "JUMP", len(self.code))
            self.set_current_loc(stmt)
            self.emit("MAKE_CLOSURE", internal_name)
            fndef_symbol = self.resolve_symbol(stmt.name) if self.symbols is not None else None
            if fndef_symbol is not None and fndef_symbol.scope == "local" and self.in_function_scope() and fndef_symbol.index is not None:
                self.emit("STORE_LOCAL_IDX", fndef_symbol.index)
            else:
                self.emit("STORE", self.resolve_store_name(stmt.name))
            return

        if isinstance(stmt, ExportList):
            return
        if isinstance(stmt, ExportFrom):
            return
        if isinstance(stmt, ExternDecl):
            # #489: a declaration, not code. It emits nothing -- the host supplies
            # the value, and the call site compiles to the same lookup it did
            # before the declaration existed. Its whole effect is static.
            return

        raise TypeError(f"Unknown stmt node: {stmt!r}")

    def compile_expr(self, expr):
        self.set_current_module(expr)
        self.set_current_loc(expr)
        if isinstance(expr, Int):
            self.emit("PUSH_CONST", expr.v)
            return

        if isinstance(expr, Num):
            self.emit("PUSH_CONST", expr.v)
            return

        if isinstance(expr, Bool):
            self.emit("PUSH_CONST", expr.v)
            return

        if isinstance(expr, Str):
            self.emit("PUSH_CONST", expr.v)
            return

        if isinstance(expr, InterpolatedString):
            push_count = 0
            for part in expr.parts:
                if isinstance(part, StringLiteralPart):
                    self.emit("PUSH_CONST", part.text)
                    push_count += 1
                elif isinstance(part, InterpolationPart):
                    self.compile_expr(part.expression)
                    self.emit("CALL", "str", 1)
                    push_count += 1
            for _ in range(push_count - 1):
                self.emit("ADD")
            return

        if isinstance(expr, Nil):
            self.emit("PUSH_CONST", None)
            return

        if isinstance(expr, Match):
            self.compile_match(expr)
            return

        if isinstance(expr, Var):
            symbol = self.resolve_symbol(expr.name)
            if symbol is not None and symbol.scope == "upvalue":
                self.emit("LOAD_UPVALUE", symbol.index)
                return
            if symbol is not None and symbol.scope == "local" and self.in_function_scope():
                # symbol.index is always non-None here: SymbolTable.define() assigns
                # a slot whenever _current_function_scope() is not None, which is the
                # same condition as in_function_scope(). If this fires it is a compiler bug.
                assert symbol.index is not None, (
                    f"Internal compiler error: local symbol '{expr.name}' has no slot index. "
                    f"This indicates a missing slot assignment in SymbolTable. Please file a bug."
                )
                self.emit("LOAD_LOCAL_IDX", symbol.index)
                return
            self.ensure_name_access(expr.name, node=expr)
            self.emit("LOAD", self.resolve_name(expr.name))
            return

        if isinstance(expr, Attr):
            if isinstance(expr.obj, Var):
                module = self.current_module or ""
                aliases = self.module_aliases.get(module, {})
                if expr.obj.name in aliases:
                    resolved = self.resolve_module_name(expr.obj.name, expr.name, node=expr)
                    self.emit("LOAD", resolved)
                    return
            self.compile_expr(expr.obj)
            self.emit("LOAD_FIELD", expr.name)
            return

        if isinstance(expr, CompoundAssign):
            self.compile_expr(Assign(expr.name, Bin(expr.op, Var(expr.name), expr.expr)))
            return

        if isinstance(expr, Assign):
            symbol = self.resolve_symbol(expr.name)
            if symbol is None and self.symbols is not None:
                # A write the closure cannot reach must not become a new local
                # of the closure, silently (#416, #1101).
                if self.symbols.is_uncapturable_top_level_local(expr.name):
                    self._raise_uncapturable(expr.name, expr)
                self.symbols.define(expr.name)
                symbol = self.resolve_symbol(expr.name)
            self.compile_expr(expr.expr)
            if symbol is not None and symbol.scope == "upvalue":
                self.emit("STORE_UPVALUE", symbol.index)
                self.emit("LOAD_UPVALUE", symbol.index)
                return
            store_name = self.resolve_store_name(expr.name)
            if symbol is not None and symbol.scope == "local" and self.in_function_scope():
                # symbol.index is always non-None here (see Var case above for explanation).
                assert symbol.index is not None, (
                    f"Internal compiler error: local symbol '{expr.name}' has no slot index "
                    f"in Assign expression. Please file a bug."
                )
                self.emit("STORE_LOCAL_IDX", symbol.index)
                self.emit("LOAD_LOCAL_IDX", symbol.index)
            else:
                self.emit("STORE", store_name)
                self.emit("LOAD", store_name)
            return

        if isinstance(expr, Unary):
            self.compile_expr(expr.expr)
            if expr.op == "!":
                self.emit("NOT")
                return
            if expr.op == "-":
                self.emit("NEG")
                return
            raise ValueError(f"Unknown unary operator: {expr.op}")

        if isinstance(expr, Bin):
            if expr.op == "&&":
                self.compile_expr(expr.a)
                jmp_false = self.emit("JUMP_IF_FALSE", None)
                self.compile_expr(expr.b)
                self.emit("TO_BOOL")
                jmp_end = self.emit("JUMP", None)
                false_addr = len(self.code)
                self.emit("PUSH_CONST", False)
                self.patch(jmp_false, "JUMP_IF_FALSE", false_addr)
                self.patch(jmp_end, "JUMP", len(self.code))
                return

            if expr.op == "||":
                self.compile_expr(expr.a)
                jmp_true = self.emit("JUMP_IF_TRUE", None)
                self.compile_expr(expr.b)
                self.emit("TO_BOOL")
                jmp_end = self.emit("JUMP", None)
                true_addr = len(self.code)
                self.emit("PUSH_CONST", True)
                self.patch(jmp_true, "JUMP_IF_TRUE", true_addr)
                self.patch(jmp_end, "JUMP", len(self.code))
                return

            self.compile_expr(expr.a)
            self.compile_expr(expr.b)

            op_map = {
                "+": "ADD",
                "-": "SUB",
                "*": "MUL",
                "/": "DIV",
                "%": "MOD",
                "==": "EQ",
                "!=": "NE",
                "<": "LT",
                ">": "GT",
                "<=": "LE",
                ">=": "GE",
            }

            if expr.op not in op_map:
                raise ValueError(f"Unknown operator: {expr.op}")

            self.emit(op_map[expr.op])
            return

        if isinstance(expr, ListLit):
            for item in expr.items:
                self.compile_expr(item)
            self.emit("BUILD_LIST", len(expr.items))
            return

        if isinstance(expr, MapLit):
            for key_expr, value_expr in expr.items:
                self.compile_expr(key_expr)
                self.compile_expr(value_expr)
            self.emit("BUILD_MAP", len(expr.items))
            return

        if isinstance(expr, Index):
            self.compile_expr(expr.seq)
            self.compile_expr(expr.index)
            self.emit("INDEX")
            return

        if isinstance(expr, IndexAssign):
            self.compile_expr(expr.seq)
            self.compile_expr(expr.index)
            self.compile_expr(expr.value)
            self.emit("INDEX_SET")
            return

        if isinstance(expr, FieldAssign):
            self.compile_expr(expr.obj)
            self.compile_expr(expr.value)
            self.emit("STORE_FIELD", expr.name)
            return

        if isinstance(expr, RecordLiteral):
            for key, value in expr.fields:
                self.emit("PUSH_CONST", key)
                self.compile_expr(value)
            self.emit("BUILD_RECORD", len(expr.fields))
            return

        if isinstance(expr, Call):
            if isinstance(expr.callee, Var):
                symbol = self.resolve_symbol(expr.callee.name)
                if symbol is not None:
                    if symbol.scope in {"local", "upvalue"} or (symbol.scope == "global" and not symbol.is_function):
                        if symbol.scope == "upvalue":
                            self.emit("LOAD_UPVALUE", symbol.index)
                        elif symbol.scope == "local" and self.in_function_scope():
                            # symbol.index is always non-None here (see Var case above for explanation).
                            assert symbol.index is not None, (
                                f"Internal compiler error: local symbol '{expr.callee.name}' has no "
                                f"slot index in Call expression. Please file a bug."
                            )
                            self.emit("LOAD_LOCAL_IDX", symbol.index)
                        else:
                            self.emit("LOAD", self.resolve_name(expr.callee.name))
                        for arg in expr.args:
                            self.compile_expr(arg)
                        self.set_call_loc(expr)
                        self.emit("CALL_VALUE", len(expr.args))
                        return
                for arg in expr.args:
                    self.compile_expr(arg)
                self.ensure_name_access(expr.callee.name, node=expr)
                self.set_call_loc(expr)
                self.emit("CALL", self.resolve_name(expr.callee.name), len(expr.args))
                return
            if isinstance(expr.callee, Attr) and isinstance(expr.callee.obj, Var):
                module = self.current_module or ""
                aliases = self.module_aliases.get(module, {})
                if expr.callee.obj.name in aliases:
                    for arg in expr.args:
                        self.compile_expr(arg)
                    resolved = self.resolve_module_name(expr.callee.obj.name, expr.callee.name, node=expr)
                    self.set_call_loc(expr)
                    self.emit("CALL", resolved, len(expr.args))
                    return
            if isinstance(expr.callee, Attr):
                self.compile_expr(expr.callee.obj)
                for arg in expr.args:
                    self.compile_expr(arg)
                self.set_call_loc(expr)
                self.emit("CALL_METHOD", expr.callee.name, len(expr.args))
                return
            self.compile_expr(expr.callee)
            for arg in expr.args:
                self.compile_expr(arg)
            self.set_call_loc(expr)
            self.emit("CALL_VALUE", len(expr.args))
            return

        if isinstance(expr, FnExpr):
            jump_over = self.emit("JUMP", None)
            self.fn_counter += 1
            anon_name = f"__anon_{self.fn_counter}"
            internal_name = self.compile_fn_def(
                FnDef(anon_name, expr.params, expr.body, return_type=expr.return_type,
                      step_owner=expr.step_owner),
                is_nested=True,
            )
            self.patch(jump_over, "JUMP", len(self.code))
            self.emit("MAKE_CLOSURE", internal_name)
            return

        raise TypeError(f"Unknown expr node: {expr!r}")

    def collect_pattern_names(self, pattern) -> list[str]:
        """Delegates: one implementation lives in `ast_nodes` (#602)."""
        return pattern_names(pattern)

    def destructure_from_name(self, pattern, temp_name: str) -> None:
        temp_symbol = self.resolve_symbol(temp_name) if self.symbols is not None else None
        if temp_symbol is not None and temp_symbol.scope == "local" and self.in_function_scope() and temp_symbol.index is not None:
            self.emit("LOAD_LOCAL_IDX", temp_symbol.index)
        else:
            self.emit("LOAD", temp_name)
        self.destructure_from_stack(pattern)

    def destructure_from_stack(self, pattern) -> None:
        if isinstance(pattern, VarPattern):
            symbol = self.resolve_symbol(pattern.name) if self.symbols is not None else None
            if symbol is not None and symbol.scope == "local" and self.in_function_scope() and symbol.index is not None:
                self.emit("STORE_LOCAL_IDX", symbol.index)
            else:
                self.emit("STORE", self.resolve_store_name(pattern.name))
            return
        temp = self.new_temp()
        if self.symbols is not None:
            self.symbols.define(temp)
        temp_symbol = self.resolve_symbol(temp) if self.symbols is not None else None
        if temp_symbol is not None and temp_symbol.scope == "local" and self.in_function_scope() and temp_symbol.index is not None:
            self.emit("STORE_LOCAL_IDX", temp_symbol.index)
        else:
            self.emit("STORE", temp)
        if isinstance(pattern, ListPattern):
            for idx, item in enumerate(pattern.elements):
                if temp_symbol is not None and temp_symbol.scope == "local" and self.in_function_scope() and temp_symbol.index is not None:
                    self.emit("LOAD_LOCAL_IDX", temp_symbol.index)
                else:
                    self.emit("LOAD", temp)
                self.emit("PUSH_CONST", float(idx))
                self.emit("INDEX")
                self.destructure_from_stack(item)
            return
        if isinstance(pattern, RecordPattern):
            for key, value in pattern.fields:
                if temp_symbol is not None and temp_symbol.scope == "local" and self.in_function_scope() and temp_symbol.index is not None:
                    self.emit("LOAD_LOCAL_IDX", temp_symbol.index)
                else:
                    self.emit("LOAD", temp)
                self.emit("LOAD_FIELD", key)
                self.destructure_from_stack(value)
            return

    def param_names(self, params: list[Param]) -> list[str]:
        return [param.name for param in params]


def display_name(name: str) -> str:
    if "__fn" in name:
        name = name.split("__fn", 1)[0]
    if name.startswith("__mod") and "__" in name[5:]:
        parts = name.split("__", 2)
        if len(parts) == 3 and parts[2]:
            return parts[2]
    return name


def format_loc(loc: tuple[str | None, int | None, int | None]) -> str | None:
    path, line, col = loc
    if path and line is not None and col is not None:
        return f"{path}:{line}:{col}"
    if path:
        return path
    if line is not None and col is not None:
        return f"{line}:{col}"
    return None


def format_bytecode(
    code: list[tuple] | dict,
    code_locs: list[tuple[str | None, int | None, int | None]],
    functions: dict[str, FunctionInfo],
) -> str:
    _version, instructions = normalize_bytecode(code)
    lines, _structured = _format_bytecode_ranges(instructions, code_locs, functions, structured=False)
    return "\n".join(lines)


def build_disassembly(
    code: list[tuple] | dict,
    code_locs: list[tuple[str | None, int | None, int | None]],
    functions: dict[str, FunctionInfo],
) -> tuple[str, list[str], list[dict]]:
    _version, instructions = normalize_bytecode(code)
    lines, structured = _format_bytecode_ranges(instructions, code_locs, functions, structured=True)
    return "\n".join(lines), lines, structured


def _format_bytecode_ranges(
    code: list[tuple],
    code_locs: list[tuple[str | None, int | None, int | None]],
    functions: dict[str, FunctionInfo],
    *,
    structured: bool,
) -> tuple[list[str], list[dict]]:
    lines: list[str] = []
    structured_out: list[dict] = []
    main_addr = 0
    if code and code[0][0] == "JUMP":
        main_addr = code[0][1]

    fn_list = sorted(functions.values(), key=lambda f: f.addr)
    fn_starts = [fn.addr for fn in fn_list]
    fn_ranges: list[tuple[str, int, int]] = []
    for idx, fn in enumerate(fn_list):
        start = fn.addr
        end = fn_list[idx + 1].addr if idx + 1 < len(fn_list) else main_addr
        fn_ranges.append((display_name(fn.name), start, end))

    # (header, start, end, base). #1083: each header is printed with its own
    # instructions -- every header used to be printed first and every body
    # after, so all of them sat under `Function main:` -- and the text listing
    # numbers instructions by their absolute index, the number a jump operand
    # names. Numbering each section from 0 made `JUMP_IF_FALSE 8` point at the
    # line displayed as 7. `base` survives only for the structured form's
    # section-relative `offset`.
    ranges: list[tuple[str, int, int, int]] = []
    if fn_starts:
        init_end = fn_starts[0]
        if init_end > 0:
            ranges.append(("Program init:", 0, init_end, 0))

    for name, start, end in fn_ranges:
        ranges.append((f"Function {name}:", start, end, start))

    if main_addr < len(code):
        ranges.append(("Function main:", main_addr, len(code), main_addr))

    for header, start, end, base in ranges:
        lines.append(header)
        lines.extend(_format_range(code, code_locs, start, end))
        if structured:
            structured_out.extend(_format_structured_range(code, code_locs, start, end, base=base))

    return lines, structured_out


def _format_structured_range(
    code: list[tuple],
    code_locs: list[tuple[str | None, int | None, int | None]],
    start: int,
    end: int,
    *,
    base: int,
) -> list[dict]:
    out: list[dict] = []
    for ip in range(start, end):
        instr = code[ip]
        op = instr[0]
        operands = instr[1:]
        if len(operands) == 0:
            arg = None
        elif len(operands) == 1:
            arg = operands[0]
        else:
            arg = list(operands)
        # `offset` is within the function; `ip` is the absolute index a jump
        # operand names (#1083).
        entry = {"offset": ip - base, "ip": ip, "opcode": op, "arg": arg}
        if ip < len(code_locs):
            _path, line, col = code_locs[ip]
            if line is not None and col is not None:
                entry["line"] = line
                entry["column"] = col
        out.append(entry)
    return out


def _format_range(
    code: list[tuple],
    code_locs: list[tuple[str | None, int | None, int | None]],
    start: int,
    end: int,
    base: int = 0,
) -> list[str]:
    out: list[str] = []
    for ip in range(start, end):
        instr = code[ip]
        op = instr[0]
        operands = instr[1:]
        formatted_ops = []
        for value in operands:
            if isinstance(value, str):
                formatted_ops.append(value)
            else:
                formatted_ops.append(repr(value))
        op_text = " ".join([op] + formatted_ops) if formatted_ops else op
        loc_text = format_loc(code_locs[ip]) if ip < len(code_locs) else None
        if loc_text:
            out.append(f"  {ip - base}: {op_text}  ({loc_text})")
        else:
            out.append(f"  {ip - base}: {op_text}")
    return out
