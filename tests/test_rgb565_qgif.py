"""Tests for RGB565 pixel conversion and deferred QGIF metadata/encoder."""

import pytest
from PIL import Image

from rt82_companion.protocol import (
    DISPLAY_HEIGHT,
    DISPLAY_WIDTH,
    DeferredQGIFEncoder,
    image_to_rgb565,
    inspect_qgif_header,
    rgb_to_rgb565,
)


def test_rgb565_primaries_and_full_frame_size() -> None:
    assert rgb_to_rgb565(255, 0, 0) == 0xF800
    assert rgb_to_rgb565(0, 255, 0) == 0x07E0
    assert rgb_to_rgb565(0, 0, 255) == 0x001F
    assert rgb_to_rgb565(255, 255, 255) == 0xFFFF
    assert rgb_to_rgb565(0, 0, 0) == 0x0000
    assert rgb_to_rgb565(255, 255, 255, mode="shift") == 0xFFFF

    img = Image.new("RGB", (DISPLAY_WIDTH, DISPLAY_HEIGHT), (255, 0, 0))
    raw = image_to_rgb565(img)
    assert len(raw) == DISPLAY_WIDTH * DISPLAY_HEIGHT * 2
    # Little-endian 0xF800 -> 0x00, 0xF8
    assert raw[:4] == bytes([0x00, 0xF8, 0x00, 0xF8])


def test_qgif_header_inspection_and_deferred_encoder() -> None:
    sample = b"QGIF\x00\x03\x00\x01\x3b\x21\xff\xff"
    info = inspect_qgif_header(sample)
    assert info.magic == b"QGIF"
    assert info.size_bytes == len(sample)
    assert info.version_or_flags == (0x00, 0x03)
    assert info.frame_count_hint == 1

    with pytest.raises(ValueError):
        inspect_qgif_header(b"NOTQ12345678")

    encoder = DeferredQGIFEncoder()
    assert encoder.is_available is False
    with pytest.raises(NotImplementedError):
        encoder.encode_frames([Image.new("RGB", (240, 136))])
