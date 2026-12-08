"""16-bit RGB565 little-endian pixel conversion utilities."""

from __future__ import annotations

from typing import Literal

from PIL import Image

RoundingMode = Literal["shift", "rounded"]


def rgb_to_rgb565(r: int, g: int, b: int, *, mode: RoundingMode = "rounded") -> int:
    """Convert 8-bit RGB channels to a 16-bit RGB565 integer."""
    if mode == "shift":
        r5 = (r >> 3) & 0x1F
        g6 = (g >> 2) & 0x3F
        b5 = (b >> 3) & 0x1F
    else:
        r5 = min(31, int(r * (31.0 / 255.0) + 0.5))
        g6 = min(63, int(g * (63.0 / 255.0) + 0.5))
        b5 = min(31, int(b * (31.0 / 255.0) + 0.5))
    return (r5 << 11) | (g6 << 5) | b5


def image_to_rgb565(image: Image.Image, *, mode: RoundingMode = "rounded") -> bytes:
    """Convert a PIL Image into packed little-endian RGB565 bytes (2 bytes/pixel)."""
    rgb_img = image.convert("RGB") if image.mode != "RGB" else image
    raw = rgb_img.tobytes()
    out = bytearray((len(raw) // 3) * 2)

    if mode == "shift":
        r_lut = [(i >> 3) << 11 for i in range(256)]
        g_lut = [(i >> 2) << 5 for i in range(256)]
        b_lut = [i >> 3 for i in range(256)]
    else:
        r_lut = [min(31, int(i * (31.0 / 255.0) + 0.5)) << 11 for i in range(256)]
        g_lut = [min(63, int(i * (63.0 / 255.0) + 0.5)) << 5 for i in range(256)]
        b_lut = [min(31, int(i * (31.0 / 255.0) + 0.5)) for i in range(256)]

    j = 0
    for i in range(0, len(raw), 3):
        val = r_lut[raw[i]] | g_lut[raw[i + 1]] | b_lut[raw[i + 2]]
        out[j] = val & 0xFF
        out[j + 1] = (val >> 8) & 0xFF
        j += 2
    return bytes(out)
