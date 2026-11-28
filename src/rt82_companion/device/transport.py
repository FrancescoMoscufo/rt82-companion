"""Display transport abstractions, mock transport, and fail-closed hardware guard.

Milestone 1 strictly prohibits physical USB/HID writes. All transfers run
against MockDisplayTransport, while FailClosedHardwareTransport unconditionally
blocks writes until physical validation is separately approved in Milestone 2.
"""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from datetime import UTC, datetime

from .lock import CancellationToken
from .models import MockTransferRecord


class HardwareWriteDisabledError(PermissionError):
    """Raised whenever a physical hardware write is attempted while disabled."""


class DisplayTransport(ABC):
    """Abstract interface for submitting encoded display frames."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable identifier for this transport."""

    @property
    @abstractmethod
    def is_physical(self) -> bool:
        """True only for transports capable of physical USB/HID writes."""

    @property
    @abstractmethod
    def physical_writes_executed(self) -> int:
        """Count of physical USB/HID output or feature reports sent."""

    @abstractmethod
    def send_frame(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        content_hash: str,
        cancel_token: CancellationToken | None = None,
    ) -> None:
        """Submit a frame payload to the transport."""


class MockDisplayTransport(DisplayTransport):
    """In-memory display transport for testing, GUI preview, and Milestone 1 safety."""

    def __init__(
        self,
        *,
        simulated_latency_ms: float = 0.0,
        connected: bool = True,
        fail_next_error: Exception | None = None,
    ) -> None:
        self._simulated_latency_ms = simulated_latency_ms
        self._connected = connected
        self._fail_next_error = fail_next_error
        self._lock = threading.Lock()
        self._records: list[MockTransferRecord] = []
        self._last_frame_bytes: bytes | None = None

    @property
    def name(self) -> str:
        return "mock_display_transport"

    @property
    def is_physical(self) -> bool:
        return False

    @property
    def physical_writes_executed(self) -> int:
        return 0

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def set_connected(self, connected: bool) -> None:
        with self._lock:
            self._connected = connected

    def inject_next_error(self, exc: Exception | None) -> None:
        with self._lock:
            self._fail_next_error = exc

    @property
    def records(self) -> list[MockTransferRecord]:
        with self._lock:
            return list(self._records)

    @property
    def last_frame_bytes(self) -> bytes | None:
        with self._lock:
            return self._last_frame_bytes

    def send_frame(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        content_hash: str,
        cancel_token: CancellationToken | None = None,
    ) -> None:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()

        with self._lock:
            if not self._connected:
                raise ConnectionError("Mock display transport is disconnected.")
            if self._fail_next_error is not None:
                err = self._fail_next_error
                self._fail_next_error = None
                raise err

        if self._simulated_latency_ms > 0:
            deadline = time.monotonic() + (self._simulated_latency_ms / 1000.0)
            while time.monotonic() < deadline:
                if cancel_token is not None:
                    cancel_token.raise_if_cancelled()
                time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))

        if cancel_token is not None:
            cancel_token.raise_if_cancelled()

        with self._lock:
            seq = len(self._records) + 1
            self._last_frame_bytes = bytes(frame_bytes)
            self._records.append(
                MockTransferRecord(
                    sequence=seq,
                    timestamp_utc=datetime.now(UTC),
                    widget_id=widget_id,
                    content_hash=content_hash,
                    payload_bytes=len(frame_bytes),
                    simulated_latency_ms=self._simulated_latency_ms,
                )
            )


class FailClosedHardwareTransport(DisplayTransport):
    """Unconditional Milestone 1 guard ensuring zero physical HID writes can occur."""

    @property
    def name(self) -> str:
        return "fail_closed_hardware_guard"

    @property
    def is_physical(self) -> bool:
        return True

    @property
    def physical_writes_executed(self) -> int:
        return 0

    def send_frame(
        self,
        frame_bytes: bytes,
        *,
        widget_id: str,
        content_hash: str,
        cancel_token: CancellationToken | None = None,
    ) -> None:
        raise HardwareWriteDisabledError(
            "Physical USB/HID writes are strictly disabled in Milestone 1. "
            "Use MockDisplayTransport until controlled Milestone 2 hardware validation "
            "is explicitly approved."
        )
