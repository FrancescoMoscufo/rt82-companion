"""Desktop GUI package for RT82 Companion."""

from .main_window import MainWindow
from .preview_widget import VirtualDisplayBezel
from .startup_windows import WindowsStartupManager
from .tray import SystemTrayController, build_app_icon

__all__ = [
    "MainWindow",
    "SystemTrayController",
    "VirtualDisplayBezel",
    "WindowsStartupManager",
    "build_app_icon",
]
