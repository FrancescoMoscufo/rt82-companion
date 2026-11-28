# Epomaker RT82 Display Protocol Documentation

> **Milestone 1 Safety Boundary:** This document is strictly for passive research, unit testing against mock transports, and planning future controlled hardware validation. **Milestone 1 performs zero physical USB/HID writes.**

## Epistemic Classification Framework

Every technical claim in this document is explicitly tagged with one of five evidence levels:

- **Verified:** Directly observed on the local physical RT82 via read-only OS APIs, or unambiguously confirmed in multiple consistent primary sources.
- **Observed but not fully understood:** Seen in upstream captures or public web-driver code, but exact firmware preconditions, edge cases, or hardware responses are not yet confirmed on our unit.
- **Hypothesized:** Plausible inference grounded in observed hardware/protocol patterns, awaiting experimental verification.
- **Unknown:** Not yet observed and cannot be inferred from available evidence.
- **Unsupported by available evidence:** No evidence found in inspected public tools or captures; **absence of evidence does not prove non-existence in firmware**.

---

## 1. Device Identification & USB/HID Descriptors

### Keyboard Composite Device (`0x36B0:0x30A3`) — **Verified** (Local Read-Only Enumeration)

Directly enumerated on Windows (`Get-PnpDevice` + Win32 `HidD_GetAttributes` / `HidP_GetCaps` with `dwDesiredAccess = 0`):

- **Vendor ID:** `0x36B0` (14000) — Shaodong Tongchi Technology / RDMCTMZT platform
- **Product ID:** `0x30A3` (12451)
- **Version / Revision:** `0x0007` (`REV_0007`)
- **Manufacturer String:** `RDMCTMZT`
- **Product String:** `Epomaker RT82`
- **Serial Number:** `20250901`

| Interface / Collection | Usage Page | Usage | Input Report (Bytes) | Output Report (Bytes) | Feature Report (Bytes) | Function | Status |
|---|---|---|---|---|---|---|---|
| `MI_00` | `0x0001` | `0x0006` | 9 | 2 | 0 | Boot Keyboard | **Verified** |
| **`MI_01`** | **`0xFF60`** | **`0x0061`** | **33** | **33** | **0** | **Vendor Raw HID (Activation / Control)** | **Verified** |
| `MI_02` Col01 | `0x0001` | `0x0002` | 6 | 0 | 0 | HID Mouse | **Verified** |
| `MI_02` Col02 | `0x0001` | `0x0080` | 3 | 0 | 0 | System Control | **Verified** |
| `MI_02` Col03 | `0x000C` | `0x0001` | 3 | 0 | 0 | Consumer / Media Keys | **Verified** |
| `MI_02` Col04 | `0x0001` | `0x0006` | 32 | 2 | 0 | NKRO Keyboard | **Verified** |

> **Critical Windows Distinction (Verified):** On Windows, `HIDP_CAPS.OutputReportByteLength = 33` includes the leading 1-byte Report ID (`0x00`), leaving a **32-byte payload**. Upstream Linux/macOS tooling sends 64-byte packets without a Report ID to `0x36B0`, which is incompatible with Windows `hidapi` strict length validation.

### Secondary LCD Composite Device (`0x1919:0x1919`) — **Observed but not fully understood**

- **Status on local machine (idle):** Confirmed **absent** during read-only enumeration (**Verified**).
- **Expected VID/PID after activation:** `0x1919:0x1919` (**Observed but not fully understood** — documented in `guysoft/rt82display` and official web client filters for `UsagePage = 0x00FF, Usage = 0x0001`).
- **Expected report size:** 65 bytes on Windows (1-byte Report ID `0x00` + 64-byte payload) (**Hypothesized**, inferred from official web client `Array(65)` with `reportId = 0`, awaiting read-only `HidP_GetCaps` verification in Milestone 2 Stage 1).

---

## 2. Display Specifications & Pixel Formats

