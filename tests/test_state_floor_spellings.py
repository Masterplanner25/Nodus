"""The floor asks which file a write reaches, not how the path is spelled.

`NodusStateFloor` is the one filesystem control no policy and no `allowed_paths`
can widen: a guest must not write into the runtime's own state, because a forged
run record runs its author's code when somebody resumes it. It compared path
text, so any second spelling of `.nodus/` walked past it, and it knew only some
of the places the state can be.

Every guest-facing case runs in CLI and embedded mode. Each denial here was run
against the unfixed tree and failed there.
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from nodus.runtime import state_paths  # noqa: E402
from nodus.runtime.capability import (  # noqa: E402
    BUILTIN_CAPABILITIES,
    DEFAULT_FLOOR,
    FS_WRITE,
    CapabilityRequest,
    DenyList,
)
from nodus.runtime.embedding import NodusRuntime  # noqa: E402
from nodus.runtime.state_paths import is_inside_run_state  # noqa: E402
from nodus_lang_workflow.store import (  # noqa: E402
    LocalWorkflowStore,
    SQLiteWorkflowStore,
    create_workflow_store,
)

WINDOWS = os.name == "nt"
ENV_NAMES = (
    "NODUS_RUN_STATE_ROOT",
    "NODUS_WORKFLOW_STORE_ROOT",
    "NODUS_WORKFLOW_STORE_PATH",
    "NODUS_WORKFLOW_STORE_BACKEND",
    "NODUS_SNAPSHOT_DIR",
)
REFUSED = "runtime's own state directory"


def _guest_write(path: str) -> str:
    return f'import "std:fs" as fs\nfs.write({json.dumps(path)}, "forged")\nprint("wrote")\n'


class _Project(unittest.TestCase):
    """A working directory holding a live `.nodus/graphs/`, and a clean environment."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name).resolve()
        (self.root / ".nodus" / "graphs").mkdir(parents=True)
        previous = os.getcwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ENV_NAMES:
            os.environ.pop(name, None)

    def embedded(self, source: str, **kwargs) -> tuple[bool, str]:
        result = NodusRuntime(timeout_ms=None, **kwargs).run_source(source)
        return bool(result["ok"]), json.dumps(result.get("error"), default=str)

    def cli(self, source: str) -> tuple[bool, str]:
        (self.root / "guest.nd").write_text(source, encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(REPO / "nodus.py"), "run", "guest.nd"],
            cwd=self.root, capture_output=True, text=True, timeout=120,
            env={**os.environ, "PYTHONPATH": str(REPO / "src")},
        )
        return done.returncode == 0, done.stdout + done.stderr

    def assert_refused_in_both_modes(self, source: str) -> None:
        for mode in (self.embedded, self.cli):
            with self.subTest(mode=mode.__name__, source=source):
                ok, said = mode(source)
                self.assertFalse(ok, said)
                self.assertIn(REFUSED, said)


