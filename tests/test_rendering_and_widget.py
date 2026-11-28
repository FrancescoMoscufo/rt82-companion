"""Tests for 240x135 rendering, themes, dominant color, Unicode, and all 3 Spotify layouts."""

import pytest
from PIL import Image

from rt82_companion.integrations.media_base import MediaSessionSnapshot, PlaybackStatus
from rt82_companion.integrations.spotify import generate_demo_artwork
from rt82_companion.protocol.constants import (
    DISPLAY_HEIGHT,
    DISPLAY_WIDTH,
    QGIF_ALIGNED_HEIGHT,
    QGIF_ALIGNED_WIDTH,
)
from rt82_companion.rendering import (
    contrast_ratio,
    ensure_readable_accent,
    extract_dominant_color,
    get_theme,
    list_themes,
    pad_for_qgif,
)
from rt82_companion.widgets import (
    SpotifyNowPlayingWidget,
    WidgetContext,
    create_default_widget_registry,
)


def test_dominant_color_and_readable_accent_contrast() -> None:
    red_img = Image.new("RGB", (64, 64), (220, 40, 60))
    dom = extract_dominant_color(red_img)
    assert dom[0] > 180 and dom[1] < 80

    dark_bg = (13, 15, 20)
    adjusted = ensure_readable_accent((20, 22, 40), dark_bg, min_contrast=4.0)
    assert contrast_ratio(adjusted, dark_bg) >= 3.8


@pytest.mark.parametrize("layout_id", ["classic", "full_artwork", "minimal_mono"])
def test_all_three_spotify_layouts_render_exact_240x135(layout_id: str) -> None:
    widget = SpotifyNowPlayingWidget()
    art = generate_demo_artwork((32, 45, 96), (140, 42, 92), (255, 200, 120))
    media = MediaSessionSnapshot(
        title="Midnight City",
        artist="M83",
        album="Hurry Up, We're Dreaming",
        artwork_bytes=art,
        status=PlaybackStatus.PLAYING,
        position_seconds=64.0,
        duration_seconds=243.0,
        source_app_id="Spotify.exe",
        is_spotify=True,
        captured_at_monotonic=100.0,
    )
    img = widget.render(
        WidgetContext(
            media=media,
            theme=get_theme("album_glow"),
            layout_id=layout_id,  # type: ignore[arg-type]
            now_monotonic=102.0,
        )
    )
    assert img.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)
    assert img.mode == "RGB"
    # Verify non-empty rendered content (not a solid blank image)
    assert len(set(img.getdata())) > 5

    padded = pad_for_qgif(img)
    assert padded.size == (QGIF_ALIGNED_WIDTH, QGIF_ALIGNED_HEIGHT)


@pytest.mark.parametrize("layout_id", ["classic", "full_artwork", "minimal_mono"])
def test_long_unicode_cjk_emoji_and_missing_or_corrupt_artwork(layout_id: str) -> None:
    widget = SpotifyNowPlayingWidget()
    media = MediaSessionSnapshot(
        title=(
            "夜の向こう側 — Super Extremely Long Track Title With Unicode ✨🎵 "
            "& Parenthetical (Deluxe 2026 Remaster)"
        ),
        artist="宇多田ヒカル feat. Very Long Collaborator Ensemble Orchestra Name",
        album="Album Title That Is Also Way Too Long For A 240px Display",
        artwork_bytes=b"NOT_A_VALID_PNG_STREAM",
        status=PlaybackStatus.PAUSED,
        position_seconds=12.0,
        duration_seconds=310.0,
        source_app_id="Spotify.exe",
        is_spotify=True,
    )
    img = widget.render(
        WidgetContext(
            media=media,
            theme=get_theme("obsidian"),
            layout_id=layout_id,  # type: ignore[arg-type]
        )
    )
    assert img.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)
    assert img.mode == "RGB"

    # Completely missing artwork (None)
    media_no_art = MediaSessionSnapshot(
        title="No Art Track",
        artist="Solo Artist",
        artwork_bytes=None,
        status=PlaybackStatus.PLAYING,
        position_seconds=0.0,
        duration_seconds=0.0,
    )
    img2 = widget.render(
        WidgetContext(
            media=media_no_art,
            theme=get_theme("nordic_slate"),
            layout_id=layout_id,  # type: ignore[arg-type]
        )
    )
    assert img2.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)


def test_idle_state_and_all_themes_render_cleanly() -> None:
    widget = SpotifyNowPlayingWidget()
    idle = MediaSessionSnapshot(status=PlaybackStatus.CLOSED, provider_status="idle")
    for theme in list_themes():
        img = widget.render(WidgetContext(media=idle, theme=theme, layout_id="classic"))
        assert img.size == (DISPLAY_WIDTH, DISPLAY_HEIGHT)

    # Distinct layouts produce visually distinct output
    art = generate_demo_artwork((20, 40, 80), (120, 30, 80), (240, 200, 90))
    active = MediaSessionSnapshot(
        title="Resonance",
        artist="HOME",
        album="Odyssey",
        artwork_bytes=art,
        status=PlaybackStatus.PLAYING,
        position_seconds=50.0,
        duration_seconds=200.0,
    )
    imgs = [
        widget.render(WidgetContext(media=active, theme=get_theme("obsidian"), layout_id=lid))
        for lid in ("classic", "full_artwork", "minimal_mono")
    ]
    assert imgs[0].tobytes() != imgs[1].tobytes()
    assert imgs[1].tobytes() != imgs[2].tobytes()
    assert imgs[0].tobytes() != imgs[2].tobytes()


def test_default_widget_registry_contains_spotify_and_planned_ecosystem() -> None:
    registry = create_default_widget_registry()
    available = registry.list_available()
    assert len(available) == 1
    assert available[0].widget_id == "spotify_now_playing"
    catalog = registry.list_catalog()
    assert len(catalog) >= 5
