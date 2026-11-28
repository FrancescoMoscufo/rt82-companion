"""Pure media session selection policy prioritizing Spotify with graceful fallback."""

from __future__ import annotations

from dataclasses import dataclass

from rt82_companion.integrations.media_base import PlaybackStatus


@dataclass(frozen=True, slots=True)
class SessionCandidate:
    """Lightweight descriptor of an active OS media session."""

    session_id: str
    source_app_id: str
    status: PlaybackStatus
    is_os_current: bool = False


def is_spotify_app_id(source_app_id: str) -> bool:
    """Return True if a Windows AUMID or desktop app identifier belongs to Spotify."""
    return "spotify" in (source_app_id or "").lower()


def select_best_session(
    candidates: list[SessionCandidate],
    *,
    prefer_spotify: bool = True,
    allow_fallback: bool = True,
) -> SessionCandidate | None:
    """Select the most appropriate media session deterministically.

    When prefer_spotify is True:
      1. Playing Spotify session
      2. Paused / other active Spotify session
      3. (If allow_fallback) Playing non-Spotify session (preferring OS current)
      4. (If allow_fallback) Paused / OS current non-Spotify session
    """
    active = [c for c in candidates if c.status != PlaybackStatus.CLOSED]
    if not active:
        return None

    if prefer_spotify:
        spotify_sessions = [c for c in active if is_spotify_app_id(c.source_app_id)]
        if spotify_sessions:
            playing_spotify = [c for c in spotify_sessions if c.status == PlaybackStatus.PLAYING]
            if playing_spotify:
                return playing_spotify[0]
            paused_spotify = [c for c in spotify_sessions if c.status == PlaybackStatus.PAUSED]
            if paused_spotify:
                return paused_spotify[0]
            return spotify_sessions[0]
        if not allow_fallback:
            return None

    playing = [c for c in active if c.status == PlaybackStatus.PLAYING]
    if playing:
        os_playing = [c for c in playing if c.is_os_current]
        return os_playing[0] if os_playing else playing[0]

    os_current = [c for c in active if c.is_os_current]
    if os_current:
        return os_current[0]

    paused = [c for c in active if c.status == PlaybackStatus.PAUSED]
    if paused:
        return paused[0]

    return active[0]
