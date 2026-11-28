"""CLI and desktop GUI entrypoint for RT82 Companion."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict

from rt82_companion import __version__
from rt82_companion.core import ConfigStore, PersistentWriteLedger
from rt82_companion.device import ReadOnlyHIDDiscovery
from rt82_companion.integrations.spotify import WindowsGSMTCProvider


def run_readonly_diagnostics() -> int:
    """Execute strictly read-only hardware discovery and a one-shot GSMTC media probe."""
    discovery = ReadOnlyHIDDiscovery()
    snap = discovery.scan()

    provider = WindowsGSMTCProvider()
    received = []
    provider.start(received.append)
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and not received:
        time.sleep(0.05)
    media = provider.latest_snapshot()
    provider.stop()

    ledger = PersistentWriteLedger()
    cfg = ConfigStore().load()

    report = {
        "app_version": __version__,
        "safety_boundary": {
            "allow_writes": cfg.hardware_safety.allow_writes,
            "physical_writes_attempted_by_discovery": discovery.physical_writes_attempted,
            "ledger_healthy": ledger.is_healthy,
        },
        "hardware_discovery": {
            "state": snap.state.value,
            "summary": snap.summary_label,
            "keyboard_detected": snap.keyboard_detected,
            "lcd_interface_detected": snap.lcd_interface is not None,
            "interfaces": [asdict(i) for i in snap.interfaces],
            "error": snap.enumeration_error,
        },
        "windows_gsmtc": {
            "provider_status": media.provider_status,
            "playback_status": media.status.value,
            "is_spotify": media.is_spotify,
            "source_app_id": media.source_app_id,
            "title": media.title,
            "artist": media.artist,
            "album": media.album,
            "has_artwork": media.artwork_bytes is not None,
            "artwork_bytes": len(media.artwork_bytes) if media.artwork_bytes else 0,
            "position_seconds": round(media.position_seconds, 2),
            "duration_seconds": round(media.duration_seconds, 2),
            "error": media.error_message,
        },
    }
    print(json.dumps(report, indent=2, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rt82-companion",
        description="RT82 Companion — open-source virtual display studio for the Epomaker RT82.",
    )
    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Run strictly read-only USB/HID and Windows GSMTC diagnostics and exit.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Launch desktop GUI with offline Demo Preview enabled.",
    )
    args = parser.parse_args(argv)

    if args.diagnostics:
        return run_readonly_diagnostics()

    from PySide6.QtWidgets import QApplication

    from rt82_companion.gui import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("RT82 Companion")
    app.setApplicationVersion(__version__)

    window = MainWindow(start_demo=args.demo)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
