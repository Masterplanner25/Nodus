"""Closed-issue test for #1035: a deleted SQLite store killed the server sweeper.

`SQLiteWorkflowStore` opens a new connection for every operation, and
`sqlite3.connect` creates a new, empty file when the old one is gone. So once
the store's file was deleted under a running `RuntimeService`, the next sweep
read a database with no schema and raised `no such table: workflow_runs`. That
is a `sqlite3.Error`, not an `OSError`, so `_run_workflow_sweep_once` did not
catch it, `_worker_sweeper_loop` ended, and wait deadlines and retries stopped
being enforced with one traceback and nothing after.

SQLite is the default store since 6.0.0 (#797), which is what made this reach
a default deployment. Found by the 6.0.0 Gate 10b run.

Two fixes, each tested here:

- the store gives a missing file its schema back, and warns once that it was
  missing, since the runs it held are gone;
- the server sweep records a store error and keeps running, as it already did
  for `OSError`. Narrowly: an error that is not a store error still raises.
"""
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import warnings
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

from nodus_lang_workflow.store import SQLiteWorkflowStore  # noqa: E402


def _remove_store_files(path: str) -> None:
    """Delete the database and its WAL files, retrying while Windows holds them."""
    deadline = time.monotonic() + 5.0
    for suffix in ("", "-wal", "-shm"):
        target = path + suffix
        while os.path.exists(target):
            try:
                os.remove(target)
            except PermissionError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.02)


class StoreSurvivesItsFileBeingDeleted(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "store.sqlite3")

    # closes: #1035
    def test_a_deleted_file_is_recreated_with_its_schema(self):
        store = SQLiteWorkflowStore(path=self.path)
        store.create_run(run_id="g1", graph_id="g1", workflow_name="w",
                         execution_kind="workflow")
        _remove_store_files(self.path)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.assertEqual(store.list_runs(), [])  # raised `no such table` before
            self.assertEqual(store.list_runs(), [])
        messages = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("recreated empty", messages[0])
        self.assertIn(self.path, messages[0])
        # And it is a working store again, not merely a quiet one.
        store.create_run(run_id="g2", graph_id="g2", workflow_name="w",
                         execution_kind="workflow")
        self.assertEqual([r.run_id for r in store.list_runs()], ["g2"])

    def test_a_file_that_exists_without_the_schema_gets_it_back(self):
        """The state a WAL-mode race leaves: delete the database, a reconnect
        recreates the schema into a new `-wal`, then the `-wal` is deleted too.
        The file exists and holds no table. Checking for the file, not the
        schema, missed it (seen on Linux CI)."""
        store = SQLiteWorkflowStore(path=self.path)
        _remove_store_files(self.path)
        sqlite3.connect(self.path).close()  # an existing, empty database
        self.assertTrue(os.path.exists(self.path))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.assertEqual(store.list_runs(), [])
        self.assertTrue([w for w in caught if "recreated empty" in str(w.message)])

    def test_recovery_holds_with_warnings_as_errors(self):
        """`-W error` raised the notice inside `_connect`, with the connection
        open: the operation that had just recovered failed, and the connection
        leaked. The store recovers and the operation succeeds."""
        store = SQLiteWorkflowStore(path=self.path)
        _remove_store_files(self.path)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertEqual(store.list_runs(), [])

    def test_a_new_store_does_not_warn(self):
        """Creating the file is the ordinary first use, not a loss."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            store = SQLiteWorkflowStore(path=self.path)
            store.list_runs()
        self.assertEqual([], [str(w.message) for w in caught
                              if "recreated" in str(w.message)])


class ServerSweepRecordsAStoreError(unittest.TestCase):
    def setUp(self):
        from nodus.services.server import RuntimeService

        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, self._cwd)
        self.service = RuntimeService(
            workflow_store_backend="sqlite",
            workflow_store_path=os.path.join(self._tmp.name, "store.sqlite3"),
            worker_sweep_interval_ms=20,
        )
        self.addCleanup(self.service.close)

    def test_a_sqlite_error_is_recorded_not_raised(self):
        boom = sqlite3.OperationalError("no such table: workflow_runs")
        with mock.patch.object(self.service.workflow_runner, "sweep", side_effect=boom):
            result = self.service._run_workflow_sweep_once()
        self.assertIn("no such table", result.get("error", ""))

    def test_an_error_that_is_not_a_store_error_still_raises(self):
        """Narrow on purpose: a bug in the sweep must surface, not be retried."""
        with mock.patch.object(self.service.workflow_runner, "sweep",
                               side_effect=ValueError("a bug")):
            with self.assertRaises(ValueError):
                self.service._run_workflow_sweep_once()

    # closes: #1035
    def test_the_sweeper_thread_survives_its_store_file_being_deleted(self):
        died = []
        previous = threading.excepthook

        def hook(args):
            died.append(args)
            previous(args)

        threading.excepthook = hook
        self.addCleanup(setattr, threading, "excepthook", previous)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            _remove_store_files(self.service.workflow_runner.store.path)
            latest = self._wait_for_a_clean_sweep_after_the_deletion()
        self.assertEqual([], died, "a thread died")
        self.assertTrue(self.service._sweeper_thread.is_alive(), "the sweeper stopped")
        self.assertNotIn("error", latest, "the sweeper did not recover within 3 s")

    def _wait_for_a_clean_sweep_after_the_deletion(self) -> dict:
        """The most recent sweep, once one that began after the deletion is clean.

        #1074: this asserted on whichever sweep was last after a fixed 300 ms,
        and once on CI that one had recorded `disk I/O error`. A sweep in
        flight while its files are removed may fail; the claim is that the
        sweeper *recovers*, so wait for a clean one rather than inspect a
        sample. Each sweep stores a new dict, so the second new one seen
        began after the deletion ended. An error that persists still fails,
        after 3 s instead of 300 ms.
        """
        before = self.service._last_workflow_sweep
        seen: list[dict] = []  # references, not ids: a freed dict's id is reused
        latest = before
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            latest = self.service._last_workflow_sweep
            if latest is not before and (not seen or seen[-1] is not latest):
                seen.append(latest)
            if len(seen) >= 2 and "error" not in latest:
                break
            time.sleep(0.005)
        return latest


if __name__ == "__main__":
    unittest.main()
