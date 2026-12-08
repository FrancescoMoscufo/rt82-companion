"""Built-in widget registry and Spotify Now Playing widget."""

from .base import Widget, WidgetContext, WidgetMetadata, WidgetRegistry
from .spotify_now_playing import SPOTIFY_LAYOUTS, SpotifyNowPlayingWidget


def create_default_widget_registry() -> WidgetRegistry:
    """Create the default registry with Spotify active and future roadmap widgets listed."""
    registry = WidgetRegistry()
    registry.register(SpotifyNowPlayingWidget())
    for planned in (
        WidgetMetadata(
            widget_id="system_monitor",
            display_name="System Monitor",
            description="Live CPU, GPU, RAM, and VRAM utilization cards via psutil.",
            category="System",
            available=False,
        ),
        WidgetMetadata(
            widget_id="clock_calendar",
            display_name="Clock & Calendar",
            description="Minimal digital clock, date, and upcoming schedule indicator.",
            category="Productivity",
            available=False,
        ),
        WidgetMetadata(
            widget_id="obs_studio",
            display_name="OBS & Twitch Stats",
            description="Live stream status, bitrate, dropped frames, and viewer count.",
            category="Streaming",
            available=False,
        ),
        WidgetMetadata(
            widget_id="local_llm",
            display_name="Local LLM Telemetry",
            description="Tokens/sec, active model, and VRAM footprint for local inference.",
            category="Developer",
            available=False,
        ),
        WidgetMetadata(
            widget_id="custom_media",
            display_name="Custom Images & GIFs",
            description="Static artwork and animation manager (pending QGIF provenance review).",
            category="Media",
            available=False,
        ),
    ):
        registry.register_planned(planned)
    return registry


__all__ = [
    "SPOTIFY_LAYOUTS",
    "SpotifyNowPlayingWidget",
    "Widget",
    "WidgetContext",
    "WidgetMetadata",
    "WidgetRegistry",
    "create_default_widget_registry",
]
