"""Stub for future Linux MPRIS2 over D-Bus media session support."""

from __future__ import annotations

from rt82_companion.integrations.media_base import (
    MediaSessionProvider,
    MediaSessionSnapshot,
    PlaybackStatus,
    SnapshotCallback,
)


class LinuxMPRISProvider(MediaSessionProvider):
    """Placeholder interface for future Linux D-Bus MPRIS2 integration."""

    def __init__(self) -> None:
        self._latest = MediaSessionSnapshot(
            status=PlaybackStatus.CLOSED,
            provider_status="planned_linux_mpris",
        )

    @property
    def name(self) -> str:
        return "linux_mpris_stub"

    def start(self, on_snapshot: SnapshotCallback) -> None:
        on_snapshot(self._latest)

    def stop(self) -> None:
        return None

    def latest_snapshot(self) -> MediaSessionSnapshot:
        return self._latest
