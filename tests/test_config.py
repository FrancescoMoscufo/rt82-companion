"""Tests for Pydantic application configuration and atomic persistence."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from rt82_companion.core.config import AppConfig, ConfigStore, UpdatePolicyConfig


def test_default_config_is_fail_closed() -> None:
    cfg = AppConfig()
    assert cfg.hardware_safety.allow_writes is False
    assert cfg.hardware_safety.require_explicit_opt_in is True
    assert cfg.update_policy.hardware_trigger_mode == "manual_only"
    assert cfg.spotify_layout == "classic"
    assert cfg.gui.launch_at_startup is False


def test_config_roundtrip_persistence(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.json")
    cfg = AppConfig(
        spotify_layout="minimal_mono",
        prefer_spotify_session=True,
    )
    cfg.theme.theme_id = "emerald_night"
    cfg.update_policy.preview_fps = 10
    cfg.update_policy.hardware_cooldown_seconds = 60.0

    saved_path = store.save(cfg)
    assert saved_path.exists()

    loaded = store.load()
    assert store.last_load_error is None
    assert loaded.spotify_layout == "minimal_mono"
    assert loaded.theme.theme_id == "emerald_night"
    assert loaded.update_policy.preview_fps == 10
    assert loaded.update_policy.hardware_cooldown_seconds == 60.0
    assert loaded.hardware_safety.allow_writes is False


def test_corrupt_config_falls_back_to_fail_closed_defaults(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text("{not valid json", encoding="utf-8")

    store = ConfigStore(cfg_path)
    loaded = store.load()
    assert loaded.hardware_safety.allow_writes is False
    assert store.last_load_error is not None


def test_update_policy_bounds() -> None:
    with pytest.raises(ValidationError):
        UpdatePolicyConfig(preview_fps=0)
    with pytest.raises(ValidationError):
        UpdatePolicyConfig(hardware_cooldown_seconds=1.0)
    with pytest.raises(ValidationError):
        UpdatePolicyConfig(daily_write_budget=-1)
