# RT82 Companion

An open-source desktop companion and customizable widget platform for the **Epomaker RT82** keyboard and its integrated `240 × 135` mini LCD display — built with Python 3.12, PySide6, Pillow, and Windows GSMTC.

> **Milestone 1 Safety Notice:** Physical USB/HID writes are **strictly disabled** in Milestone 1. RT82 Companion performs **read-only** USB/HID device discovery and renders live widgets to a real-time `240 × 135` virtual LCD preview using a mock display transport. Firmware is never modified or flashed.

## Highlights

- **Spotify Now Playing (Zero Credentials):** Uses the native Windows Global System Media Transport Controls (GSMTC) API — no Spotify Developer account, OAuth tokens, or external API calls required.
- **Three Legible `240 × 135` Widget Layouts:**
  1. **Classic Now Playing** — rounded album artwork, adaptive typography, status indicator, and live progress bar.
  2. **Full Artwork Overlay** — edge-to-edge album artwork with bottom gradient scrim and minimal metadata overlay.
  3. **Minimal Monochrome** — high-contrast editorial typography player engineered for small-screen clarity.
- **Customizable Themes & Dominant Color Extraction:** Built-in curated themes plus optional album-art accent tinting with contrast safeguards.
- **Polished Desktop UI & System Tray:** Overview dashboard, live virtual LCD preview, Widget Library, Appearance studio, Device & Safety monitor, Settings persistence, optional Windows startup toggle, and tray controls.
- **Hardware Safety & Fail-Closed Scheduler:** Strict separation of media state updates, widget rendering, GUI preview refresh, and hardware transfer scheduling — with explicit opt-in gating, content-hash deduplication, cooldown enforcement, daily write-budget caps, persistent write-attempt accounting, and transfer serialization.
- **Extensible Widget Architecture:** Designed for future widgets (CPU/GPU/RAM/VRAM monitoring, Clock & Calendar, OBS statistics, Twitch, Local LLM metrics, and Custom GIFs).

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — 8-layer modular architecture, concurrency model, and cadence separation.
- [`docs/protocol.md`](docs/protocol.md) — Epistemic classification of verified, observed, hypothesized, and unknown RT82 protocol details.
- [`docs/hardware-research.md`](docs/hardware-research.md) — Local HID descriptor inventory, SPI flash findings, passive capture plan, and staged physical validation gates.
- [`docs/licensing.md`](docs/licensing.md) — MIT license, third-party dependency licenses, research provenance, and deferred QGIF encoder status.
- [`AGENTS.md`](AGENTS.md) — Engineering rules, safety invariants, and contributor/agent guidance.

## Quick Start (Windows, Python 3.12 + `uv`)

```powershell
# 1. Install dependencies from the reproducible lockfile
uv sync --frozen

# 2. Launch the desktop application
uv run rt82-companion

# 3. Run read-only local hardware & media diagnostics (zero USB writes)
uv run rt82-companion --diagnostics
```

## Development & Testing

```powershell
# Run full automated test suite (offscreen Qt)
$env:QT_QPA_PLATFORM="offscreen"
uv run pytest -v

# Lint and format checks
uv run ruff check .
uv run ruff format --check .
```

## Project Status

- **Milestone 1 (Current):** Read-only RT82 discovery, mock display transport, fail-closed hardware scheduler with persistent write ledger, live Windows GSMTC Spotify integration, `240 × 135` renderer with 3 layouts and customizable themes, PySide6 desktop app + tray, comprehensive test suite and documentation.
- **Milestone 2 (Planned — Separate Approval Required):** Passive USBPcap protocol research, controlled Stage 1 read-only activation/query validation, and legal/technical review of QGIF encoding.

## License

Licensed under the [MIT License](LICENSE). See [`docs/licensing.md`](docs/licensing.md) for third-party licenses and attribution notes.

*Epomaker, RT82, and Spotify are trademarks of their respective owners. This is an independent, unofficial open-source project.*
