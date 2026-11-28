"""Pillow drawing primitives, typography, Unicode fallback, and artwork processing."""

from __future__ import annotations

import io
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from rt82_companion.integrations.media_base import PlaybackStatus

from .colors import RGB, blend_rgb
from .themes import WidgetTheme

FontType = ImageFont.FreeTypeFont | ImageFont.ImageFont

_WINDOWS_FONTS_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

_LATIN_BOLD_CANDIDATES = (
    _WINDOWS_FONTS_DIR / "segoeuib.ttf",
    _WINDOWS_FONTS_DIR / "seguisb.ttf",
    _WINDOWS_FONTS_DIR / "arialbd.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
)

_LATIN_REGULAR_CANDIDATES = (
    _WINDOWS_FONTS_DIR / "segoeui.ttf",
    _WINDOWS_FONTS_DIR / "arial.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
)

_UNICODE_CJK_CANDIDATES = (
    _WINDOWS_FONTS_DIR / "YuGothB.ttc",
    _WINDOWS_FONTS_DIR / "YuGothM.ttc",
    _WINDOWS_FONTS_DIR / "msyhbd.ttc",
    _WINDOWS_FONTS_DIR / "msyh.ttc",
    _WINDOWS_FONTS_DIR / "meiryo.ttc",
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


def _needs_cjk_font(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if (
            0x3000 <= code <= 0x9FFF
            or 0xAC00 <= code <= 0xD7AF
            or 0xF900 <= code <= 0xFAFF
            or 0xFF00 <= code <= 0xFFEF
        ):
            return True
    return False


@lru_cache(maxsize=64)
def _load_font_cached(size: int, bold: bool, cjk: bool) -> FontType:
    if cjk:
        candidates = _UNICODE_CJK_CANDIDATES + (
            _LATIN_BOLD_CANDIDATES if bold else _LATIN_REGULAR_CANDIDATES
        )
    else:
        candidates = _LATIN_BOLD_CANDIDATES if bold else _LATIN_REGULAR_CANDIDATES

    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue

    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def load_font(size: int, *, bold: bool = False, text: str = "") -> FontType:
    """Load a crisp TrueType font with automatic CJK/Unicode fallback."""
    return _load_font_cached(max(8, size), bold, _needs_cjk_font(text))


def measure_text_width(draw: ImageDraw.ImageDraw, text: str, font: FontType) -> int:
    """Measure pixel width of a single line of text safely."""
    if not text:
        return 0
    bbox = draw.textbbox((0, 0), text, font=font)
    return max(0, int(bbox[2] - bbox[0]))


def truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    max_width: int,
    *,
    ellipsis: str = "…",
) -> str:
    """Truncate text to fit strictly within max_width pixels using binary search."""
    cleaned = " ".join(text.split())
    if not cleaned or max_width <= 0:
        return ""
    if measure_text_width(draw, cleaned, font) <= max_width:
        return cleaned

    ell_w = measure_text_width(draw, ellipsis, font)
    if ell_w >= max_width:
        return ellipsis

    lo, hi = 0, len(cleaned)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidate = cleaned[:mid].rstrip() + ellipsis
        if measure_text_width(draw, candidate, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return cleaned[:lo].rstrip() + ellipsis if lo > 0 else ellipsis


def wrap_two_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    max_width: int,
) -> list[str]:
    """Wrap text into at most two clean lines, truncating the second line with ellipsis."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if measure_text_width(draw, cleaned, font) <= max_width:
        return [cleaned]

    words = cleaned.split(" ")
    if len(words) == 1:
        # Single long word / CJK string without spaces: split by character width
        cut = len(cleaned)
        while cut > 1 and measure_text_width(draw, cleaned[:cut], font) > max_width:
            cut -= 1
        line1 = cleaned[:cut]
        rest = cleaned[cut:]
        line2 = truncate_text(draw, rest, font, max_width)
        return [line1, line2] if line2 else [line1]

    line1_words: list[str] = []
    idx = 0
    while idx < len(words):
        trial = " ".join([*line1_words, words[idx]])
        if measure_text_width(draw, trial, font) <= max_width:
            line1_words.append(words[idx])
            idx += 1
        else:
            break

    if not line1_words:
        # First word itself exceeds max_width
        return [truncate_text(draw, cleaned, font, max_width)]

    line1 = " ".join(line1_words)
    remainder = " ".join(words[idx:])
    if not remainder:
        return [line1]
    line2 = truncate_text(draw, remainder, font, max_width)
    return [line1, line2]


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    w, h = size
    scale = 2
    mask = Image.new("L", (w * scale, h * scale), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        [0, 0, w * scale - 1, h * scale - 1],
        radius=radius * scale,
        fill=255,
    )
    return mask.resize((w, h), Image.Resampling.LANCZOS)


def decode_artwork(artwork_bytes: bytes | None) -> Image.Image | None:
    """Safely decode raw thumbnail bytes into an RGB Pillow image."""
    if not artwork_bytes:
        return None
    try:
        with Image.open(io.BytesIO(artwork_bytes)) as img:
            return img.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def prepare_artwork(
    artwork: Image.Image,
    size: tuple[int, int],
    *,
    radius: int = 8,
    grayscale: bool = False,
) -> Image.Image:
    """Center-crop and resize artwork to exact target dimensions with rounded corners (RGBA)."""
    fitted = ImageOps.fit(artwork.convert("RGB"), size, method=Image.Resampling.LANCZOS)
    if grayscale:
        fitted = ImageOps.grayscale(fitted).convert("RGB")
    rgba = fitted.convert("RGBA")
    if radius > 0:
        rgba.putalpha(_rounded_mask(size, radius))
    return rgba


def draw_missing_artwork_placeholder(
    size: tuple[int, int],
    theme: WidgetTheme,
    accent: RGB,
    *,
    radius: int = 8,
) -> Image.Image:
    """Create a sleek geometric placeholder card when album artwork is unavailable."""
    w, h = size
    base = Image.new("RGB", size, theme.surface)
    draw = ImageDraw.Draw(base)

    # Subtle diagonal tonal depth
    top_col = blend_rgb(theme.surface, accent, 0.14)
    bot_col = blend_rgb(theme.surface, theme.background, 0.35)
    for y in range(h):
        t = y / max(1, h - 1)
        draw.line([(0, y), (w, y)], fill=blend_rgb(top_col, bot_col, t))

    # Minimal crisp musical note emblem
    cx, cy = w // 2, h // 2
    note_col = blend_rgb(theme.text_secondary, accent, 0.45)
    stem_x1 = cx - int(w * 0.10)
    stem_x2 = cx + int(w * 0.14)
    top_y = cy - int(h * 0.22)
    bot_y = cy + int(h * 0.16)
    draw.line([(stem_x1, bot_y), (stem_x1, top_y + 4)], fill=note_col, width=3)
    draw.line([(stem_x2, bot_y - 4), (stem_x2, top_y)], fill=note_col, width=3)
    draw.polygon(
        [(stem_x1, top_y + 4), (stem_x2, top_y), (stem_x2, top_y + 6), (stem_x1, top_y + 10)],
        fill=note_col,
    )
    r = max(4, w // 14)
    draw.ellipse([stem_x1 - r - 3, bot_y - r, stem_x1 + 2, bot_y + r], fill=note_col)
    draw.ellipse([stem_x2 - r - 3, bot_y - 4 - r, stem_x2 + 2, bot_y - 4 + r], fill=note_col)

    rgba = base.convert("RGBA")
    if radius > 0:
        rgba.putalpha(_rounded_mask(size, radius))
    return rgba


def draw_playback_glyph(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    size: int,
    status: PlaybackStatus,
    color: RGB,
) -> None:
    """Draw a crisp vector playback state icon (Play, Pause, or Stop)."""
    if status == PlaybackStatus.PLAYING:
        draw.polygon(
            [(x, y), (x, y + size), (x + size, y + size // 2)],
            fill=color,
        )
    elif status == PlaybackStatus.PAUSED:
        bar_w = max(2, size // 3)
        gap = max(2, size - 2 * bar_w)
        draw.rectangle([x, y, x + bar_w - 1, y + size], fill=color)
        draw.rectangle([x + bar_w + gap, y, x + size, y + size], fill=color)
    else:
        draw.rectangle([x, y, x + size, y + size], fill=color)


def draw_progress_bar(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    height: int,
    ratio: float,
    *,
    track_color: RGB,
    fill_color: RGB,
) -> None:
    """Draw a crisp pill-shaped progress bar."""
    if width <= 0 or height <= 0:
        return
    radius = max(1, height // 2)
    draw.rounded_rectangle([x, y, x + width, y + height], radius=radius, fill=track_color)
    clamped = max(0.0, min(1.0, ratio))
    fill_w = round(width * clamped)
    if fill_w > 0:
        fill_w = max(height, fill_w) if fill_w < width else width
        draw.rounded_rectangle([x, y, x + fill_w, y + height], radius=radius, fill=fill_color)


def format_mmss(seconds: float) -> str:
    """Format non-negative seconds as M:SS."""
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins}:{secs:02d}"
