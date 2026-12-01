"""Closed-issue test for #1064: `nodus add` ignored a version constraint.

`nodus add mypackage "^1.0.0"` wrote the **latest** version from the local
registry into `nodus.toml` as an exact pin, 2.0.0 here, outside the range asked
for, and exited 0. `_package_add` passed only `positional[0]` on, and
`add_dependency` took no constraint. It is the positional-argument form of the
5.12.0 finding that an unknown flag was silently dropped (#791).

`add` now takes an optional constraint, writes it to the manifest as given, and
installs the best version it admits. A constraint nothing satisfies, or one
that does not parse, is refused before the manifest is touched. An argument
beyond the constraint is refused by name, and `remove` refuses its extras the
same way.
"""

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

import nodus as lang  # noqa: E402

VERSIONS = ("1.0.0", "1.5.0", "2.0.0")
MANIFEST = '[package]\nname = "app"\nversion = "0.1.0"\n\n[dependencies]\n'


@pytest.fixture
def project(tmp_path):
    registry = []
    for version in VERSIONS:
        pkg = tmp_path / "registry" / f"mypackage-{version}"
        pkg.mkdir(parents=True)
        (pkg / "nodus.toml").write_text(
            f'[package]\nname = "mypackage"\nversion = "{version}"\n', encoding="utf-8"
        )
        (pkg / "module.nd").write_text(f'export let version = "{version}"\n', encoding="utf-8")
        registry.append(
            f'[packages.mypackage."{version}"]\npath = "../../registry/mypackage-{version}"\n'
        )
    app = tmp_path / "app"
    (app / ".nodus").mkdir(parents=True)
    (app / "src").mkdir()
    (app / "src" / "main.nd").write_text("print(1)\n", encoding="utf-8")
    (app / "nodus.toml").write_text(MANIFEST, encoding="utf-8")
    (app / ".nodus" / "registry.toml").write_text("\n".join(registry), encoding="utf-8")
    return app


def _add(project, *args):
    return lang.main(["nodus", "add", *args, "--project-root", str(project)])


def _manifest(project) -> str:
    return (project / "nodus.toml").read_text(encoding="utf-8")


def _installed(project) -> str:
    text = (project / ".nodus" / "modules" / "mypackage" / "module.nd").read_text(encoding="utf-8")
    return text.split('"')[1]


# closes: #1064
def test_a_caret_constraint_is_written_and_its_best_match_installed(project):
    assert _add(project, "mypackage", "^1.0.0") == 0
    assert 'mypackage = "^1.0.0"' in _manifest(project)
    assert _installed(project) == "1.5.0"


# closes: #1064
def test_an_exact_constraint_installs_that_version(project):
    assert _add(project, "mypackage", "1.0.0") == 0
    assert 'mypackage = "1.0.0"' in _manifest(project)
    assert _installed(project) == "1.0.0"


def test_no_constraint_still_pins_the_latest(project):
    """Unchanged: the documented behaviour without a constraint."""
    assert _add(project, "mypackage") == 0
    assert 'mypackage = "2.0.0"' in _manifest(project)
    assert _installed(project) == "2.0.0"


# closes: #1064
def test_a_constraint_nothing_satisfies_is_refused_before_writing(project, capsys):
    assert _add(project, "mypackage", "^3.0.0") == 1
    err = capsys.readouterr().err
    assert "^3.0.0" in err
    for version in VERSIONS:
        assert version in err, f"the refusal should list {version}"
    assert _manifest(project) == MANIFEST
    assert not (project / ".nodus" / "modules" / "mypackage").exists()


# closes: #1064
def test_a_constraint_that_does_not_parse_is_refused(project, capsys):
    assert _add(project, "mypackage", "banana") == 1
    assert "banana" in capsys.readouterr().err
    assert _manifest(project) == MANIFEST


# closes: #1064
def test_an_argument_past_the_constraint_is_refused_by_name(project, capsys):
    assert _add(project, "mypackage", "^1.0.0", "stray") == 1
    assert "stray" in capsys.readouterr().err
    assert _manifest(project) == MANIFEST


# closes: #1064
def test_remove_refuses_a_second_package_instead_of_ignoring_it(project, capsys):
    assert _add(project, "mypackage") == 0
    before = _manifest(project)
    assert lang.main(["nodus", "remove", "mypackage", "other", "--project-root", str(project)]) == 1
    assert "other" in capsys.readouterr().err
    assert _manifest(project) == before
