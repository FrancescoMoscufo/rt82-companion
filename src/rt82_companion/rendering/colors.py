"""Dominant color extraction and contrast-safe color helpers for 240x135 rendering."""

from __future__ import annotations

import colorsys

from PIL import Image

RGB = tuple[int, int, int]


def blend_rgb(a: RGB, b: RGB, ratio: float) -> RGB:
    """Linearly interpolate between two RGB colors."""
    t = max(0.0, min(1.0, ratio))
    return (
        round(a[0] * (1.0 - t) + b[0] * t),
        round(a[1] * (1.0 - t) + b[1] * t),
        round(a[2] * (1.0 - t) + b[2] * t),
    )


def _linear_channel(channel: int) -> float:
    c = channel / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(color: RGB) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0]."""
    r, g, b = (_linear_channel(ch) for ch in color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: RGB, bg: RGB) -> float:
    """Compute WCAG contrast ratio between two RGB colors."""
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter, darker = (l1, l2) if l1 >= l2 else (l2, l1)
    return (lighter + 0.05) / (darker + 0.05)


def ensure_readable_accent(accent: RGB, background: RGB, *, min_contrast: float = 4.0) -> RGB:
    """Adjust accent lightness so indicators remain legible on dark 1.14" LCD backgrounds."""
    if contrast_ratio(accent, background) >= min_contrast:
        return accent

    h, l_val, s = colorsys.rgb_to_hls(accent[0] / 255.0, accent[1] / 255.0, accent[2] / 255.0)
    bg_lum = relative_luminance(background)
    step = 0.04 if bg_lum < 0.5 else -0.04
    best = accent
    for _ in range(25):
        l_val = max(0.05, min(0.95, l_val + step))
        r_f, g_f, b_f = colorsys.hls_to_rgb(h, l_val, min(1.0, max(s, 0.35)))
        candidate = (round(r_f * 255), round(g_f * 255), round(b_f * 255))
        best = candidate
        if contrast_ratio(candidate, background) >= min_contrast:
            return candidate
    return best


def extract_dominant_color(image: Image.Image, *, fallback: RGB = (30, 215, 96)) -> RGB:
    """Extract a visually vibrant dominant RGB color from album artwork."""
    sample = image.convert("RGB").resize((48, 48), Image.Resampling.BILINEAR)
    quantized = sample.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    counts = quantized.getcolors(maxcolors=16) or []
    if not palette or not counts:
        return fallback

    total_pixels = sum(count for count, _ in counts) or 1
    best_score = -1.0
    best_color = fallback

    for count, idx in counts:
        base = idx * 3
        if base + 2 >= len(palette):
            continue
        r, g, b = palette[base], palette[base + 1], palette[base + 2]
        _, l_val, sat = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        freq = count / total_pixels
        # Penalize near-black and washed-out white regions
        penalty = 0.15 if l_val < 0.12 or l_val > 0.9 else 1.0
        score = (sat * 0.75 + 0.25) * (0.35 + 0.65 * freq) * penalty
        if score > best_score:
            best_score = score
            best_color = (r, g, b)

    return best_color
