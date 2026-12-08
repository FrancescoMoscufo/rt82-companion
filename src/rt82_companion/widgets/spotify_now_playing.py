"""Spotify Now Playing widget with three legible native 240x135 layouts.

Layouts:
  1. classic      — Rounded album artwork on left, adaptive title/artist/album,
                    status badge, and full-width progress bar with timestamps.
  2. full_artwork — Full-bleed album artwork with dark gradient scrim, crisp
                    minimal metadata overlay, playback glyph, and edge bar.
  3. minimal_mono — High-contrast pitch-black monochrome editorial player
                    engineered for maximum clarity on a 1.14" 240x135 screen.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from rt82_companion.integrations.media_base import MediaSessionSnapshot, PlaybackStatus
from rt82_companion.protocol.constants import DISPLAY_HEIGHT, DISPLAY_WIDTH
from rt82_companion.rendering.canvas import (
    decode_artwork,
    draw_missing_artwork_placeholder,
    draw_playback_glyph,
    draw_progress_bar,
    format_mmss,
    load_font,
    measure_text_width,
    prepare_artwork,
    truncate_text,
    wrap_two_lines,
)
from rt82_companion.rendering.colors import (
    RGB,
    blend_rgb,
    ensure_readable_accent,
    extract_dominant_color,
)
from rt82_companion.rendering.themes import WidgetTheme

from .base import Widget, WidgetContext, WidgetMetadata

SPOTIFY_LAYOUTS: tuple[tuple[str, str], ...] = (
    ("classic", "Classic Now Playing"),
    ("full_artwork", "Full Artwork Overlay"),
    ("minimal_mono", "Minimal Monochrome"),
)


class SpotifyNowPlayingWidget(Widget):
    """Renders Spotify (or fallback GSMTC) media sessions at native 240x135."""

    _META = WidgetMetadata(
        widget_id="spotify_now_playing",
        display_name="Spotify Now Playing",
        description=(
            "Live track metadata, album artwork, playback status, and progress "
            "via Windows GSMTC — zero credentials required."
        ),
        category="Media",
        available=True,
        supported_layouts=SPOTIFY_LAYOUTS,
    )

    @property
    def metadata(self) -> WidgetMetadata:
        return self._META

    def render(self, context: WidgetContext) -> Image.Image:
        media = context.media
        theme = context.theme

        if not media.is_active:
            return self._render_idle(context)

        artwork_img = decode_artwork(media.artwork_bytes)
        accent = self._resolve_accent(artwork_img, theme, context.use_dominant_accent)

        if context.layout_id == "full_artwork":
            return self._render_full_artwork(context, artwork_img, accent)
        if context.layout_id == "minimal_mono":
            return self._render_minimal_mono(context)
        return self._render_classic(context, artwork_img, accent)

    @staticmethod
    def _resolve_accent(
        artwork_img: Image.Image | None,
        theme: WidgetTheme,
        use_dominant_accent: bool,
    ) -> RGB:
        if theme.force_monochrome:
            return (255, 255, 255)
        if use_dominant_accent and artwork_img is not None:
            dom = extract_dominant_color(artwork_img, fallback=theme.accent)
            return ensure_readable_accent(dom, theme.background, min_contrast=4.2)
        return ensure_readable_accent(theme.accent, theme.background, min_contrast=4.0)

    def _render_idle(self, context: WidgetContext) -> Image.Image:
        theme = context.theme
        mono = context.layout_id == "minimal_mono" or theme.force_monochrome
        bg = (0, 0, 0) if mono else theme.background
        accent = (255, 255, 255) if mono else theme.accent
        text_primary = (255, 255, 255) if mono else theme.text_primary
        text_muted = (152, 152, 152) if mono else theme.text_muted

        canvas = Image.new("RGB", (DISPLAY_WIDTH, DISPLAY_HEIGHT), bg)
        draw = ImageDraw.Draw(canvas)

        if not mono:
            # Subtle top-to-bottom depth
            top_bg = blend_rgb(bg, theme.surface, 0.45)
            for y in range(DISPLAY_HEIGHT):
                t = y / (DISPLAY_HEIGHT - 1)
                draw.line([(0, y), (DISPLAY_WIDTH, y)], fill=blend_rgb(top_bg, bg, t))

        # Minimal centered audio-bar emblem
        cx = DISPLAY_WIDTH // 2
        bar_y = 48
        bar_heights = (10, 20, 28, 16, 24, 12)
        bar_w = 4
        gap = 5
        total_w = len(bar_heights) * bar_w + (len(bar_heights) - 1) * gap
        start_x = cx - total_w // 2
        for idx, bh in enumerate(bar_heights):
            bx = start_x + idx * (bar_w + gap)
            col = accent if idx in (2, 4) else blend_rgb(text_muted, accent, 0.35)
            draw.rounded_rectangle(
                [bx, bar_y - bh // 2, bx + bar_w, bar_y + bh // 2],
                radius=2,
                fill=col,
            )

        title_text = "No Active Playback"
        sub_text = (
            "Reconnecting to media service…"
            if context.media.provider_status == "reconnecting"
            else "Play a track on Spotify to preview"
        )
        title_font = load_font(15, bold=True, text=title_text)
        sub_font = load_font(11, bold=False, text=sub_text)

        t_w = measure_text_width(draw, title_text, title_font)
        draw.text(((DISPLAY_WIDTH - t_w) // 2, 74), title_text, font=title_font, fill=text_primary)

        sub_fit = truncate_text(draw, sub_text, sub_font, DISPLAY_WIDTH - 24)
        s_w = measure_text_width(draw, sub_fit, sub_font)
        draw.text(((DISPLAY_WIDTH - s_w) // 2, 98), sub_fit, font=sub_font, fill=text_muted)

        return canvas

    def _render_classic(
        self,
        context: WidgetContext,
        artwork_img: Image.Image | None,
        accent: RGB,
    ) -> Image.Image:
        media = context.media
        theme = context.theme
        canvas = Image.new("RGB", (DISPLAY_WIDTH, DISPLAY_HEIGHT), theme.background)
        draw = ImageDraw.Draw(canvas)

        # Optional subtle ambient glow on left behind artwork
        if (theme.ambient_glow or context.use_dominant_accent) and not theme.force_monochrome:
            tint = blend_rgb(theme.background, accent, 0.22 if theme.ambient_glow else 0.10)
            for y in range(DISPLAY_HEIGHT):
                t = y / (DISPLAY_HEIGHT - 1)
                draw.line([(0, y), (DISPLAY_WIDTH, y)], fill=blend_rgb(tint, theme.background, t))

        # Artwork card (88x88) on left
        art_size = (88, 88)
        art_x, art_y = 10, 11
        if artwork_img is not None:
            art_card = prepare_artwork(
                artwork_img,
                art_size,
                radius=9,
                grayscale=theme.force_monochrome,
            )
        else:
            art_card = draw_missing_artwork_placeholder(art_size, theme, accent, radius=9)
        canvas.paste(art_card, (art_x, art_y), art_card)
        draw.rounded_rectangle(
            [art_x, art_y, art_x + art_size[0] - 1, art_y + art_size[1] - 1],
            radius=9,
            outline=blend_rgb(theme.border, accent, 0.25),
            width=1,
        )

        # Right column metadata
        text_x = 108
        max_w = DISPLAY_WIDTH - text_x - 10

        # Status badge (top right column)
        status_label = "PLAYING" if media.status == PlaybackStatus.PLAYING else "PAUSED"
        status_col = accent if media.status == PlaybackStatus.PLAYING else theme.text_muted
        draw_playback_glyph(draw, text_x, 14, 8, media.status, status_col)
        badge_font = load_font(10, bold=True, text=status_label)
        draw.text((text_x + 13, 11), status_label, font=badge_font, fill=status_col)

        # Adaptive title typography (15px single-line or 13px two-line)
        raw_title = media.title or "Untitled Track"
        title_font_lg = load_font(15, bold=True, text=raw_title)
        if measure_text_width(draw, raw_title, title_font_lg) <= max_w:
            draw.text((text_x, 29), raw_title, font=title_font_lg, fill=theme.text_primary)
            artist_y = 53
        else:
            title_font_md = load_font(13, bold=True, text=raw_title)
            lines = wrap_two_lines(draw, raw_title, title_font_md, max_w)
            draw.text((text_x, 28), lines[0], font=title_font_md, fill=theme.text_primary)
            if len(lines) > 1:
                draw.text((text_x, 45), lines[1], font=title_font_md, fill=theme.text_primary)
                artist_y = 65
            else:
                artist_y = 51

        # Artist line
        artist_text = media.artist or "Unknown Artist"
        artist_font = load_font(12, bold=False, text=artist_text)
        artist_fit = truncate_text(draw, artist_text, artist_font, max_w)
        draw.text((text_x, artist_y), artist_fit, font=artist_font, fill=theme.text_secondary)

        # Optional album subtitle if vertical room remains
        if context.show_album_name and media.album and artist_y <= 65:
            album_y = artist_y + 17
            if album_y + 12 <= 102:
                album_font = load_font(10, bold=False, text=media.album)
                album_fit = truncate_text(draw, media.album, album_font, max_w)
                draw.text((text_x, album_y), album_fit, font=album_font, fill=theme.text_muted)

        # Bottom progress bar + timestamps
        if context.show_progress_bar:
            pos_s = media.interpolated_position(context.now_monotonic)
            dur_s = media.duration_seconds
            ratio = media.progress_ratio(context.now_monotonic)

            time_font = load_font(10, bold=False)
            pos_str = format_mmss(pos_s)
            dur_str = format_mmss(dur_s) if dur_s > 0 else "--:--"
            pos_w = measure_text_width(draw, pos_str, time_font)
            dur_w = measure_text_width(draw, dur_str, time_font)

            bar_y = 115
            draw.text((10, bar_y - 3), pos_str, font=time_font, fill=theme.text_muted)
            draw.text(
                (DISPLAY_WIDTH - 10 - dur_w, bar_y - 3),
                dur_str,
                font=time_font,
                fill=theme.text_muted,
            )

            bar_x = 10 + pos_w + 7
            bar_w = (DISPLAY_WIDTH - 10 - dur_w - 7) - bar_x
            if bar_w >= 30:
                draw_progress_bar(
                    draw,
                    bar_x,
                    bar_y,
                    bar_w,
                    5,
                    ratio,
                    track_color=theme.progress_track,
                    fill_color=accent,
                )

        return canvas

    def _render_full_artwork(
        self,
        context: WidgetContext,
        artwork_img: Image.Image | None,
        accent: RGB,
    ) -> Image.Image:
        media = context.media
        theme = context.theme

        if artwork_img is not None:
            base = prepare_artwork(
                artwork_img,
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                radius=0,
                grayscale=theme.force_monochrome,
            ).convert("RGBA")
        else:
            base = draw_missing_artwork_placeholder(
                (DISPLAY_WIDTH, DISPLAY_HEIGHT),
                theme,
                accent,
                radius=0,
            )

        # Smooth bottom dark scrim guaranteeing strong WCAG text legibility over any album art
        scrim = Image.new("RGBA", (DISPLAY_WIDTH, DISPLAY_HEIGHT), (0, 0, 0, 0))
        scrim_draw = ImageDraw.Draw(scrim)
        scrim_start = 42
        for y in range(scrim_start, DISPLAY_HEIGHT):
            t = (y - scrim_start) / max(1, DISPLAY_HEIGHT - 1 - scrim_start)
            alpha = int(min(232, (t**1.35) * 232))
            scrim_draw.line([(0, y), (DISPLAY_WIDTH, y)], fill=(6, 8, 12, alpha))

        # Translucent top-right playback pill
        scrim_draw.rounded_rectangle(
            [DISPLAY_WIDTH - 32, 8, DISPLAY_WIDTH - 8, 28],
            radius=10,
            fill=(8, 10, 14, 185),
        )
        composited = Image.alpha_composite(base, scrim).convert("RGB")
        draw = ImageDraw.Draw(composited)

        # Playback icon in top-right pill
        glyph_col = accent if media.status == PlaybackStatus.PLAYING else (220, 224, 232)
        draw_playback_glyph(draw, DISPLAY_WIDTH - 24, 14, 8, media.status, glyph_col)

        # Minimal bottom metadata overlay
        pad_x = 12
        max_w = DISPLAY_WIDTH - 2 * pad_x
        raw_title = media.title or "Untitled Track"
        title_font = load_font(16, bold=True, text=raw_title)
        title_fit = truncate_text(draw, raw_title, title_font, max_w)
        if len(raw_title) > len(title_fit) + 4:
            title_font = load_font(14, bold=True, text=raw_title)
            title_fit = truncate_text(draw, raw_title, title_font, max_w)

        artist_text = media.artist or "Unknown Artist"
        artist_font = load_font(12, bold=False, text=artist_text)
        artist_fit = truncate_text(draw, artist_text, artist_font, max_w)

        title_y = 84 if context.show_progress_bar else 90
        artist_y = title_y + 21

        # Subtle 1px dark shadow for razor sharpness on bright photography
        draw.text((pad_x + 1, title_y + 1), title_fit, font=title_font, fill=(0, 0, 0))
        draw.text((pad_x, title_y), title_fit, font=title_font, fill=(252, 253, 255))
        draw.text((pad_x, artist_y), artist_fit, font=artist_font, fill=(208, 214, 224))

        if context.show_progress_bar:
            ratio = media.progress_ratio(context.now_monotonic)
            draw_progress_bar(
                draw,
                pad_x,
                126,
                DISPLAY_WIDTH - 2 * pad_x,
                3,
                ratio,
                track_color=(64, 68, 78),
                fill_color=accent,
            )

        return composited

    def _render_minimal_mono(self, context: WidgetContext) -> Image.Image:
        media: MediaSessionSnapshot = context.media
        canvas = Image.new("RGB", (DISPLAY_WIDTH, DISPLAY_HEIGHT), (0, 0, 0))
        draw = ImageDraw.Draw(canvas)

        ink = (255, 255, 255)
        secondary = (186, 186, 186)
        muted = (128, 128, 128)
        rule = (38, 38, 38)

        pad_x = 14
        max_w = DISPLAY_WIDTH - 2 * pad_x

        # Top header strip: status glyph + label on left, M:SS / M:SS on right
        draw_playback_glyph(draw, pad_x, 14, 8, media.status, ink)
        state_text = "NOW PLAYING" if media.status == PlaybackStatus.PLAYING else "PAUSED"
        meta_font = load_font(10, bold=True, text=state_text)
        draw.text((pad_x + 14, 11), state_text, font=meta_font, fill=secondary)

        pos_s = media.interpolated_position(context.now_monotonic)
        dur_s = media.duration_seconds
        time_str = f"{format_mmss(pos_s)} / {format_mmss(dur_s) if dur_s > 0 else '--:--'}"
        time_font = load_font(10, bold=False)
        tw = measure_text_width(draw, time_str, time_font)
        draw.text((DISPLAY_WIDTH - pad_x - tw, 11), time_str, font=time_font, fill=muted)

        draw.line([(pad_x, 30), (DISPLAY_WIDTH - pad_x, 30)], fill=rule, width=1)

        # Center bold editorial typography
        raw_title = media.title or "Untitled Track"
        title_font_xl = load_font(18, bold=True, text=raw_title)
        if measure_text_width(draw, raw_title, title_font_xl) <= max_w:
            draw.text((pad_x, 45), raw_title, font=title_font_xl, fill=ink)
            artist_y = 75
        else:
            title_font_lg = load_font(15, bold=True, text=raw_title)
            lines = wrap_two_lines(draw, raw_title, title_font_lg, max_w)
            draw.text((pad_x, 40), lines[0], font=title_font_lg, fill=ink)
            if len(lines) > 1:
                draw.text((pad_x, 60), lines[1], font=title_font_lg, fill=ink)
                artist_y = 85
            else:
                artist_y = 66

        artist_text = media.artist or "Unknown Artist"
        artist_font = load_font(13, bold=False, text=artist_text)
        artist_fit = truncate_text(draw, artist_text, artist_font, max_w)
        draw.text((pad_x, artist_y), artist_fit, font=artist_font, fill=secondary)

        # Bottom high-contrast monochrome progress bar
        if context.show_progress_bar:
            ratio = media.progress_ratio(context.now_monotonic)
            draw_progress_bar(
                draw,
                pad_x,
                118,
                max_w,
                4,
                ratio,
                track_color=(42, 42, 42),
                fill_color=ink,
            )

        return canvas
