"""Where a run's state lives, and what the Floor must therefore protect (#585).

A durable run is **one thing split across two directories**: the graph state and
checkpoint in `.nodus/graphs/`, and the run record in
`.nodus/workflow_framework/`. #476 gave those two halves a shared *lifecycle* —
cleanup and the record cap remove them together. Their *location* stayed
asymmetric: `NODUS_WORKFLOW_STORE_ROOT` moved the record half and nothing moved
the graph half, which was a hardcoded module constant. So "give this process its
own store" was not expressible, and every tenant in a process shared one
CWD-relative `.nodus/graphs/`.

`NODUS_RUN_STATE_ROOT` moves both halves together. There is deliberately **no**
per-half variable for graphs: a second knob would re-enable exactly the
half-relocated state this exists to prevent. `NODUS_WORKFLOW_STORE_ROOT` is kept
because it is documented and pinned by a test, but it now reads as the narrower,
legacy gesture that it is.

**Two families live under `.nodus/` and only one of them is here.** These are the
*run-state* paths, resolved against the current working directory. The others —
`cache/`, `modules/`, `deps.json` — are project-scoped, resolved against
`find_project_root()`, and have nothing to do with which run wrote them. Moving
those would change module resolution, so this variable is named for the half it
actually moves rather than for the whole directory.

**The Floor consults these roots.** `DEFAULT_FLOOR` forbids a Nodus program from
writing into the runtime's own state, and it used to answer that question by
looking for a literal `.nodus` path segment. Relocated state has no such segment,
so the supported way to move the store also moved it out of the Floor's reach —
demonstrated, not inferred: with `NODUS_WORKFLOW_STORE_ROOT` set, a guest calling
`fs.write("../relocated/pwned.txt", …)` succeeded, while the identical write to
the default location was denied. `run_state_roots()` is what closes that, and it
is why this module imports only the standard library: `capability.py` is a low-level
module and must be able to import it.
"""

import os
import sys
import unicodedata


STATE_DIRNAME = ".nodus"
GRAPHS_DIRNAME = "graphs"
WORKFLOW_DIRNAME = "workflow_framework"
WORKFLOW_SQLITE_FILENAME = "workflow_framework.sqlite3"

RUN_STATE_ROOT_ENV = "NODUS_RUN_STATE_ROOT"
WORKFLOW_STORE_ROOT_ENV = "NODUS_WORKFLOW_STORE_ROOT"
WORKFLOW_STORE_PATH_ENV = "NODUS_WORKFLOW_STORE_PATH"
SNAPSHOT_DIR_ENV = "NODUS_SNAPSHOT_DIR"

#: Longest id we will turn into a filename. Real ids are a short prefix plus
#: 8–12 hex; 128 is slack, not a target.
_MAX_STATE_ID_LEN = 128


class InvalidStateId(ValueError):
    """A run/graph/snapshot id that must not be built into a filesystem path.

    These ids name a `<id>.json`/`.pkl` file under a run-state root, and several
    reach that path builder straight from a caller the runtime did not author: a
    guest `resume_workflow(id)`, an HTTP `graph_id`, a restored `snapshot`. An id
    with a path separator or `..` then escapes the state directory. Every path
    builder for run state validates through `safe_state_id`, so the check lives in
    one place rather than at each of the four sites (see `safe_state_id`).
    """


def safe_state_id(value: str) -> str:
    """Return *value* if it is a usable id, else raise `InvalidStateId`.

    Deliberately an allowlist, not a `..`/separator blocklist: a real id is a
    prefix (`g_`, `snap_`, `run_`, `task_`) plus an ASCII-alnum body, so letters,
    digits, `_` and `-` are all one ever needs, and anything else — a separator,
    a drive letter's `:`, a `.`, a NUL — cannot name a run and is refused. ASCII
    only on purpose: `str.isalnum` would admit Unicode digits and letters that a
    filesystem may fold onto `.` or a separator.
    """
    if not isinstance(value, str) or not value:
        raise InvalidStateId("state id must be a non-empty string")
    if len(value) > _MAX_STATE_ID_LEN:
        raise InvalidStateId(f"state id longer than {_MAX_STATE_ID_LEN} characters")
    for char in value:
        if not (("a" <= char <= "z") or ("A" <= char <= "Z")
                or ("0" <= char <= "9") or char in "_-"):
            raise InvalidStateId(
                f"state id {value!r} has a character that cannot be in a filename id"
            )
    return value


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def run_state_root() -> str:
    """The directory holding both halves of a run's state.

    Read on every call rather than cached, because a host may set it after
    import and the test suite chdirs constantly; a cached value would make the
    answer depend on import order.
    """
    return _env(RUN_STATE_ROOT_ENV) or STATE_DIRNAME


