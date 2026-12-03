"""Import resolution confines every path form to the project root.

`tests/test_import_containment.py` covers the `../` form through the loaders;
this file covers every form, end to end.

The check used to run only for paths beginning with `.`. A project-relative
path with `..` inside it (`sub/../../x.nd`) or an absolute path was joined and
normalised without being checked, and loaded a module from outside the root.
The `.nodus/modules` fallback joined the same path, so it escaped too.

The decision is made once, after normalisation, in `resolve_import_path`, which
every importer funnels into (the CLI, `NodusRuntime`, the LSP and the tooling
loader). Per the security-boundary rule, the escape is checked in both CLI mode
and embedded mode, and the legitimate forms are checked to still resolve.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).parents[1]
_SRC = str(_REPO_ROOT / "src")
sys.path.insert(0, _SRC)  # noqa: E402

from nodus import NodusRuntime  # noqa: E402


def _layout(tmp: str) -> str:
    """`tmp/outside.nd` beside `tmp/proj/`, which holds `inside.nd` and `sub/`."""
    proj = os.path.join(tmp, "proj")
    os.makedirs(os.path.join(proj, "sub"))
    Path(tmp, "outside.nd").write_text('print("outside")\n', encoding="utf-8")
    Path(proj, "inside.nd").write_text('print("inside")\n', encoding="utf-8")
    Path(proj, "sub", "deep.nd").write_text('print("deep")\n', encoding="utf-8")
    return proj


def _escapes(tmp: str) -> list[str]:
    outside = os.path.join(tmp, "outside.nd").replace("\\", "/")
    forms = [
        "../outside.nd",
        "./../outside.nd",
        "sub/../../outside.nd",
        "sub/../sub/../../outside.nd",
    ]
    # A drive-letter path is read as `package:module` and refused there, so
    # the absolute form that reaches this branch on Windows is drive-relative.
    forms.append(os.path.splitdrive(outside)[1])
    return forms


_INSIDE = {
    "inside.nd": "inside",
    "./inside.nd": "inside",
    "sub/deep.nd": "deep",
    "sub/../inside.nd": "inside",
    "./sub/../sub/deep.nd": "deep",
}


def _cli(proj: str, source: str) -> subprocess.CompletedProcess:
    Path(proj, "main.nd").write_text(source, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=_SRC)
    return subprocess.run(
        [sys.executable, "-m", "nodus", "run", "main.nd"],
        cwd=proj, env=env, capture_output=True, text=True, timeout=60,
    )


def _embedded(proj: str, source: str) -> dict:
    # `filename` must name an existing file for `./` paths to resolve from
    # its directory rather than the process CWD (see `run_source`).
    main = os.path.join(proj, "main.nd")
    Path(main).write_text(source, encoding="utf-8")
    return NodusRuntime(project_root=proj).run_source(source, filename=main)


class EmbeddedMode(unittest.TestCase):
    def test_every_escaping_form_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = _layout(tmp)
            for path in _escapes(tmp):
                with self.subTest(path=path):
                    result = _embedded(proj, f'import "{path}" as o\n')
                    self.assertFalse(result["ok"], f"{path!r} loaded: {result['stdout']!r}")
                    self.assertNotIn("outside", result["stdout"])
                    self.assertIn("escapes the project root", result["error"]["message"])

    def test_paths_inside_the_root_still_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = _layout(tmp)
            inside_abs = os.path.splitdrive(os.path.join(proj, "inside.nd").replace("\\", "/"))[1]
            for path, printed in {**_INSIDE, inside_abs: "inside"}.items():
                with self.subTest(path=path):
                    result = _embedded(proj, f'import "{path}" as o\n')
                    self.assertTrue(result["ok"], result.get("error"))
                    self.assertEqual(result["stdout"].strip(), printed)


class CliMode(unittest.TestCase):
    def test_every_escaping_form_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = _layout(tmp)
            for path in _escapes(tmp):
                with self.subTest(path=path):
                    proc = _cli(proj, f'import "{path}" as o\n')
                    self.assertNotEqual(proc.returncode, 0, f"{path!r} loaded: {proc.stdout!r}")
                    self.assertNotIn("outside", proc.stdout)
                    self.assertIn("escapes the project root", proc.stdout + proc.stderr)

    def test_a_path_inside_the_root_still_resolves(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = _layout(tmp)
            proc = _cli(proj, 'import "sub/../inside.nd" as o\n')
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual(proc.stdout.strip(), "inside")


if __name__ == "__main__":
    unittest.main()
