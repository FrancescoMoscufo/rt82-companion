# Licensing, Provenance, and Legal Boundaries

## Project License

All independently authored source code, documentation, UI design, and tests in **RT82 Companion** (`FrancescoMoscufo/rt82-companion`) are licensed under the **MIT License** (see [`LICENSE`](../LICENSE)).

## Strict Code Separation Policy

To avoid copyright contamination and license incompatibilities, this repository strictly enforces the following rules:

1. **No GPL-3.0 upstream code:** We do **not** copy, translate, vendor, or redistribute any source code from `guysoft/rt82display` (licensed under GNU GPL v3.0 or later).
2. **No proprietary binaries or derived artifacts:** We do **not** vendor or redistribute `qgif.wasm`, `qgif_generated.c`, `qgif.js`, WebHID client JavaScript from `image.rdmctmzt.com`, or official Epomaker software binaries or visual assets.
3. **No formal clean-room claim:** Because protocol facts were studied directly from public repositories, live local USB/HID metadata, and public web client behavior without an auditable two-team Chinese wall, this project does **not** claim a formal clean-room legal status. All code in this repository is independently authored around interoperability facts and documented wire specifications.
4. **Deferred production QGIF encoder:** Production QGIF encoding is **intentionally deferred** out of Milestone 1 until both the legal provenance and exact binary specification of QGIF compression can be independently reviewed and verified. Milestone 1 includes only QGIF header validation/parsing utilities and an abstract encoder interface.

## Research Sources & Attribution

| Source | License / Status | How Used |
|---|---|---|
| [`guysoft/rt82display`](https://github.com/guysoft/rt82display) (Guy Sheffer) | GNU GPL-3.0-or-later | Passive protocol reference for VID/PID pairs, two-stage activation concepts, and known Linux/macOS quirks. **Zero source files copied or translated.** |
| `https://image.rdmctmzt.com/` | Proprietary / All rights reserved (ODM: Shaodong Tongchi Technology / RDMCTMZT) | Passive inspection of wire-level command identifiers, device profile structure, and flash erase semantics for interoperability documentation only. **Zero scripts, assets, or WASM binaries copied or redistributed.** |
| Local physical Epomaker RT82 (`VID=0x36B0, PID=0x30A3, REV=0x0007`) | Hardware owned by project author | Strictly read-only Windows PnP and Win32 `HidP_GetCaps` descriptor enumeration. |

## Third-Party Runtime & Development Dependencies

| Package | License | Role | Distribution Notes |
|---|---|---|---|
| **PySide6** (Qt for Python) | LGPL-3.0-only (commercial option) | Desktop GUI & system tray | Dynamically linked; MIT application code is compatible with LGPLv3 provided users can replace Qt libraries in future binary distributions (e.g., PyInstaller one-dir layout or LGPL notice). |
| **Pillow** | MIT-CMU (Historical Permission Notice & Disclaimer) | 240×135 virtual display rendering | Permissive. |
| **hidapi** (Python bindings + C library) | BSD-3-Clause / GPL-3.0 / HIDAPI original license (tri-licensed; `cython-hidapi` ships BSD/GPL/original) | Read-only USB HID enumeration | Verify selected license terms (`LICENSE-bsd.txt` / `LICENSE-orig.txt`) before binary packaging. |
| **Pydantic** (`pydantic`, `pydantic-core`) | MIT | Configuration & state validation | Permissive. |
| **psutil** | BSD-3-Clause | Future system metrics & diagnostics | Permissive. |
| **pywinrt** (`winrt-runtime`, `winrt-Windows.*`) | MIT | Windows GSMTC media session API | Permissive; Windows-only conditional dependency. |
| **pytest** / **pytest-qt** | MIT | Automated test suite | Dev dependency only. |
| **Ruff** | MIT | Linting and formatting | Dev dependency only. |

## Open Licensing Uncertainties

1. **QGIF Encoder Provenance:** Upstream `rt82display` compiles `qgif_generated.c` translated via `wasm2c` from the manufacturer's proprietary `qgif.wasm`. Redistributing or linking that artifact in an MIT project carries clear copyright and provenance risk. A future QGIF encoder must either be independently designed from verified public format documentation or delegated to an explicitly user-installed external tool with clear user consent.
2. **Future Binary Packaging (PyInstaller):** When distributing standalone Windows builds, LGPLv3 compliance for PySide6/Qt6 requires preserving license texts and allowing library relinking (typically via non-single-file or documented Qt library replacement) rather than statically obscuring LGPL components.
3. **Epomaker / Spotify Trademarks:** "Epomaker", "RT82", and "Spotify" are trademarks of their respective owners. RT82 Companion is an independent, unofficial open-source project not affiliated with or endorsed by Epomaker, RDMCTMZT, or Spotify.
