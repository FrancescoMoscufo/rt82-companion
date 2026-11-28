"""Deterministic mock media session provider for automated tests and GUI demo mode."""

from __future__ import annotations

import io
import threading
import time

from PIL import Image, ImageDraw

from rt82_companion.integrations.media_base import (
    MediaSessionProvider,
    MediaSessionSnapshot,
    PlaybackStatus,
    SnapshotCallback,
)


def generate_demo_artwork(
    primary: tuple[int, int, int],
    secondary: tuple[int, int, int],
    accent: tuple[int, int, int],
    size: int = 160,
) -> bytes:
    """Create crisp procedural album artwork PNG bytes locally (zero external assets)."""
    img = Image.new("RGB", (size, size), primary)
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(primary[0] * (1 - t) + secondary[0] * t)
        g = int(primary[1] * (1 - t) + secondary[1] * t)
        b = int(primary[2] * (1 - t) + secondary[2] * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b))

    # Minimal geometric vinyl / wave motif
    cx, cy = int(size * 0.52), int(size * 0.48)
    for radius, width in ((int(size * 0.36), 4), (int(size * 0.24), 2), (int(size * 0.12), 2)):
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            outline=accent,
            width=width,
        )
    draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=accent)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_demo_tracks() -> list[MediaSessionSnapshot]:
    """Return a curated list of offline demo snapshots exercising all UI capabilities."""
    return [
        MediaSessionSnapshot(
            title="Midnight City (Remastered)",
            artist="M83",
            album="Hurry Up, We're Dreaming",
            artwork_bytes=generate_demo_artwork((26, 22, 68), (118, 34, 96), (255, 166, 94)),
            status=PlaybackStatus.PLAYING,
            position_seconds=78.0,
            duration_seconds=243.0,
            source_app_id="Spotify.exe",
            is_spotify=True,
            provider_status="demo",
        ),
        MediaSessionSnapshot(
            title="夜の向こう側 — Nocturne in Tokyo (Extended Edition)",
            artist="Nujabes & Uyama Hiroto",
            album="Modal Soul",
            artwork_bytes=generate_demo_artwork((12, 48, 56), (20, 96, 86), (138, 240, 206)),
            status=PlaybackStatus.PLAYING,
            position_seconds=112.0,
            duration_seconds=265.0,
            source_app_id="Spotify.exe",
            is_spotify=True,
            provider_status="demo",
        ),
        MediaSessionSnapshot(
            title="Resonance",
            artist="HOME",
            album="Odyssey",
            artwork_bytes=generate_demo_artwork((42, 24, 58), (186, 78, 52), (255, 224, 152)),
            status=PlaybackStatus.PAUSED,
            position_seconds=94.0,
            duration_seconds=212.0,
            source_app_id="Spotify.exe",
            is_spotify=True,
            provider_status="demo",
        ),
    ]


class MockMediaProvider(MediaSessionProvider):
    """Thread-safe in-memory media provider for tests and offline GUI preview."""

    def __init__(self, initial_snapshot: MediaSessionSnapshot | None = None) -> None:
        self._lock = threading.Lock()
        self._callback: SnapshotCallback | None = None
        self._snapshot = initial_snapshot or MediaSessionSnapshot(provider_status="mock")
        self._demo_tracks = build_demo_tracks()
        self._demo_index = 0

    @property
    def name(self) -> str:
        return "mock_media_provider"

    def start(self, on_snapshot: SnapshotCallback) -> None:
        with self._lock:
            self._callback = on_snapshot
            snap = self._snapshot
        on_snapshot(snap)

    def stop(self) -> None:
        with self._lock:
            self._callback = None

    def latest_snapshot(self) -> MediaSessionSnapshot:
        with self._lock:
            return self._snapshot

    def push_snapshot(self, snapshot: MediaSessionSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot
            cb = self._callback
        if cb is not None:
            cb(snapshot)

    def next_demo_track(self) -> MediaSessionSnapshot:
        track = self._demo_tracks[self._demo_index % len(self._demo_tracks)]
        self._demo_index += 1
        fresh = MediaSessionSnapshot(
            title=track.title,
            artist=track.artist,
            album=track.album,
            artwork_bytes=track.artwork_bytes,
            status=track.status,
            position_seconds=track.position_seconds,
            duration_seconds=track.duration_seconds,
            source_app_id=track.source_app_id,
            is_spotify=track.is_spotify,
            captured_at_monotonic=time.monotonic(),
            provider_status="demo",
        )
        self.push_snapshot(fresh)
        return fresh
