"""Closed-issue test for #1065: a path dependency that is not a Nodus project.

`locallib = { path = "../locallib" }` naming a directory with no `nodus.toml`
failed `nodus install` and `nodus update` with a bare
`[Errno 2] No such file or directory: '.../locallib/nodus.toml'`. It named a
file the user never mentioned and gave no reason why it was wanted. A missing
directory, and a path naming a file, failed with the same text.

The resolver now checks the declared path before loading it and refuses each
case in its own words: the dependency name, the path as declared, the manifest
that declares it, and what to do. The check sits where every path dependency
is resolved, so a nested one gets the same message.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus.tooling.package_manager import install_dependencies_for_project  # noqa: E402

APP_MANIFEST = (
    '[package]\nname = "app"\nversion = "0.1.0"\n\n'
    '[dependencies]\nlocallib = {{ path = "{path}" }}\n'
)


def _app(tmp_path: Path, dep_path: str = "../locallib") -> Path:
    app = tmp_path / "app"
    app.mkdir()
    (app / "nodus.toml").write_text(APP_MANIFEST.format(path=dep_path), encoding="utf-8")
    return app


def _project(directory: Path, name: str, extra: str = "") -> None:
    directory.mkdir()
    (directory / "nodus.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "0.3.0"\n{extra}', encoding="utf-8"
    )
    (directory / "module.nd").write_text('export fn hi() { return "local" }\n', encoding="utf-8")


def _refusal(app: Path, **kwargs) -> str:
    with pytest.raises(ValueError) as caught:
        install_dependencies_for_project(str(app), **kwargs)
    message = str(caught.value)
    assert "Errno" not in message
    return message


# closes: #1065
@pytest.mark.parametrize("update", [False, True], ids=["install", "update"])
def test_directory_without_manifest_is_refused_with_the_reason(tmp_path, update):
    app = _app(tmp_path)
    lib = tmp_path / "locallib"
    lib.mkdir()
    (lib / "module.nd").write_text('export fn hi() { return "local" }\n', encoding="utf-8")

    message = _refusal(app, update=update)

    assert "path dependency 'locallib'" in message
    assert '"../locallib"' in message
    assert str(app / "nodus.toml") in message
    assert "has no nodus.toml" in message
    assert "must be a Nodus project" in message
    assert 'name = "locallib"' in message
    assert not (app / "nodus.lock").exists()


def test_missing_directory_gets_its_own_message(tmp_path):
    app = _app(tmp_path)

    message = _refusal(app)

    assert "path dependency 'locallib'" in message
    assert "does not exist" in message
    assert "has no nodus.toml" not in message


def test_path_naming_a_file_gets_its_own_message(tmp_path):
    app = _app(tmp_path)
    (tmp_path / "locallib").write_text("not a project", encoding="utf-8")

    message = _refusal(app)

    assert "is a file, not a directory" in message


def test_nested_path_dependency_names_the_manifest_that_declares_it(tmp_path):
    app = _app(tmp_path)
    _project(
        tmp_path / "locallib",
        "locallib",
        extra='\n[dependencies]\ninner = { path = "../inner" }\n',
    )
    (tmp_path / "inner").mkdir()

    message = _refusal(app)

    assert "path dependency 'inner'" in message
    assert str(tmp_path / "locallib" / "nodus.toml") in message
    assert "has no nodus.toml" in message


def test_control_a_path_dependency_with_a_manifest_installs(tmp_path):
    app = _app(tmp_path)
    _project(tmp_path / "locallib", "locallib")

    installed = install_dependencies_for_project(str(app))

    assert "locallib" in installed
    lock = (app / "nodus.lock").read_text(encoding="utf-8")
    assert 'version = "0.3.0"' in lock
    assert 'source = "path"' in lock


def test_cli_prints_the_refusal_and_exits_1(tmp_path):
    app = _app(tmp_path)
    (tmp_path / "locallib").mkdir()

    result = subprocess.run(
        [sys.executable, "-m", "nodus", "install"],
        cwd=app,
        env={**os.environ,"PYTHONPATH": str(_REPO_ROOT / "src")},
        capture_output=True,
        text=True,
        timeout=120,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "Errno" not in output
    assert "has no nodus.toml" in output
    assert "must be a Nodus project" in output
