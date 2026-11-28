"""Tests for MockDisplayTransport, FailClosedHardwareTransport, and zero-write safety."""

from pathlib import Path

import pytest

from rt82_companion.device import (
    CancellationToken,
    FailClosedHardwareTransport,
    HardwareWriteDisabledError,
    MockDisplayTransport,
    TransferBusyError,
    TransferCancelledError,
    TransferLock,
)


def test_mock_transport_records_frames_and_never_writes_physically() -> None:
    transport = MockDisplayTransport()
    assert transport.is_physical is False
    assert transport.physical_writes_executed == 0

    transport.send_frame(b"rgb565-bytes", widget_id="spotify_now_playing", content_hash="abc123")
    assert len(transport.records) == 1
    assert transport.records[0].payload_bytes == len(b"rgb565-bytes")
    assert transport.last_frame_bytes == b"rgb565-bytes"
    assert transport.physical_writes_executed == 0


def test_mock_transport_disconnect_error_and_cancellation() -> None:
    transport = MockDisplayTransport(connected=False)
    with pytest.raises(ConnectionError):
        transport.send_frame(b"x", widget_id="w", content_hash="h")

    transport.set_connected(True)
    transport.inject_next_error(TimeoutError("simulated timeout"))
    with pytest.raises(TimeoutError):
        transport.send_frame(b"x", widget_id="w", content_hash="h")

    token = CancellationToken()
    token.cancel()
    with pytest.raises(TransferCancelledError):
        transport.send_frame(b"x", widget_id="w", content_hash="h", cancel_token=token)


def test_fail_closed_hardware_transport_unconditionally_refuses_writes() -> None:
    hw = FailClosedHardwareTransport()
    assert hw.is_physical is True
    assert hw.physical_writes_executed == 0
    with pytest.raises(HardwareWriteDisabledError):
        hw.send_frame(b"payload", widget_id="spotify_now_playing", content_hash="deadbeef")
    assert hw.physical_writes_executed == 0


def test_transfer_lock_prevents_concurrent_access() -> None:
    lock = TransferLock()
    with lock.acquire_exclusive():
        assert lock.is_locked is True
        with pytest.raises(TransferBusyError), lock.acquire_exclusive():
            pass
    assert lock.is_locked is False


def test_source_tree_contains_zero_physical_hid_write_calls() -> None:
    """Static safety audit proving Milestone 1 cannot invoke hid.device write/feature APIs."""
    src_root = Path(__file__).resolve().parents[1] / "src" / "rt82_companion"
    forbidden_tokens = (
        ".open_path(",
        "hid.device(",
        ".send_feature_report(",
        ".get_feature_report(",
        "HidD_SetOutputReport",
        "HidD_SetFeature",
    )
    violations: list[str] = []
    for py_file in src_root.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            if token in text:
                violations.append(f"{py_file.name}: contains forbidden token {token!r}")
    assert violations == []