def graph_root() -> str:
    """Graph state and checkpoints. Moves only with `NODUS_RUN_STATE_ROOT`."""
    return os.path.join(run_state_root(), GRAPHS_DIRNAME)


def workflow_store_root() -> str:
    """Run records.

    `NODUS_WORKFLOW_STORE_ROOT` still wins, so anything relying on it keeps
    working — but note that using it *alone* is the half-relocated state #585 is
    about: the records move and the graphs do not.
    """
    return _env(WORKFLOW_STORE_ROOT_ENV) or os.path.join(run_state_root(), WORKFLOW_DIRNAME)


def workflow_sqlite_path() -> str:
    """Default path for the SQLite store — a file beside the local store, not inside it."""
    return os.path.join(run_state_root(), WORKFLOW_SQLITE_FILENAME)


def sqlite_path_beside(store_root: str) -> str:
    """The SQLite file that goes with a JSON store rooted at *store_root*."""
    return os.path.abspath(store_root).rstrip("\\/") + ".sqlite3"


def snapshot_root() -> str:
    """Session snapshots. Pickled, so writing one is running code at restore."""
    return _env(SNAPSHOT_DIR_ENV) or os.path.join(STATE_DIRNAME, "snapshots")


#: State paths in use that no variable names: a store built with an explicit
#: `root=` or `path=`, or from `--workflow-store-path`. Two indexes, so the cost
#: of a guest write does not grow with the number of stores a host has open.
#: Never pruned: the file outlives the object that opened it, and a parked run
#: in it is still worth forging.
_REGISTERED: dict[str, str] = {}
_REGISTERED_IDENTITIES: dict[tuple[int, int], str] = {}


def register_state_path(path: str) -> None:
    """Protect *path*, a state directory or SQLite file, from guest writes.

    Anything that keeps runtime state outside `.nodus/` must call this. The
    floor cannot protect a location it was never told about. Call it again once
    the path exists, or has been recreated, so its identity is known as well as
    its name.
    """
    absolute = os.path.abspath(path)
    _REGISTERED[_canonical(absolute)] = absolute
    identity = _identity(absolute)
    if identity is not None:
        _REGISTERED_IDENTITIES[identity] = absolute


def run_state_roots() -> tuple[str, ...]:
    """Every path the settings put run state at, absolute and de-duplicated.

    Directories and SQLite files both. With what `register_state_path` was told,
    this is the Floor's deny-list; order is not significant. Each SQLite file appears wherever a variable would put it,
    because the process that resumes a run need not be the one running the guest.
    """
    seen: dict[str, None] = {}
    paths = [
        run_state_root(), graph_root(), workflow_store_root(), snapshot_root(),
        workflow_sqlite_path(), sqlite_path_beside(workflow_store_root()),
    ]
    store_path = _env(WORKFLOW_STORE_PATH_ENV)
    if store_path:
        paths.append(store_path)
    for path in paths:
        seen.setdefault(os.path.abspath(path), None)
    return tuple(seen)


#: What SQLite appends to a database's name. A forged `-wal` or `-journal` is
#: replayed into the database, so these are the database.
_SQLITE_SIDE_FILES = ("-wal", "-shm", "-journal")

_IS_WINDOWS = os.name == "nt"
_FOLDS_CASE = _IS_WINDOWS or sys.platform == "darwin"


def _real(path: str) -> str:
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        # A NUL or an unencodable character. Opening it fails the same way.
        return os.path.abspath(path)


