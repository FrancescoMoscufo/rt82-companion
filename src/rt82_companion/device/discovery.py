"""Strictly read-only USB/HID discovery for the Epomaker RT82.

SAFETY INVARIANT:
This module NEVER opens HID handles with write permissions, NEVER sends
HID output reports, and NEVER sends HID feature reports. On Windows, optional
report-length metadata is queried using CreateFileW(..., dwDesiredAccess=0, ...)
which requests metadata-only access from the OS HID class driver.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any

from rt82_companion.protocol.constants import (
    RT82_KBD_PID,
    RT82_KBD_RAW_INTERFACE,
    RT82_KBD_USAGE,
    RT82_KBD_USAGE_PAGE,
    RT82_KBD_VID,
    RT82_LCD_INTERFACE,
    RT82_LCD_PID,
    RT82_LCD_USAGE_PAGE,
    RT82_LCD_VID,
)

from .models import ConnectionState, DeviceRole, DiscoverySnapshot, HIDInterfaceDescriptor

RawEnumerator = Callable[[], Iterable[dict[str, Any]]]


def _classify_interface(
    vid: int, pid: int, usage_page: int, usage: int, interface_number: int
) -> DeviceRole:
    if vid == RT82_LCD_VID and pid == RT82_LCD_PID:
        if usage_page == RT82_LCD_USAGE_PAGE or interface_number == RT82_LCD_INTERFACE:
            return DeviceRole.LCD_DATA
        return DeviceRole.UNKNOWN

    if vid == RT82_KBD_VID and pid == RT82_KBD_PID:
        if (usage_page == RT82_KBD_USAGE_PAGE and usage in (RT82_KBD_USAGE, 0)) or (
            usage_page == 0 and interface_number == RT82_KBD_RAW_INTERFACE
        ):
            return DeviceRole.KEYBOARD_RAW_HID
        if usage_page == 0x0001 and usage == 0x0006:
            return DeviceRole.KEYBOARD_HID
        if usage_page == 0x000C:
            return DeviceRole.CONSUMER_CONTROL
        if usage_page == 0x0001 and usage in (0x0002, 0x0080):
            return DeviceRole.MOUSE_OR_SYSTEM

    return DeviceRole.UNKNOWN


def _query_windows_report_caps_readonly(path: str) -> tuple[int, int, int] | None:
    """Query HIDP_CAPS report byte lengths on Windows with dwDesiredAccess=0 (metadata only)."""
    if sys.platform != "win32" or not path:
        return None

    class _HIDPCaps(ctypes.Structure):
        _fields_ = [
            ("Usage", wintypes.USHORT),
            ("UsagePage", wintypes.USHORT),
            ("InputReportByteLength", wintypes.USHORT),
            ("OutputReportByteLength", wintypes.USHORT),
            ("FeatureReportByteLength", wintypes.USHORT),
            ("Reserved", wintypes.USHORT * 17),
            ("NumberLinkCollectionNodes", wintypes.USHORT),
            ("NumberInputButtonCaps", wintypes.USHORT),
            ("NumberInputValueCaps", wintypes.USHORT),
            ("NumberInputDataIndices", wintypes.USHORT),
            ("NumberOutputButtonCaps", wintypes.USHORT),
            ("NumberOutputValueCaps", wintypes.USHORT),
            ("NumberOutputDataIndices", wintypes.USHORT),
            ("NumberFeatureButtonCaps", wintypes.USHORT),
            ("NumberFeatureValueCaps", wintypes.USHORT),
            ("NumberFeatureDataIndices", wintypes.USHORT),
        ]

    try:
        kernel32 = ctypes.windll.kernel32
        hid_dll = ctypes.windll.hid

        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.c_void_p,
        ]
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        hid_dll.HidD_GetPreparsedData.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        hid_dll.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDPCaps)]
        hid_dll.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]

        # dwDesiredAccess = 0 -> metadata query only; FILE_SHARE_READ | FILE_SHARE_WRITE = 3
        handle = kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
        invalid_handle = ctypes.c_void_p(-1).value
        if not handle or handle == invalid_handle:
            return None
        try:
            preparsed = ctypes.c_void_p()
            if not hid_dll.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
                return None
            try:
                caps = _HIDPCaps()
                hid_dll.HidP_GetCaps(preparsed, ctypes.byref(caps))
                return (
                    int(caps.InputReportByteLength),
                    int(caps.OutputReportByteLength),
                    int(caps.FeatureReportByteLength),
                )
            finally:
                hid_dll.HidD_FreePreparsedData(preparsed)
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None


def _default_hid_enumerate() -> Iterable[dict[str, Any]]:
    import hid

    return hid.enumerate()


class ReadOnlyHIDDiscovery:
    """Detects connected Epomaker RT82 USB/HID interfaces without writing to hardware."""

    def __init__(
        self,
        enumerator: RawEnumerator | None = None,
        *,
        query_windows_caps: bool = True,
    ) -> None:
        self._enumerator = enumerator if enumerator is not None else _default_hid_enumerate
        self._query_windows_caps = query_windows_caps and enumerator is None
        self._physical_writes_attempted = 0

    @property
    def physical_writes_attempted(self) -> int:
        """Always 0; discovery is strictly read-only."""
        return self._physical_writes_attempted

    def scan(self) -> DiscoverySnapshot:
        """Enumerate HID interfaces and return an immutable RT82 DiscoverySnapshot."""
        now = datetime.now(UTC)
        try:
            raw_devices = list(self._enumerator())
        except Exception as exc:
            return DiscoverySnapshot(
                scanned_at_utc=now,
                state=ConnectionState.DISCONNECTED,
                interfaces=(),
                keyboard_detected=False,
                raw_hid_interface=None,
                lcd_interface=None,
                enumeration_error=str(exc),
            )

        found: list[HIDInterfaceDescriptor] = []
        seen_paths: set[str] = set()

        for item in raw_devices:
            vid = int(item.get("vendor_id", 0) or 0)
            pid = int(item.get("product_id", 0) or 0)
            is_rt82 = (vid == RT82_KBD_VID and pid == RT82_KBD_PID) or (
                vid == RT82_LCD_VID and pid == RT82_LCD_PID
            )
            if not is_rt82:
                continue

            raw_path = item.get("path", b"")
            path_str = (
                raw_path.decode("utf-8", errors="replace")
                if isinstance(raw_path, (bytes, bytearray))
                else str(raw_path)
            )
            if path_str and path_str in seen_paths:
                continue
            seen_paths.add(path_str)

            usage_page = int(item.get("usage_page", 0) or 0)
            usage = int(item.get("usage", 0) or 0)
            iface = int(item.get("interface_number", -1))
            role = _classify_interface(vid, pid, usage_page, usage, iface)

            caps = (
                _query_windows_report_caps_readonly(path_str) if self._query_windows_caps else None
            )

            found.append(
                HIDInterfaceDescriptor(
                    vendor_id=vid,
                    product_id=pid,
                    interface_number=iface,
                    usage_page=usage_page,
                    usage=usage,
                    manufacturer=str(item.get("manufacturer_string") or "Unknown"),
                    product_name=str(item.get("product_string") or f"RT82 ({vid:04X}:{pid:04X})"),
                    serial_number=str(item.get("serial_number") or ""),
                    path=path_str,
                    role=role,
                    release_number=int(item.get("release_number", 0) or 0),
                    input_report_bytes=caps[0] if caps else None,
                    output_report_bytes=caps[1] if caps else None,
                    feature_report_bytes=caps[2] if caps else None,
                )
            )

        found.sort(key=lambda d: (d.vendor_id, d.interface_number, d.usage_page, d.usage))

        raw_hid = next((d for d in found if d.role == DeviceRole.KEYBOARD_RAW_HID), None)
        lcd_iface = next((d for d in found if d.role == DeviceRole.LCD_DATA), None)
        kbd_detected = any(
            d.vendor_id == RT82_KBD_VID and d.product_id == RT82_KBD_PID for d in found
        )

        if lcd_iface is not None:
            state = ConnectionState.LCD_INTERFACE_DETECTED_READ_ONLY
        elif kbd_detected:
            state = ConnectionState.KEYBOARD_DETECTED_READ_ONLY
        else:
            state = ConnectionState.DISCONNECTED

        return DiscoverySnapshot(
            scanned_at_utc=now,
            state=state,
            interfaces=tuple(found),
            keyboard_detected=kbd_detected,
            raw_hid_interface=raw_hid,
            lcd_interface=lcd_iface,
        )
