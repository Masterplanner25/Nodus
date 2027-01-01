"""The local workflow store refuses a store path rather than dropping it (#1209).

`create_workflow_store(backend="local", path=...)` passed on only `root`, so
`nodus serve --workflow-store-path` and `RuntimeService(workflow_store_path=)`
were accepted and did nothing, and two services given different paths shared one
store. The path is a SQLite file. Reading it as the JSON store's root would have
moved that store away from the runs already in the default one without a word,
so the combination is refused.

`migrate-store` is the sibling: it handed the environment's path to both ends,
and one end is always the JSON store.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

from nodus.services.server import RuntimeService  # noqa: E402
from nodus_lang_workflow.runner import (  # noqa: E402
    configure_default_workflow_runner,
    get_default_workflow_runner,
    reset_default_workflow_runner,
)
from nodus_lang_workflow.store import (  # noqa: E402
    LocalWorkflowStore,
    WorkflowStoreConfigError,
    create_workflow_store,
)

_VARS = ("NODUS_WORKFLOW_STORE_BACKEND", "NODUS_WORKFLOW_STORE_PATH",
         "NODUS_WORKFLOW_STORE_ROOT", "NODUS_RUN_STATE_ROOT")


class _Isolated(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(reset_default_workflow_runner)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self._tmp.name)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in _VARS:
            os.environ.pop(name, None)
        reset_default_workflow_runner()

    def _nodus(self, *args, **env):
        return subprocess.run(
            [sys.executable, "-m", "nodus", *args], cwd=self._tmp.name, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=str(_REPO / "src"), **env), timeout=120,
        )


# closes: #1209
class ALocalStoreWithAPathIsRefused(_Isolated):
    def test_by_every_door(self):
        def from_environment():
            os.environ["NODUS_WORKFLOW_STORE_BACKEND"] = "local"
            os.environ["NODUS_WORKFLOW_STORE_PATH"] = "a.db"
            return get_default_workflow_runner()

        doors = {
            "factory": lambda: create_workflow_store(backend="local", path="a.db"),
            "factory, root too": lambda: create_workflow_store(backend=" Local ", root="r", path="a.db"),
            "configure": lambda: configure_default_workflow_runner(backend="local", path="a.db"),
            "service": lambda: RuntimeService(workflow_store_backend="local", workflow_store_path="a.db"),
            "environment": from_environment,
        }
        for name, build in doors.items():
            with self.subTest(door=name):
                with self.assertRaises(WorkflowStoreConfigError) as caught:
                    build()
                message = str(caught.exception)
                self.assertIn("a.db", message)
                self.assertIn("--workflow-store-path", message)
                self.assertIn("NODUS_WORKFLOW_STORE_PATH", message)
                self.assertIn("NODUS_WORKFLOW_STORE_ROOT", message)
        left = [p.name for p in Path(self._tmp.name).rglob("*")]
        self.assertEqual([n for n in left if n not in (".nodus", "snapshots")], [], "a refused store left files behind")

    def test_the_remedy_it_names_moves_the_store(self):
        moved = os.path.join(self._tmp.name, "moved")
        os.environ["NODUS_WORKFLOW_STORE_ROOT"] = moved
        service = RuntimeService(workflow_store_backend="local")
        self.addCleanup(service.close)
        self.assertEqual(os.path.abspath(str(service.workflow_runner.store.root)), moved)

    def test_local_without_a_path_and_sqlite_with_one_still_work(self):
        self.assertIsInstance(create_workflow_store(backend="local"), LocalWorkflowStore)
        target = os.path.join(self._tmp.name, "a.db")
        for backend in ("sqlite", None):
            with self.subTest(backend=backend):
                self.assertEqual(create_workflow_store(backend=backend, path=target).path, target)


class TheCommandLine(_Isolated):
    def test_bad_settings_are_one_line_from_every_kind_of_command(self):
        cases = {
            "takes no path": dict(NODUS_WORKFLOW_STORE_BACKEND="local", NODUS_WORKFLOW_STORE_PATH="a.db"),
            "no such backend": dict(NODUS_WORKFLOW_STORE_BACKEND="postgres"),
        }
        says = {"takes no path": "does not take a store path (a.db)",
                "no such backend": "Unknown workflow store backend: postgres"}
        for name, env in cases.items():
            for args in (("workflow", "runs"), ("serve", "--port", "0")):
                with self.subTest(case=name, command=args[0]):
                    done = self._nodus(*args, **env)
                    self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                    self.assertIn(says[name], done.stderr)
                    self.assertNotIn("Traceback", done.stderr)

    def test_migrate_store_still_works_with_the_sqlite_path_in_the_environment(self):
        """The documented setup for SQLite sets that variable, and the source of
        this migration is the JSON store."""
        LocalWorkflowStore(root=os.path.join(".nodus", "workflow_framework")).create_run(
            run_id="g_old", graph_id="g_old", workflow_name="w", execution_kind="workflow")
        target = os.path.join(self._tmp.name, "moved.db")
        done = self._nodus("workflow", "migrate-store", "--to", "sqlite", NODUS_WORKFLOW_STORE_PATH=target)
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout)
        self.assertEqual(report["migrated"], ["g_old"])
        self.assertEqual(report["target"]["path"], target)

        back = self._nodus("workflow", "migrate-store", "--to", "local", NODUS_WORKFLOW_STORE_PATH=target)
        self.assertEqual(back.returncode, 0, back.stderr)
        self.assertEqual(json.loads(back.stdout)["source"]["path"], target)

    def test_migrating_to_local_with_a_store_path_is_refused(self):
        done = self._nodus("workflow", "migrate-store", "--to", "local", "--store-path", "a.db")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("does not take a store path", done.stderr)
        self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
