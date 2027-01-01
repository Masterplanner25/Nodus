"""`nodus_gate --closed-issues --installed <python>` tests the installed package.

Gate 4 said to run the regression tests "against the installed wheel", and the
way it was done tested the source tree whatever was installed: the gate put
`src/` on PYTHONPATH, `tests/conftest.py` inserted it, most test files insert it
again (some by this machine's absolute path), and the repo-root `nodus.py` shim
makes `import nodus` resolve to the checkout for any process run from the repo.

Installed mode runs from a copy of the tracked tree whose `src/` is the
installed packages and which has no shim, and conftest imports the packages
first and refuses anything not installed. These tests pin each part.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))  # noqa: E402
sys.path.insert(0, str(REPO / "src"))  # noqa: E402

from tools.nodus_gate.closed_issues_phase import (  # noqa: E402
    INSTALLED_PACKAGES,
    build_installed_tree,
    installed_location,
    resolve_installed,
)


class TheTreeIsMadeOfTheInstalledPackages(unittest.TestCase):
    """Built from stand-in "installed" packages, each with a marker file the
    checkout does not have, so the test can tell which one landed in `src/`."""

    @classmethod
    def setUpClass(cls):
        cls.site = tempfile.mkdtemp(prefix="fake-site-packages-")
        cls.locations = {}
        for name in INSTALLED_PACKAGES:
            package = Path(cls.site, "site-packages", name)
            (package / "__pycache__").mkdir(parents=True)
            (package / "__init__.py").write_text(f"# installed {name}\n", encoding="utf-8")
            (package / "SHIPPED_MARKER").write_text("from the wheel\n", encoding="utf-8")
            (package / "__pycache__" / "x.pyc").write_bytes(b"")
            cls.locations[name] = str(package / "__init__.py")
        cls.tree = build_installed_tree(str(REPO), cls.locations)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tree, ignore_errors=True)
        shutil.rmtree(cls.site, ignore_errors=True)

    def test_src_holds_the_installed_packages_not_the_checkout(self):
        for name in INSTALLED_PACKAGES:
            package = Path(self.tree, "src", name)
            self.assertTrue((package / "SHIPPED_MARKER").is_file(), name)
            self.assertEqual((package / "__init__.py").read_text(encoding="utf-8"), f"# installed {name}\n")
            self.assertFalse((package / "__pycache__").exists())
        # Nothing of the checkout's own src/ came along.
        self.assertFalse(Path(self.tree, "src", "nodus", "vm").exists())

    def test_the_shim_is_left_out(self):
        self.assertFalse(Path(self.tree, "nodus.py").exists())

    def test_the_tests_and_the_documents_they_read_are_there(self):
        for rel in ("tests/conftest.py", "tests/closed_issues", "CHANGELOG.md", "docs", "tools"):
            self.assertTrue(Path(self.tree, rel).exists(), rel)


class ASourceCheckoutIsRefused(unittest.TestCase):
    def test_this_interpreter_resolves_to_a_source_tree_and_is_refused(self):
        """Here the packages come from `src/` (an editable install, or not
        installed at all). The run must refuse, not test a source tree and
        call it the wheel."""
        locations, error = resolve_installed(sys.executable)
        if all(installed_location(locations.get(n)) for n in INSTALLED_PACKAGES):
            self.skipTest("this interpreter has a real installed nodus-lang")
        self.assertTrue(error)


class ARelativeInterpreterPathRuns(unittest.TestCase):
    def test_a_path_relative_to_the_caller_is_found(self):
        """`release-sequence.md` gives `--installed .venv-validation/Scripts/python.exe`,
        a path relative to the repo. The probe ran it from an empty temp
        directory, where it named nothing: `could not run ...: [WinError 2]`
        at the 6.2.0 cut. Whatever this interpreter resolves to, the run must
        get as far as asking it."""
        from tools.nodus_gate.closed_issues_phase import run_closed_issues_phase

        # Written as the documented command writes it, with `/`. On Windows a
        # relative path with `\` happened to resolve against the parent's
        # directory anyway, so a test using `os.path.relpath` as-is passed on
        # the unfixed code and proved nothing.
        try:
            relative = os.path.relpath(sys.executable).replace(os.sep, "/")
        except ValueError:  # another drive on Windows: no relative path exists
            self.skipTest("the interpreter is on another drive")
        self.assertTrue(os.path.dirname(relative), "needs a path with a directory part")
        self.assertFalse(os.path.isabs(relative))
        with tempfile.TemporaryDirectory() as root:
            Path(root, "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
            result = run_closed_issues_phase(root, installed_python=relative)
        self.assertNotIn("could not run", result.installed_error)
        self.assertTrue(result.installed_from, result.installed_error)


class InstalledLocation(unittest.TestCase):
    def test_site_packages_is_installed(self):
        path = os.path.join("venv", "Lib", "site-packages", "nodus", "__init__.py")
        self.assertTrue(installed_location(path))

    def test_a_source_tree_is_not(self):
        self.assertFalse(installed_location(str(REPO / "src" / "nodus" / "__init__.py")))
        self.assertFalse(installed_location(str(REPO / "nodus.py")))
        self.assertFalse(installed_location("ERROR: ModuleNotFoundError('nodus')"))


class TestsFindThePackageByItsPath(unittest.TestCase):
    def test_no_closed_issue_test_reads_nodus_dunder_file(self):
        """A test that reads a source file finds the package as `nodus.__path__[0]`:
        `src/nodus` in development, the installed directory in installed mode.
        Not `nodus.__file__`: the repo-root `nodus.py` shim can occupy `nodus`,
        and its `__file__` is the repo root, so `Path(nodus.__file__).parent`
        named the wrong directory whenever a test put the root on `sys.path`
        first -- which depends on test order (found under #1144). Nor the same
        question asked through `import_module(...)`, which this missed (#1212)."""
        asks = re.compile(r"\bnodus\.__file__|import_module\([^)\n]*\)\.__file__")
        offenders = [
            path.name for path in sorted((REPO / "tests" / "closed_issues").glob("issue_*.py"))
            if asks.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])


class ConftestRefusesASourceTree(unittest.TestCase):
    def test_installed_mode_stops_before_any_test_runs(self):
        """Run from the checkout, `nodus` resolves to the source tree, so the
        guard must end the session with exit 2 and say why."""
        env = dict(os.environ, NODUS_TEST_INSTALLED="1", PYTHONPATH=str(REPO / "src"))
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "--co", "-q",
             str(REPO / "tests" / "closed_issues" / "issue_1116.py")],
            cwd=REPO, env=env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("not an installed package", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
