"""Curated visual themes for 240x135 virtual display widgets."""

from __future__ import annotations

from dataclasses import dataclass

from .colors import RGB


@dataclass(frozen=True, slots=True)
class WidgetTheme:
    """Color palette and styling parameters for a widget theme."""

    theme_id: str
    display_name: str
    description: str
    background: RGB
    surface: RGB
    text_primary: RGB
    text_secondary: RGB
    text_muted: RGB
    accent: RGB
    progress_track: RGB
    border: RGB
    ambient_glow: bool = False
    force_monochrome: bool = False


THEMES: dict[str, WidgetTheme] = {
    "obsidian": WidgetTheme(
        theme_id="obsidian",
        display_name="Obsidian",
        description="Deep matte obsidian with crisp white typography and emerald accent.",
        background=(13, 15, 20),
        surface=(23, 27, 36),
        text_primary=(245, 247, 250),
        text_secondary=(176, 184, 198),
        text_muted=(120, 129, 146),
        accent=(30, 215, 96),
        progress_track=(42, 48, 62),
        border=(46, 54, 70),
        ambient_glow=False,
    ),
    "album_glow": WidgetTheme(
        theme_id="album_glow",
        display_name="Album Glow",
        description="Dark canvas infused with a subtle ambient tint from album artwork.",
        background=(11, 13, 18),
        surface=(24, 28, 38),
        text_primary=(248, 250, 252),
        text_secondary=(196, 204, 218),
        text_muted=(136, 146, 164),
        accent=(56, 189, 248),
        progress_track=(48, 55, 70),
        border=(58, 66, 84),
        ambient_glow=True,
    ),
    "nordic_slate": WidgetTheme(
        theme_id="nordic_slate",
        display_name="Nordic Slate",
        description="Cool slate tones paired with high-contrast glacial cyan accents.",
        background=(17, 22, 31),
        surface=(28, 36, 49),
        text_primary=(241, 245, 249),
        text_secondary=(166, 182, 202),
        text_muted=(114, 132, 154),
        accent=(103, 232, 249),
        progress_track=(46, 58, 76),
        border=(56, 70, 92),
        ambient_glow=False,
    ),
    "amber_vinyl": WidgetTheme(
        theme_id="amber_vinyl",
        display_name="Amber Vinyl",
        description="Warm analog studio dark palette with amber highlights.",
        background=(20, 16, 13),
        surface=(34, 27, 22),
        text_primary=(253, 246, 236),
        text_secondary=(208, 188, 164),
        text_muted=(148, 128, 108),
        accent=(245, 158, 11),
        progress_track=(58, 46, 36),
        border=(72, 58, 46),
        ambient_glow=False,
    ),
    "pure_mono": WidgetTheme(
        theme_id="pure_mono",
        display_name="Pure Mono",
        description="High-contrast black and white tuned for maximum small-screen legibility.",
        background=(0, 0, 0),
        surface=(22, 22, 22),
        text_primary=(255, 255, 255),
        text_secondary=(190, 190, 190),
        text_muted=(132, 132, 132),
        accent=(255, 255, 255),
        progress_track=(44, 44, 44),
        border=(52, 52, 52),
        ambient_glow=False,
        force_monochrome=True,
    ),
}


def get_theme(theme_id: str) -> WidgetTheme:
    """Retrieve a built-in theme by ID, falling back safely to 'obsidian'."""
    return THEMES.get(theme_id, THEMES["obsidian"])


def list_themes() -> list[WidgetTheme]:
    """Return all built-in themes in display order."""
    return list(THEMES.values())
