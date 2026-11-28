"""Spotify media session providers (Windows GSMTC, Mock, and future Linux MPRIS)."""

from .gsmtc_windows import WindowsGSMTCProvider
from .mock_provider import MockMediaProvider, build_demo_tracks, generate_demo_artwork
from .mpris_linux import LinuxMPRISProvider
from .selection import SessionCandidate, is_spotify_app_id, select_best_session

__all__ = [
    "LinuxMPRISProvider",
    "MockMediaProvider",
    "SessionCandidate",
    "WindowsGSMTCProvider",
    "build_demo_tracks",
    "generate_demo_artwork",
    "is_spotify_app_id",
    "select_best_session",
]
