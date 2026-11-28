"""Device discovery, transfer serialization, and display transports."""

from .discovery import ReadOnlyHIDDiscovery
from .lock import CancellationToken, TransferBusyError, TransferCancelledError, TransferLock
from .models import (
    ConnectionState,
    DeviceRole,
    DiscoverySnapshot,
    HIDInterfaceDescriptor,
    MockTransferRecord,
)
from .transport import (
    DisplayTransport,
    FailClosedHardwareTransport,
    HardwareWriteDisabledError,
    MockDisplayTransport,
)

__all__ = [
    "CancellationToken",
    "ConnectionState",
    "DeviceRole",
    "DiscoverySnapshot",
    "DisplayTransport",
    "FailClosedHardwareTransport",
    "HIDInterfaceDescriptor",
    "HardwareWriteDisabledError",
    "MockDisplayTransport",
    "MockTransferRecord",
    "ReadOnlyHIDDiscovery",
    "TransferBusyError",
    "TransferCancelledError",
    "TransferLock",
]
