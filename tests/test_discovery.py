"""Tests for strictly read-only RT82 USB/HID discovery."""

from rt82_companion.device import ConnectionState, DeviceRole, ReadOnlyHIDDiscovery


def test_discovery_classifies_windows_rt82_interfaces() -> None:
    fake_devices = [
        {
            "vendor_id": 0x1234,
            "product_id": 0x5678,
            "interface_number": 0,
            "usage_page": 0x0001,
            "usage": 0x0002,
            "manufacturer_string": "Other",
            "product_string": "Unrelated Mouse",
            "serial_number": "000",
            "path": b"\\\\?\\hid#other",
        },
        {
            "vendor_id": 0x36B0,
            "product_id": 0x30A3,
            "interface_number": 0,
            "usage_page": 0x0001,
            "usage": 0x0006,
            "manufacturer_string": "RDMCTMZT",
            "product_string": "Epomaker RT82",
            "serial_number": "20250901",
            "path": b"\\\\?\\hid#vid_36b0&pid_30a3&mi_00",
        },
        {
            "vendor_id": 0x36B0,
            "product_id": 0x30A3,
            "interface_number": 1,
            "usage_page": 0xFF60,
            "usage": 0x0061,
            "manufacturer_string": "RDMCTMZT",
            "product_string": "Epomaker RT82",
            "serial_number": "20250901",
            "path": b"\\\\?\\hid#vid_36b0&pid_30a3&mi_01",
        },
    ]

    discovery = ReadOnlyHIDDiscovery(enumerator=lambda: fake_devices)
    snap = discovery.scan()

    assert discovery.physical_writes_attempted == 0
    assert snap.state == ConnectionState.KEYBOARD_DETECTED_READ_ONLY
    assert snap.keyboard_detected is True
    assert snap.lcd_interface is None
    assert snap.raw_hid_interface is not None
    assert snap.raw_hid_interface.role == DeviceRole.KEYBOARD_RAW_HID
    assert snap.raw_hid_interface.vid_pid == "36B0:30A3"
    assert len(snap.interfaces) == 2


def test_discovery_handles_linux_zero_usage_page_fallback() -> None:
    linux_devices = [
        {
            "vendor_id": 0x36B0,
            "product_id": 0x30A3,
            "interface_number": 1,
            "usage_page": 0,
            "usage": 0,
            "manufacturer_string": "RDMCTMZT",
            "product_string": "Epomaker RT82",
            "serial_number": "20250901",
            "path": b"1-2:1.1",
        }
    ]
    snap = ReadOnlyHIDDiscovery(enumerator=lambda: linux_devices).scan()
    assert snap.raw_hid_interface is not None
    assert snap.raw_hid_interface.role == DeviceRole.KEYBOARD_RAW_HID


def test_discovery_handles_disconnected_and_enumerator_errors() -> None:
    empty_snap = ReadOnlyHIDDiscovery(enumerator=list).scan()
    assert empty_snap.state == ConnectionState.DISCONNECTED
    assert empty_snap.keyboard_detected is False

    def _boom() -> list[dict[str, object]]:
        raise OSError("HID backend unavailable")

    err_snap = ReadOnlyHIDDiscovery(enumerator=_boom).scan()
    assert err_snap.state == ConnectionState.DISCONNECTED
    assert err_snap.enumeration_error is not None
