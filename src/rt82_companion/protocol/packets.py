"""Pure, side-effect-free HID packet builders and response parsers.

These functions only construct or decode byte buffers in memory for unit tests
and mock transport simulation. They perform zero USB/HID I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .constants import (
    CMD_FLASH_WRITE,
    CMD_SYNC_TIME,
    DEFAULT_SCREEN_PARAM,
    MAGIC_BYTE,
    REPORT_ID_DEFAULT,
    RESPONSE_ERROR_CODE,
    RT82_KBD_PAYLOAD_BYTES,
    RT82_KBD_RAW_REPORT_BYTES,
    RT82_LCD_DATA_CHUNK_BYTES,
    RT82_LCD_PAYLOAD_BYTES,
    RT82_LCD_REPORT_BYTES,
)


@dataclass(frozen=True, slots=True)
class HIDPacket:
    """In-memory representation of a framed HID report."""

    report_id: int
    payload: bytes

    @property
    def report_bytes(self) -> bytes:
        """Full report buffer with leading Report ID byte (Windows HIDAPI format)."""
        return bytes([self.report_id]) + self.payload

    def __len__(self) -> int:
        return len(self.report_bytes)


@dataclass(frozen=True, slots=True)
class ScreenInfoResponse:
    """Decoded geometry and slot metadata from a 0x12 response payload."""

    width: int
    height: int
    image_size_code: int
    max_screens: int
    rotation: int


def build_keyboard_command(
    cmd: int,
    params: bytes = b"",
    *,
    report_id: int = REPORT_ID_DEFAULT,
) -> HIDPacket:
    """Build a 33-byte (1B Report ID + 32B payload) command for 0x36B0:0x30A3 MI_01."""
    if len(params) > RT82_KBD_PAYLOAD_BYTES - 2:
        raise ValueError(f"Keyboard command params exceed {RT82_KBD_PAYLOAD_BYTES - 2} bytes.")
    buf = bytearray(RT82_KBD_PAYLOAD_BYTES)
    buf[0] = MAGIC_BYTE
    buf[1] = cmd & 0xFF
    if params:
        buf[2 : 2 + len(params)] = params
    packet = HIDPacket(report_id=report_id, payload=bytes(buf))
    assert len(packet) == RT82_KBD_RAW_REPORT_BYTES
    return packet


def build_lcd_command(
    cmd: int,
    params: bytes = b"",
    *,
    report_id: int = REPORT_ID_DEFAULT,
) -> HIDPacket:
    """Build a 65-byte (1B Report ID + 64B payload) command for 0x1919:0x1919."""
    if len(params) > RT82_LCD_PAYLOAD_BYTES - 2:
        raise ValueError(f"LCD command params exceed {RT82_LCD_PAYLOAD_BYTES - 2} bytes.")
    buf = bytearray(RT82_LCD_PAYLOAD_BYTES)
    buf[0] = MAGIC_BYTE
    buf[1] = cmd & 0xFF
    if params:
        buf[2 : 2 + len(params)] = params
    packet = HIDPacket(report_id=report_id, payload=bytes(buf))
    assert len(packet) == RT82_LCD_REPORT_BYTES
    return packet


def build_data_chunk_packet(offset: int, chunk: bytes) -> HIDPacket:
    """Build a 65-byte 0x19 chunk packet carrying up to 56 bytes at a 24-bit offset."""
    if offset < 0 or offset > 0xFFFFFF:
        raise ValueError(f"Offset out of 24-bit range: {offset}")
    if not chunk or len(chunk) > RT82_LCD_DATA_CHUNK_BYTES:
        raise ValueError(f"Chunk length must be 1..{RT82_LCD_DATA_CHUNK_BYTES}, got {len(chunk)}.")
    header = bytes(
        [
            offset & 0xFF,
            (offset >> 8) & 0xFF,
            (offset >> 16) & 0xFF,
            len(chunk),
            0x00,
            0x00,
        ]
    )
    padded_chunk = chunk + bytes(RT82_LCD_DATA_CHUNK_BYTES - len(chunk))
    return build_lcd_command(CMD_FLASH_WRITE, header + padded_chunk)


def build_sync_time_packet(dt: datetime) -> HIDPacket:
    """Build a 65-byte 0x17 wall-clock synchronization packet (BCD-like decimal digits)."""
    yr = dt.year
    # Python weekday(): Mon=0..Sun=6; JS getDay(): Sun=0..Sat=6
    js_weekday = (dt.weekday() + 1) % 7
    digits = bytes(
        [
            0x00,
            0x00,
            0x00,
            DEFAULT_SCREEN_PARAM,
            0x00,
            0x00,
            (yr // 1000) % 10,
            (yr // 100) % 10,
            (yr // 10) % 10,
            yr % 10,
            (dt.month // 10) % 10,
            dt.month % 10,
            js_weekday,
            (dt.day // 10) % 10,
            dt.day % 10,
            (dt.hour // 10) % 10,
            dt.hour % 10,
            (dt.minute // 10) % 10,
            dt.minute % 10,
            (dt.second // 10) % 10,
            dt.second % 10,
        ]
    )
    return build_lcd_command(CMD_SYNC_TIME, digits)


def find_magic_offset(response: bytes | bytearray | list[int]) -> int:
    """Locate the 0xAA magic byte at index 0 (no Report ID) or index 1 (with Report ID)."""
    if not response:
        return -1
    if response[0] == MAGIC_BYTE:
        return 0
    if len(response) > 1 and response[1] == MAGIC_BYTE:
        return 1
    return -1


def is_error_response(response: bytes | bytearray | list[int]) -> bool:
    """Return True if a response carries the observed 0x0F rejection/CRC error byte."""
    offset = find_magic_offset(response)
    if offset < 0 or len(response) <= offset + 7:
        return False
    return (response[offset + 7] & 0xFF) == RESPONSE_ERROR_CODE


def parse_screen_info_response(response: bytes | bytearray | list[int]) -> ScreenInfoResponse:
    """Decode screen width, height, max screens, and rotation from a 0x12 response."""
    offset = find_magic_offset(response)
    if offset < 0:
        raise ValueError("Response does not contain 0xAA magic header.")
    # Normalize so index 1 == 0xAA (matching 65-byte report layout)
    normalized = bytes([0x00, *response]) if offset == 0 else bytes(response)
    if len(normalized) < 27:
        raise ValueError(f"Screen info response too short: {len(normalized)} bytes.")
    raw_w = normalized[20] | (normalized[21] << 8)
    raw_h = normalized[22] | (normalized[23] << 8)
    image_size_code = normalized[24]
    max_screens = normalized[25]
    rotation = normalized[26]
    if rotation in (1, 3):
        width, height = raw_h, raw_w
    else:
        width, height = raw_w, raw_h
    return ScreenInfoResponse(
        width=width,
        height=height,
        image_size_code=image_size_code,
        max_screens=max_screens,
        rotation=rotation,
    )
