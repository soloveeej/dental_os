"""One writer at a time, by an operating-system lock on a file (`fcntl.flock`; review of phase 1b, finding 10).

The lock ends with the process that holds it, so a run or a write that was killed leaves nothing behind that stops
the next one, and two processes can never both take it. The lock file itself stays, empty. For the clinic's Mac
(decision Р-10) and Linux.
"""
from __future__ import annotations

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path


class Busy(FileExistsError):
    """Another process holds the lock."""


@contextmanager
def exclusive(path: Path, what: str, wait: float = 0.0):
    """Hold the lock; wait up to `wait` seconds for another holder to finish (a write is short), then give up."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Busy(f"{what} of this case is in progress") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)
