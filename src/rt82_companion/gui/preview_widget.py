"""Virtual 240x135 LCD bezel preview widget for PySide6."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from rt82_companion.protocol.constants import DISPLAY_HEIGHT, DISPLAY_WIDTH
from rt82_companion.rendering.preview import pil_to_qimage


class VirtualDisplayBezel(QFrame):
    """Hardware-inspired matte bezel displaying the live scaled 240x135 widget frame."""

    def __init__(self, *, scale: int = 3, compact: bool = False) -> None:
        super().__init__()
        self.setObjectName("DisplayBezel")
        self._scale = max(1, min(4, scale))
        self._compact = compact
        self._last_image: Image.Image | None = None

        root = QVBoxLayout(self)
        margin = 12 if compact else 18
        root.setContentsMargins(margin, 10 if compact else 14, margin, margin)
        root.setSpacing(8 if compact else 12)

        header = QHBoxLayout()
        self._caption_label = QLabel("VIRTUAL LCD · 240 × 135")
        self._caption_label.setObjectName("MutedText")
        header.addWidget(self._caption_label)
        header.addStretch(1)

        self._meta_label = QLabel("Preview Only")
        self._meta_label.setObjectName("BadgeNeutral")
        header.addWidget(self._meta_label)
        root.addLayout(header)

        self._screen_label = QLabel()
        self._screen_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._screen_label.setStyleSheet(
            "background-color: #000000; border: 1px solid #2A3244; border-radius: 6px;"
        )
        root.addWidget(self._screen_label, alignment=Qt.AlignmentFlag.AlignCenter)
        self._apply_dimensions()

    @property
    def scale(self) -> int:
        return self._scale

    def set_scale(self, scale: int) -> None:
        clamped = max(1, min(4, scale))
        if clamped != self._scale:
            self._scale = clamped
            self._apply_dimensions()
            if self._last_image is not None:
                self.update_frame(self._last_image)

    def set_meta_text(self, text: str) -> None:
        self._meta_label.setText(text)

    def _apply_dimensions(self) -> None:
        w = DISPLAY_WIDTH * self._scale
        h = DISPLAY_HEIGHT * self._scale
        self._screen_label.setFixedSize(w, h)

    def update_frame(self, image: Image.Image) -> None:
        """Render a native 240x135 Pillow image crisply into the virtual LCD bezel."""
        self._last_image = image
        qimg = pil_to_qimage(image)
        pixmap = QPixmap.fromImage(qimg)
        target_w = DISPLAY_WIDTH * self._scale
        target_h = DISPLAY_HEIGHT * self._scale
        scaled = pixmap.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self._screen_label.setPixmap(scaled)
