# RT82 Companion — Architecture

## Design Principles

1. **Strict Hardware Safety & Fail-Closed Defaults:** Physical HID writes are disabled by default (`HardwareSafetyConfig.allow_writes = False`). Milestone 1 uses a mock display transport and strictly read-only USB/HID discovery.
2. **Decoupled Pipelines:** Media ingestion, widget rendering, GUI preview refresh, and hardware transfer scheduling run independently so the desktop virtual display updates smoothly (e.g., 10 FPS progress bar and transitions) regardless of physical display constraints.
3. **Hardware-Independent Widgets:** Widgets render pure `240 × 135` Pillow `RGB` images from a typed `WidgetContext`, with zero dependency on Qt, HIDAPI, or QGIF encoding.
4. **Extensibility without Bloat:** Clean `Widget` and `MediaSessionProvider` interfaces support future integrations (Linux MPRIS, CPU/GPU/RAM/VRAM via `psutil`, Clock/Calendar, OBS, Twitch, Local LLM metrics, Custom GIFs) without shipping unfinished stubs in the UI.

## Layered Architecture

```mermaid
flowchart TD
    subgraph Integrations["5. Media & Telemetry Integrations"]
        GSMTC["WindowsGSMTCProvider<br/>(WinRT asyncio thread)"]
        MOCKM["MockMediaProvider<br/>(Tests / Demo mode)"]
        MPRIS["MPRISProvider<br/>(Future Linux D-Bus)"]
    end

    subgraph Widgets["4. Widget Lifecycle & 3. Rendering"]
        REG["WidgetRegistry"]
        SPOT["SpotifyNowPlayingWidget<br/>(Classic / Full Art / Minimal Mono)"]
        REND["240x135 Pillow Renderer<br/>(Canvas, Colors, Themes, Fonts)"]
    end

    subgraph Core["6. Config & 8. Scheduling"]
        CFG["AppConfig (Pydantic v2)<br/>config.json"]
        SCHED["HardwareTransferScheduler<br/>(Fail-Closed, Dedupe, Cooldown, Budget)"]
        LEDGER["PersistentWriteLedger<br/>write_ledger.json"]
    end

    subgraph Hardware["2. Protocol & 1. Device / Transport"]
        PROTO["Protocol Framing & RGB565<br/>(QGIF Encoder Deferred)"]
        DISC["ReadOnlyHIDDiscovery<br/>(hidapi + Win32 metadata)"]
        TRANS["MockDisplayTransport /<br/>FailClosedHardwareTransport"]
        LOCK["TransferLock & CancellationToken"]
    end

    subgraph GUI["7. Desktop GUI (PySide6)"]
        WIN["MainWindow<br/>(Overview, Widgets, Appearance, Device, Settings)"]
        PREV["VirtualLCDPreview<br/>(Scaled 240x135 Bezel)"]
        TRAY["SystemTrayController"]
    end

    GSMTC --> SPOT
    MOCKM --> SPOT
    REG --> SPOT
    SPOT --> REND
    REND --> PREV
    REND --> SCHED
    CFG --> WIN
    CFG --> SCHED
    SCHED --> LEDGER
    SCHED --> LOCK
    LOCK --> TRANS
    PROTO --> TRANS
    DISC --> WIN
    TRANS --> WIN
    WIN --> TRAY
```

## Threading & Concurrency Model

- **Qt Main Thread (STA):** Owns `QApplication`, `MainWindow`, `QSystemTrayIcon`, user settings controls, and the smooth preview refresh timer (`QTimer`). Never blocks on WinRT or HID I/O.
- **WinRT Media Thread (Daemon `asyncio` loop):** Runs `WindowsGSMTCProvider` inside its own `asyncio` event loop to avoid COM STA/MTA conflicts with Qt. Subscribes to GSMTC `sessions_changed`, `media_properties_changed`, `playback_info_changed`, and `timeline_properties_changed` events, pushing immutable `MediaSessionSnapshot` objects to the GUI thread via Qt signals.
- **Hardware Discovery & Transfer Serialization:**
  - Read-only device polling executes non-destructively without opening write handles.
  - All transport transfers acquire `TransferLock` (non-blocking exclusive serialization) and honor `CancellationToken` to prevent conflicting overlapping operations.

## Separation of Cadences

| Pipeline | Trigger / Cadence | Purpose | Touches Physical Hardware? |
|---|---|---|---|
| **Media State Updates** | Event-driven (WinRT GSMTC events + reconnect guard) | Track metadata, artwork bytes, playback status, timeline anchor | No |
| **Widget Rendering** | On media change, theme/layout change, or preview timeline tick | Produces native `240 × 135` `PIL.Image` | No |
| **GUI Preview Refresh** | Smooth timer (default 4–10 FPS while playing, idle on pause) | Interpolates playback progress smoothly in the virtual LCD preview | No |
| **Hardware Transfer Scheduler** | Explicitly gated (`allow_writes=False` in M1), change-only triggers | Content-hash dedupe → cooldown check → daily write budget → persistent ledger → serialized transport | **Never in Milestone 1** (Mock transport only; fail-closed) |
