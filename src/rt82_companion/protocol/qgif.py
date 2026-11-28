"""QGIF header inspection and deferred encoder abstraction.

Production QGIF encoding is intentionally deferred in Milestone 1 until the
legal provenance and binary format specification have been independently
reviewed. See docs/licensing.md and docs/protocol.md.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from PIL import Image

from .constants import QGIF_MAGIC


@dataclass(frozen=True, slots=True)
class QGIFHeaderInfo:
    """Parsed metadata from the leading bytes of a QGIF payload."""

    magic: bytes
    size_bytes: int
    version_or_flags: tuple[int, int]
    frame_count_hint: int


def inspect_qgif_header(data: bytes) -> QGIFHeaderInfo:
    """Validate QGIF magic header and extract leading header fields."""
    if len(data) < 10:
        raise ValueError(f"QGIF payload too short ({len(data)} bytes; minimum 10).")
    if data[:4] != QGIF_MAGIC:
        raise ValueError(f"Invalid QGIF magic: expected {QGIF_MAGIC!r}, got {data[:4]!r}.")
    return QGIFHeaderInfo(
        magic=data[:4],
        size_bytes=len(data),
        version_or_flags=(data[4], data[5]),
        frame_count_hint=data[7],
    )


class QGIFEncoder(ABC):
    """Abstract interface for future verified QGIF encoders."""

    @property
    @abstractmethod
    def is_available(self) -> bool:
        """Whether this encoder implementation is ready to produce QGIF payloads."""

    @abstractmethod
    def encode_frames(self, frames: list[Image.Image], *, fps: int = 1) -> bytes:
        """Encode one or more 240x136 PIL frames into QGIF bytes."""


class DeferredQGIFEncoder(QGIFEncoder):
    """Placeholder encoder enforcing Milestone 1 legal and technical deferral."""

    @property
    def is_available(self) -> bool:
        return False

    def encode_frames(self, frames: list[Image.Image], *, fps: int = 1) -> bytes:
        raise NotImplementedError(
            "Production QGIF encoding is deferred in Milestone 1 pending legal and "
            "technical provenance review. See docs/licensing.md."
        )
