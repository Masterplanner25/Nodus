"""A capability flag set after a VM is built withholds its builtins too.

`allow_subprocess`, `allow_network` and `allow_env` withhold their builtins at
*registration*: `BuiltinRegistry.register_all` installs either the real group or
refusing stubs, according to the flag's value when the VM is constructed. A flag
assigned afterwards changed the attribute and nothing else.

Two places assign afterwards, and both are where confinement is applied:

- `RuntimeService._apply_runtime_policies`, which confines every VM `nodus
  serve` runs code in. Its VMs are built with the VM's permissive defaults, so a
  default server refused `import "std:subprocess"` -- a module function runs on
  a child VM constructed with the caller's flags -- and **ran
  `subprocess_run(...)` called directly**. The same for `http_get` and
  `env_get`. #754's tests used only the module forms, so they stayed green.
- `inherit_authority`, which every derived VM goes through, including the child
  a workflow resume builds.

The flags are properties now, and setting one re-applies its gate. So there is
no order in which a caller can set a flag and keep the other group installed.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus.runtime.capability import GATED_BUILTINS, inherit_authority  # noqa: E402
from nodus.services.server import RuntimeService  # noqa: E402
from nodus.vm.vm import VM  # noqa: E402

_PY = sys.executable.replace("\\", "/")

#: Each withheld group, called **directly** -- the form #754's tests missed --
#: with a program that succeeds when the group is granted.
DIRECT = {
    "allow_subprocess": (
        f'let r = subprocess_run(["{_PY}", "-c", "print(1)"])\n'
        'print("exit=\\(r.exit_code)")\n'
    ),
    "allow_network": 'let r = http_get("http://127.0.0.1:9/")\nprint("done")\n',
    "allow_env": 'print("path=\\(env_get("PATH") != nil)")\n',
}


def _blocked(vm, name) -> bool:
    info = vm.builtins.get(name)
    return info is not None and getattr(info.fn, "nodus_blocked_capability", None) is not None


def _refused(result) -> bool:
    return (not result.get("ok")) and (result.get("error") or {}).get("kind") == "sandbox"


class TheFlagDecidesWhatIsInstalledTests(unittest.TestCase):
    """Every name in every gated group, in both directions."""

    # closes: #1070
    def test_withdrawing_a_flag_after_construction_withholds_its_group(self):
        for flag, group in GATED_BUILTINS.items():
            vm = VM([], {})
            setattr(vm, flag, False)
            for name in group.names:
                with self.subTest(flag=flag, name=name):
                    self.assertTrue(_blocked(vm, name), f"{name} still installed after {flag}=False")

    def test_granting_a_flag_after_construction_installs_its_group(self):
        for flag, group in GATED_BUILTINS.items():
            vm = VM([], {}, **{flag: False})
            setattr(vm, flag, True)
            for name in group.names:
                with self.subTest(flag=flag, name=name):
                    self.assertFalse(_blocked(vm, name), f"{name} still refused after {flag}=True")

    def test_one_flag_leaves_the_other_groups_alone(self):
        vm = VM([], {})
        vm.allow_env = False
        for flag in ("allow_subprocess", "allow_network"):
            for name in GATED_BUILTINS[flag].names:
                with self.subTest(name=name):
                    self.assertFalse(_blocked(vm, name))

    def test_a_derived_vm_takes_the_parents_gates(self):
        parent = VM([], {}, allow_subprocess=False, allow_network=False, allow_env=False)
        child = VM([], {})
        inherit_authority(child, parent)
        for group in GATED_BUILTINS.values():
            for name in group.names:
                with self.subTest(name=name):
                    self.assertTrue(_blocked(child, name), f"{name} installed on a derived VM")


class AConfinedRuntimesResumeChildIsConfinedTests(unittest.TestCase):
    """The embedded instance of the same shape.

    A resume that cannot reuse the registered VM runs on a child built by
    `VM._resume_target_vm` with the VM defaults, then confined through
    `inherit_authority`. Under a `NodusRuntime` that denied all three, the child
    held the real builtins, so a resumed step could call them.
    """

    # closes: #1070
    def test_the_resume_child_holds_only_refusing_stubs(self):
        from nodus import NodusRuntime

        runtime = NodusRuntime()
        self.assertTrue(runtime.run_source("let x = 1\n")["ok"])
        vm = runtime._get_active_vm()
        child = vm._resume_target_vm("g_not_registered_anywhere")
        self.assertIsNot(child, vm, "expected a derived VM for this case")
        for group in GATED_BUILTINS.values():
            for name in group.names:
                with self.subTest(name=name):
                    self.assertTrue(_blocked(child, name), f"{name} installed on the resume child")


class ServeRefusesTheDirectFormTests(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory(prefix="nodusgate-")
        os.chdir(self._tmp.name)
        self._services = []

    def tearDown(self):
        for service in self._services:
            service.close()
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def service(self, **kwargs):
        svc = RuntimeService(**kwargs)
        self._services.append(svc)
        return svc

    ROUTES = {
        "execute": lambda svc, src: svc.execute({"code": src, "filename": "r.nd"}),
        "graph": lambda svc, src: svc.graph({"code": src, "filename": "r.nd"}),
    }

    # closes: #1070
    def test_a_default_server_refuses_each_group_called_directly(self):
        svc = self.service()
        for route, call in self.ROUTES.items():
            for flag, src in DIRECT.items():
                with self.subTest(route=route, flag=flag):
                    result = call(svc, src)
                    self.assertTrue(_refused(result), f"{route} ran {flag} code: {result}")
                    self.assertIn(flag, result["error"]["message"])

    def test_a_granted_server_runs_each_group_called_directly(self):
        """The control: each program runs when its flag is granted, so a refusal
        above is the gate and not a broken program."""
        for flag, src in DIRECT.items():
            with self.subTest(flag=flag):
                result = self.service(**{flag: True}).execute({"code": src, "filename": "r.nd"})
                self.assertTrue(result.get("ok"), f"{flag}: {result.get('error')}")

    def test_the_runtime_reports_what_it_enforces(self):
        svc = self.service()
        result = svc.execute({
            "code": 'import "std:runtime" as rt\nlet c = rt.capabilities()\n'
                    'print("\\(c["subprocess"]) \\(c["network"]) \\(c["env"])")\n',
            "filename": "r.nd",
        })
        self.assertTrue(result.get("ok"), result.get("error"))
        self.assertEqual(result["stdout"].strip(), "deny deny deny")


if __name__ == "__main__":
    unittest.main()
