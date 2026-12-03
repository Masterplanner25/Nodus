"""Retry stdlib builtins — wraps nodus-retry (optional dep)."""

from __future__ import annotations

try:
    from nodus_retry import execute_with_retry, RetryPolicy
    from nodus_retry import policy as _retry_policy_module
    _RETRY_AVAILABLE = True
except ImportError:
    _RETRY_AVAILABLE = False

from nodus.vm.types import Closure, _ClosureProxy

_DEPENDENCY_ERR = {"kind": "dependency_error", "message": "nodus-retry package not installed"}


def _named_policies() -> dict[str, "RetryPolicy"]:
    """nodus-retry's named policies, by lower-case name (#1111).

    Read from the package rather than listed here, so a policy nodus-retry adds
    is available without a nodus-lang release, and none can be named here that
    the installed version does not have.
    """
    return {
        attr.lower(): value
        for attr, value in vars(_retry_policy_module).items()
        if attr.isupper() and not attr.startswith("_") and isinstance(value, RetryPolicy)
    }


def _policy_from_map(policy_map: dict) -> "RetryPolicy":
    if not _RETRY_AVAILABLE:
        raise ImportError("nodus-retry not available")
    if "name" in policy_map:
        # #1111: this called `resolve_retry_policy(name.upper())`, which is
        # keyword-only and takes an execution type, not a policy name, so every
        # named policy failed with a Python TypeError.
        name = policy_map["name"]
        named = _named_policies()
        if not isinstance(name, str) or name.lower() not in named:
            raise ValueError(f"unknown policy name {name!r}; known: {', '.join(sorted(named))}")
        others = sorted(str(k) for k in policy_map if k != "name")
        if others:
            raise ValueError(
                f"a named policy takes no other fields, got {', '.join(others)}; "
                "give either name or the fields"
            )
        return named[name.lower()]
    # Accept both DSL short-form keys (max, delay_ms) and long-form keys (max_attempts, backoff_ms).
    max_attempts = policy_map.get("max_attempts", policy_map.get("max", 1))
    backoff_ms = policy_map.get("backoff_ms", policy_map.get("delay_ms", 0))
    return RetryPolicy(
        max_attempts=int(max_attempts),
        backoff_ms=int(backoff_ms),
        exponential_backoff=bool(policy_map.get("exponential_backoff", False)),
        high_risk_immediate_fail=bool(policy_map.get("high_risk_immediate_fail", False)),
    )


def register(vm, registry) -> None:
    def retry_available():
        return _RETRY_AVAILABLE

    def retry_call(fn_value, policy_map):
        if not _RETRY_AVAILABLE:
            vm.runtime_error(
                "dependency",
                "nodus-retry is required for @retry — install it with: pip install 'nodus-lang[retry]'",
            )
        if not isinstance(fn_value, Closure):
            vm.runtime_error("type", "retry_call(fn, policy) expects a function as first argument")
        if not isinstance(policy_map, dict):
            vm.runtime_error("type", "retry_call(fn, policy) expects a map as second argument")
        try:
            policy = _policy_from_map(policy_map)
        except Exception as exc:
            vm.runtime_error("type", f"retry_call: invalid policy: {exc}")

        def execute_fn():
            if isinstance(fn_value, _ClosureProxy):
                return fn_value.caller_vm.run_closure_for(fn_value.caller_vm, fn_value._proxied_closure, [])
            return vm.run_closure_for(vm, fn_value, [])

        return execute_with_retry(execute_fn, policy=policy)

    registry.add("retry_available", 0, retry_available)
    registry.add("retry_call", 2, retry_call)
