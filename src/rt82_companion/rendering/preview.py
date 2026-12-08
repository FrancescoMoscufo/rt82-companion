"""Preview and QGIF-alignment conversion helpers."""

from __future__ import annotations

from typing import Any

from PIL import Image

from rt82_companion.protocol.constants import (
    DISPLAY_HEIGHT,
    DISPLAY_WIDTH,
    QGIF_ALIGNED_HEIGHT,
    QGIF_ALIGNED_WIDTH,
)


def pad_for_qgif(image: Image.Image) -> Image.Image:
    """Pad a native 240x135 RGB frame to 240x136 (divisible by 4) without distorting pixels."""
    rgb = image.convert("RGB")
    if rgb.size != (DISPLAY_WIDTH, DISPLAY_HEIGHT):
        rgb = rgb.resize((DISPLAY_WIDTH, DISPLAY_HEIGHT), Image.Resampling.LANCZOS)
    padded = Image.new("RGB", (QGIF_ALIGNED_WIDTH, QGIF_ALIGNED_HEIGHT))
    padded.paste(rgb, (0, 0))
    # Duplicate the final scanline cleanly for the 136th row
    bottom_row = rgb.crop((0, DISPLAY_HEIGHT - 1, DISPLAY_WIDTH, DISPLAY_HEIGHT))
    padded.paste(bottom_row, (0, DISPLAY_HEIGHT))
    return padded


def pil_to_qimage(image: Image.Image) -> Any:
    """Convert a Pillow Image into a detached PySide6 QImage (GUI-only helper)."""
    from PySide6.QtGui import QImage

    rgb = image.convert("RGB")
    width, height = rgb.size
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, width, height, width * 3, QImage.Format.Format_RGB888)
    return qimg.copy()
