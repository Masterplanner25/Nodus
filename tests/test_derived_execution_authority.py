"""Code run on a guest's behalf carries the guest's authority.

Two advisories, one shape: a check that holds on the path a host tests and not
on a sibling path the guest can choose.

**GHSA-q4rf-c4xg-8hf5.** `tool_call("nodus_execute", {"code": ...})` ran the code
through a fresh `run_source`, which builds a VM with the CLI's defaults. A
`NodusRuntime()` that refused `subprocess_run(...)` ran the same call passed as
source to `nodus_execute`; so did `nodus serve` without `--allow-subprocess`,
and `allowed_paths`, `allow_env`, `allow_network` and a `capability_policy`
went the same way. `nodus_execute` is now handed the calling VM and runs on a VM
derived from it.

**GHSA-23q4-82vg-4x2v.** `extensions=` withheld the domain surfaces on the
top-level VM only. A module function ran on a derived VM carrying the whole
surface, so `extensions=[]` withheld nothing from code one import away, and
`std:tools` / `std:agent` are imports. `extensions` is now in
`AUTHORITY_ATTRIBUTES`. Separately, `tool_invoke` reached host-registered tools
with the `tool` group withheld; it now refuses them.

Per the security-boundary rule, the escape is checked in embedded mode, CLI mode
and `nodus serve`, and the legitimate uses are checked to still work.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus import NodusRuntime  # noqa: E402
from nodus.runtime.capability import (  # noqa: E402
    AUTHORITY_ATTRIBUTES,
    DOMAIN_BUILTIN_GROUPS,
    DenyList,
    inherit_authority,
)
from nodus.vm.vm import VM  # noqa: E402

# An env read is the probe for "ran with authority it was not given": it needs no
# executable, no network and no file, and is denied by a bare NodusRuntime().
_ENV_READ = 'print(env_has("PATH"))'


def _via_execute(inner: str) -> str:
    return 'print(tool_call("nodus_execute", {"code": %s}))' % json.dumps(inner)


def _ran(result: dict) -> bool:
    """Whether the inner program printed `true`, i.e. read the environment."""
    return "true" in (result.get("stdout") or "")


class NodusExecuteRunsUnderTheCallersAuthority(unittest.TestCase):
    """GHSA-q4rf-c4xg-8hf5, embedded mode."""

    def test_the_inner_code_is_denied_what_the_caller_is_denied(self):
        rt = NodusRuntime(timeout_ms=None)
        direct = rt.run_source(_ENV_READ)
        self.assertEqual((direct.get("error") or {}).get("kind"), "sandbox")
        result = rt.run_source(_via_execute(_ENV_READ))
        self.assertFalse(_ran(result), result.get("stdout"))
        self.assertIn("allow_env", result.get("stdout") or "")

    def test_subprocess_is_denied_inside_too(self):
        inner = 'print(subprocess_run(["definitely-not-run"]))'
        result = NodusRuntime(timeout_ms=None).run_source(_via_execute(inner))
        self.assertIn("allow_subprocess", result.get("stdout") or "")

    def test_a_capability_policy_holds_inside(self):
        rt = NodusRuntime(timeout_ms=None, allow_env=True, capability_policy=DenyList("env"))
        result = rt.run_source(_via_execute(_ENV_READ))
        self.assertFalse(_ran(result), result.get("stdout"))

    def test_the_filesystem_jail_holds_inside(self):
        # The secret sits in the working directory: a fresh `run_source` confines
        # to the CWD, so a file anywhere else would be refused with or without
        # the fix and the test would check nothing.
        with tempfile.TemporaryDirectory() as jail, tempfile.TemporaryDirectory() as outside:
            secret = Path(outside, "secret.txt")
            secret.write_text("s3cr3t", encoding="utf-8")
            inner = 'print(read_file(%s))' % json.dumps(str(secret).replace("\\", "/"))
            rt = NodusRuntime(timeout_ms=None, allowed_paths=[jail])
            cwd = os.getcwd()
            os.chdir(outside)
            try:
                result = rt.run_source(_via_execute(inner))
            finally:
                os.chdir(cwd)
            self.assertNotIn("s3cr3t", result.get("stdout") or "")
            self.assertIn("blocked", result.get("stdout") or "")

    def test_std_tools_reaches_the_same_tool_and_the_same_answer(self):
        src = 'import "std:tools" as t\nprint(t.execute("nodus_execute", {"code": %s}))' % (
            json.dumps(_ENV_READ))
        result = NodusRuntime(timeout_ms=None).run_source(src)
        self.assertFalse(_ran(result), result.get("stdout"))

    def test_a_granted_capability_is_still_granted_inside(self):
        result = NodusRuntime(timeout_ms=None, allow_env=True).run_source(_via_execute(_ENV_READ))
        self.assertTrue(_ran(result), result.get("stdout"))

    def test_the_inner_run_is_charged_to_the_callers_step_budget(self):
        # Well inside a fresh run_source's own limits (10M steps, 200 ms), far
        # outside the caller's 5,000, so only an inherited budget stops it.
        inner = "let i = 0\nwhile (i < 20000) {\n    i = i + 1\n}\nprint(i)"
        rt = NodusRuntime(timeout_ms=None, max_steps=5000)
        result = rt.run_source(_via_execute(inner))
        self.assertNotIn("20000", result.get("stdout") or "")

    def test_called_from_the_host_it_keeps_the_cli_defaults(self):
        # The host is not a guest: with no calling VM there is nothing to inherit.
        from nodus.tools import nodus_execute

        self.assertTrue(nodus_execute(_ENV_READ)["ok"])


class NodusExecuteUnderTheCli(unittest.TestCase):
    """GHSA-q4rf-c4xg-8hf5, CLI mode: `nodus run --allow-paths`."""

    def test_a_write_outside_the_jail_is_refused_inside_nodus_execute(self):
        with tempfile.TemporaryDirectory() as jail, tempfile.TemporaryDirectory() as outside:
            target = os.path.join(outside, "escaped.txt").replace("\\", "/")
            inner = 'write_file(%s, "escaped")' % json.dumps(target)
            script = os.path.join(jail, "t.nd")
            Path(script).write_text(_via_execute(inner) + "\n", encoding="utf-8")
            env = dict(os.environ, PYTHONPATH=str(_REPO_ROOT / "src"))
            proc = subprocess.run(
                [sys.executable, str(_REPO_ROOT / "nodus.py"), "run", script,
                 "--allow-paths", jail],
                # Run from `outside`: an unconfined inner run is confined to its
                # CWD, so from `jail` the write would fail with or without the fix.
                cwd=outside, env=env, capture_output=True, text=True, timeout=120,
            )
            self.assertFalse(os.path.exists(target), proc.stdout + proc.stderr)
            self.assertIn("blocked", proc.stdout + proc.stderr)


class NodusExecuteUnderServe(unittest.TestCase):
    """GHSA-q4rf-c4xg-8hf5, `nodus serve` without `--allow-env`."""

    def test_submitted_code_cannot_reach_the_environment_through_it(self):
        from nodus.services.server import RuntimeService

        with tempfile.TemporaryDirectory() as state:
            old = os.environ.get("NODUS_RUN_STATE_ROOT")
            os.environ["NODUS_RUN_STATE_ROOT"] = state
            try:
                service = RuntimeService()
                try:
                    direct = service.execute({"code": _ENV_READ})
                    self.assertFalse(direct["ok"])
                    result = service.execute({"code": _via_execute(_ENV_READ)})
                finally:
                    service.close()
            finally:
                if old is None:
                    os.environ.pop("NODUS_RUN_STATE_ROOT", None)
                else:
                    os.environ["NODUS_RUN_STATE_ROOT"] = old
        self.assertFalse(_ran(result), result.get("stdout"))


class ExtensionsAreInherited(unittest.TestCase):
    """GHSA-23q4-82vg-4x2v: what `extensions=` withholds, a derived VM withholds."""

    def test_extensions_is_authority(self):
        self.assertIn("extensions", AUTHORITY_ATTRIBUTES)

    def test_the_property_reads_what_the_constructor_withheld(self):
        self.assertIsNone(VM([], {}).extensions)
        self.assertEqual(VM([], {}, extensions=["tool"]).extensions, ("tool",))
        self.assertEqual(VM([], {}, extensions=[]).extensions, ())

    def test_inherit_authority_narrows_a_full_child(self):
        parent = VM([], {}, extensions=["workflow"])
        child = VM([], {})
        inherit_authority(child, parent)
        self.assertEqual(child.extensions, ("workflow",))
        for name in DOMAIN_BUILTIN_GROUPS["tool"].names:
            fn = child.builtins[name].fn
            self.assertIsNotNone(getattr(fn, "nodus_blocked_capability", None), name)

    def test_a_module_function_cannot_reach_a_withheld_surface(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "helper.nd").write_text(
                'export fn go() {\n    return syscall_list()\n}\n', encoding="utf-8")
            Path(root, "main.nd").write_text(
                'import "./helper.nd" as h\nprint(h.go())\n', encoding="utf-8")
            for compile_functions in (True, False):
                rt = NodusRuntime(timeout_ms=None, extensions=[], allowed_paths=[root],
                                  compile_functions=compile_functions)
                result = rt.run_file(os.path.join(root, "main.nd"))
                self.assertIn('extensions=["syscall"]',
                              (result.get("error") or {}).get("message", ""), result)

    def test_std_tools_is_withheld_with_the_tool_group(self):
        src = 'import "std:tools" as t\nprint(t.execute("nodus_check", {"code": "print(1)"}))'
        result = NodusRuntime(timeout_ms=None, extensions=[]).run_source(src)
        self.assertIn('extensions=["tool"]', (result.get("error") or {}).get("message", ""))

    def test_std_agent_is_withheld_with_the_agent_group(self):
        src = 'import "std:agent" as a\nprint(a.call("nobody", {}))'
        result = NodusRuntime(timeout_ms=None, extensions=[]).run_source(src)
        self.assertIn('extensions=["agent"]', (result.get("error") or {}).get("message", ""))

    def test_a_granted_surface_still_works_from_a_module(self):
        src = 'import "std:tools" as t\nprint(t.execute("nodus_check", {"code": "print(1)"}))'
        result = NodusRuntime(timeout_ms=None, extensions=["tool"]).run_source(src)
        self.assertIsNone(result.get("error"), result)


def _host_tool(rt, calls):
    rt.tool_registry.register({
        "name": "host.echo", "description": "d",
        "handler": lambda args: calls.append(args) or {"ok": True},
    })


class HostToolsAreTheToolSurface(unittest.TestCase):
    """GHSA-23q4-82vg-4x2v: `tool_invoke` reached host tools with `tool` withheld."""

    def test_a_host_tool_is_refused_when_the_tool_group_is_withheld(self):
        calls = []
        rt = NodusRuntime(timeout_ms=None, extensions=[])
        _host_tool(rt, calls)
        result = rt.run_source('print(tool_invoke("host.echo", {"a": 1}))')
        self.assertEqual(calls, [])
        self.assertEqual((result.get("error") or {}).get("kind"), "sandbox")
        self.assertIn('extensions=["tool"]', result["error"]["message"])

    def test_a_host_tool_runs_when_the_tool_group_is_granted(self):
        for extensions in (None, ["tool"]):
            calls = []
            rt = NodusRuntime(timeout_ms=None, extensions=extensions)
            _host_tool(rt, calls)
            result = rt.run_source('print(tool_invoke("host.echo", {"a": 1}))')
            self.assertIsNone(result.get("error"), result)
            self.assertEqual(calls, [{"a": 1}])

    def test_a_guest_tool_still_runs_with_nothing_granted(self):
        # The guest-registered half of `tool_invoke` confers nothing, and is
        # why `tool_invoke` is not in the group (DOMAIN_SURFACE_DIVERGENCES).
        src = (
            'fn h(args) {\n    return {ok: true}\n}\n'
            'tool_register({name: "guest.t", description: "d", handler: h})\n'
            'print(tool_invoke("guest.t", {}))\n'
        )
        result = NodusRuntime(timeout_ms=None, extensions=[]).run_source(src)
        self.assertIsNone(result.get("error"), result)
        self.assertIn('"ok": true', result["stdout"])


if __name__ == "__main__":
    unittest.main()
