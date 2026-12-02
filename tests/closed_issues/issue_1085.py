"""Closed-issue test for #1085: `RuntimeEventBus(history=None)` was not unbounded.

The class docstring, `docs/runtime/RUNTIME_EVENTS.md` and a comment in
`_history_from_env` all said `history=None` keeps every event. But `None` was
also the constructor's default, so it was resolved to `NODUS_EVENT_HISTORY` or
`DEFAULT_HISTORY` (50,000) before anything could ask for unbounded; a negative
`NODUS_EVENT_HISTORY` ended at 50,000 too. A sentinel default now separates
"not given" from `None`.

`DEFAULT_HISTORY` is patched down to 5 so "past the default" costs a handful of
events. The existing `test_history_none_is_unbounded` emitted 200, far under
50,000, which is why it passed on the bug.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus.runtime import runtime_events  # noqa: E402
from nodus.runtime.runtime_events import RuntimeEventBus  # noqa: E402

SMALL_DEFAULT = 5
PAST_IT = 20


def _kept(bus: RuntimeEventBus) -> int:
    for i in range(PAST_IT):
        bus.emit_event("custom", name=str(i))
    return len(bus.events())


class HistoryNoneIsUnbounded(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(runtime_events, "DEFAULT_HISTORY", SMALL_DEFAULT)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("NODUS_EVENT_HISTORY", None)

    # closes: #1085
    def test_history_none_keeps_every_event(self):
        bus = RuntimeEventBus(history=None)
        self.assertIsNone(bus.history_limit)
        self.assertEqual(_kept(bus), PAST_IT)

    # closes: #1085
    def test_a_negative_environment_value_is_unbounded(self):
        os.environ["NODUS_EVENT_HISTORY"] = "-1"
        bus = RuntimeEventBus()
        self.assertIsNone(bus.history_limit)
        self.assertEqual(_kept(bus), PAST_IT)

    def test_not_given_is_still_the_default(self):
        bus = RuntimeEventBus()
        self.assertEqual(bus.history_limit, SMALL_DEFAULT)
        self.assertEqual(_kept(bus), SMALL_DEFAULT)

    def test_an_explicit_none_beats_the_environment(self):
        os.environ["NODUS_EVENT_HISTORY"] = "3"
        self.assertEqual(RuntimeEventBus().history_limit, 3)
        self.assertIsNone(RuntimeEventBus(history=None).history_limit)

    def test_zero_still_keeps_nothing(self):
        seen = []
        bus = RuntimeEventBus(history=0)
        bus.add_sink(seen.append)
        self.assertEqual(_kept(bus), 0)
        self.assertEqual(len(seen), PAST_IT)


if __name__ == "__main__":
    unittest.main()
