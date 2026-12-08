"""Tests for pure HID packet builders and response parsers."""

from datetime import datetime

import pytest

from rt82_companion.protocol import (
    RT82_KBD_RAW_REPORT_BYTES,
    RT82_LCD_REPORT_BYTES,
    build_data_chunk_packet,
    build_keyboard_command,
    build_lcd_command,
    build_sync_time_packet,
    is_error_response,
    parse_screen_info_response,
)
from rt82_companion.protocol.constants import CMD_FLASH_WRITE, CMD_GET_SCREEN_MODE, MAGIC_BYTE


def test_keyboard_command_is_33_bytes_with_report_id() -> None:
    pkt = build_keyboard_command(CMD_GET_SCREEN_MODE)
    assert len(pkt) == RT82_KBD_RAW_REPORT_BYTES == 33
    raw = pkt.report_bytes
    assert raw[0] == 0x00
    assert raw[1] == MAGIC_BYTE
    assert raw[2] == CMD_GET_SCREEN_MODE
    assert all(b == 0 for b in raw[3:])


def test_lcd_command_and_24bit_data_chunk_framing() -> None:
    pkt = build_lcd_command(0x10)
    assert len(pkt) == RT82_LCD_REPORT_BYTES == 65
    assert pkt.report_bytes[0:3] == bytes([0x00, MAGIC_BYTE, 0x10])

    chunk = b"QGIF" + b"\x01\x02\x03\x04"
    data_pkt = build_data_chunk_packet(0x010203, chunk)
    raw = data_pkt.report_bytes
    assert len(raw) == 65
    assert raw[0:3] == bytes([0x00, MAGIC_BYTE, CMD_FLASH_WRITE])
    assert raw[3:6] == bytes([0x03, 0x02, 0x01])
    assert raw[6] == len(chunk)
    assert raw[9 : 9 + len(chunk)] == chunk
    assert all(b == 0 for b in raw[9 + len(chunk) :])


def test_data_chunk_validation() -> None:
    with pytest.raises(ValueError):
        build_data_chunk_packet(-1, b"abc")
    with pytest.raises(ValueError):
        build_data_chunk_packet(0, b"")
    with pytest.raises(ValueError):
        build_data_chunk_packet(0, b"x" * 57)


def test_sync_time_packet_digits() -> None:
    # 2026-11-29 is a Sunday -> js_weekday == 0
    dt = datetime(2026, 11, 29, 14, 35, 9)
    pkt = build_sync_time_packet(dt)
    raw = pkt.report_bytes
    assert len(raw) == 65
    assert raw[1:3] == bytes([MAGIC_BYTE, 0x17])
    assert raw[6] == 0x38
    assert list(raw[9:24]) == [2, 0, 2, 6, 1, 1, 0, 2, 9, 1, 4, 3, 5, 0, 9]


def test_error_response_and_screen_info_parser() -> None:
    ok_resp = bytes([0x00, MAGIC_BYTE, 0x15, 0, 0, 0, 0, 0, 0x00])
    err_resp = bytes([0x00, MAGIC_BYTE, 0x15, 0, 0, 0, 0, 0, 0x0F])
    err_no_rid = bytes([MAGIC_BYTE, 0x15, 0, 0, 0, 0, 0, 0x0F])
    assert is_error_response(ok_resp) is False
    assert is_error_response(err_resp) is True
    assert is_error_response(err_no_rid) is True

    # Simulate 0x12 response with 240x135, max_screens=3, rotation=0
    resp = bytearray(65)
    resp[1] = MAGIC_BYTE
    resp[2] = 0x12
    resp[20] = 240 & 0xFF
    resp[21] = 240 >> 8
    resp[22] = 135 & 0xFF
    resp[23] = 135 >> 8
    resp[24] = 1
    resp[25] = 3
    resp[26] = 0
    info = parse_screen_info_response(resp)
    assert info.width == 240
    assert info.height == 135
    assert info.max_screens == 3
    assert info.rotation == 0

    # Rotation=1 swaps width/height
    resp[26] = 1
    rotated = parse_screen_info_response(resp)
    assert rotated.width == 135
    assert rotated.height == 240
