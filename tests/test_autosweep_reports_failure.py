"""The default runner's background sweep reports a failure, once, and keeps going.

`_auto_sweep_loop` settled expired waits every 30 s with `except Exception:
pass`, so a store that could not be read, or a real bug, was invisible in every
process that holds the default runner. Decided 2026-11-28, after #1035 made
the server's sweeper record its errors: warn on the first failure, naming it,
and keep sweeping. A failure costs timeliness only, because every resume,
delivery and rehydration checks a wait's deadline itself.
"""

import os
import sys
import threading
import time
import unittest
import warnings
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))  # noqa: E402

from nodus_lang_workflow import runner as runner_module  # noqa: E402
from nodus_lang_workflow.runner import AutoSweepWarning  # noqa: E402


class _Runner:
    """Stands in for a runner: `expire_wait_timeouts` runs the given behaviour."""

    def __init__(self, *behaviours):
        self._behaviours = list(behaviours)
        self.calls = 0

    def expire_wait_timeouts(self):
        self.calls += 1
        behaviour = self._behaviours.pop(0) if self._behaviours else None
        if isinstance(behaviour, BaseException):
            raise behaviour
        return []


def _sweep(runner, state):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        runner_module._auto_sweep_once(runner, state)
    return [w for w in caught if issubclass(w.category, AutoSweepWarning)]


class OnePassTests(unittest.TestCase):
    def test_the_first_failure_warns_naming_the_error(self):
        found = _sweep(_Runner(OSError("disk gone")), {})
        self.assertEqual(len(found), 1)
        message = str(found[0].message)
        self.assertIn("OSError: disk gone", message)
        self.assertIn("settled late", message)

    def test_a_bug_is_reported_too_not_swallowed(self):
        """The old `except Exception: pass` hid bugs as well as store errors."""
        found = _sweep(_Runner(TypeError("a bug")), {})
        self.assertIn("TypeError: a bug", str(found[0].message))

    def test_later_failures_are_quiet(self):
        state = {}
        runner = _Runner(OSError("one"), OSError("two"), OSError("three"))
        self.assertEqual(len(_sweep(runner, state)), 1)
        self.assertEqual(_sweep(runner, state), [])
        self.assertEqual(_sweep(runner, state), [])

    def test_a_clean_sweep_says_nothing(self):
        self.assertEqual(_sweep(_Runner(), {}), [])

    def test_it_never_raises(self):
        runner_module._auto_sweep_once(_Runner(RuntimeError("x")), {"warned": True})

    def test_it_never_raises_with_warnings_as_errors(self):
        """`-W error` turns the warning into an exception; on the sweep thread
        that would end the thread, so the pass must swallow it."""
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            runner_module._auto_sweep_once(_Runner(OSError("disk gone")), {})


class TheThreadSurvives(unittest.TestCase):
    def test_a_failing_store_does_not_stop_the_loop(self):
        runner = _Runner(*[OSError("locked")] * 50)
        stop = threading.Event()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            with mock.patch.object(runner_module, "_DEFAULT_SWEEP_INTERVAL_S", 0.01):
                thread = threading.Thread(
                    target=runner_module._auto_sweep_loop, args=(runner, stop), daemon=True
                )
                thread.start()
                deadline = time.monotonic() + 5.0
                while runner.calls < 5 and time.monotonic() < deadline:
                    time.sleep(0.01)
                alive = thread.is_alive()
                stop.set()
                thread.join(timeout=2.0)
        self.assertTrue(alive, "the sweep thread died")
        self.assertGreaterEqual(runner.calls, 5, "the loop stopped sweeping")
        found = [w for w in caught if issubclass(w.category, AutoSweepWarning)]
        self.assertEqual(len(found), 1, [str(w.message) for w in found])


if __name__ == "__main__":
    unittest.main()
