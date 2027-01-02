"""Where a program's imports may reach, for code that is not the host's own.

An import is confined to a root folder (`module_loader.resolve_import_path`).
When nobody names one, it is worked out from the program's folder, which comes
from its `filename`. That is right for `nodus run file.nd` and wrong wherever
the filename is supplied by the code being confined, or by a client: they then
choose the folder they are confined to. `tool_call("nodus_execute", ...)`,
`nodus_check`, `nodus_dis` and every `nodus serve` route that takes a `filename`
did that.

So whoever builds a VM for such code says where its imports may reach, and the
loader, which every route goes through, never works out a root outside that.

Kept beside the VM rather than on it: a VM's attribute count is budgeted (#702).
"""

from __future__ import annotations

import os
import weakref
from collections.abc import Iterable

from nodus.tooling.project import find_project_root
from nodus.vm.vm_chain import root_vm

#: VM -> the folders its imports are confined to, most specific choice first.
_LIMITS: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
#: VM -> the root its program was loaded with.
_ROOTS: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _contains(root: str, path: str) -> bool:
    def inside(parent: str, child: str) -> bool:
        parent, child = os.path.normcase(parent), os.path.normcase(child)
        try:
            return os.path.commonpath([parent, child]) == parent
        except ValueError:  # different drives
            return False

    return (inside(os.path.abspath(root), os.path.abspath(path))
            or inside(os.path.realpath(root), os.path.realpath(path)))


def working_root() -> str:
    """The root a program with no file of its own gets: the working directory's project."""
    cwd = os.getcwd()
    return os.environ.get("NODUS_PROJECT_ROOT") or find_project_root(cwd) or cwd


def choose_root(base_dir: str, limits: Iterable[str]) -> str:
    """The import root for a program in *base_dir* that may not leave *limits*.

    Its own project if that is inside one of them, otherwise the one it is in.
    A program outside them all gets the first, and its relative imports then
    fail as leaving the root, which is the refusal.
    """
    limits = list(limits)
    found = os.environ.get("NODUS_PROJECT_ROOT") or find_project_root(base_dir)
    if found is not None and any(_contains(limit, found) for limit in limits):
        return os.path.abspath(found)
    for limit in limits:
        if _contains(limit, base_dir):
            return os.path.abspath(limit)
    return os.path.abspath(limits[0])


def limit_imports(vm, limits: Iterable[str] | None) -> None:
    """Confine what *vm* imports to *limits*. `None` lifts a limit set before."""
    if limits is None:
        _LIMITS.pop(vm, None)
    else:
        _LIMITS[vm] = tuple(limits)


def import_limits(vm) -> tuple[str, ...] | None:
    return None if vm is None else _LIMITS.get(root_vm(vm)) or _LIMITS.get(vm)


def record_import_root(vm, root: str | None) -> None:
    if vm is not None and root:
        _ROOTS[vm] = os.path.abspath(root)


def import_root(vm) -> str:
    """Where *vm*'s program imports from. For code run on its behalf."""
    if vm is None:
        return working_root()
    # A module call runs on a child VM, which loaded no program of its own.
    return _ROOTS.get(vm) or _ROOTS.get(root_vm(vm)) or working_root()


def label_dir(filename: str | None, root: str) -> str:
    """The folder relative imports start from, for a guest-supplied *filename*.

    `None` and labels such as `<memory>` name no file, so they start in the
    working directory when that is inside *root*, and in *root* when it is not.
    """
    start = os.getcwd() if _contains(root, os.getcwd()) else root
    if not filename or filename.startswith("<"):
        return start
    return os.path.dirname(os.path.normpath(os.path.join(start, filename)))
