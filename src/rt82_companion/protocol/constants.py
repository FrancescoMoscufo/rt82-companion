"""Verified and observed RT82 USB/HID and display protocol constants.

See docs/protocol.md for the epistemic classification of each constant.
"""

from __future__ import annotations

# Native display geometry (Verified)
DISPLAY_WIDTH = 240
DISPLAY_HEIGHT = 135

# Block-aligned dimensions for QGIF encoding (Observed; height rounded to multiple of 4)
QGIF_ALIGNED_WIDTH = 240
QGIF_ALIGNED_HEIGHT = 136

# Primary keyboard composite device (Verified locally via read-only Windows HID enumeration)
RT82_KBD_VID = 0x36B0
RT82_KBD_PID = 0x30A3
RT82_KBD_USAGE_PAGE = 0xFF60
RT82_KBD_USAGE = 0x0061
RT82_KBD_RAW_INTERFACE = 1
RT82_KBD_RAW_REPORT_BYTES = 33  # 1-byte Report ID (0x00) + 32-byte payload (Verified on Windows)
RT82_KBD_PAYLOAD_BYTES = 32

# Secondary LCD device after activation (Observed; absent while idle)
RT82_LCD_VID = 0x1919
RT82_LCD_PID = 0x1919
RT82_LCD_USAGE_PAGE = 0x00FF
RT82_LCD_USAGE = 0x0001
RT82_LCD_INTERFACE = 1
RT82_LCD_REPORT_BYTES = 65  # 1-byte Report ID (0x00) + 64-byte payload (Hypothesized for Windows)
RT82_LCD_PAYLOAD_BYTES = 64
RT82_LCD_DATA_CHUNK_BYTES = 56  # 64-byte payload minus 8-byte header

# Framing bytes (Observed)
REPORT_ID_DEFAULT = 0x00
MAGIC_BYTE = 0xAA
RESPONSE_ERROR_CODE = 0x0F
DEFAULT_SCREEN_PARAM = 0x38
FLASH_ERASE_BLOCK_BYTES = 65536

# Observed command opcodes (documented in docs/protocol.md; NOT sent to hardware in Milestone 1)
CMD_START_COMM = 0x10
CMD_EXIT_DOWNLOAD = 0x11
CMD_GET_SCREEN_SIZE = 0x12
CMD_READ_PARTITION_DIR = 0x14
CMD_WRITE_PARTITION_DIR = 0x15
CMD_COMMIT_PARTITION_DIR = 0x16
CMD_SYNC_TIME = 0x17
CMD_FLASH_ERASE = 0x18
CMD_FLASH_WRITE = 0x19
CMD_END_DOWNLOAD = 0x1A
CMD_START_DOWNLOAD = 0x1B
CMD_CONNECT_STATUS = 0x1C
CMD_OPEN_SCREEN_MODE = 0xE0
CMD_GET_SCREEN_MODE = 0xE2
CMD_DOWNLOAD_MODE = 0xE3

QGIF_MAGIC = b"QGIF"
