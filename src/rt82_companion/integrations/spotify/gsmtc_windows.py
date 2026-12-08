"""Event-driven Windows Global System Media Transport Controls (GSMTC) provider.

Runs WinRT async operations inside a dedicated daemon asyncio thread so it never
blocks or conflicts with the PySide6 GUI event loop. Requires zero Spotify API
credentials, OAuth tokens, or external network requests.
"""

from __future__ import annotations

import asyncio
import contextlib
import sys
import threading
import time
from typing import Any

from rt82_companion.integrations.media_base import (
    MediaSessionProvider,
    MediaSessionSnapshot,
    PlaybackStatus,
    SnapshotCallback,
)

from .selection import SessionCandidate, is_spotify_app_id, select_best_session


def _map_winrt_playback_status(raw_status: Any) -> PlaybackStatus:
    """Map WinRT GlobalSystemMediaTransportControlsSessionPlaybackStatus to PlaybackStatus."""
    try:
        code = int(raw_status)
    except (TypeError, ValueError):
        return PlaybackStatus.UNKNOWN
    # WinRT enum values: Closed=0, Opened=1, Changing=2, Stopped=3, Playing=4, Paused=5
    mapping = {
        0: PlaybackStatus.CLOSED,
        1: PlaybackStatus.PAUSED,
        2: PlaybackStatus.PAUSED,
        3: PlaybackStatus.STOPPED,
        4: PlaybackStatus.PLAYING,
        5: PlaybackStatus.PAUSED,
    }
    return mapping.get(code, PlaybackStatus.UNKNOWN)


def _timedelta_to_seconds(value: Any) -> float:
    if value is None:
        return 0.0
    if hasattr(value, "total_seconds"):
        return max(0.0, float(value.total_seconds()))
    if hasattr(value, "duration"):
        # WinRT TimeSpan uses 100-nanosecond ticks
        return max(0.0, float(value.duration) / 10_000_000.0)
    return 0.0


