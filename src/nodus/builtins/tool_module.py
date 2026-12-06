"""std:tool — Tool registry builtins for Nodus VM (v4.0 Design Doc 06)."""

import re
import sys

from nodus.runtime.schema_contract import (
    as_dict as _as_dict,
    normalize_runtime_schema as _normalize_schema,
    validate_args as _validate_args,
    validate_return as _validate_return,
)
from nodus.vm.types import Closure, Record
from nodus_lang_schema.contracts import VALID_EFFECTS
from nodus.vm.vm_chain import root_vm as _root_vm

_TOOL_NAME_RE = re.compile(r'^[a-z0-9][a-z0-9_.\-]*$')
_TOOL_NAME_MAX_LEN = 200

# Every Nodus type name, and the JSON Schema type it becomes.
#
# #479: this used to be a private list of seven, which made it a *third*
# enumeration of the language's type vocabulary alongside `TYPE_NAMES` and the
# parser -- and it had already drifted: `record` and `function` were missing, so
# neither could be named in a tool schema. `tests/closed_issues/issue_479.py`
# pins it against `TYPE_NAMES` so a tenth type cannot be added in one place and
# missed here.
#
# `record` maps to `object` like `map`, because JSON Schema has no finer notion
# and the checker does not tell them apart either (see `is_assignable`).
# `function` has no JSON Schema type at all -- a callable does not cross a
# process boundary -- so it is named and refused rather than silently absent.
# The effect vocabulary is `HandlerContract`'s, not this module's (#685).
#
# It was enumerated here as well, and the two sets agreed -- by coincidence, not
# by construction. `HandlerContract` calls itself the unified contract for every
# handler surface (tools, syscalls, extension tools), so a private copy in the
# tool registry meant adding an effect took two edits, and missing one would let
# `tool.register()` accept an effect the contract rejects, or the reverse.
#
# Found by `nodus_gate --shapes` on the first run of its equal-enumeration
# detector -- and note the comment directly above: #479 made exactly this fix to
# the *type* vocabulary in this same file, and left its neighbour. That is the
# whole argument for detecting the pre-drift state: the fix is one import, and
# only while the two still agree.
_VALID_EFFECTS = VALID_EFFECTS


def _validate_tool_name(name):
    """Return error message if invalid, else None."""
    if not isinstance(name, str) or not name:
        return "tool name must be a non-empty string"
    if "." not in name:
        return f"tool name '{name}' must use dotted namespacing (e.g. 'myapp.tool_name')"
    if not _TOOL_NAME_RE.match(name):
        return f"tool name '{name}' contains invalid characters (allowed: [a-z0-9_.-], must start with letter or digit)"
    return None


def _handler_arity_error(handler, tool_name: str) -> str | None:
    """Refuse a handler the registry could never invoke (#479).

    **A tool handler takes exactly one parameter: the args record.**
    `tool_invoke` calls `run_closure(handler, [args])` -- one argument, always --
    so a handler declaring two or more can never run. Registration accepted them
    anyway, and the failure surfaced at *call* time as a bare `Stack underflow`
    naming the handler, with nothing to connect it to the registration.

    This is what "check the declaration against the handler" means on this
    surface. #479 asks for the schema to be *derived* from the handler's
    parameters, but that describes a shape this registry does not have: the
    schema names the keys of the single args record, and a signature cannot
    carry those. The one thing the signature genuinely says -- how many
    arguments the handler accepts -- is the thing that was going unchecked.
    """
    closure = getattr(handler, "closure", handler)
    function = getattr(closure, "function", None)
    if function is None:
        return None
    params = list(getattr(function, "params", []) or [])
    if len(params) == 1:
        return None
    if not params:
        return (
            f"tool '{tool_name}' handler takes no parameters, but a handler is "
            f"always called with one argument: the args record. Declare it, e.g. "
            f"`fn handler(args) {{ ... }}`."
        )
    return (
        f"tool '{tool_name}' handler declares {len(params)} parameters "
        f"({', '.join(repr(n) for n in params)}), but a handler is called with "
        f"exactly one argument: the args record. Take one parameter and read the "
        f"fields from it, e.g. `fn handler(args) {{ ... args.{params[0]} ... }}`."
    )


