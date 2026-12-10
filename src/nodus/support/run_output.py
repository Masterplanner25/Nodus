"""Sending what a program prints to the run that printed it (GHSA-v7q6-mggc-hf2m).

A run's output used to be collected by replacing `sys.stdout` for its duration.
`sys.stdout` is one per process, so two runs at once each replaced the other's:
a program's output landed in another's result, and when they ended out of order
`sys.stdout` was left pointing at a finished run's buffer.

`sys.stdout` is still replaced while anything is running, because a host's own
`print()` in a tool handler has always been part of the run that called it. What
replaces it now is a switch: each write goes to the run the writing thread is
in, and to the real stream from a thread that is in none.

Which run a thread is in is a `ContextVar`, and a new thread starts with none.
So a thread started to do a run's work has to be told: `in_this_run` wraps its
target. A host's own threads are not the run's, and their output is not either.
"""

from __future__ import annotations

import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from typing import Any, Callable, Iterator


class _Capture:
    """One run's pair of streams. `previous` is the run it is nested inside."""

    def __init__(self, stdout: Any, stderr: Any, previous: "_Capture | None") -> None:
        self.streams = {"stdout": stdout, "stderr": stderr}
        self.previous = previous
        self.open = True


_current: ContextVar[_Capture | None] = ContextVar("nodus_run_output", default=None)


def _open_capture() -> _Capture | None:
    capture = _current.get()
    # A thread can outlive the run it was started for (an abandoned agent call).
    while capture is not None and not capture.open:
        capture = capture.previous
    return capture


class _Switch:
    """Stands in for `sys.stdout` or `sys.stderr` while any run is going."""

    def __init__(self, name: str, real: Any) -> None:
        self.name = name
        self.real = real
        self.runs = 0

    def _stream(self) -> Any:
        capture = _open_capture()
        return self.real if capture is None else capture.streams[self.name]

    def write(self, text: str) -> Any:
        stream = self._stream()
        # None is pythonw, where a plain `print` is a no-op too.
        return len(text) if stream is None else stream.write(text)

    def flush(self) -> None:
        stream = self._stream()
        if stream is not None:
            stream.flush()

    def __getattr__(self, attribute: str) -> Any:
        return getattr(self._stream(), attribute)


_install_lock = threading.Lock()


def _install(name: str) -> _Switch:
    with _install_lock:
        switch = getattr(sys, name)
        if not isinstance(switch, _Switch):
            switch = _Switch(name, switch)
            setattr(sys, name, switch)
        switch.runs += 1
        return switch


def _uninstall(switch: _Switch) -> None:
    with _install_lock:
        switch.runs -= 1
        # If a host has replaced it since, that is the host's to undo; a switch
        # put back with nothing running only passes writes through.
        if switch.runs == 0 and getattr(sys, switch.name) is switch:
            setattr(sys, switch.name, switch.real)


def current_stream(name: str) -> Any:
    """What a write to `sys.stdout` or `sys.stderr` from here would reach."""
    stream = getattr(sys, name)
    return stream._stream() if isinstance(stream, _Switch) else stream


@contextmanager
def collect_output(stdout: Any, stderr: Any) -> Iterator[None]:
    """Send what this thread writes to *stdout* and *stderr* until the block ends."""
    capture = _Capture(stdout, stderr, _open_capture())
    switches = [_install("stdout"), _install("stderr")]
    _current.set(capture)
    try:
        yield
    finally:
        capture.open = False
        _current.set(capture.previous)
        for switch in switches:
            _uninstall(switch)


def in_this_run(target: Callable[..., Any]) -> Callable[..., Any]:
    """*target*, as a thread's target, with its output going to the run starting it."""
    context = copy_context()

    def run(*args: Any, **kwargs: Any) -> Any:
        return context.run(target, *args, **kwargs)

    return run