| Property | Value / Detail | Status |
|---|---|---|
| Native Panel Resolution | `240 × 135` pixels (1.14" detachable LCD) | **Verified** (product spec + upstream + web driver) |
| QGIF Encoder Frame Dimensions | `240 × 136` pixels (height rounded to nearest multiple of 4) | **Observed but not fully understood** (official web tool rounds `height` to multiple of 4 because `qgif.wasm` enforces divisibility by 4) |
| Color Depth | 16-bit RGB565 (little-endian) | **Observed but not fully understood** |
| RGB565 Quantization | `round(r * 31/255) << 11 \| round(g * 63/255) << 5 \| round(b * 31/255)` | **Observed but not fully understood** (from upstream decompilation notes) |
| QGIF Compression | 4×4 block-based proprietary format (`"QGIF"` magic, byte 5 patched `0x05 → 0x03` in upstream) | **Observed but not fully understood** (production encoder deferred pending legal & technical review) |
| Pure PackBits RLE (`rt82display/qgif.py`) | Legacy unused prototype in upstream | **Unsupported by available evidence** (never invoked by upstream CLI; raw RGB565 displays garbled) |

---

## 3. Known Packet Framing & Transfer Sequence

### Packet Structure — **Observed but not fully understood**

- **Keyboard Raw HID (`0x36B0:0x30A3`, `MI_01`):** `[0x00 (Report ID), 0xAA, cmd, ...up to 30 payload bytes]` (33 bytes total on Windows).
- **LCD Data Interface (`0x1919:0x1919`, `UP=0x00FF`):** `[0x00 (Report ID), 0xAA, cmd, off_L, off_M, off_H, len_or_param, 0x00, 0x00, ...56 payload bytes]` (65 bytes total on Windows).
- **Response Echo & Error Flag:** Responses start with `0xAA` (at byte 0 or 1 depending on Report ID stripping); byte `offset + 7 == 0x0F` indicates rejection / CRC error in the official web client (**Observed but not fully understood**).

### Command Inventory

| Opcode | Target Device | Observed Name / Role | Classification |
|---|---|---|---|
| `0xE2` | `0x36B0` (`MI_01`) | `getScreenMode` / Init query | **Observed but not fully understood** |
| `0xE0` | `0x36B0` (`MI_01`) | `openScreenMode` / Activate LCD USB device (`0x1919`) | **Observed but not fully understood** |
| `0xE3` | `0x36B0` & `0x1919` | `getGifCount` / Download mode trigger | **Observed but not fully understood** |
| `0x10` | `0x36B0` & `0x1919` | Start communication / Query | **Observed but not fully understood** |
| `0x11` | `0x1919` | Exit download / Start normal display | **Observed but not fully understood** |
| `0x12` | `0x1919` | `getScreenSize` (returns `width`, `height`, `imageSize`, `maxScreen`, `rotate`) | **Observed but not fully understood** |
| `0x14` | `0x1919` | Read flash partition / function directory (56 bytes) | **Observed but not fully understood** |
| `0x15` | `0x1919` | `AP_WRITE_FUNC` — Write 128-byte slot/partition table (56 + 56 + 16 B) | **Observed but not fully understood** |
| `0x16` | `0x1919` | `AP_WRITE_FUNC_OK` — Commit partition table | **Observed but not fully understood** |
| `0x17` | `0x1919` | `syncTime` — Sync wall-clock BCD digits (YYYY MM W DD HH MM SS) | **Observed but not fully understood** |
| `0x18` | `0x1919` | `AP_FLASH_ERASE` — Erase 64 KB SPI flash blocks (`block_count`) | **Observed but not fully understood** |
| `0x19` | `0x1919` | `AP_FLASH_WRITE` — Write 56-byte chunk at 24-bit flash byte offset | **Observed but not fully understood** |
| `0x1A` | `0x1919` | End download session | **Observed but not fully understood** |
| `0x1B` | `0x1919` | `AP_FUNC_START_DOWNLOAD` — Enter download mode | **Observed but not fully understood** |
| `0x1C` | `0x1919` | `getConnectStatus` (Bluetooth / 2.4G / USB) & heartbeat | **Observed but not fully understood** |
| `0x1D` / `0x1E` | `0x1919` | Static image slot flash erase / write (seen for multi-type profiles like `RDR-8Screen`) | **Observed but not fully understood** |
| `0x30` | `0x1919` (33B) | `getDeviceInfo` (firmware version, IC type, battery, charge flag) | **Observed but not fully understood** |

---

## 4. Memory Architecture, Slots & Volatile Update Research Track

### SPI Flash Storage Findings

- **Observed flash write workflow:** Both the official web tool and upstream CLI write media assets to **persistent SPI Flash** in 64 KB (`0x10000`) erase-block increments using `AP_WRITE_FUNC` (`0x15`), `AP_FLASH_ERASE` (`0x18`), and `AP_FLASH_WRITE` (`0x19`) (**Observed but not fully understood**).
- **Available image slots:** Official `device-profiles.json` assigns `0x36B0:0x30A3` to `defaultProfile` (`useDeviceMaxScreen: true`), meaning the slot count (`maxScreen`, commonly reported as up to 3) is queried dynamically via `0x12` (**Hypothesized** for our specific `REV_0007` unit until Stage 1 read-only query).
- **Flash chip & endurance:** Exact SPI NOR flash part number, erase-sector size, total free flash budget, and wear-leveling behavior inside the MCU firmware are **Unknown**. **No flash write frequency should be treated as safe until verified.**

### Volatile Framebuffer / Direct Rendering Research Track

| Capability | Classification | Notes |
|---|---|---|
| Volatile RAM framebuffer updates | **Unsupported by available evidence** | Not present in `image.rdmctmzt.com` or `guysoft/rt82display`. **However, absence in inspected web-client code does NOT prove the firmware lacks such a command.** |
| Dynamic updates without Download Mode | **Unsupported by available evidence** | Only `0x17` (`syncTime`) is observed updating display content without Download Mode; image/text overlays outside Download Mode are **Unknown**. |
| Partial framebuffer / dirty-rect updates | **Unsupported by available evidence** | `AP_FLASH_WRITE` writes linear file offsets into flash, not `(x, y, w, h)` display regions. |
| Temporary OSD / vendor telemetry overlays (e.g., CPU/temp/media text) | **Unknown** | Some RDMCTMZT-family keyboards have desktop-driver telemetry packets on `0x36B0` `MI_01` or `0x1919`; passive capture of the official Windows driver (if available) is queued in `docs/hardware-research.md`. |

All investigation of these unresolved capabilities remains **strictly passive** during Milestone 1.

---

## 5. OS Compatibility Notes

- **Windows (Primary Milestone 1 target):** Read-only `hidapi` enumeration works without admin privileges or custom drivers (`HidUsb` inbox driver). Future writes will require strict Report ID prefixing (`33` bytes for `0x36B0` `MI_01`, `65` bytes for `0x1919`), Windows-compatible locking (`msvcrt` / threading), and non-POSIX timeouts.
- **Linux (Future target):** Requires `udev` rules for non-root `/dev/hidraw*` access; `libusb` backend may report `usage_page = 0`, requiring `interface_number == 1` fallback matching; USB re-enumeration after Stage 1 takes ~1–2 seconds.
