"""Pydantic v2 application configuration and atomic local JSON persistence."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

SpotifyLayoutId = Literal["classic", "full_artwork", "minimal_mono"]
HardwareTriggerMode = Literal["manual_only", "track_change_only"]


def default_app_data_dir() -> Path:
    """Return the local per-user directory for config and accounting files."""
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "rt82-companion"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "rt82-companion"
    return Path.home() / ".config" / "rt82-companion"


class ThemeConfig(BaseModel):
    """Visual theme and layout detail settings for virtual display widgets."""

    model_config = ConfigDict(validate_assignment=True)

    theme_id: str = Field(default="obsidian", min_length=1, max_length=64)
    use_dominant_accent: bool = True
    show_progress_bar: bool = True
    show_album_name: bool = True


class UpdatePolicyConfig(BaseModel):
    """Independent cadence settings for preview rendering vs. hardware transfers."""

    model_config = ConfigDict(validate_assignment=True)

    preview_fps: int = Field(default=6, ge=1, le=30)
    hardware_cooldown_seconds: float = Field(default=30.0, ge=5.0, le=3600.0)
    daily_write_budget: int = Field(default=50, ge=0, le=500)
    hardware_trigger_mode: HardwareTriggerMode = "manual_only"


class HardwareSafetyConfig(BaseModel):
    """Fail-closed hardware safety guardrails.

    Physical writes are strictly disabled by default in Milestone 1.
    """

    model_config = ConfigDict(validate_assignment=True)

    allow_writes: bool = False
    require_explicit_opt_in: bool = True
    read_only_discovery_interval_s: float = Field(default=5.0, ge=1.0, le=60.0)


class GuiConfig(BaseModel):
    """Desktop application presentation and system integration settings."""

    model_config = ConfigDict(validate_assignment=True)

    preview_scale: int = Field(default=3, ge=1, le=4)
    minimize_to_tray: bool = True
    launch_at_startup: bool = False
    demo_mode_enabled: bool = False


class AppConfig(BaseModel):
    """Top-level persistent configuration for RT82 Companion."""

    model_config = ConfigDict(validate_assignment=True)

    schema_version: int = 1
    active_widget_id: str = Field(default="spotify_now_playing", min_length=1)
    spotify_layout: SpotifyLayoutId = "classic"
    prefer_spotify_session: bool = True
    allow_other_media_fallback: bool = True
    theme: ThemeConfig = Field(default_factory=ThemeConfig)
    update_policy: UpdatePolicyConfig = Field(default_factory=UpdatePolicyConfig)
    hardware_safety: HardwareSafetyConfig = Field(default_factory=HardwareSafetyConfig)
    gui: GuiConfig = Field(default_factory=GuiConfig)


class ConfigStore:
    """Atomic JSON loader and saver for AppConfig with fail-closed fallback."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else default_app_data_dir() / "config.json"
        self.last_load_error: str | None = None

    def load(self) -> AppConfig:
        """Load configuration from disk, returning safe defaults on missing or invalid data."""
        self.last_load_error = None
        if not self.path.exists():
            return AppConfig()
        try:
            raw = self.path.read_text(encoding="utf-8")
            return AppConfig.model_validate_json(raw)
        except (OSError, ValidationError, ValueError) as exc:
            self.last_load_error = f"Failed to load config ({exc}); using fail-closed defaults."
            return AppConfig()

    def save(self, config: AppConfig) -> Path:
        """Atomically persist AppConfig to disk as formatted JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".json.tmp")
        tmp_path.write_text(config.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp_path, self.path)
        return self.path
