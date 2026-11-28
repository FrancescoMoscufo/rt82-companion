"""Optional Windows HKCU Run startup helper (opt-in, disabled by default)."""

from __future__ import annotations

import sys
from typing import Protocol

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "RT82Companion"


class StartupRegistryBackend(Protocol):
    """Testable abstraction over HKCU Run registry reads and writes."""

    def get_value(self, name: str) -> str | None: ...
    def set_value(self, name: str, command: str) -> None: ...
    def delete_value(self, name: str) -> None: ...


class _WinRegBackend:
    def get_value(self, name: str) -> str | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, name)
                return str(val)
        except FileNotFoundError:
            return None

    def set_value(self, name: str, command: str) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)

    def delete_value(self, name: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            return


class WindowsStartupManager:
    """Manages optional launch-at-Windows-startup via HKCU Run."""

    def __init__(self, backend: StartupRegistryBackend | None = None) -> None:
        self._backend = (
            backend
            if backend is not None
            else (_WinRegBackend() if sys.platform == "win32" else None)
        )

    @property
    def is_supported(self) -> bool:
        return self._backend is not None

    def is_enabled(self) -> bool:
        if self._backend is None:
            return False
        try:
            return bool(self._backend.get_value(APP_VALUE_NAME))
        except OSError:
            return False

    def set_enabled(self, enabled: bool, *, command: str | None = None) -> bool:
        """Enable or disable HKCU startup entry; returns resulting state."""
        if self._backend is None:
            return False
        try:
            if enabled:
                cmd = command or f'"{sys.executable}" -m rt82_companion'
                self._backend.set_value(APP_VALUE_NAME, cmd)
                return True
            self._backend.delete_value(APP_VALUE_NAME)
            return False
        except OSError:
            return self.is_enabled()
