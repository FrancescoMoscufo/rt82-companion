"""Offscreen PySide6 GUI smoke tests and startup registry unit tests."""

from pathlib import Path
from typing import Any

from pytestqt.qtbot import QtBot

from rt82_companion.core import ConfigStore, PersistentWriteLedger, WriteAttemptOutcome
from rt82_companion.device import MockDisplayTransport, ReadOnlyHIDDiscovery
from rt82_companion.gui import MainWindow, WindowsStartupManager
from rt82_companion.integrations.spotify import MockMediaProvider


class _InMemoryRegistry:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get_value(self, name: str) -> str | None:
        return self.values.get(name)

    def set_value(self, name: str, command: str) -> None:
        self.values[name] = command

    def delete_value(self, name: str) -> None:
        self.values.pop(name, None)


def test_windows_startup_manager_toggle_with_mock_registry() -> None:
    backend = _InMemoryRegistry()
    mgr = WindowsStartupManager(backend=backend)
    assert mgr.is_supported is True
    assert mgr.is_enabled() is False

    assert mgr.set_enabled(True, command="rt82-companion.exe") is True
    assert mgr.is_enabled() is True
    assert backend.values["RT82Companion"] == "rt82-companion.exe"

    assert mgr.set_enabled(False) is False
    assert mgr.is_enabled() is False


def test_main_window_smoke_layouts_themes_and_fail_closed_gate(
    qtbot: QtBot, tmp_path: Path
) -> None:
    fake_hid: list[dict[str, Any]] = [
        {
            "vendor_id": 0x36B0,
            "product_id": 0x30A3,
            "interface_number": 1,
            "usage_page": 0xFF60,
            "usage": 0x0061,
            "manufacturer_string": "RDMCTMZT",
            "product_string": "Epomaker RT82",
            "serial_number": "20250901",
            "path": b"\\\\?\\hid#vid_36b0&pid_30a3&mi_01",
        }
    ]
    store = ConfigStore(tmp_path / "config.json")
    ledger = PersistentWriteLedger(tmp_path / "ledger.json")
    discovery = ReadOnlyHIDDiscovery(enumerator=lambda: fake_hid)
    mock_media = MockMediaProvider()
    mock_transport = MockDisplayTransport()
    startup_mgr = WindowsStartupManager(backend=_InMemoryRegistry())

    win = MainWindow(
        config_store=store,
        ledger=ledger,
        discovery=discovery,
        media_provider=mock_media,
        mock_transport=mock_transport,
        startup_manager=startup_mgr,
        enable_tray=False,
        start_demo=True,
    )
    qtbot.addWidget(win)
    win.show()

    # Verify all 3 Spotify layouts switch cleanly and persist
    for layout_id in ("classic", "full_artwork", "minimal_mono"):
        win._set_spotify_layout(layout_id)  # type: ignore[arg-type]
        assert win.config.spotify_layout == layout_id

    # Verify theme switching persists
    win._set_theme("nordic_slate")
    assert store.load().theme.theme_id == "nordic_slate"

    # Navigate all 5 sidebar pages cleanly
    for page_idx in range(5):
        win._select_page(page_idx)
        assert win._pages.currentIndex() == page_idx

    # Trigger scheduler gate -> must fail closed and record persistent audit entry
    win._trigger_mock_scheduler_attempt()
    summary = ledger.summary()
    assert summary.allowed_today == 0
    assert summary.blocked_today == 1
    assert summary.recent_records[-1].outcome == WriteAttemptOutcome.BLOCKED_WRITES_DISABLED
    assert mock_transport.physical_writes_executed == 0
    assert discovery.physical_writes_attempted == 0

    win.shutdown()
