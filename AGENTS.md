# AGENTS.md — Engineering & Safety Rules for RT82 Companion

This document defines non-negotiable engineering, legal, and hardware-safety rules for human contributors and AI agents working on `FrancescoMoscufo/rt82-companion`.

## 1. Hardware Safety Invariants (Non-Negotiable)

- **Never flash or modify keyboard firmware.**
- **Milestone 1 is strictly read-only on USB/HID.** Do NOT send HID output reports, state-modifying feature reports, Stage 1/Stage 2 activation commands (`0xE2`, `0xE0`), Download Mode triggers (`0x1B`, `0xE3`), partition commands (`0x15`, `0x16`), or SPI flash erase/write packets (`0x18`, `0x19`) to physical hardware.
- **Fail-closed default:** `HardwareSafetyConfig.allow_writes` MUST default to `False`. Any hardware transport MUST refuse writes unless explicitly enabled and approved in a future milestone.
- **No assumed safe flash cadence:** Never label any SPI flash write interval as "safe" until flash hardware endurance and erase semantics are experimentally verified.
- **Never bypass the transfer lock or write ledger.**

## 2. Licensing & Intellectual Property Hygiene

- Independently authored code in this repository is licensed under **MIT**.
- **Never** copy, translate, vendor, or redistribute GPL-covered code (e.g., from `guysoft/rt82display`), proprietary WebAssembly binaries (`qgif.wasm`), `wasm2c`-generated C files (`qgif_generated.c`), or proprietary JavaScript from `image.rdmctmzt.com`.
- Do **not** claim a formal clean-room implementation.
- Production QGIF encoding is **deferred** pending legal and technical provenance review.
- Keep all diagnostics strictly local; never commit credentials, API keys, or OAuth tokens.

## 3. Architecture & Module Boundaries

Maintain strict separation between the eight layers in `src/rt82_companion/`:

1. `device/` — Read-only HID discovery, transport abstractions, mock transport, exclusive transfer lock.
2. `protocol/` — Constants, pure packet framing/parsers, RGB565 conversion, QGIF metadata/abstract encoder interface.
3. `rendering/` — Hardware-independent `240 × 135` Pillow canvas, dominant-color extraction, themes, Qt preview conversion.
4. `widgets/` — `Widget` lifecycle ABC, `WidgetRegistry`, and concrete widgets (`spotify_now_playing.py`).
5. `integrations/` — Event-driven Windows GSMTC provider, mock media provider, future Linux MPRIS & system/OBS hooks.
6. `core/` — Pydantic v2 configuration persistence, event types, persistent write ledger, fail-closed hardware transfer scheduler.
7. `gui/` — Polished minimal PySide6 desktop GUI, virtual LCD preview, system tray, Windows startup helper.

Rules:
- `widgets/` and `rendering/` MUST NOT import `PySide6`, `hid`, or `winrt`.
- `protocol/` MUST remain pure (no hardware I/O).
- `integrations/spotify/gsmtc_windows.py` MUST run WinRT async calls off the Qt main thread and degrade gracefully when WinRT is unavailable (e.g., Linux CI).

## 4. Development Commands

```powershell
uv sync --frozen
$env:QT_QPA_PLATFORM="offscreen"; uv run pytest -v
uv run ruff check .
uv run ruff format --check .
```

## 5. Epistemic Rigor in Documentation

When documenting hardware or protocol behavior, classify every capability explicitly as one of:
- `Verified`
- `Observed but not fully understood`
- `Hypothesized`
- `Unknown`
- `Unsupported by available evidence`

Absence of a documented volatile framebuffer command does not prove that one does not exist.