def _to_host_value(value):
    """Translate Nodus runtime value to Python value for Python-callable handlers."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, float):
        # Convert whole-number floats to int (Nodus uses float for numeric literals)
        return int(value) if value.is_integer() else value
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        return [_to_host_value(item) for item in value]
    if isinstance(value, Record):
        result = {str(k): _to_host_value(v) for k, v in value.fields.items()}
        if value.kind == "error":
            result["__nodus_err__"] = True
        return result
    if isinstance(value, dict):
        return {str(k): _to_host_value(v) for k, v in value.items()}
    return value


def _to_runtime_value(value):
    """Translate Python value to Nodus runtime value (dicts become Records for dot-access)."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, list):
        return [_to_runtime_value(item) for item in value]
    if isinstance(value, dict):
        return Record({str(k): _to_runtime_value(v) for k, v in value.items()})
    return value
def _validate_effects(effects_raw):
    """Return (normalized_list, error_msg_or_None)."""
    if effects_raw is None:
        return ["pure"], None
    if not isinstance(effects_raw, list):
        return None, "effects must be a list"
    if not effects_raw:
        return ["pure"], None
    for e in effects_raw:
        if not isinstance(e, str):
            return None, "each effect must be a string"
        if e not in _VALID_EFFECTS:
            allowed = ", ".join(sorted(_VALID_EFFECTS))
            return None, f"unknown effect {e!r} (allowed: {allowed})"
    if "pure" in effects_raw and len(effects_raw) > 1:
        return None, "'pure' cannot be combined with other effects"
    return list(effects_raw), None


def _entry_for_nodus(entry: dict) -> Record:
    """Return entry as a Record safe to return to Nodus.

    Excludes internal-only keys and `handler` (#1164): a host tool's handler is
    the host's Python callable, which rendered into guest output as
    `<function ... at 0x...>`, naming the function and an address. A guest has
    nothing to do with a handler through this record; it calls `tool_invoke`.
    """
    fields = {k: v for k, v in entry.items() if not k.startswith("_") and k != "handler"}
    return Record(fields, kind="record")


def _is_host_entry(entry: dict) -> bool:
    """A host tool: its handler is a Python callable. A guest's is a Closure."""
    return not isinstance(entry.get("handler"), Closure)


def _hidden_from_guest(rvm, entry: dict) -> bool:
    """#1164: the one answer to "may this guest see this registry entry?".

    A host-registered tool is the host's tool surface, and `extensions=`
    without `"tool"` withholds that surface: it cannot be invoked
    (GHSA-23q4-82vg-4x2v), and it is not listed, looked up, reported by
    `tool_has`, unregistered or shadowed either. Every `tool_*` builtin asks
    this, so no verb can describe what another refuses. Guest-registered tools
    are always visible: they run guest code and confer nothing.
    """
    if not _is_host_entry(entry):
        return False
    from nodus.runtime.capability import withheld_domain_groups

    return "tool" in withheld_domain_groups(rvm)


def _guest_entry(rvm, name: str) -> dict | None:
    """The entry for *name* as this guest may see it, or None."""
    with rvm._tool_registry_lock:
        entry = rvm.tool_registry.get(name)
    if entry is None or _hidden_from_guest(rvm, entry):
        return None
    return entry


