"""Closed-issue test for #1154: no scaffold in `packages/` shadows a published package.

Seven scaffolds installed a top-level module named like a published companion
(`packages/nodus-http` shipped `nodus_http`, as does `nodus-http` on PyPI). Five
shared the distribution name too. Installing one replaced the published
package's module with an API that differs from it, and pip reported success.
It was live in this repo's own `.venv`: `import nodus_http` loaded the scaffold.

A distribution name alone does not prevent this. `packages/nodus-a2a` was already
`nodus-a2a-spec` and still shipped `nodus_a2a` (NAME-COL-001: the distribution is
what a user types, the module is what Python resolves). So both names are checked.

The published names come from `docs/ecosystem/README.md`, the ecosystem's list.
A scaffold that *is* the published package (it ships from `packages/`, as
`nodus-container` does) says so by pointing its `Homepage` at its own directory.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - 3.10 floor
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
README = ROOT / "docs" / "ecosystem" / "README.md"

_LINKED = re.compile(r"\[`(nodus-[a-z0-9-]+)`\]\(https://github\.com/Masterplanner25/")


def _published_names() -> set[str]:
    return set(_LINKED.findall(README.read_text(encoding="utf-8")))


def _scaffolds() -> list[Path]:
    return sorted(p for p in PACKAGES.glob("*/pyproject.toml"))


def _ships_from_here(pyproject: Path, data: dict) -> bool:
    homepage = data.get("project", {}).get("urls", {}).get("Homepage", "")
    return homepage.rstrip("/").endswith(f"/packages/{pyproject.parent.name}")


def _top_level_modules(pyproject: Path) -> list[str]:
    src = pyproject.parent / "src"
    mods = [d.name for d in src.iterdir() if (d / "__init__.py").is_file()]
    mods += [f.stem for f in src.glob("*.py")]
    return sorted(mods)


def test_the_published_list_is_read():
    # Without this, a change to the README's link format empties the set and
    # the test below passes on everything.
    names = _published_names()
    for expected in ("nodus-http", "nodus-agent", "nodus-a2a", "nodus-memory", "nodus-store-sql"):
        assert expected in names, (expected, sorted(names))


def test_every_python_scaffold_is_checked():
    dirs = {p.parent.name for p in _scaffolds()}
    assert {"nodus-http", "nodus-a2a", "nodus-container"} <= dirs, dirs
    for pyproject in _scaffolds():
        assert _top_level_modules(pyproject), f"{pyproject.parent.name}: no module found under src/"


# closes: #1154
def test_no_scaffold_shadows_a_published_package():
    published = _published_names()
    clashes = []
    for pyproject in _scaffolds():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        if _ships_from_here(pyproject, data):
            continue
        dist = data["project"]["name"]
        if dist in published:
            clashes.append(f"{pyproject.parent.name}: distribution {dist!r}")
        for mod in _top_level_modules(pyproject):
            if mod.replace("_", "-") in published:
                clashes.append(f"{pyproject.parent.name}: module {mod!r}")
    assert not clashes, (
        "scaffolds named like a published package (use a -spec / _spec name):\n  "
        + "\n  ".join(clashes)
    )