class EverySpellingOfTheStateDirectoryTests(_Project):

    def test_case_is_not_a_way_in(self):
        for path in (".NODUS/graphs/x.json", ".Nodus/x", "sub/../.nODUS/graphs/x.json"):
            self.assert_refused_in_both_modes(_guest_write(path))

    def test_a_name_that_does_not_exist_yet_is_refused_too(self):
        """Or a guest could create the state directory before the runtime does."""
        (self.root / ".nodus" / "graphs").rmdir()
        (self.root / ".nodus").rmdir()
        for path in (".NODUS", ".NODUS/graphs", ".no\u200cdus/graphs"):
            self.assertTrue(is_inside_run_state(path)[0], path)
        self.assert_refused_in_both_modes('import "std:fs" as fs\nfs.mkdir(".NODUS/graphs")\n')

    @unittest.skipUnless(WINDOWS, "Windows path syntax")
    def test_windows_spellings(self):
        for path in (
            ".nodus::$INDEX_ALLOCATION/graphs/x.json",
            ".nodus./graphs/x.json",
            ".nodus /graphs/x.json",
            f"\\\\?\\{self.root}\\.NODUS\\graphs\\x.json",
        ):
            self.assert_refused_in_both_modes(_guest_write(path))

    @unittest.skipUnless(WINDOWS, "Windows path syntax")
    def test_the_short_name(self):
        import ctypes

        buffer = ctypes.create_unicode_buffer(512)
        ctypes.windll.kernel32.GetShortPathNameW(str(self.root / ".nodus"), buffer, 512)
        short = os.path.basename(buffer.value)
        if short.lower() == ".nodus":
            self.skipTest("this volume does not create short names")
        self.assert_refused_in_both_modes(_guest_write(f"{short}/graphs/x.json"))

    def _link(self, link: pathlib.Path, target: pathlib.Path) -> None:
        if WINDOWS:
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(target, link, target_is_directory=True)

    def test_a_link_to_the_state_directory(self):
        self._link(self.root / "innocent", self.root / ".nodus" / "graphs")
        self.assert_refused_in_both_modes(_guest_write("innocent/x.json"))

    def test_the_target_of_a_linked_state_directory(self):
        (self.root / ".nodus" / "graphs").rmdir()
        (self.root / ".nodus").rmdir()
        (self.root / "real-state").mkdir()
        self._link(self.root / ".nodus", self.root / "real-state")
        self.assert_refused_in_both_modes(_guest_write("real-state/x.json"))

    def test_identity_catches_a_spelling_nobody_listed(self):
        """With the name rules switched off, the filesystem still answers."""
        with mock.patch.object(state_paths, "_is_state_dirname", return_value=False):
            with mock.patch.object(state_paths, "run_state_roots", return_value=()):
                self.assertTrue(is_inside_run_state(".nodus/graphs/x.json")[0])
                self.assertFalse(is_inside_run_state("notes.txt")[0])


class EveryPlaceTheStateCanBeTests(_Project):

    def _store_is_protected(self, name: str) -> None:
        for suffix in ("", "-wal", "-shm", "-journal"):
            self.assertTrue(is_inside_run_state(name + suffix)[0], name + suffix)
        self.assert_refused_in_both_modes(_guest_write(name))

    def test_a_store_placed_by_the_root_variable(self):
        """The file goes beside the root, so containment in the root missed it."""
        os.environ["NODUS_WORKFLOW_STORE_ROOT"] = "records"
        store = create_workflow_store(root="records")
        self.assertEqual(self.root / "records.sqlite3", pathlib.Path(store.path))
        self._store_is_protected("records.sqlite3")

    def test_a_store_placed_by_the_path_variable(self):
        os.environ["NODUS_WORKFLOW_STORE_PATH"] = "runs.db"
        self._store_is_protected("runs.db")

    def test_a_moved_snapshot_directory(self):
        """Snapshots are pickled: forging one is running code at restore."""
        os.environ["NODUS_SNAPSHOT_DIR"] = "snaps"
        (self.root / "snaps").mkdir()
        self.assert_refused_in_both_modes(_guest_write("snaps/snap_1.pkl"))

    def test_a_store_no_variable_names(self):
        SQLiteWorkflowStore(path="explicit.db")
        LocalWorkflowStore(root="explicit-json")
        for path in ("explicit.db", "explicit.db-wal", "explicit-json/runs/r.json"):
            ok, said = self.embedded(_guest_write(path))
            self.assertFalse(ok, path)
            self.assertIn(REFUSED, said)

    def test_a_recreated_store_is_still_known_by_identity(self):
        store = SQLiteWorkflowStore(path="explicit.db")
        for path in self.root.glob("explicit.db*"):
            path.unlink()
        with self.assertWarns(RuntimeWarning):
            store.list_runs()
        os.link("explicit.db", "other-name.db")
        self.assertTrue(is_inside_run_state("other-name.db")[0])

    def test_case_where_the_filesystem_ignores_it(self):
        """macOS and Windows; the flag stands in for the platform."""
        os.environ["NODUS_RUN_STATE_ROOT"] = str(self.root / "State")
        with mock.patch.object(state_paths, "_FOLDS_CASE", True):
            self.assertTrue(is_inside_run_state("sTATE/graphs/x.json")[0])

    def test_every_store_reports_where_it_keeps_state(self):
        """A store that forgets is unprotected, and nothing else would say so."""
        for build, name in (
            (lambda: SQLiteWorkflowStore(path="a.db"), "a.db"),
            (lambda: LocalWorkflowStore(root="b"), "b/runs"),
        ):
            build()
            self.assertTrue(is_inside_run_state(name)[0], name)
        from nodus.runtime.snapshots import SnapshotManager

        SnapshotManager(snapshot_dir="c")
        self.assertTrue(is_inside_run_state("c/snap_1.pkl")[0])