def register(vm, registry) -> None:
    """Register tool_* builtins onto the registry."""

    def builtin_tool_register(meta):
        rvm = _root_vm(vm)
        d = _as_dict(meta)
        if d is None:
            return rvm.make_err("tool_error", "tool.register: metadata must be a map", payload={
                "category": "invalid_metadata", "name": None, "details": "metadata must be a map",
            })
        name = d.get("name")
        name_err = _validate_tool_name(name)
        if name_err:
            category = "invalid_name" if isinstance(name, str) else "invalid_metadata"
            return rvm.make_err("tool_error", f"tool.register: {name_err}", payload={
                "category": category, "name": name, "details": name_err,
            })
        handler = d.get("handler")
        if handler is None:
            return rvm.make_err("tool_error", "tool.register: 'handler' is required", payload={
                "category": "invalid_metadata", "name": name,
                "details": "missing required field 'handler'",
            })
        desc = d.get("description")
        if not isinstance(desc, str) or not desc:
            return rvm.make_err(
                "tool_error",
                "tool.register: 'description' must be a non-empty string",
                payload={
                    "category": "invalid_metadata", "name": name,
                    "details": "missing or invalid 'description'",
                },
            )
        schema_raw = _as_dict(d.get("schema")) or {}
        schema, schema_err = _normalize_schema(schema_raw)
        if schema_err:
            return rvm.make_err("tool_error", f"tool.register: invalid schema: {schema_err}", payload={
                "category": "invalid_metadata", "name": name, "details": schema_err,
            })
        returns_raw = _as_dict(d.get("returns_schema")) or {}
        returns_schema, returns_err = _normalize_schema(returns_raw)
        if returns_err:
            return rvm.make_err("tool_error", f"tool.register: invalid returns_schema: {returns_err}", payload={
                "category": "invalid_metadata", "name": name, "details": returns_err,
            })

        # #479: refuse a handler this registry could never invoke. See
        # `_handler_arity_error` for why arity -- not a derived schema -- is the
        # thing the signature can actually check here.
        arity_err = _handler_arity_error(handler, name)
        if arity_err:
            return rvm.make_err(
                "tool_error",
                f"tool.register: {arity_err}",
                payload={
                    "category": "invalid_handler", "name": name,
                    "details": arity_err,
                },
            )

        effects_raw = d.get("effects")
        if isinstance(effects_raw, list):
            effects_raw = [e for e in effects_raw]
        effects, effects_err = _validate_effects(effects_raw)
        if effects_err:
            return rvm.make_err("tool_error", f"tool.register: invalid effects: {effects_err}", payload={
                "category": "invalid_metadata", "name": name, "details": effects_err,
            })
        if len(name) > _TOOL_NAME_MAX_LEN:
            print(
                f"Warning: tool name exceeds {_TOOL_NAME_MAX_LEN} characters.",
                file=sys.stderr,
            )
        tags_raw = d.get("tags")
        tags = list(tags_raw) if isinstance(tags_raw, list) else []
        meta_raw = _as_dict(d.get("metadata")) or {}
        entry = {
            "name": name,
            "handler": handler,
            "description": desc,
            "schema": schema,
            "returns_schema": returns_schema,
            "effects": effects,
            "version": d.get("version") or "1.0.0",
            "tags": tags,
            "deprecated": bool(d.get("deprecated", False)),
            "metadata": meta_raw,
            "_handler_code": rvm.code,
            "_handler_functions": rvm.functions,
            "_handler_code_locs": rvm.code_locs,
            "_handler_globals": rvm.globals,
        }
        with rvm._tool_registry_lock:
            if name in rvm.tool_registry:
                existing = rvm.tool_registry[name]
                if _hidden_from_guest(rvm, existing):
                    # #1164: refused, since replacing it would put guest code
                    # behind the host's own `tool_registry.invoke(name)`, and
                    # refused without the host's description.
                    return rvm.make_err(
                        "tool_error",
                        f"Tool '{name}' is already registered",
                        payload={"category": "registration_conflict", "name": name, "details": None},
                    )
                return rvm.make_err(
                    "tool_error",
                    f"Tool '{name}' is already registered",
                    payload={
                        "category": "registration_conflict",
                        "name": name,
                        "details": {
                            "existing_description": existing["description"],
                            "attempted_description": desc,
                        },
                    },
                )
            rvm.tool_registry[name] = entry
        return _entry_for_nodus(entry)

    def builtin_tool_unregister(name):
        rvm = _root_vm(vm)
        if not isinstance(name, str):
            return rvm.make_err("tool_error", "tool.unregister: name must be a string", payload={
                "category": "invalid_metadata", "name": None, "details": "name must be a string",
            })
        with rvm._tool_registry_lock:
            entry = rvm.tool_registry.get(name)
            if entry is not None and _hidden_from_guest(rvm, entry):
                entry = None
            elif entry is not None:
                del rvm.tool_registry[name]
        if entry is None:
            return rvm.make_err("tool_error", f"Tool '{name}' is not registered", payload={
                "category": "tool_not_found", "name": name, "details": None,
            })
        rvm._tool_deprecated_warned.discard(name)
        return _entry_for_nodus(entry)

    def builtin_tool_invoke(name, args=None):
        rvm = _root_vm(vm)
        if not isinstance(name, str):
            return rvm.make_err("tool_error", "tool.invoke: name must be a string", payload={
                "category": "invalid_metadata", "name": None, "details": "name must be a string",
            })
        with rvm._tool_registry_lock:
            entry = rvm.tool_registry.get(name)
        if entry is None:
            return rvm.make_err("tool_error", f"Tool '{name}' is not registered", payload={
                "category": "tool_not_found", "name": name, "details": None,
            })
        if _hidden_from_guest(rvm, entry):
            # GHSA-23q4-82vg-4x2v: the host's tool surface, withheld. Refused
            # here, before the schema is checked, so a validation message cannot
            # describe the tool (#1164). Raises the group's own refusal.
            from nodus.runtime.capability import refuse_withheld_group

            refuse_withheld_group(rvm, "tool")
        if args is None:
            args = {}
        schema = entry.get("schema") or {}
        if schema:
            schema_err = _validate_args(args, schema)
            if schema_err:
                return rvm.make_err(
                    "tool_error",
                    f"Tool '{name}': schema validation failed: {schema_err}",
                    payload={
                        "category": "schema_mismatch", "name": name, "details": schema_err,
                    },
                )
        if entry.get("deprecated") and name not in rvm._tool_deprecated_warned:
            rvm._tool_deprecated_warned.add(name)
            print(
                f"Warning: tool '{name}' is deprecated."
                " (This warning is shown once per VM instance.)",
                file=sys.stderr,
            )
        handler = entry["handler"]
        if isinstance(handler, Closure):
            handler_code = entry.get("_handler_code")
            if handler_code is not None and handler_code is not rvm.code:
                from nodus.vm.vm import VM
                child_vm = VM(
                    handler_code,
                    entry["_handler_functions"],
                    code_locs=entry.get("_handler_code_locs"),
                    module_globals=entry.get("_handler_globals"),
                    allowed_paths=rvm.allowed_paths,
                    writable_paths=getattr(rvm, "writable_paths", None),
                    fs_root=rvm.fs_root,
                    allow_subprocess=getattr(rvm, "allow_subprocess", True),
                    allow_network=getattr(rvm, "allow_network", True),
                    allow_env=getattr(rvm, "allow_env", True),
                    allowed_commands=getattr(rvm, "allowed_commands", None),
                    allowed_hosts=getattr(rvm, "allowed_hosts", None),
                )
                # #405, #868: see module.py. A tool handler is not a way out of
                # the caller's authority, its host wiring or its bounds.
                from nodus.runtime.capability import charge_run_bounds, derive_child_vm  # noqa: E402

                derive_child_vm(child_vm, rvm)
                setattr(child_vm, "_caller_vm", rvm)
                try:
                    result = child_vm.run_closure_for(vm, handler, [args])
                finally:
                    charge_run_bounds(child_vm, rvm)
            else:
                result = rvm.run_closure_for(vm, handler, [args])
        elif callable(handler):
            # A host tool. Withheld ones were refused above (`_hidden_from_guest`).
            host_args = _to_host_value(args)
            result = handler(host_args)
            result = _to_runtime_value(result)
        else:
            return rvm.make_err("tool_error", f"Tool '{name}': handler is not callable", payload={
                "category": "handler_error", "name": name, "details": "handler is not callable",
            })
        returns_schema = entry.get("returns_schema") or {}
        if returns_schema:
            return_err = _validate_return(result, returns_schema)
            if return_err:
                return rvm.make_err(
                    "tool_error",
                    f"Tool '{name}': contract violation: {return_err}",
                    payload={
                        "category": "contract_violation",
                        "name": name,
                        "details": return_err,
                    },
                )
        return result

    def builtin_tool_lookup(name):
        rvm = _root_vm(vm)
        if not isinstance(name, str):
            return rvm.make_err("tool_error", "tool.lookup: name must be a string", payload={
                "category": "invalid_metadata", "name": None, "details": "name must be a string",
            })
        entry = _guest_entry(rvm, name)
        if entry is None:
            return rvm.make_err("tool_error", f"Tool '{name}' is not registered", payload={
                "category": "tool_not_found", "name": name, "details": None,
            })
        return _entry_for_nodus(entry)

    def builtin_tool_list(filter_map=None):
        rvm = _root_vm(vm)
        with rvm._tool_registry_lock:
            all_entries = list(rvm.tool_registry.values())
        all_entries = [e for e in all_entries if not _hidden_from_guest(rvm, e)]
        if filter_map is None:
            return [_entry_for_nodus(e) for e in all_entries]
        f = _as_dict(filter_map)
        if f is None:
            return [_entry_for_nodus(e) for e in all_entries]
        results = []
        for entry in all_entries:
            if "namespace" in f:
                ns = str(f["namespace"])
                if not entry["name"].startswith(ns + "."):
                    continue
            if "tag" in f:
                tag = f["tag"]
                if tag not in entry.get("tags", []):
                    continue
            if "deprecated" in f:
                want = bool(f["deprecated"])
                if bool(entry.get("deprecated", False)) != want:
                    continue
            results.append(_entry_for_nodus(entry))
        return results

    def builtin_tool_has(name):
        rvm = _root_vm(vm)
        if not isinstance(name, str):
            return False
        return _guest_entry(rvm, name) is not None

    registry.add("tool_register", 1, builtin_tool_register)
    registry.add("tool_unregister", 1, builtin_tool_unregister)
    registry.add("tool_invoke", (1, 2), builtin_tool_invoke)
    registry.add("tool_lookup", 1, builtin_tool_lookup)
    registry.add("tool_list", (0, 1), builtin_tool_list)
    registry.add("tool_has", 1, builtin_tool_has)
