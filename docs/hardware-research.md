# RT82 Hardware Research & Controlled Validation Plan

> **Milestone 1 Status:** Passive research and read-only enumeration only. **No physical USB/HID writes, activation commands, or flash operations are executed in Milestone 1.**

## 1. Verified Local HID Interface Descriptors

Captured read-only on Windows (`Get-PnpDevice` + Win32 `SetupDiEnumDeviceInterfaces` + `CreateFileW(..., dwDesiredAccess=0, ...)` + `HidD_GetAttributes` + `HidP_GetCaps`):

- **Composite USB Device:** `USB\VID_36B0&PID_30A3\20250901` (`REV_0007`)
- **Bus Reported Description:** `Epomaker RT82`
- **Manufacturer / Product / Serial:** `RDMCTMZT` / `Epomaker RT82` / `20250901`
- **Secondary LCD Device (`VID_1919&PID_1919`):** Not present while idle (**Verified**).

| Interface | Hardware ID | Usage Page | Usage | IN (B) | OUT (B) | FEAT (B) | Windows Driver |
|---|---|---|---|---|---|---|---|
| `MI_00` | `HID\VID_36B0&PID_30A3&REV_0007&MI_00` | `0x0001` | `0x0006` | 9 | 2 | 0 | `kbdhid` |
| **`MI_01`** | **`HID\VID_36B0&PID_30A3&REV_0007&MI_01`** | **`0xFF60`** | **`0x0061`** | **33** | **33** | **0** | Vendor-defined HID |
| `MI_02&Col01` | `HID\VID_36B0&PID_30A3&REV_0007&MI_02&Col01` | `0x0001` | `0x0002` | 6 | 0 | 0 | `mouhid` |
| `MI_02&Col02` | `HID\VID_36B0&PID_30A3&REV_0007&MI_02&Col02` | `0x0001` | `0x0080` | 3 | 0 | 0 | System Controller |
| `MI_02&Col03` | `HID\VID_36B0&PID_30A3&REV_0007&MI_02&Col03` | `0x000C` | `0x0001` | 3 | 0 | 0 | Consumer Control |
| `MI_02&Col04` | `HID\VID_36B0&PID_30A3&REV_0007&MI_02&Col04` | `0x0001` | `0x0006` | 32 | 2 | 0 | `kbdhid` (NKRO) |

## 2. Report ID and Payload-Length Distinctions

A critical cross-platform pitfall identified during Phase 0:

1. **Windows HIDAPI (`hid.dll`)** enforces exact report buffer lengths equal to `HIDP_CAPS.OutputReportByteLength`, **always including byte 0 as the Report ID** (`0x00` for unnumbered reports):
   - `0x36B0:0x30A3` `MI_01`: **`33` bytes** = `[0x00]` + 32-byte command payload.
   - `0x1919:0x1919` (`UP=0x00FF`): expected **`65` bytes** = `[0x00]` + 64-byte command payload (*to be verified via `HidP_GetCaps` once enumerated in Stage 1*).
2. **WebHID (`navigator.hid`)** passes `reportId` as a separate parameter (`sendReport(0, Uint8Array(32 or 64))`). The official web driver builds `Array(33)` or `Array(65)` with index 0 as Report ID, then slices `e.slice(1)` before calling `sendReport(e[0], payload)`.
3. **macOS / Linux `hidapi`** behaves more permissively when omitting or over-padding Report IDs on unnumbered collections, masking bugs that fail outright on Windows (`ERROR_INVALID_USER_BUFFER` / write returning `-1`).

## 3. Stage 1 & Stage 2 Activation Research (Not Executed Yet)

- **Stage 1 (Control plane on `0x36B0:0x30A3` `MI_01`):** Official web client sends `0xAA 0xE2` (`getScreenMode`, with retry via `0xAA 0x10` if response status byte is `0x0F`) followed by `0xAA 0xE0` (`openScreenMode`), causing the keyboard MCU to expose a second USB device (`0x1919:0x1919`).
- **Stage 2 (LCD data plane on `0x1919:0x1919`):** Once `0x1919:0x1919` enumerates, read-only queries (`0x10`, `0x12`, `0x14`, `0x1C`, `0x30`) can inspect display geometry, current partition directory, and connection mode without triggering Download Mode or erasing flash.
- **Open question:** Does `0x1919:0x1919` remain enumerated indefinitely after Stage 1, or auto-disconnect after idle timeout / wireless mode switch? (**Unknown**)

## 4. Known Command Inventory & SPI Flash Findings

See [`docs/protocol.md`](protocol.md) for the complete classified command table. Key flash findings:

- Observed image uploads use `0x1B` (`AP_FUNC_START_DOWNLOAD`), `0x15` (`AP_WRITE_FUNC`), `0x16` (`AP_WRITE_FUNC_OK`), `0x18` (`AP_FLASH_ERASE`), `0x19` (`AP_FLASH_WRITE`), `0x1A` (End), `0x17` (`syncTime`), `0x11` (Start).
- Erase granularity is **64 KB (`0x10000`)** blocks (`ceil(size / 65536)` in official web client; upstream `rt82display` adds `+1`).
- **Safety stance:** Because SPI NOR flash chip model, endurance rating, bad-block handling, and firmware wear behavior are **Unknown**, **no flash write cadence is assumed safe** until experimentally characterized.