def _windows_name(component: str) -> str:
    """The name Windows opens for *component*: no `:stream`, no trailing dot or space."""
    if component in (".", ".."):
        return component
    return component.split(":", 1)[0].rstrip(". ")


def _components(path: str) -> tuple[str, list[str]]:
    drive, rest = os.path.splitdrive(os.path.normpath(path))
    names = [name for name in rest.split(os.sep) if name]
    if _IS_WINDOWS:
        names = [_windows_name(name) for name in names]
    return drive, names


def _fold(path: str) -> str:
    return unicodedata.normalize("NFC", path).casefold() if _FOLDS_CASE else path


def _canonical(path: str) -> str:
    """One comparable spelling: links and short names resolved, case folded
    where the platform's filesystem ignores it."""
    drive, names = _components(_real(path))
    return _fold(drive + os.sep + os.sep.join(names))


def _is_state_dirname(name: str) -> bool:
    """Whether a filesystem could open *name* as `.nodus`.

    Case and invisible characters are ignored on every platform, not only where
    the default filesystem ignores them: a Linux host can mount one that does,
    and refusing a guest a directory called `.NODUS` costs nothing.
    """
    visible = "".join(ch for ch in name if unicodedata.category(ch) != "Cf")
    return unicodedata.normalize("NFKC", visible).casefold() == STATE_DIRNAME


def _identity(path: str) -> tuple[int, int] | None:
    try:
        found = os.stat(path)
    except (OSError, ValueError):
        return None
    # Some network filesystems report no inode; zero identifies nothing.
    return (found.st_dev, found.st_ino) if found.st_ino else None


def _ancestry(path: str) -> list[str]:
    """*path* and every directory above it."""
    chain = [path]
    while True:
        parent = os.path.dirname(chain[-1])
        if parent == chain[-1]:
            return chain
        chain.append(parent)


def is_inside_run_state(path: str) -> tuple[bool, str | None]:
    """Whether *path* is inside runtime-owned state, and which root caught it.

    Three rules, because none alone is enough:

    - a `.nodus` path segment, which covers the default location and the
      project-scoped `cache/`, `modules/` and `deps.json` this module does not
      otherwise manage;
    - containment in a run-state root, which covers relocated state that has no
      such segment;
    - being the same file or directory as either, by identity rather than name.

    **The question is which file the write reaches, not how it is spelled.** The
    first two rules used to compare text, and a filesystem has more than one
    spelling for a path: on Windows `.NODUS/`, `NODUS~1/`, a `:stream` suffix and
    a junction all reached `.nodus/` and matched neither. So the path is resolved
    before it is compared, and the third rule asks the filesystem, which covers
    the spellings nobody listed.

    Segment comparison, not substring: a file named `my.nodus-notes.txt` is not
    caught, and `../.nodus/x` is.
    """
    real = _real(path)
    for spelling in (path, real):
        if any(_is_state_dirname(part)
               for name in _components(spelling)[1] for part in name.split("\\")):
            return True, STATE_DIRNAME

    drive, names = _components(real)
    real = drive + os.sep + os.sep.join(names)
    targets = [real]
    for suffix in _SQLITE_SIDE_FILES:
        if real.lower().endswith(suffix):
            targets.append(real[: -len(suffix)])

    roots = run_state_roots()
    by_name = {_canonical(root): root for root in roots}
    for target in targets:
        for ancestor in _ancestry(_fold(target)):
            root = by_name.get(ancestor) or _REGISTERED.get(ancestor)
            if root is not None:
                return True, root

    by_identity = {_identity(root): root for root in roots}
    for target in targets:
        for ancestor in _ancestry(target):
            identity = _identity(ancestor)
            if identity is None:
                continue
            if identity in by_identity:
                return True, by_identity[identity]
            registered = _REGISTERED_IDENTITIES.get(identity)
            # Asked again: a deleted file's inode is reused by an unrelated one.
            if registered is not None and _identity(registered) == identity:
                return True, registered
            if identity == _identity(os.path.join(os.path.dirname(ancestor), STATE_DIRNAME)):
                return True, STATE_DIRNAME
    return False, None
