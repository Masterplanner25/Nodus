"""A directory passed to `fs.*` is reported as a directory on Windows too (#1114).

Windows raises `PermissionError`, not `IsADirectoryError`, when a directory is
opened or removed as a file. `fs.read` and `fs.read_bytes` checked
`os.path.isdir` in that branch; `fs.write`, `fs.write_bytes`, `fs.append` and
`fs.delete` did not, so on Windows they said `permission denied: "d"` for a
directory. All six now ask one helper.

CI runs on Linux, where the error is `IsADirectoryError` and the Windows branch
never runs, so `WindowsErrors` forces it: `open` and `os.remove` raise
`PermissionError` for the directory, as Windows does.
"""

import builtins
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.builtins import io as io_builtins  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402

CALLS = {
    "delete": ('fs.delete("d")', 'cannot delete a directory with fs.delete: "d"'),
    "read": ('fs.read("d")', 'expected a file, got a directory: "d"'),
    "read_bytes": ('fs.read_bytes("d")', 'expected a file, got a directory: "d"'),
    "write": ('fs.write("d", "x")', 'expected a file, got a directory: "d"'),
    "write_bytes": ('fs.write_bytes("d", [1i])', 'expected a file, got a directory: "d"'),
    "append": ('fs.append("d", "x")', 'expected a file, got a directory: "d"'),
}


def _messages(project: str) -> dict:
    source = 'import "std:fs" as fs\n' + "".join(
        f'print("{name}|" + str({call}))\n' for name, (call, _) in CALLS.items())
    cwd = os.getcwd()
    os.chdir(project)
    try:
        result = NodusRuntime(timeout_ms=None, project_root=project).run_source(
            source, filename=os.path.join(project, "main.nd"))
    finally:
        os.chdir(cwd)
    if not result["ok"]:
        raise AssertionError(result.get("error"))
    return dict(line.split("|", 1) for line in result["stdout"].splitlines())


def _windows_like_errors(project: str):
    """`open` and `os.remove` raise PermissionError for the directory `d`."""
    target = os.path.normcase(os.path.join(project, "d"))
    real_open, real_remove = builtins.open, os.remove

    def is_target(path) -> bool:
        return os.path.normcase(os.path.abspath(path)) == target

    def fake_open(path, *args, **kwargs):
        if isinstance(path, str) and is_target(path):
            raise PermissionError(13, "Permission denied", path)
        return real_open(path, *args, **kwargs)

    def fake_remove(path, *args, **kwargs):
        if is_target(path):
            raise PermissionError(13, "Permission denied", path)
        return real_remove(path, *args, **kwargs)

    return mock.patch.multiple(io_builtins, open=fake_open, create=True), \
        mock.patch.object(io_builtins.os, "remove", fake_remove)


# closes: #1114
class ADirectoryIsReportedAsOne(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = self._tmp.name
        os.mkdir(os.path.join(self.project, "d"))

    def tearDown(self):
        self._tmp.cleanup()

    def _check(self, got: dict):
        for name, (_call, expected) in CALLS.items():
            with self.subTest(name):
                self.assertEqual(got[name], expected)

    def test_on_this_platform(self):
        self._check(_messages(self.project))

    def test_where_the_os_says_permission_error(self):
        patch_open, patch_remove = _windows_like_errors(self.project)
        with patch_open, patch_remove:
            self._check(_messages(self.project))

    def test_a_real_permission_failure_still_says_so(self):
        # A file, not a directory: the helper must not call it one.
        with open(os.path.join(self.project, "plain.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
        cwd = os.getcwd()
        os.chdir(self.project)
        try:
            with mock.patch.object(io_builtins.os, "remove",
                                   side_effect=PermissionError(13, "Permission denied")):
                got = NodusRuntime(timeout_ms=None, project_root=self.project).run_source(
                    'import "std:fs" as fs\nprint(fs.delete("plain.txt"))\n',
                    filename=os.path.join(self.project, "main.nd"))
        finally:
            os.chdir(cwd)
        self.assertTrue(got["ok"], got.get("error"))
        self.assertEqual(got["stdout"].strip(), 'permission denied: "plain.txt"')


if __name__ == "__main__":
    unittest.main()
