"""Data models for read-only USB/HID discovery and mock display transfers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class DeviceRole(StrEnum):
    """Classified role of a discovered RT82 USB/HID interface."""

    KEYBOARD_RAW_HID = "keyboard_raw_hid"
    KEYBOARD_HID = "keyboard_hid"
    CONSUMER_CONTROL = "consumer_control"
    MOUSE_OR_SYSTEM = "mouse_or_system"
    LCD_DATA = "lcd_data"
    UNKNOWN = "unknown"


class ConnectionState(StrEnum):
    """High-level read-only connection status for the RT82."""

    DISCONNECTED = "disconnected"
    KEYBOARD_DETECTED_READ_ONLY = "keyboard_detected_read_only"
    LCD_INTERFACE_DETECTED_READ_ONLY = "lcd_interface_detected_read_only"


@dataclass(frozen=True, slots=True)
class HIDInterfaceDescriptor:
    """Immutable metadata for a single enumerated USB HID collection."""

    vendor_id: int
    product_id: int
    interface_number: int
    usage_page: int
    usage: int
    manufacturer: str
    product_name: str
    serial_number: str
    path: str
    role: DeviceRole
    release_number: int = 0
    input_report_bytes: int | None = None
    output_report_bytes: int | None = None
    feature_report_bytes: int | None = None

    @property
    def vid_pid(self) -> str:
        return f"{self.vendor_id:04X}:{self.product_id:04X}"


@dataclass(frozen=True, slots=True)
class DiscoverySnapshot:
    """Point-in-time result of a strictly read-only HID scan."""

    scanned_at_utc: datetime
    state: ConnectionState
    interfaces: tuple[HIDInterfaceDescriptor, ...]
    keyboard_detected: bool
    raw_hid_interface: HIDInterfaceDescriptor | None
    lcd_interface: HIDInterfaceDescriptor | None
    enumeration_error: str | None = None

    @property
    def summary_label(self) -> str:
        if self.enumeration_error:
            return f"Discovery Error ({self.enumeration_error})"
        if self.lcd_interface is not None:
            return "RT82 Connected — LCD & Keyboard Detected (Read-Only)"
        if self.keyboard_detected:
            return "Epomaker RT82 Connected (Read-Only)"
        return "RT82 Not Detected"


@dataclass(frozen=True, slots=True)
class MockTransferRecord:
    """Recorded frame transfer captured by MockDisplayTransport."""

    sequence: int
    timestamp_utc: datetime = field(default_factory=lambda: datetime.now(UTC))
    widget_id: str = ""
    content_hash: str = ""
    payload_bytes: int = 0
    simulated_latency_ms: float = 0.0
