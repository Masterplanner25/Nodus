"""BuiltinRegistry: collects builtin function registrations from category modules."""

from nodus.builtins.nodus_builtins import BuiltinInfo
from nodus.runtime.capability import GATED_BUILTINS, GatedBuiltinGroup


#: The module that registers each gated group's real builtins.
_GATED_MODULES: dict[str, str] = {
    "allow_env": "env",
    "allow_network": "http_module",
    "allow_subprocess": "subprocess_module",
}


def _denied_reason(what: str, grant: str, serve_grant: str | None = None) -> str:
    """Say how to grant the capability, not merely that it is absent.

    `NodusRuntime` denies these by default (#405 stage 5), so most readers of
    this message never set the flag to False — it was off before they arrived,
    and the useful thing to tell them is how to turn it on.

    `grant` is the whole phrase rather than a flag name, because a domain
    extension is granted by a list rather than a boolean (#167) and both kinds of
    group are withheld through the same stub. One sentence, each group type
    supplying its own half of it.

    #1071: the refusal is the same on `nodus serve`, whose operator grants with
    a flag, not a keyword. `serve_grant` names that flag *inside* the sentence
    rather than replacing it: `grant` (`allow_env=True`) is the denial
    contract embedders and downstream confinement tests match on.
    """
    where = f" (nodus serve: {serve_grant})" if serve_grant else ""
    return f"{what} is not granted; pass {grant} to NodusRuntime{where} to allow it"


def _make_blocked_stub(vm, reason: str, capability: str | None = None):
    """Return a callable that raises a sandbox error for any number of args.

    #405: it now also records the refusal on the event bus. Until this, a denial
    was *raised* and nothing else — so "what did this program try to do that it
    was not allowed to?" had no answer, which is the question an operator running
    generated code actually has. The registration-time gates below
    (`allow_subprocess=False` and friends) are the oldest capability mechanism in
    the runtime and were the least visible.
    """
    def _blocked(*_args):
        from nodus.runtime.capability import CapabilityRequest, emit_denied

        emit_denied(
            getattr(vm, "event_bus", None),
            CapabilityRequest(capability=capability, target=reason, kind="builtin"),
            reason,
        )
        vm.runtime_error("sandbox", f"Blocked: {reason}")

    # #87: an explicit marker so `runtime.capabilities()` can tell a withheld
    # group from a granted one. Sniffing `__name__ == "_blocked"` would work
    # today and break the first time someone renames this function.
    # setattr rather than attribute assignment: mypy rejects adding an attribute
    # to a function object, and a `type: ignore` here would be flagged unused on
    # the runner that type-checks CI.
    setattr(_blocked, "nodus_blocked_capability", capability or True)
    return _blocked


class BuiltinRegistry:
    """Collects builtin function registrations from category modules.

    VM.__init__ instantiates one BuiltinRegistry, calls register_all(vm) which
    delegates to each category module's register(vm, registry) function, then
    merges .entries into self.builtins.
    """

    def __init__(self) -> None:
        self._entries: dict[str, BuiltinInfo] = {}

    def add(self, name: str, arity: int | tuple, fn) -> None:
        """Register a single builtin by name, arity, and callable."""
        self._entries[name] = BuiltinInfo(name, arity, fn)

    def block_group(self, vm, group: GatedBuiltinGroup) -> None:
        """Register refusing stubs for every builtin in a withheld capability group.

        The names, arity and denial wording all come from `GATED_BUILTINS`, so the
        gate and the published surface cannot disagree: there is one list, and both
        this and any embedder enumerating the gated builtins read it.
        """
        blocked = _make_blocked_stub(
            vm,
            _denied_reason(group.description, group.grant, group.serve_grant),
            group.capability,
        )
        for name in group.names:
            self.add(name, group.arity, blocked)

    @property
    def entries(self) -> dict[str, BuiltinInfo]:
        return self._entries

    def register_gated_group(self, vm, flag: str) -> None:
        """Install the real builtins for *flag*'s group, or its refusing stubs.

        The one place that decision is made. `register_all` calls it at
        construction, and the VM's `allow_*` setters call it whenever a flag
        changes afterwards. Before that second caller existed, a flag assigned
        after construction changed the attribute and left the other group
        installed, which is how `nodus serve` came to run `subprocess_run(...)`
        for submitted code while refusing `import "std:subprocess"`.
        """
        if getattr(vm, flag, True):
            import importlib

            module = importlib.import_module(f"nodus.builtins.{_GATED_MODULES[flag]}")
            module.register(vm, self)
        else:
            self.block_group(vm, GATED_BUILTINS[flag])

    def register_all(self, vm) -> None:
        """Register all extracted builtin category groups onto this registry.

        Called by VM.__init__ before execution begins.  Each category module's
        register(vm, registry) is invoked here so all extracted builtins are
        available to the VM.

        Category module imports are deferred (not module-level) to avoid
        circular imports — the category modules reference VM helper types.
        """
        from nodus.builtins import io as _io
        _io.register(vm, self)
        from nodus.builtins import math as _math_builtins
        _math_builtins.register(vm, self)
        from nodus.builtins import coroutine as _coroutine
        _coroutine.register(vm, self)
        from nodus.builtins import collections as _collections
        _collections.register(vm, self)
        self.register_gated_group(vm, "allow_env")
        from nodus.builtins import time_module as _time
        _time.register(vm, self)
        from nodus.builtins import hash_module as _hash
        _hash.register(vm, self)
        from nodus.builtins import encoding_module as _encoding
        _encoding.register(vm, self)
        from nodus.builtins import secrets_module as _secrets
        _secrets.register(vm, self)
        self.register_gated_group(vm, "allow_network")
        self.register_gated_group(vm, "allow_subprocess")
        from nodus.builtins import tool_module as _tool
        _tool.register(vm, self)
        from nodus.builtins import test_module as _test
        _test.register(vm, self)
        from nodus.builtins import identity_module as _identity
        _identity.register(vm, self)
        from nodus.builtins import memory_module as _memory
        _memory.register(vm, self)
        from nodus.builtins import effects_module as _effects
        _effects.register(vm, self)
        from nodus.builtins import retry_module as _retry
        _retry.register(vm, self)
        from nodus.builtins import circuit_breaker_module as _cb
        _cb.register(vm, self)
