"""Hardware-independent 240x135 virtual display rendering pipeline."""

from .canvas import (
    draw_missing_artwork_placeholder,
    draw_playback_glyph,
    draw_progress_bar,
    format_mmss,
    load_font,
    prepare_artwork,
    truncate_text,
    wrap_two_lines,
)
from .colors import blend_rgb, contrast_ratio, ensure_readable_accent, extract_dominant_color
from .preview import pad_for_qgif, pil_to_qimage
from .themes import THEMES, WidgetTheme, get_theme, list_themes

__all__ = [
    "THEMES",
    "WidgetTheme",
    "blend_rgb",
    "contrast_ratio",
    "draw_missing_artwork_placeholder",
    "draw_playback_glyph",
    "draw_progress_bar",
    "ensure_readable_accent",
    "extract_dominant_color",
    "format_mmss",
    "get_theme",
    "list_themes",
    "load_font",
    "pad_for_qgif",
    "pil_to_qimage",
    "prepare_artwork",
    "truncate_text",
    "wrap_two_lines",
]
