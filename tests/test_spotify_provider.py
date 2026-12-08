"""Tests for Spotify session selection, timeline interpolation, and mock/GSMTC providers."""

from datetime import timedelta

from rt82_companion.integrations.media_base import MediaSessionSnapshot, PlaybackStatus
from rt82_companion.integrations.spotify import (
    MockMediaProvider,
    SessionCandidate,
    is_spotify_app_id,
    select_best_session,
)
from rt82_companion.integrations.spotify.gsmtc_windows import (
    _map_winrt_playback_status,
    _timedelta_to_seconds,
)


def test_spotify_app_id_detection() -> None:
    assert is_spotify_app_id("Spotify.exe") is True
    assert is_spotify_app_id("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") is True
    assert is_spotify_app_id("chrome.exe") is False
    assert is_spotify_app_id("") is False


def test_session_selection_prioritizes_spotify_over_browser() -> None:
    candidates = [
        SessionCandidate("1", "chrome.exe", PlaybackStatus.PLAYING, is_os_current=True),
        SessionCandidate("2", "Spotify.exe", PlaybackStatus.PAUSED, is_os_current=False),
    ]
    chosen = select_best_session(candidates, prefer_spotify=True, allow_fallback=True)
    assert chosen is not None
    assert chosen.session_id == "2"

    # When Spotify is playing, it wins over paused Spotify or Chrome
    candidates.append(
        SessionCandidate("3", "SpotifyAB.SpotifyMusic", PlaybackStatus.PLAYING, is_os_current=False)
    )
    chosen2 = select_best_session(candidates, prefer_spotify=True, allow_fallback=True)
    assert chosen2 is not None
    assert chosen2.session_id == "3"


def test_session_selection_handles_spotify_closed_and_fallback_disabled() -> None:
    candidates = [
        SessionCandidate("1", "chrome.exe", PlaybackStatus.PLAYING, is_os_current=True),
    ]
    assert select_best_session(candidates, prefer_spotify=True, allow_fallback=False) is None
    fallback = select_best_session(candidates, prefer_spotify=True, allow_fallback=True)
    assert fallback is not None
    assert fallback.session_id == "1"

    # All sessions closed -> None
    closed_only = [SessionCandidate("1", "Spotify.exe", PlaybackStatus.CLOSED)]
    assert select_best_session(closed_only, prefer_spotify=True, allow_fallback=True) is None


def test_timeline_interpolation_and_clamping() -> None:
    playing = MediaSessionSnapshot(
        title="Track",
        artist="Artist",
        status=PlaybackStatus.PLAYING,
        position_seconds=10.0,
        duration_seconds=100.0,
        captured_at_monotonic=500.0,
    )
    assert playing.interpolated_position(now_monotonic=505.5) == 15.5
    assert playing.interpolated_position(now_monotonic=900.0) == 100.0
    assert abs(playing.progress_ratio(now_monotonic=515.0) - 0.25) < 1e-6

    paused = MediaSessionSnapshot(
        title="Track",
        artist="Artist",
        status=PlaybackStatus.PAUSED,
        position_seconds=42.0,
        duration_seconds=100.0,
        captured_at_monotonic=500.0,
    )
    assert paused.interpolated_position(now_monotonic=999.0) == 42.0


def test_mock_provider_transitions_and_disconnection() -> None:
    received: list[MediaSessionSnapshot] = []
    provider = MockMediaProvider()
    provider.start(received.append)
    assert len(received) == 1
    assert received[0].is_active is False

    track = provider.next_demo_track()
    assert track.is_active is True
    assert track.artwork_bytes is not None
    assert received[-1].title == track.title

    # Simulate Spotify session disconnection (closed)
    provider.push_snapshot(
        MediaSessionSnapshot(status=PlaybackStatus.CLOSED, provider_status="idle")
    )
    assert received[-1].is_active is False
    assert received[-1].status == PlaybackStatus.CLOSED

    provider.stop()
    provider.push_snapshot(track)
    # No further callbacks after stop()
    assert received[-1].status == PlaybackStatus.CLOSED


def test_winrt_mapping_helpers() -> None:
    assert _map_winrt_playback_status(4) == PlaybackStatus.PLAYING
    assert _map_winrt_playback_status(5) == PlaybackStatus.PAUSED
    assert _map_winrt_playback_status(3) == PlaybackStatus.STOPPED
    assert _map_winrt_playback_status(0) == PlaybackStatus.CLOSED
    assert _map_winrt_playback_status("bad") == PlaybackStatus.UNKNOWN
    assert _timedelta_to_seconds(timedelta(seconds=93.5)) == 93.5
    assert _timedelta_to_seconds(None) == 0.0