class WindowsGSMTCProvider(MediaSessionProvider):
    """Live event-driven Windows GSMTC media session provider with reconnect recovery."""

    def __init__(
        self,
        *,
        prefer_spotify: bool = True,
        allow_fallback: bool = True,
        reconnect_base_delay_s: float = 1.0,
        reconnect_max_delay_s: float = 5.0,
    ) -> None:
        self._prefer_spotify = prefer_spotify
        self._allow_fallback = allow_fallback
        self._reconnect_base_delay_s = reconnect_base_delay_s
        self._reconnect_max_delay_s = reconnect_max_delay_s

        self._callback: SnapshotCallback | None = None
        self._state_lock = threading.Lock()
        self._latest = MediaSessionSnapshot(provider_status="idle")
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_flag = threading.Event()
        self._refresh_event: asyncio.Event | None = None
        self._artwork_cache_key: str | None = None
        self._artwork_cache_bytes: bytes | None = None

    @property
    def name(self) -> str:
        return "windows_gsmtc"

    def set_selection_policy(self, *, prefer_spotify: bool, allow_fallback: bool) -> None:
        self._prefer_spotify = prefer_spotify
        self._allow_fallback = allow_fallback
        self.refresh_now()

    def latest_snapshot(self) -> MediaSessionSnapshot:
        with self._state_lock:
            return self._latest

    def _emit(self, snapshot: MediaSessionSnapshot) -> None:
        with self._state_lock:
            self._latest = snapshot
            cb = self._callback
        if cb is not None:
            with contextlib.suppress(Exception):
                cb(snapshot)

    def start(self, on_snapshot: SnapshotCallback) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._callback = on_snapshot
        self._stop_flag.clear()
        self._thread = threading.Thread(
            target=self._run_thread,
            name="rt82-gsmtc-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_flag.set()
        loop = self._loop
        ev = self._refresh_event
        if loop is not None and ev is not None and loop.is_running():
            loop.call_soon_threadsafe(ev.set)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None

    def refresh_now(self) -> None:
        loop = self._loop
        ev = self._refresh_event
        if loop is not None and ev is not None and loop.is_running():
            loop.call_soon_threadsafe(ev.set)

    def _run_thread(self) -> None:
        if sys.platform != "win32":
            self._emit(
                MediaSessionSnapshot(
                    status=PlaybackStatus.CLOSED,
                    provider_status="unsupported_platform",
                    error_message="Windows GSMTC is only available on Windows.",
                )
            )
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._async_main())
        finally:
            with contextlib.suppress(Exception):
                loop.close()
            self._loop = None

    async def _async_main(self) -> None:
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as SessionManager,
            )
        except Exception as exc:
            self._emit(
                MediaSessionSnapshot(
                    status=PlaybackStatus.CLOSED,
                    provider_status="unavailable",
                    error_message=f"WinRT GSMTC bindings unavailable: {exc}",
                )
            )
            return

        self._refresh_event = asyncio.Event()
        backoff = self._reconnect_base_delay_s

        while not self._stop_flag.is_set():
            manager = None
            mgr_tokens: list[tuple[str, Any]] = []
            bound_session: Any = None
            bound_tokens: list[tuple[str, Any]] = []

            try:
                manager = await SessionManager.request_async()
                backoff = self._reconnect_base_delay_s

                def _trigger_refresh(*_args: Any) -> None:
                    loop = self._loop
                    ev = self._refresh_event
                    if loop is not None and ev is not None and loop.is_running():
                        loop.call_soon_threadsafe(ev.set)

                mgr_tokens.append(
                    ("sessions_changed", manager.add_sessions_changed(_trigger_refresh))
                )
                mgr_tokens.append(
                    (
                        "current_session_changed",
                        manager.add_current_session_changed(_trigger_refresh),
                    )
                )

                self._refresh_event.set()
                while not self._stop_flag.is_set():
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self._refresh_event.wait(), timeout=2.0)
                    self._refresh_event.clear()
                    if self._stop_flag.is_set():
                        break

                    selected = self._pick_session(manager)
                    if selected is not bound_session:
                        self._unbind_session(bound_session, bound_tokens)
                        bound_session = selected
                        bound_tokens = self._bind_session(bound_session, _trigger_refresh)

                    snapshot = await self._read_snapshot(bound_session)
                    self._emit(snapshot)

            except Exception as exc:
                self._emit(
                    MediaSessionSnapshot(
                        status=PlaybackStatus.CLOSED,
                        provider_status="reconnecting",
                        error_message=f"GSMTC session error (retrying): {exc}",
                    )
                )
                await asyncio.sleep(backoff)
                backoff = min(self._reconnect_max_delay_s, backoff * 2.0)
            finally:
                self._unbind_session(bound_session, bound_tokens)
                self._unbind_manager(manager, mgr_tokens)

    def _pick_session(self, manager: Any) -> Any:
        raw_sessions = list(manager.get_sessions() or [])
        if not raw_sessions:
            return None

        current_session = manager.get_current_session()
        current_aumid = (
            getattr(current_session, "source_app_user_model_id", "") if current_session else ""
        )

        candidates: list[SessionCandidate] = []
        session_map: dict[str, Any] = {}
        for idx, session in enumerate(raw_sessions):
            aumid = str(getattr(session, "source_app_user_model_id", "") or "")
            pb_info = session.get_playback_info()
            status = (
                _map_winrt_playback_status(pb_info.playback_status)
                if pb_info is not None
                else PlaybackStatus.UNKNOWN
            )
            sid = f"{idx}:{aumid}"
            session_map[sid] = session
            candidates.append(
                SessionCandidate(
                    session_id=sid,
                    source_app_id=aumid,
                    status=status,
                    is_os_current=bool(current_aumid and aumid == current_aumid),
                )
            )

        chosen = select_best_session(
            candidates,
            prefer_spotify=self._prefer_spotify,
            allow_fallback=self._allow_fallback,
        )
        return session_map[chosen.session_id] if chosen is not None else None

    @staticmethod
    def _bind_session(session: Any, handler: Any) -> list[tuple[str, Any]]:
        if session is None:
            return []
        tokens: list[tuple[str, Any]] = []
        for name, adder in (
            ("media", "add_media_properties_changed"),
            ("playback", "add_playback_info_changed"),
            ("timeline", "add_timeline_properties_changed"),
        ):
            with contextlib.suppress(Exception):
                tokens.append((name, getattr(session, adder)(handler)))
        return tokens

    @staticmethod
    def _unbind_session(session: Any, tokens: list[tuple[str, Any]]) -> None:
        if session is None:
            return
        removers = {
            "media": "remove_media_properties_changed",
            "playback": "remove_playback_info_changed",
            "timeline": "remove_timeline_properties_changed",
        }
        for name, token in tokens:
            with contextlib.suppress(Exception):
                getattr(session, removers[name])(token)

    @staticmethod
    def _unbind_manager(manager: Any, tokens: list[tuple[str, Any]]) -> None:
        if manager is None:
            return
        removers = {
            "sessions_changed": "remove_sessions_changed",
            "current_session_changed": "remove_current_session_changed",
        }
        for name, token in tokens:
            with contextlib.suppress(Exception):
                getattr(manager, removers[name])(token)

    async def _read_snapshot(self, session: Any) -> MediaSessionSnapshot:
        if session is None:
            self._artwork_cache_key = None
            self._artwork_cache_bytes = None
            return MediaSessionSnapshot(
                status=PlaybackStatus.CLOSED,
                provider_status="idle",
            )

        aumid = str(getattr(session, "source_app_user_model_id", "") or "")
        pb_info = session.get_playback_info()
        status = (
            _map_winrt_playback_status(pb_info.playback_status)
            if pb_info is not None
            else PlaybackStatus.UNKNOWN
        )

        tl = session.get_timeline_properties()
        position_s = _timedelta_to_seconds(getattr(tl, "position", None)) if tl else 0.0
        duration_s = _timedelta_to_seconds(getattr(tl, "end_time", None)) if tl else 0.0

        media_props = await session.try_get_media_properties_async()
        title = str(getattr(media_props, "title", "") or "").strip() if media_props else ""
        artist = str(getattr(media_props, "artist", "") or "").strip() if media_props else ""
        album = str(getattr(media_props, "album_title", "") or "").strip() if media_props else ""

        cache_key = f"{aumid}|{title}|{artist}|{album}"
        if cache_key == self._artwork_cache_key:
            artwork = self._artwork_cache_bytes
        else:
            artwork = await self._read_thumbnail_bytes(getattr(media_props, "thumbnail", None))
            self._artwork_cache_key = cache_key
            self._artwork_cache_bytes = artwork

        return MediaSessionSnapshot(
            title=title,
            artist=artist,
            album=album,
            artwork_bytes=artwork,
            status=status,
            position_seconds=position_s,
            duration_seconds=duration_s,
            source_app_id=aumid,
            is_spotify=is_spotify_app_id(aumid),
            captured_at_monotonic=time.monotonic(),
            provider_status="connected",
        )

    @staticmethod
    async def _read_thumbnail_bytes(thumbnail_ref: Any) -> bytes | None:
        if thumbnail_ref is None:
            return None
        try:
            from winrt.windows.storage.streams import Buffer, InputStreamOptions

            stream = await thumbnail_ref.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 10 * 1024 * 1024:
                return None
            buf = Buffer(size)
            await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
            return bytes(buf)
        except Exception:
            return None
