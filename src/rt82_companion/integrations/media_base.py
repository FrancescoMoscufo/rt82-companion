"""Abstract media session models and provider interface."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum


class PlaybackStatus(StrEnum):
    """Normalized playback state across OS media session backends."""

    PLAYING = "playing"
    PAUSED = "paused"
    STOPPED = "stopped"
    CLOSED = "closed"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class MediaSessionSnapshot:
    """Immutable point-in-time snapshot of the selected media session."""

    title: str = ""
    artist: str = ""
    album: str = ""
    artwork_bytes: bytes | None = None
    status: PlaybackStatus = PlaybackStatus.CLOSED
    position_seconds: float = 0.0
    duration_seconds: float = 0.0
    source_app_id: str = ""
    is_spotify: bool = False
    captured_at_monotonic: float = field(default_factory=time.monotonic)
    provider_status: str = "idle"
    error_message: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status in (PlaybackStatus.PLAYING, PlaybackStatus.PAUSED) and bool(
            self.title.strip() or self.artist.strip()
        )

    @property
    def track_key(self) -> str:
        return f"{self.source_app_id}|{self.title}|{self.artist}|{self.album}"

    def interpolated_position(self, now_monotonic: float | None = None) -> float:
        """Compute smooth live playback position without hammering OS media APIs."""
        base = max(0.0, self.position_seconds)
        if self.status != PlaybackStatus.PLAYING:
            if self.duration_seconds > 0:
                return min(base, self.duration_seconds)
            return base
        now = time.monotonic() if now_monotonic is None else now_monotonic
        elapsed = max(0.0, now - self.captured_at_monotonic)
        pos = base + elapsed
        if self.duration_seconds > 0:
            return min(pos, self.duration_seconds)
        return pos

    def progress_ratio(self, now_monotonic: float | None = None) -> float:
        """Return playback progress normalized to [0.0, 1.0]."""
        if self.duration_seconds <= 0:
            return 0.0
        return max(0.0, min(1.0, self.interpolated_position(now_monotonic) / self.duration_seconds))


SnapshotCallback = Callable[[MediaSessionSnapshot], None]


class MediaSessionProvider(ABC):
    """Base interface for OS media session backends (Windows GSMTC, future Linux MPRIS)."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable backend identifier."""

    @abstractmethod
    def start(self, on_snapshot: SnapshotCallback) -> None:
        """Begin emitting event-driven MediaSessionSnapshot updates."""

    @abstractmethod
    def stop(self) -> None:
        """Unsubscribe from OS events and stop background threads cleanly."""

    @abstractmethod
    def latest_snapshot(self) -> MediaSessionSnapshot:
        """Return the most recently observed MediaSessionSnapshot."""

    def refresh_now(self) -> None:  # noqa: B027
        """Optionally trigger an immediate re-read of session state."""