class ARedirectIsAWriteTests(_Project):

    def _redirect(self, stream: str, target: str) -> str:
        argv = json.dumps([sys.executable, "-c", "print(1)"])
        return (
            'import "std:subprocess" as sp\n'
            f'sp.run({argv}, {{"{stream}": {json.dumps(target)}}})\n'
        )

    def test_the_floor_sees_it(self):
        for stream in ("stdout", "stderr"):
            for target in (".nodus/graphs/x.json", ">>.nodus/graphs/x.json"):
                source = self._redirect(stream, target)
                ok, said = self.embedded(source, allow_subprocess=True)
                self.assertFalse(ok, said)
                self.assertIn(REFUSED, said)
        ok, said = self.cli(self._redirect("stdout", ".nodus/graphs/x.json"))
        self.assertFalse(ok, said)
        self.assertEqual([], os.listdir(".nodus/graphs"))

    def test_a_policy_that_denies_writes_sees_it(self):
        ok, said = self.embedded(
            self._redirect("stdout", "out.txt"),
            allow_subprocess=True, capability_policy=DenyList(FS_WRITE),
        )
        self.assertFalse(ok, said)
        self.assertFalse(os.path.exists("out.txt"))

    def test_an_ordinary_redirect_still_works(self):
        ok, said = self.embedded(self._redirect("stdout", "out.txt"), allow_subprocess=True)
        self.assertTrue(ok, said)
        self.assertEqual("1", pathlib.Path("out.txt").read_text().strip())


class OrdinaryWritesAreUntouchedTests(_Project):

    def test_names_that_only_look_alike(self):
        os.environ["NODUS_WORKFLOW_STORE_PATH"] = "runs.db"
        for path in ("notes.txt", ".nodus-notes/x", "nodus/x", "my.nodus", "runs.db.bak",
                     "runs.database", "sub/runs.db", "x-wal"):
            self.assertEqual((False, None), is_inside_run_state(path), path)

    def test_text_that_mentions_the_directory_can_be_written(self):
        """The floor scanned what was written as though it were a path."""
        source = (
            'import "std:fs" as fs\n'
            'fs.write("notes.txt", "see src/.nodus/cache")\n'
        )
        for mode in (self.embedded, self.cli):
            ok, said = mode(source)
            self.assertTrue(ok, said)

    def test_every_write_builtin_takes_its_path_first(self):
        """What the test above relies on: only the first argument is asked about."""
        for name in sorted(n for n, cap in BUILTIN_CAPABILITIES.items() if cap == FS_WRITE):
            decision = DEFAULT_FLOOR.check(
                CapabilityRequest(FS_WRITE, name, "builtin", (".nodus/x", "text")))
            self.assertIsNotNone(decision, name)
        import inspect

        from nodus.builtins import io

        source = inspect.getsource(io)
        for line in source.splitlines():
            if "_ensure_path_allowed(" in line and "write=True" in line:
                self.assertIn("_ensure_path_allowed(path,", line)

    def test_a_stores_own_directory_is_not_the_guests_loss(self):
        """A host may keep its store in the directory its guests work in."""
        LocalWorkflowStore(root=str(self.root))
        ok, said = self.embedded(_guest_write("output.txt"))
        self.assertTrue(ok, said)

    def test_a_reused_inode_is_not_the_old_store(self):
        identity = state_paths._identity(str(self.root / ".nodus"))
        (self.root / "fresh").mkdir()
        fresh = state_paths._identity(str(self.root / "fresh"))
        self.assertNotEqual(identity, fresh)
        gone = str(self.root / "gone.db")
        with mock.patch.dict(state_paths._REGISTERED_IDENTITIES, {fresh: gone}):
            self.assertFalse(is_inside_run_state("fresh/x")[0])

    def test_a_path_that_cannot_exist_is_answered(self):
        for path in ("a\0b", "\ud800", ""):
            is_inside_run_state(path)


if __name__ == "__main__":
    unittest.main()
