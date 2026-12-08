"""Widget lifecycle abstraction and registry for extensible RT82 display widgets."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from PIL import Image

from rt82_companion.core.config import SpotifyLayoutId
from rt82_companion.integrations.media_base import MediaSessionSnapshot
from rt82_companion.rendering.themes import WidgetTheme, get_theme


@dataclass(frozen=True, slots=True)
class WidgetMetadata:
    """Descriptor metadata shown in the desktop Widget Library."""

    widget_id: str
    display_name: str
    description: str
    category: str
    available: bool = True
    supported_layouts: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class WidgetContext:
    """Hardware-independent render inputs passed to any Widget.render() call."""

    media: MediaSessionSnapshot = field(default_factory=MediaSessionSnapshot)
    theme: WidgetTheme = field(default_factory=lambda: get_theme("obsidian"))
    layout_id: SpotifyLayoutId = "classic"
    use_dominant_accent: bool = True
    show_progress_bar: bool = True
    show_album_name: bool = True
    now_monotonic: float = field(default_factory=time.monotonic)


class Widget(ABC):
    """Base contract for all 240x135 virtual display widgets."""

    @property
    @abstractmethod
    def metadata(self) -> WidgetMetadata:
        """Return static metadata describing this widget."""

    @abstractmethod
    def render(self, context: WidgetContext) -> Image.Image:
        """Render an exact 240x135 RGB Pillow image from WidgetContext."""


class WidgetRegistry:
    """Registry managing active widgets and planned future ecosystem catalog entries."""

    def __init__(self) -> None:
        self._widgets: dict[str, Widget] = {}
        self._planned: list[WidgetMetadata] = []

    def register(self, widget: Widget) -> None:
        self._widgets[widget.metadata.widget_id] = widget

    def register_planned(self, metadata: WidgetMetadata) -> None:
        self._planned.append(metadata)

    def get(self, widget_id: str) -> Widget:
        if widget_id in self._widgets:
            return self._widgets[widget_id]
        # Safe fallback to first registered active widget
        return next(iter(self._widgets.values()))

    def list_available(self) -> list[WidgetMetadata]:
        return [w.metadata for w in self._widgets.values()]

    def list_catalog(self) -> list[WidgetMetadata]:
        return [*self.list_available(), *self._planned]
