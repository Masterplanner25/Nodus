"""A cached run re-checks where each import resolves (#1106).

The bytecode cache is keyed on the importing file's path and mtime, and its
staleness check followed the *resolved* files' mtimes. Neither changes when a
module is added at a path that resolves first, so after one run a project-local
`m.nd` added next to a cached `.nodus/modules/m/` was ignored, and so was a
`.nodus/modules/<name>/` copy added after an installed entry-point package --
until the importing file was touched. The docs promise "local always wins".

`deps.json` now records each import as written next to what it resolved to, and
the staleness check asks `resolve_import_path` again for each one.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.cli.cli import main  # noqa: E402


def _write(path: str, text: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def _run(project: str, *extra: str) -> tuple[str, str]:
    out, err = io.StringIO(), io.StringIO()
    cwd = os.getcwd()
    os.chdir(project)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["nodus", "run", *extra, os.path.join(project, "main.nd")])
    finally:
        os.chdir(cwd)
    if code != 0:
        raise AssertionError(err.getvalue())
    return out.getvalue().strip(), err.getvalue()


def _module(value: str) -> str:
    return f'export fn v() {{ return "{value}" }}\n'


# closes: #1106
class ACachedRunSeesANewResolution(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.project = self._tmp.name
        _write(os.path.join(self.project, ".nodus", "modules", "m", "index.nd"), _module("modules"))
        _write(os.path.join(self.project, "main.nd"), 'import "m" as m\nprint(m.v())\n')

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_project_local_module_added_later_wins(self):
        self.assertEqual(_run(self.project)[0], "modules")
        _write(os.path.join(self.project, "m.nd"), _module("project-local"))
        self.assertEqual(_run(self.project)[0], "project-local")

    def test_removing_it_falls_back(self):
        _write(os.path.join(self.project, "m.nd"), _module("project-local"))
        self.assertEqual(_run(self.project)[0], "project-local")
        os.remove(os.path.join(self.project, "m.nd"))
        self.assertEqual(_run(self.project)[0], "modules")

    def test_an_unchanged_project_still_uses_the_cache(self):
        _run(self.project)
        _out, err = _run(self.project, "--trace-imports")
        self.assertIn("(from bytecode cache)", err)

    def test_the_import_is_recorded_as_written(self):
        _run(self.project)
        with open(os.path.join(self.project, ".nodus", "deps.json"), encoding="utf-8") as fh:
            deps = json.load(fh)
        node = deps["modules"][os.path.abspath(os.path.join(self.project, "main.nd"))]
        ((raw, resolved),) = node["specs"]
        self.assertEqual(raw, "m")
        self.assertTrue(resolved.endswith(os.path.join("modules", "m", "index.nd")), resolved)

    def test_an_entry_without_specs_is_rechecked_once(self):
        # Written before #1106: it cannot be checked, so it counts as stale.
        _run(self.project)
        deps_path = os.path.join(self.project, ".nodus", "deps.json")
        with open(deps_path, encoding="utf-8") as fh:
            deps = json.load(fh)
        for node in deps["modules"].values():
            node.pop("specs", None)
        with open(deps_path, "w", encoding="utf-8") as fh:
            json.dump(deps, fh)
        _write(os.path.join(self.project, "m.nd"), _module("project-local"))
        self.assertEqual(_run(self.project)[0], "project-local")


# closes: #1106
class ALocalCopyBeatsAnInstalledPackageAfterACachedRun(unittest.TestCase):
    def test_modules_copy_added_after_the_installed_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = os.path.join(tmp, "site")
            _write(os.path.join(site, "nodus_issue1106", "__init__.py"),
                   "import os\ndef get_nd_root():\n"
                   "    return os.path.join(os.path.dirname(__file__), 'nd')\n")
            _write(os.path.join(site, "nodus_issue1106", "nd", "index.nd"), _module("installed"))
            _write(os.path.join(site, "nodus_issue1106-0.1.dist-info", "METADATA"),
                   "Metadata-Version: 2.1\nName: nodus-issue1106\nVersion: 0.1\n")
            _write(os.path.join(site, "nodus_issue1106-0.1.dist-info", "entry_points.txt"),
                   "[nodus.nd]\nnodus-issue1106 = nodus_issue1106:get_nd_root\n")
            project = os.path.join(tmp, "proj")
            _write(os.path.join(project, "main.nd"), 'import "nodus-issue1106" as ex\nprint(ex.v())\n')
            sys.path.insert(0, site)
            try:
                self.assertEqual(_run(project)[0], "installed")
                _write(os.path.join(project, ".nodus", "modules", "nodus-issue1106", "index.nd"),
                       _module("local copy"))
                self.assertEqual(_run(project)[0], "local copy")
            finally:
                sys.path.remove(site)
                sys.modules.pop("nodus_issue1106", None)


if __name__ == "__main__":
    unittest.main()
