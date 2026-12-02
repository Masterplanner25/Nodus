"""Test runner for Nodus std:test framework."""

from __future__ import annotations

import os
import time as _time
from dataclasses import dataclass, field
from typing import Any

from nodus.runtime.diagnostics import LangRuntimeError
from nodus.vm.vm import VM
from nodus.vm.types import Closure, Record, BuiltinMethod


@dataclass
class TestResult:
    suite_path: list[str]    # e.g. ["user validation", "email checks"]
    case_name: str
    status: str              # "pass" | "fail" | "skip" | "error"
    duration_ms: float = 0.0
    failure_message: str = ""
    failure_kind: str = ""
    failure_payload: object = None
    skip_reason: str = ""
    source_path: str = ""


@dataclass
class SuiteResult:
    suite_path: list[str]
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    duration_ms: float = 0.0
    results: list[TestResult] = field(default_factory=list)


class TestRunner:
    """Executes a registered test tree and collects results."""

    def __init__(self, root_vm: VM, *, source_path: str = ""):
        self._rvm = root_vm
        self._source_path = source_path
        self._results: list[TestResult] = []
        # #1119: ids of spawned-coroutine failures a case has answered for, so
        # the rest can be reported against the file.
        self._attributed: set[int] = set()
        # The failure of an async case's own coroutine, which already fails it.
        self._case_own_failure: BaseException | None = None

    def run_all(self) -> list[TestResult]:
        """Run all registered suites and return results."""
        state = self._rvm.test_state
        for suite in state.get("top_level_suites", []):
            self._run_suite(suite, parent_path=[], parent_hooks={
                "before_each": [], "after_each": [],
            })
        return self._results

    def _run_suite(self, suite: dict, parent_path: list[str], parent_hooks: dict) -> None:
        path = parent_path + [suite["name"]]
        hooks = suite["hooks"]

        # Accumulate before_each / after_each from parents
        effective_before_each = parent_hooks["before_each"] + hooks["before_each"]
        effective_after_each = hooks["after_each"] + parent_hooks["after_each"]

        child_hooks = {
            "before_each": effective_before_each,
            "after_each": effective_after_each,
        }

        # Run before_all for this suite
        before_all_err = None
        for fn in hooks["before_all"]:
            err = self._run_hook(fn, path, "before_all")
            if err and not before_all_err:
                before_all_err = err

        # Suite-scope fixture cache
        suite_fixture_cache: dict[str, Any] = {}
        suite_fixture_cleanups: list = []

        # Run cases
        for case in suite["cases"]:
            self._run_case(
                case, path, suite, child_hooks,
                suite_fixture_cache, suite_fixture_cleanups,
                before_all_err=before_all_err,
            )

        # Run nested suites
        for nested in suite["suites"]:
            self._run_suite(nested, path, child_hooks)

        # Run suite-scope fixture cleanups
        for fn in reversed(suite_fixture_cleanups):
            self._invoke_fn(fn, [])

        # Run after_all
        for fn in hooks["after_all"]:
            self._run_hook(fn, path, "after_all")

    def _run_case(
        self, case: dict, suite_path: list[str], suite: dict,
        hooks: dict, suite_fixture_cache: dict, suite_fixture_cleanups: list,
        before_all_err=None,
    ) -> None:
        result = TestResult(
            suite_path=suite_path,
            case_name=case["name"],
            status="pass",
            source_path=self._source_path,
        )

        if case.get("skip"):
            result.status = "skip"
            result.skip_reason = case.get("skip_reason") or ""
            self._results.append(result)
            return

        if before_all_err:
            result.status = "error"
            result.failure_message = f"before_all failed: {before_all_err}"
            result.failure_kind = "hook_error"
            self._results.append(result)
            return

        # Snapshot state for isolation
        isolated = suite.get("options", {}).get("isolated", True)
        snapshot = _take_snapshot(self._rvm) if isolated else None

        test_fixture_cache: dict[str, Any] = {}
        test_fixture_cleanups: list = []

        # Build ctx object for fixtures
        ctx = self._make_ctx(
            suite, suite_fixture_cache, suite_fixture_cleanups,
            test_fixture_cache, test_fixture_cleanups,
        )

        # #1119: a spawned coroutine that fails unjoined while this case runs
        # (its hooks and fixtures included) is this case's failure.
        failures_before = len(self._rvm.scheduler.spawned_failures())
        self._case_own_failure = None
        t0 = _time.monotonic()
        try:
            # before_each hooks
            for fn in hooks["before_each"]:
                self._invoke_fn(fn, [])

            # Run the test case fn
            fn = case["fn"]
            params = fn.function.params if isinstance(fn, Closure) else []
            args = [ctx] if params else []

            if case.get("async_"):
                self._run_async_case(fn, args)
            else:
                self._rvm.run_closure(fn, args)

        except LangRuntimeError as exc:
            if exc.kind == "test_error":
                payload = exc.payload or {}
                if isinstance(payload, dict) and payload.get("category") == "skip":
                    result.status = "skip"
                    result.skip_reason = payload.get("reason") or str(exc)
                else:
                    result.status = "fail"
                    result.failure_message = str(exc)
                    result.failure_kind = "assertion_failure"
                    result.failure_payload = exc.payload
            else:
                result.status = "error"
                result.failure_message = str(exc)
                result.failure_kind = exc.kind
                result.failure_payload = exc.payload
        except Exception as exc:
            result.status = "error"
            result.failure_message = str(exc)
            result.failure_kind = "python_error"
        finally:
            result.duration_ms = (_time.monotonic() - t0) * 1000

            # after_each hooks (run even on failure)
            for fn in hooks["after_each"]:
                self._run_hook(fn, suite_path, "after_each")

            # Test-scope fixture cleanups (LIFO)
            for fn in reversed(test_fixture_cleanups):
                self._invoke_fn(fn, [])

            # Restore snapshot if isolated
            if isolated and snapshot is not None:
                _restore_snapshot(self._rvm, snapshot)

        self._fail_on_spawned(result, failures_before)
        self._results.append(result)

    def _fail_on_spawned(self, result: TestResult, failures_before: int) -> None:
        """Fail a passing case whose spawned coroutine failed unjoined (#1119).

        `nodus run` exits 1 on such a failure (#1117), from the same
        `Scheduler.spawned_failures()`; the test runner reported the case as
        passed, with the trace printed above the summary. A case that already
        failed keeps its own failure; the spawned one is still attributed to it,
        so it is not reported a second time against the file.
        """
        during = self._rvm.scheduler.spawned_failures()[failures_before:]
        # All of them are this case's, its own async body included.
        self._attributed.update(id(e) for e in during)
        new = [e for e in during if e is not self._case_own_failure]
        if not new or result.status != "pass":
            return
        result.status = "error"
        result.failure_kind = "spawned_coroutine_error"
        result.failure_message = _spawned_message(new)

    def outside_case_failures(self) -> TestResult | None:
        """One result for spawned failures no case answered for (#1119).

        From the file's top-level code, `before_all` / `after_all`, or a suite
        fixture's cleanup. Call after `run_all`; the CLI adds it after
        `--filter`, which must not hide it.
        """
        rest = [e for e in self._rvm.scheduler.spawned_failures() if id(e) not in self._attributed]
        if not rest:
            return None
        return TestResult(
            suite_path=["(spawned coroutines)"],
            case_name=os.path.basename(self._source_path) or "<file>",
            status="error",
            failure_message=_spawned_message(rest, " outside any test case"),
            failure_kind="spawned_coroutine_error",
            source_path=self._source_path,
        )

    def _run_async_case(self, fn: Closure, args: list) -> None:
        """Run an async test case using the scheduler with virtual clock."""
        from nodus.runtime.coroutine import Coroutine
        from nodus.runtime.time_source import HostTimeSource
        state = self._rvm.test_state

        # Set up virtual clock (starts at t=0).
        # #182: one time source, not a lambda per installer. It also supplies
        # the *waiting* half, so a case whose coroutine sleeps resolves by
        # moving the clock rather than blocking the host -- with only the
        # reading half injected, `run_loop()` waited for a `now` that never
        # moved and hung.
        from nodus.runtime.time_source import VirtualTimeSource

        state["virtual_clock_ms"] = 0.0
        virtual = VirtualTimeSource(0.0)
        self._rvm.scheduler.time_source = virtual

        # Create coroutine in "created" state; set initial args if any
        coro = Coroutine(fn)
        if args:
            coro.initial_args = list(args)

        # Capture failures thrown inside the coroutine
        failure: list = [None]
        def _on_error(c, err) -> bool:
            failure[0] = err
            return False  # continue running other tasks

        self._rvm.scheduler.spawn(coro)
        self._rvm.scheduler.run_loop(on_error=_on_error)

        # Restore the host clock, and publish where virtual time ended up so
        # `test.advance_clock` and this runner agree on one reading.
        state["virtual_clock_ms"] = virtual.now_ms()
        self._rvm.scheduler.time_source = HostTimeSource()

        if failure[0] is not None:
            self._case_own_failure = failure[0]
            raise failure[0]

    def _make_ctx(
        self, suite, suite_fixture_cache, suite_fixture_cleanups,
        test_fixture_cache, test_fixture_cleanups,
    ) -> Record:
        """Build the ctx Record passed to test cases that accept it."""
        runner = self
        rvm = self._rvm
        state = rvm.test_state

        def fixture_fn(name):
            name_str = str(name)
            fixture_def = suite["fixtures"].get(name_str)
            if fixture_def is None:
                raise LangRuntimeError("test_error",
                    f"fixture '{name_str}' is not defined in this suite",
                    payload={"category": "fixture_not_found", "name": name_str})
            scope = fixture_def.get("scope", "test")
            cache = suite_fixture_cache if scope == "suite" else test_fixture_cache
            cleanups = suite_fixture_cleanups if scope == "suite" else test_fixture_cleanups

            if name_str in cache:
                return cache[name_str]

            # Run the fixture fn
            fixture_fn_closure = fixture_def["fn"]
            state["_active_cleanup_list"] = cleanups
            try:
                params = fixture_fn_closure.function.params if isinstance(fixture_fn_closure, Closure) else []
                fix_args = [runner._make_ctx(suite, suite_fixture_cache, suite_fixture_cleanups,
                                             test_fixture_cache, test_fixture_cleanups)] if params else []
                value = rvm.run_closure(fixture_fn_closure, fix_args)
            except LangRuntimeError as exc:
                raise LangRuntimeError("test_error",
                    f"fixture '{name_str}' threw: {exc}",
                    payload={"category": "fixture_error", "name": name_str, "cause": str(exc)}) from exc
            finally:
                state["_active_cleanup_list"] = None

            cache[name_str] = value
            return value

        return Record({"fixture": BuiltinMethod(fixture_fn)})

    def _invoke_fn(self, fn, args: list) -> object | None:
        """Call a Nodus closure, silently ignoring errors."""
        try:
            return self._rvm.run_closure(fn, args)
        except Exception:
            return None

    def _run_hook(self, fn, suite_path: list[str], hook_name: str):
        """Run a lifecycle hook; return error string on failure."""
        try:
            self._rvm.run_closure(fn, [])
            return None
        except LangRuntimeError as exc:
            return str(exc)
        except Exception as exc:
            return str(exc)


def _spawned_message(errors: list, where: str = "") -> str:
    if len(errors) == 1:
        return f"a spawned coroutine failed{where}: {errors[0]}"
    return f"{len(errors)} spawned coroutines failed{where}; the first: {errors[0]}"


# -- Isolation snapshot/restore -------------------------------------------

def _take_snapshot(rvm: VM) -> dict:
    """Snapshot mutable state that tests might change."""
    return {
        "env": dict(os.environ),
        "cwd": os.getcwd(),
        "tool_registry": dict(rvm.tool_registry),
        "tool_deprecated_warned": set(rvm._tool_deprecated_warned),
    }


def _restore_snapshot(rvm: VM, snapshot: dict) -> None:
    """Restore state from a snapshot."""
    # Restore environment variables
    os.environ.clear()
    os.environ.update(snapshot["env"])

    # Restore working directory
    try:
        os.chdir(snapshot["cwd"])
    except OSError:
        pass

    # Restore tool registry
    with rvm._tool_registry_lock:
        rvm.tool_registry.clear()
        rvm.tool_registry.update(snapshot["tool_registry"])
    rvm._tool_deprecated_warned.clear()
    rvm._tool_deprecated_warned.update(snapshot["tool_deprecated_warned"])
