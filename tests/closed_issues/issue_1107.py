"""`shutdown()` and `reset()` reach every run's spawned processes (#1107).

`subprocess_spawn` records each process on its VM, and `reset()` / `shutdown()`
drained `active_vm()` only, the latest run's VM. A process an earlier
`run_source` on the same runtime spawned was left running, against the
docstring's "kills any subprocesses started by subprocess_spawn".

Every VM the runtime builds (`run_source`, `new_vm`, sweeps) now appends to one
list the runtime owns, and that list is what is drained. Finished processes
are pruned when the next VM is built, so a long-lived runtime does not keep a
handle per process it ever spawned.
"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.tooling.runner import run_in_vm  # noqa: E402

_PY = sys.executable.replace("\\", "/")
SLEEPER = f'let h = subprocess_spawn(["{_PY}", "-c", "import time; time.sleep(30)"])'
QUICK = f'let h = subprocess_spawn(["{_PY}", "-c", "pass"])'


def _wait_dead(procs, timeout_s: float = 5.0) -> list:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline and any(p.poll() is None for p in procs):
        time.sleep(0.05)
    return [p.poll() for p in procs]


# closes: #1107
class ShutdownReachesEveryRun(unittest.TestCase):
    def setUp(self):
        self._procs = []

    def tearDown(self):
        for p in self._procs:
            if p.poll() is None:
                p.kill()

    def _spawn(self, runtime, source=SLEEPER):
        """Run *source*; return the processes this run spawned.

        Read through `active_vm()`, which both the fixed and the unfixed
        runtime have, so the tests fail on the behaviour, not on a missing
        attribute.
        """
        result = runtime.run_source(source)
        self.assertTrue(result["ok"], result.get("error"))
        procs = [h[0] for h in runtime.active_vm()._spawned_handles if h[0] not in self._procs]
        self._procs.extend(procs)
        return procs

    def test_an_earlier_runs_process_is_killed(self):
        rt = NodusRuntime(allow_subprocess=True)
        (earlier,) = self._spawn(rt)
        rt.run_source("print(1)")  # a later run replaces active_vm()
        rt.shutdown()
        self.assertIsNotNone(_wait_dead([earlier])[0], "the earlier run's process survived shutdown()")

    def test_reset_kills_every_runs_process(self):
        rt = NodusRuntime(allow_subprocess=True)
        procs = self._spawn(rt) + self._spawn(rt)
        self.assertEqual(len(procs), 2)
        rt.reset()
        self.assertNotIn(None, _wait_dead(procs))

    def test_a_new_vm_spawn_is_reached(self):
        rt = NodusRuntime(allow_subprocess=True)
        vm = rt.new_vm()
        run_in_vm(vm, SLEEPER)
        procs = [h[0] for h in vm._spawned_handles]
        self._procs.extend(procs)
        self.assertEqual(len(procs), 1)
        rt.shutdown()
        self.assertNotIn(None, _wait_dead(procs))

    def test_a_finished_process_is_pruned(self):
        rt = NodusRuntime(allow_subprocess=True)
        (quick,) = self._spawn(rt, QUICK)
        quick.wait(timeout=10)
        for _p, t_out, t_err in rt.active_vm()._spawned_handles:
            t_out.join(timeout=5)
            t_err.join(timeout=5)
        rt.run_source("print(2)")
        # The runtime's list, which the new run's VM shares.
        self.assertEqual(rt.active_vm()._spawned_handles, [])
        self.assertIs(rt.active_vm()._spawned_handles, rt._spawned_handles)

    def test_runtimes_do_not_share_the_list(self):
        a = NodusRuntime(allow_subprocess=True)
        b = NodusRuntime(allow_subprocess=True)
        (b_proc,) = self._spawn(b)
        a.shutdown()
        self.assertIsNone(b_proc.poll(), "shutting down one runtime killed another's process")
        b.shutdown()
        self.assertIsNotNone(_wait_dead([b_proc])[0])


if __name__ == "__main__":
    unittest.main()
