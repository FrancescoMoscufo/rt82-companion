"""Transfer serialization lock and cooperative cancellation token."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager


class TransferBusyError(RuntimeError):
    """Raised when a transfer is requested while another transfer is in flight."""


class TransferCancelledError(RuntimeError):
    """Raised when an active transfer is cancelled cooperatively."""


class CancellationToken:
    """Thread-safe cooperative cancellation signal for display transfers."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise TransferCancelledError("Display transfer was cancelled.")


class TransferLock:
    """Non-blocking exclusive lock preventing concurrent conflicting HID transfers."""

    def __init__(self) -> None:
        self._mutex = threading.Lock()

    @property
    def is_locked(self) -> bool:
        return self._mutex.locked()

    @contextmanager
    def acquire_exclusive(self) -> Iterator[None]:
        """Acquire exclusive transfer ownership or raise TransferBusyError immediately."""
        acquired = self._mutex.acquire(blocking=False)
        if not acquired:
            raise TransferBusyError(
                "Another display transfer is currently in progress; concurrent transfers "
                "are not permitted."
            )
        try:
            yield
        finally:
            self._mutex.release()
