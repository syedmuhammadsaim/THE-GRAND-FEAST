"""Cross-platform file locking for safe concurrent JSON storage access."""

import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


class FileLockTimeoutError(TimeoutError):
    """Raised when a file lock cannot be acquired within the timeout window."""


_PROCESS_LOCKS_GUARD = threading.Lock()
_PROCESS_LOCKS: dict[Path, threading.RLock] = {}


def _get_thread_lock(lock_path: Path) -> threading.RLock:
    resolved = lock_path.resolve()
    with _PROCESS_LOCKS_GUARD:
        lock = _PROCESS_LOCKS.get(resolved)
        if lock is None:
            lock = threading.RLock()
            _PROCESS_LOCKS[resolved] = lock
        return lock


@contextmanager
def file_lock(target_path: Path, timeout_seconds: float = 10.0) -> Iterator[None]:
    """Acquire both an in-process RLock and an OS-level advisory/file lock.

    Uses ``msvcrt.locking`` on Windows and ``fcntl.flock`` on POSIX systems.
    """
    lock_path = target_path.with_suffix(f"{target_path.suffix}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    thread_lock = _get_thread_lock(lock_path)

    deadline = time.monotonic() + timeout_seconds
    if not thread_lock.acquire(timeout=timeout_seconds):
        raise FileLockTimeoutError(f"Timed out waiting for thread lock on {target_path.name}")

    fd: int | None = None
    try:
        fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        while True:
            try:
                if sys.platform == "win32":
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise FileLockTimeoutError(
                        f"Timed out waiting for OS file lock on {target_path.name}"
                    ) from exc
                time.sleep(0.01)
        yield
    finally:
        if fd is not None:
            try:
                if sys.platform == "win32":
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            finally:
                os.close(fd)
        thread_lock.release()
