"""Disk cache for compiled Nodus module bytecode.

Cache file format (binary):
  [0:4]   Magic: b"NDSC"
  [4]     Format version: 0x01
  [5:37]  SHA-256 of the marshal payload (32 bytes)
  [37:]   marshal.dumps() of the payload dict

This format avoids pickle's arbitrary-code-execution risk and is faster to
serialize/deserialize for the primitive types that bytecode payloads contain.
"""

from __future__ import annotations

import hashlib
import marshal
import os
import struct
import uuid

from nodus.runtime.module import ModuleBytecode, NODUS_BYTECODE_VERSION
from nodus.runtime.state_paths import register_state_path
from nodus.support.version import __version__
from nodus.tooling.project import NODUS_DIRNAME


CACHE_DIRNAME = "cache"
CACHE_EXTENSION = ".nbc"

_MAGIC = b"NDSC"
_FORMAT_VERSION = 0x01
_HEADER_SIZE = 4 + 1 + 32  # magic + version byte + SHA-256


def cache_dir(project_root: str) -> str:
    project_state = os.path.join(os.path.abspath(project_root), NODUS_DIRNAME)
    # So that a `.nodus` which is a link is protected at its target too.
    register_state_path(project_state)
    return os.path.join(project_state, CACHE_DIRNAME)


def ensure_cache_dir(project_root: str) -> str:
    root = cache_dir(project_root)
    os.makedirs(root, exist_ok=True)
    return root


def publish_cache_file(path: str, data: bytes) -> bool:
    """Put `data` at `path` atomically. False, never an error, if it cannot.

    The one way a file under `.nodus/` that only saves work gets written: the
    bytecode entries here and `deps.json`. Two runs of one project write the same
    paths at once. They used to share one `.tmp` name, so each could truncate,
    rename or lock the other's, and the `OSError` became the *program's* failure:
    a third of processes started together on a cold project never ran.

    The temp name is unique, so writers cannot touch each other's. That is not
    enough on Windows, where renaming over a file another process has open also
    fails, so an `OSError` means "not cached" and the caller recompiles next
    time. That covers a read-only project and a full disk as well.
    """
    temp_path = f"{path}.{uuid.uuid4().hex}.tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(temp_path, "wb") as handle:
            handle.write(data)
        os.replace(temp_path, path)
        return True
    except OSError:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        return False


def source_mtime_ns(module_path: str) -> int:
    return os.stat(module_path).st_mtime_ns


