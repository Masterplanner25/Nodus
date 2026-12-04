"""Closed-issue test for #77: nodus workflow run --help shows help (BUG-V31E-03)."""

import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).parent.parent.parent


def _run_nodus(*args):
    # `-m nodus`, not the repo-root shim: the shim always runs the source tree,
    # and is absent when the tests run against an installed package.
    env = dict(os.environ, PYTHONPATH=str(_REPO_ROOT / "src"))
    result = subprocess.run(
        [sys.executable, "-m", "nodus"] + list(args),
        capture_output=True, text=True, env=env,
    )
    return result.returncode, result.stdout, result.stderr


def test_workflow_help_not_file_error():
    rc, stdout, stderr = _run_nodus("workflow", "run", "--help")
    # The help ran: an absent error message alone also passes when nothing ran.
    assert rc == 0, stdout + stderr
    # Should show help or exit 0/1 without "file not found: --help"
    assert "File not found: --help" not in stdout, f"Got file-not-found error: {stdout}"
    assert "File not found: --help" not in stderr, f"Got file-not-found error: {stderr}"


def test_graph_help_not_file_error():
    rc, stdout, stderr = _run_nodus("graph", "run", "--help")
    assert rc == 0, stdout + stderr
    assert "File not found: --help" not in stdout, f"Got file-not-found error: {stdout}"
    assert "File not found: --help" not in stderr, f"Got file-not-found error: {stderr}"


if __name__ == "__main__":
    test_workflow_help_not_file_error()
    test_graph_help_not_file_error()
    print("All #77 tests pass")