## 5. Unresolved Framebuffer Hypotheses

1. **H1 — Undocumented Volatile Framebuffer / Direct SPI Pass-through:** The MCU may expose an unused vendor command on `0x1919` or `0x36B0` that streams RGB565 scanlines directly to the ST7789V/GC9A01 GRAM without touching SPI Flash. *(Unsupported by available evidence; not disproven.)*
2. **H2 — Built-in Telemetry / Text Overlay Commands:** Because `0x17` (`syncTime`) updates live clock digits on the Home screen without entering Download Mode, there may exist sibling commands for live text, weather, CPU/RAM metrics, or media metadata. *(Unknown.)*
3. **H3 — Slot Switching Command:** With multiple slots stored in flash (up to `maxScreen`), there may be a non-destructive HID command to switch the active displayed slot without rewriting flash. *(Unknown.)*
4. **H4 — Static Image Partition (`0x1D`/`0x1E`):** The official web client implements `0x1D`/`0x1E` for raw RGB565 static image slots on some RDMCTMZT boards (`RDR-8Screen`). Whether RT82 `REV_0007` firmware ignores or supports `0x1D`/`0x1E` is **Unknown**.

## 6. Potential Passive USB Capture Experiments

Before sending any experimental packets, passive captures using **official Epomaker software / web tools** can answer H1–H4 with zero custom-write risk:

1. **Windows USBPcap + Wireshark capture** while running the official Epomaker RT82 desktop software (if it offers CPU/temperature/weather/music sync features) or `image.rdmctmzt.com`:
   - Filter: `usb.idVendor == 0x36b0 || usb.idVendor == 0x1919` (and child device bus addresses).
   - Observe exact `HID Report` payloads for: connecting, reading `0x12`/`0x14`, syncing time (`0x17`), switching screens on the keyboard, and any telemetry features.
2. **Non-destructive descriptor dump** of `0x1919:0x1919` immediately after the official web tool opens the screen (captures full USB Configuration Descriptor + HID Report Descriptor via Wireshark/USBView without sending custom packets).
3. **QGIF byte-vector inspection** from an official upload capture to compare header bytes, frame tables, and size behavior against documentation.

## 7. Controlled Physical Validation Plan (Milestone 2+ — Requires Separate Approval)

| Gate | Objective | Allowed Operations | Abort / Rollback Criteria |
|---|---|---|---|
| **Gate A (Passive Capture)** | Capture official driver/web-tool USB traffic with USBPcap | Strictly passive OS packet capture | None (zero custom traffic) |
| **Gate B (Stage 1 Activation + Read-Only Queries)** | Confirm Windows 33B activation on `0x36B0`, read `0x1919` `HidP_GetCaps`, query `0x12`, `0x14`, `0x1C` | `0xE2`, `0xE0` on `0x36B0`; `0x10`, `0x12`, `0x14`, `0x1C`, `0x11` on `0x1919`. **Zero `0x15`/`0x18`/`0x19` writes.** | Any unexpected timeout, `0x0F` error, or keyboard disconnect → halt and log full trace |
| **Gate C (Single Verified Static Asset Upload)** | Validate 1 single static QGIF upload after QGIF legal/technical provenance is resolved | One manual upload (`<64 KB`, 1 flash block) with explicit user click & confirmation | Screen stuck on `"Downloading"` or visual corruption → execute recovery procedure below |
| **Gate D (Wear-Guarded Sync Evaluation)** | Evaluate real upload latency, visual disruption, and endurance budget before enabling any automatic sync | Track-change-only with hard cooldown & persistent daily ledger | Abort if flash erase latency/disruption or wear profile is unacceptable |

## 8. Failure Recovery Considerations

- **Stuck on `"Downloading"` screen:** Observed in upstream when a transfer aborts before `0x1A` + `0x11`. Recovery order:
  1. Attempt protocol-level exit (`0xAA 0x1A` followed by `0xAA 0x11`) with a short timeout (1–2 s).
  2. Physically unplug USB cable, wait 5 seconds, and replug (always restores normal keyboard + screen firmware because firmware itself is never touched).
- **Interrupted `AP_WRITE_FUNC` / `AP_FLASH_ERASE`:** Could leave a custom GIF slot blank or corrupted, **not** brick keyboard typing/firmware (keyboard firmware lives in MCU flash separate from external SPI asset flash). Re-uploading a valid slot via the official web tool restores custom media.
- **Concurrent access conflict:** Official Epomaker software or an open `image.rdmctmzt.com` browser tab holding an exclusive handle can interfere with transfers. Our transfer lock + clear diagnostics warn the user before any future transfer attempt.