def source_sha256(module_path: str) -> str | None:
    """Hash of the file's bytes, or None if it cannot be read (#704).

    Deliberately over the raw bytes rather than decoded text: an encoding change
    that leaves the characters identical still produces different bytes on disk,
    and the cache is keyed to a file, not to a string.

    `None` on an unreadable file makes the comparison in `_is_valid_cache_payload`
    fail rather than raise, which is the right direction — a cache entry that
    cannot be checked must not be used.
    """
    try:
        with open(module_path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def cache_key(module_path: str, mtime_ns: int) -> str:
    normalized_path = os.path.abspath(module_path)
    digest = hashlib.sha256(f"{normalized_path}\0{mtime_ns}".encode("utf-8")).hexdigest()
    return digest


def cache_path(project_root: str, module_path: str, mtime_ns: int) -> str:
    filename = f"{cache_key(module_path, mtime_ns)}{CACHE_EXTENSION}"
    return os.path.join(cache_dir(project_root), filename)


def load_cached_bytecode(project_root: str | None, module_path: str, *, optimized: bool = True) -> ModuleBytecode | None:
    if project_root is None or not os.path.isfile(module_path):
        return None
    mtime_ns = source_mtime_ns(module_path)
    path = cache_path(project_root, module_path, mtime_ns)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as handle:
            data = handle.read()
        payload = _decode_cache_file(data)
    except Exception:
        return None
    if payload is None:
        return None
    if not _is_valid_cache_payload(payload, module_path, mtime_ns):
        return None
    # #964: optimized and unoptimized compiles of one file share a key. An
    # entry written before the optimizer was reconnected has no flag and is
    # unoptimized, so it misses once and is rewritten.
    if payload.get("optimized", False) is not optimized:
        return None
    raw_unit = payload.get("module_bytecode")
    if not isinstance(raw_unit, dict):
        return None
    return ModuleBytecode.from_cache_payload(raw_unit)


def write_cached_bytecode(
    project_root: str | None,
    module_path: str,
    module_bytecode: ModuleBytecode,
    *,
    optimized: bool = True,
) -> str | None:
    """Store a compile. Returns the entry's path, or None if nothing was stored."""
    if project_root is None or not os.path.isfile(module_path):
        return None
    mtime_ns = source_mtime_ns(module_path)
    final_path = cache_path(project_root, module_path, mtime_ns)
    payload = {
        "cache_version": NODUS_BYTECODE_VERSION,
        "compiler_version": __version__,
        "module_path": os.path.abspath(module_path),
        "mtime_ns": mtime_ns,
        # #704: what the entry was compiled *from*. The key and mtime cannot tell
        # two programs apart when an edit lands inside the platform's mtime
        # resolution; this can.
        "source_sha256": source_sha256(module_path),
        "optimized": optimized,
        "module_bytecode": module_bytecode.to_cache_payload(),
    }
    return final_path if publish_cache_file(final_path, _encode_cache_file(payload)) else None


def clear_bytecode_cache(project_root: str) -> int:
    root = cache_dir(project_root)
    if not os.path.isdir(root):
        return 0
    removed = 0
    for entry in os.scandir(root):
        if not entry.is_file():
            continue
        os.remove(entry.path)
        removed += 1
    return removed


def _encode_cache_file(payload: dict) -> bytes:
    """Serialize payload to: magic (4) + version (1) + SHA-256 (32) + marshal body."""
    body = marshal.dumps(payload)
    checksum = hashlib.sha256(body).digest()
    return _MAGIC + struct.pack("B", _FORMAT_VERSION) + checksum + body


def _decode_cache_file(data: bytes) -> dict | None:
    """Deserialize and validate cache file bytes. Returns None on any format error."""
    if len(data) < _HEADER_SIZE:
        return None
    if data[:4] != _MAGIC:
        return None
    (version,) = struct.unpack("B", data[4:5])
    if version != _FORMAT_VERSION:
        return None
    stored_checksum = data[5:37]
    body = data[37:]
    if hashlib.sha256(body).digest() != stored_checksum:
        return None
    payload = marshal.loads(body)
    if not isinstance(payload, dict):
        return None
    return payload


def _is_valid_cache_payload(payload: object, module_path: str, mtime_ns: int) -> bool:
    if not isinstance(payload, dict):
        return False
    return (
        payload.get("cache_version") == NODUS_BYTECODE_VERSION
        # Entries written by a different nodus-lang are not reusable, even when the
        # source is byte-identical (#411 follow-up).
        #
        # The key is (path, mtime) and `cache_version` is the *bytecode format*
        # version, governed by #366 (4 from v1.0, 5 since 5.17.0). Neither changes when
        # the compiler changes, so upgrading nodus-lang used to leave every cached
        # module compiled by the old compiler until its source was touched — which
        # means a compiler-level correctness fix silently did not apply.
        #
        # Demonstrated with the #411 fix itself: with a populated cache, an upgraded
        # runtime kept running the forgeable `@exactly_once` envelope and printed
        # FORGED. Deleting `.nodus/` was the only thing that applied the fix.
        #
        # Comparing the version is deliberately strict — not "newer than". A
        # downgrade must also miss, since that bytecode came from a compiler this
        # one does not match either.
        and payload.get("compiler_version") == __version__
        and payload.get("module_path") == os.path.abspath(module_path)
        and payload.get("mtime_ns") == mtime_ns
        # #704: the key and every field above are functions of the *path* and the
        # *clock*, never of what the file contains. So an edit landing inside the
        # platform's mtime resolution is invisible: the key matches, this returns
        # True, and a stale program runs.
        #
        # The window is real on CPython and enormous on PyPy. Five rapid rewrites
        # with different content each time, Windows:
        #
        #     CPython 3.11   2 distinct cache keys out of 5
        #     PyPy 7.3.23    2 distinct cache keys out of 5  (whole-second mtimes)
        #
        # It surfaced as a resume-validation test comparing an edited workflow
        # against itself, because the rebuild was handed the *original* program.
        #
        # Comparing the source hash is what makes the answer depend on the file
        # rather than on the clock. The read it costs is not the saving: the cache
        # exists to skip parse and compile, which dominate reading a few KB.
        # An entry written before this check has no hash and is treated as a miss,
        # so it recompiles once and is rewritten with one.
        and payload.get("source_sha256") == source_sha256(module_path)
    )
