"""System tray icon and menu controller for RT82 Companion."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def build_app_icon() -> QIcon:
    """Render a crisp vector application icon (dark squircle + mini LCD emerald bar)."""
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Outer matte dark rounded square
    painter.setPen(QColor("#2C3548"))
    painter.setBrush(QColor("#10141C"))
    painter.drawRoundedRect(3, 3, size - 6, size - 6, 14, 14)

    # Mini LCD screen cutout
    painter.setPen(QColor("#242D40"))
    painter.setBrush(QColor("#06080B"))
    painter.drawRoundedRect(11, 14, 42, 26, 6, 6)

    # Stylized audio / progress accent bars inside LCD
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1ED760"))
    painter.drawRoundedRect(17, 21, 9, 12, 2, 2)
    painter.setBrush(QColor("#E2E8F0"))
    painter.drawRoundedRect(30, 22, 17, 3, 1, 1)
    painter.setBrush(QColor("#7C88A0"))
    painter.drawRoundedRect(30, 28, 12, 3, 1, 1)

    # Bottom accent progress indicator
    painter.setBrush(QColor("#1ED760"))
    painter.drawRoundedRect(14, 46, 26, 4, 2, 2)
    painter.setBrush(QColor("#263044"))
    painter.drawRoundedRect(42, 46, 8, 4, 2, 2)

    painter.end()
    return QIcon(pix)


class SystemTrayController(QObject):
    """Wraps QSystemTrayIcon with graceful fallback when system tray is unavailable."""

    def __init__(
        self,
        *,
        on_show: Callable[[], None],
        on_toggle_demo: Callable[[], None],
        on_quit: Callable[[], None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_show = on_show
        self._tray: QSystemTrayIcon | None = None
        self._menu: QMenu | None = None
        self._icon = build_app_icon()

        if QSystemTrayIcon.isSystemTrayAvailable():
            tray = QSystemTrayIcon(self._icon, self)
            tray.setToolTip("RT82 Companion — Read-Only Preview Mode")
            menu = QMenu()

            act_show = QAction("Open RT82 Companion", menu)
            act_show.triggered.connect(on_show)
            menu.addAction(act_show)

            act_demo = QAction("Toggle Demo Preview", menu)
            act_demo.triggered.connect(on_toggle_demo)
            menu.addAction(act_demo)

            menu.addSeparator()

            act_quit = QAction("Quit", menu)
            act_quit.triggered.connect(on_quit)
            menu.addAction(act_quit)

            tray.setContextMenu(menu)
            tray.activated.connect(self._handle_activated)
            tray.show()
            self._tray = tray
            self._menu = menu

    @property
    def icon(self) -> QIcon:
        return self._icon

    @property
    def is_visible(self) -> bool:
        return self._tray is not None and self._tray.isVisible()

    def _handle_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._on_show()

    def hide(self) -> None:
        if self._tray is not None:
            self._tray.hide()
