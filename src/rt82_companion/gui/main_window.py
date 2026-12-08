"""Main PySide6 desktop window for RT82 Companion.

Provides five focused views:
  1. Overview Dashboard (large live 240x135 virtual display, quick layout
     selector, Spotify session status card, and device/safety summary).
  2. Widget Library (active Spotify Now Playing + future roadmap ecosystem).
  3. Appearance Studio (live preview + theme cards + layout & display toggles).
  4. Device & Safety (read-only HID interface diagnostics + persistent write
     ledger + mock transport activity).
  5. Settings (preview FPS, hardware policy guardrails, tray, Windows startup).
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from rt82_companion import __version__
from rt82_companion.core import (
    AppConfig,
    ConfigStore,
    HardwareTransferScheduler,
    PersistentWriteLedger,
    SpotifyLayoutId,
    TransferTrigger,
)
from rt82_companion.device import (
    ConnectionState,
    DiscoverySnapshot,
    MockDisplayTransport,
    ReadOnlyHIDDiscovery,
)
from rt82_companion.integrations.media_base import (
    MediaSessionProvider,
    MediaSessionSnapshot,
    PlaybackStatus,
)
from rt82_companion.integrations.spotify import MockMediaProvider, WindowsGSMTCProvider
from rt82_companion.protocol.rgb565 import image_to_rgb565
from rt82_companion.rendering import (
    format_mmss,
    get_theme,
    list_themes,
    pil_to_qimage,
)
from rt82_companion.rendering.canvas import decode_artwork, prepare_artwork
from rt82_companion.widgets import (
    SPOTIFY_LAYOUTS,
    WidgetContext,
    create_default_widget_registry,
)

from .preview_widget import VirtualDisplayBezel
from .startup_windows import WindowsStartupManager
from .styles import APP_STYLESHEET
from .tray import SystemTrayController


class _MediaBridge(QObject):
    """Thread-safe signal bridge from background GSMTC asyncio thread to Qt UI."""

    snapshot_received = Signal(object)


class MainWindow(QMainWindow):
    """Primary desktop window for RT82 Companion."""

    def __init__(
        self,
        *,
        config_store: ConfigStore | None = None,
        ledger: PersistentWriteLedger | None = None,
        discovery: ReadOnlyHIDDiscovery | None = None,
        media_provider: MediaSessionProvider | None = None,
        mock_transport: MockDisplayTransport | None = None,
        startup_manager: WindowsStartupManager | None = None,
        enable_tray: bool = True,
        start_demo: bool = False,
    ) -> None:
        super().__init__()
        self.setWindowTitle("RT82 Companion")
        self.resize(1180, 860)
        self.setMinimumSize(980, 700)
        self.setStyleSheet(APP_STYLESHEET)

        self._config_store = config_store or ConfigStore()
        self._config: AppConfig = self._config_store.load()
        if start_demo:
            self._config.gui.demo_mode_enabled = True

        self._ledger = ledger or PersistentWriteLedger()
        self._discovery = discovery or ReadOnlyHIDDiscovery()
        self._mock_transport = mock_transport or MockDisplayTransport()
        self._startup_manager = startup_manager or WindowsStartupManager()
        self._registry = create_default_widget_registry()

        self._scheduler = HardwareTransferScheduler(
            safety=self._config.hardware_safety,
            policy=self._config.update_policy,
            ledger=self._ledger,
        )

        self._live_provider: MediaSessionProvider = media_provider or WindowsGSMTCProvider(
            prefer_spotify=self._config.prefer_spotify_session,
            allow_fallback=self._config.allow_other_media_fallback,
        )
        self._demo_provider = MockMediaProvider()
        self._live_snapshot = MediaSessionSnapshot(provider_status="idle")
        self._demo_snapshot = self._demo_provider.next_demo_track()
        self._latest_discovery: DiscoverySnapshot | None = None
        self._last_rendered_rgb565: bytes = b""
        self._last_track_key: str = ""
        self._force_quit = False

        self._media_bridge = _MediaBridge(self)
        self._media_bridge.snapshot_received.connect(self._on_live_snapshot)

        # Navigation state
        self._nav_buttons: list[QPushButton] = []
        self._layout_buttons: dict[str, QPushButton] = {}
        self._appearance_layout_buttons: dict[str, QPushButton] = {}
        self._theme_buttons: dict[str, QPushButton] = {}

        self._build_ui()

        self._tray: SystemTrayController | None = None
        if enable_tray:
            self._tray = SystemTrayController(
                on_show=self._restore_from_tray,
                on_toggle_demo=self._toggle_demo_mode,
                on_quit=self._quit_application,
                parent=self,
            )
            self.setWindowIcon(self._tray.icon)

        # Start live media listener (background daemon thread)
        self._live_provider.start(self._media_bridge.snapshot_received.emit)

        # Decoupled GUI preview refresh timer (never writes to physical hardware)
        self._preview_timer = QTimer(self)
        self._preview_timer.timeout.connect(self._render_preview_frame)
        self._apply_preview_timer_interval()
        self._preview_timer.start()

        # Strictly read-only HID discovery timer
        self._discovery_timer = QTimer(self)
        self._discovery_timer.timeout.connect(self._run_readonly_discovery)
        self._discovery_timer.start(
            int(self._config.hardware_safety.read_only_discovery_interval_s * 1000)
        )

        # Initial render & read-only scan
        self._sync_ui_from_config()
        self._run_readonly_discovery()
        self._render_preview_frame()
        self._refresh_safety_and_ledger_ui()

    @property
    def config(self) -> AppConfig:
        return self._config

    @property
    def scheduler(self) -> HardwareTransferScheduler:
        return self._scheduler

    @property
    def mock_transport(self) -> MockDisplayTransport:
        return self._mock_transport

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("RootCanvas")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_sidebar())

        self._pages = QStackedWidget()
        self._pages.addWidget(self._wrap_scroll(self._build_overview_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_widgets_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_appearance_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_device_safety_page()))
        self._pages.addWidget(self._wrap_scroll(self._build_settings_page()))
        outer.addWidget(self._pages, stretch=1)

        self._select_page(0)

    @staticmethod
    def _wrap_scroll(widget: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        return scroll

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(226)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 18)
        layout.setSpacing(6)

        brand = QLabel("RT82 Companion")
        brand.setObjectName("BrandTitle")
        layout.addWidget(brand)

        sub = QLabel(f"v{__version__} · Virtual Display Studio")
        sub.setObjectName("BrandSubtitle")
        layout.addWidget(sub)
        layout.addSpacing(18)

        nav_items = [
            "Overview",
            "Widget Library",
            "Appearance",
            "Device && Safety",
            "Settings",
        ]
        for idx, title in enumerate(nav_items):
            btn = QPushButton(title)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self._select_page(i))
            self._nav_buttons.append(btn)
            layout.addWidget(btn)

        layout.addStretch(1)

        # Live sidebar status pills
        status_card = QFrame()
        status_card.setObjectName("Card")
        sc_layout = QVBoxLayout(status_card)
        sc_layout.setContentsMargins(12, 12, 12, 12)
        sc_layout.setSpacing(8)

        self._sidebar_device_badge = QLabel("Scanning RT82…")
        self._sidebar_device_badge.setObjectName("BadgeNeutral")
        self._sidebar_device_badge.setWordWrap(True)
        sc_layout.addWidget(self._sidebar_device_badge)

        self._sidebar_safety_badge = QLabel("Read-Only · Writes Off")
        self._sidebar_safety_badge.setObjectName("BadgeAmber")
        sc_layout.addWidget(self._sidebar_safety_badge)

        layout.addWidget(status_card)
        return sidebar

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(14)

        # Page Header
        hdr = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel("Overview")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Real-time 240 × 135 virtual LCD preview with live Windows Spotify session sync."
        )
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        hdr.addLayout(title_box)
        hdr.addStretch(1)

        self._overview_safety_pill = QLabel("Milestone 1 · Read-Only Mode")
        self._overview_safety_pill.setObjectName("BadgeAmber")
        hdr.addWidget(self._overview_safety_pill, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(hdr)

        # Hero Virtual Display Card
        hero = QFrame()
        hero.setObjectName("Card")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(20, 20, 20, 18)
        hero_layout.setSpacing(14)

        self._overview_bezel = VirtualDisplayBezel(scale=self._config.gui.preview_scale)
        hero_layout.addWidget(self._overview_bezel, alignment=Qt.AlignmentFlag.AlignCenter)

        # Quick controls row under bezel
        controls = QHBoxLayout()
        controls.setSpacing(8)
        for layout_id, label in SPOTIFY_LAYOUTS:
            btn = QPushButton(label)
            btn.setObjectName("SegmentButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _checked=False, lid=layout_id: self._set_spotify_layout(lid)  # type: ignore[arg-type]
            )
            self._layout_buttons[layout_id] = btn
            controls.addWidget(btn)

        controls.addStretch(1)

        self._demo_toggle_btn = QPushButton("Demo Preview")
        self._demo_toggle_btn.setObjectName("SegmentButton")
        self._demo_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._demo_toggle_btn.clicked.connect(self._toggle_demo_mode)
        controls.addWidget(self._demo_toggle_btn)

        self._next_demo_btn = QPushButton("Next Demo Track")
        self._next_demo_btn.setObjectName("SecondaryButton")
        self._next_demo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_demo_btn.clicked.connect(self._advance_demo_track)
        controls.addWidget(self._next_demo_btn)

        self._mock_sync_btn = QPushButton("Test Scheduler Gate")
        self._mock_sync_btn.setObjectName("SecondaryButton")
        self._mock_sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mock_sync_btn.clicked.connect(self._trigger_mock_scheduler_attempt)
        controls.addWidget(self._mock_sync_btn)

        hero_layout.addLayout(controls)
        layout.addWidget(hero)

        # Bottom two-column status grid
        grid = QGridLayout()
        grid.setSpacing(16)

        # Spotify Session Card
        spotify_card = QFrame()
        spotify_card.setObjectName("Card")
        sp_outer = QVBoxLayout(spotify_card)
        sp_outer.setContentsMargins(18, 16, 18, 16)
        sp_outer.setSpacing(12)

        sp_hdr = QHBoxLayout()
        sp_title = QLabel("Spotify Integration")
        sp_title.setObjectName("CardTitle")
        self._spotify_status_badge = QLabel("Idle")
        self._spotify_status_badge.setObjectName("BadgeNeutral")
        sp_hdr.addWidget(sp_title)
        sp_hdr.addStretch(1)
        sp_hdr.addWidget(self._spotify_status_badge)
        sp_outer.addLayout(sp_hdr)

        sp_body = QHBoxLayout()
        sp_body.setSpacing(14)
        self._overview_art_thumb = QLabel()
        self._overview_art_thumb.setFixedSize(64, 64)
        self._overview_art_thumb.setStyleSheet(
            "background-color: #1A202E; border-radius: 8px; border: 1px solid #283146;"
        )
        sp_body.addWidget(self._overview_art_thumb)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(3)
        self._overview_track_lbl = QLabel("No active track")
        self._overview_track_lbl.setStyleSheet("font-size: 14px; font-weight: 600; color: #F8FAFC;")
        self._overview_artist_lbl = QLabel("Waiting for Windows GSMTC media session…")
        self._overview_artist_lbl.setObjectName("MutedText")
        self._overview_source_lbl = QLabel("Source: Windows GSMTC (No credentials required)")
        self._overview_source_lbl.setObjectName("MutedText")
        self._overview_timeline_lbl = QLabel("0:00 / 0:00")
        self._overview_timeline_lbl.setObjectName("MonoText")
        meta_col.addWidget(self._overview_track_lbl)
        meta_col.addWidget(self._overview_artist_lbl)
        meta_col.addWidget(self._overview_source_lbl)
        meta_col.addWidget(self._overview_timeline_lbl)
        sp_body.addLayout(meta_col, stretch=1)
        sp_outer.addLayout(sp_body)

        grid.addWidget(spotify_card, 0, 0)

        # Device & Hardware Safety Summary Card
        dev_card = QFrame()
        dev_card.setObjectName("Card")
        dev_outer = QVBoxLayout(dev_card)
        dev_outer.setContentsMargins(18, 16, 18, 16)
        dev_outer.setSpacing(8)

        dev_hdr = QHBoxLayout()
        dev_title = QLabel("Device & Hardware Safety")
        dev_title.setObjectName("CardTitle")
        self._overview_device_badge = QLabel("Scanning…")
        self._overview_device_badge.setObjectName("BadgeNeutral")
        dev_hdr.addWidget(dev_title)
        dev_hdr.addStretch(1)
        dev_hdr.addWidget(self._overview_device_badge)
        dev_outer.addLayout(dev_hdr)

        self._overview_device_detail = QLabel("Enumerating local USB/HID descriptors (read-only)…")
        self._overview_device_detail.setObjectName("MutedText")
        self._overview_device_detail.setWordWrap(True)
        dev_outer.addWidget(self._overview_device_detail)

        self._overview_safety_detail = QLabel(
            "Physical USB writes: DISABLED (0 executed) · Fail-closed scheduler active"
        )
        self._overview_safety_detail.setObjectName("MonoText")
        self._overview_safety_detail.setWordWrap(True)
        dev_outer.addWidget(self._overview_safety_detail)

        self._overview_last_gate_lbl = QLabel("Last scheduler check: none")
        self._overview_last_gate_lbl.setObjectName("MutedText")
        self._overview_last_gate_lbl.setWordWrap(True)
        dev_outer.addWidget(self._overview_last_gate_lbl)
        dev_outer.addStretch(1)

        grid.addWidget(dev_card, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        layout.addStretch(1)
        return page

    def _build_widgets_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Widget Library")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Select an active 240 × 135 widget. Architecture is prepared for future system "
            "and streaming integrations."
        )
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        grid = QGridLayout()
        grid.setSpacing(14)

        for idx, meta in enumerate(self._registry.list_catalog()):
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 16, 16, 16)
            cl.setSpacing(8)

            top = QHBoxLayout()
            name_lbl = QLabel(meta.display_name)
            name_lbl.setObjectName("CardTitle")
            badge = QLabel("Active" if meta.available else "Planned")
            badge.setObjectName("BadgeGreen" if meta.available else "BadgeNeutral")
            top.addWidget(name_lbl)
            top.addStretch(1)
            top.addWidget(badge)
            cl.addLayout(top)

            cat_lbl = QLabel(f"Category: {meta.category}")
            cat_lbl.setObjectName("MutedText")
            cl.addWidget(cat_lbl)

            desc_lbl = QLabel(meta.description)
            desc_lbl.setObjectName("MutedText")
            desc_lbl.setWordWrap(True)
            cl.addWidget(desc_lbl)

            if meta.available and meta.supported_layouts:
                row = QHBoxLayout()
                row.setSpacing(6)
                for lid, llabel in meta.supported_layouts:
                    b = QPushButton(llabel)
                    b.setObjectName("SecondaryButton")
                    b.setCursor(Qt.CursorShape.PointingHandCursor)
                    b.clicked.connect(
                        lambda _c=False, chosen=lid: self._activate_spotify_layout_and_view(chosen)  # type: ignore[arg-type]
                    )
                    row.addWidget(b)
                cl.addLayout(row)

            cl.addStretch(1)
            grid.addWidget(card, idx // 2, idx % 2)

        layout.addLayout(grid)
        layout.addStretch(1)
        return page

    def _build_appearance_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Appearance & Themes")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Customize layouts, color palettes, and typography options live.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Live compact preview card
        prev_card = QFrame()
        prev_card.setObjectName("Card")
        pl = QVBoxLayout(prev_card)
        pl.setContentsMargins(16, 16, 16, 16)
        self._appearance_bezel = VirtualDisplayBezel(scale=2, compact=True)
        pl.addWidget(self._appearance_bezel, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(prev_card)

        # Layout picker card
        lay_card = QFrame()
        lay_card.setObjectName("Card")
        ll = QVBoxLayout(lay_card)
        ll.setContentsMargins(18, 16, 18, 16)
        ll.setSpacing(10)
        lay_hdr = QLabel("Spotify Widget Layout")
        lay_hdr.setObjectName("CardTitle")
        ll.addWidget(lay_hdr)

        lrow = QHBoxLayout()
        lrow.setSpacing(10)
        for lid, llabel in SPOTIFY_LAYOUTS:
            btn = QPushButton(llabel)
            btn.setObjectName("SegmentButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _c=False, chosen=lid: self._set_spotify_layout(chosen)  # type: ignore[arg-type]
            )
            self._appearance_layout_buttons[lid] = btn
            lrow.addWidget(btn)
        lrow.addStretch(1)
        ll.addLayout(lrow)

        # Display toggles
        self._chk_dominant = QCheckBox("Extract accent color from album artwork")
        self._chk_dominant.toggled.connect(self._on_appearance_toggle)
        self._chk_progress = QCheckBox("Show playback progress bar")
        self._chk_progress.toggled.connect(self._on_appearance_toggle)
        self._chk_album = QCheckBox("Show album subtitle (Classic layout)")
        self._chk_album.toggled.connect(self._on_appearance_toggle)
        ll.addWidget(self._chk_dominant)
        ll.addWidget(self._chk_progress)
        ll.addWidget(self._chk_album)
        layout.addWidget(lay_card)

        # Theme selection grid
        theme_card = QFrame()
        theme_card.setObjectName("Card")
        tl = QVBoxLayout(theme_card)
        tl.setContentsMargins(18, 16, 18, 16)
        tl.setSpacing(12)
        th_hdr = QLabel("Color Themes")
        th_hdr.setObjectName("CardTitle")
        tl.addWidget(th_hdr)

        tgrid = QGridLayout()
        tgrid.setSpacing(10)
        for idx, theme in enumerate(list_themes()):
            btn = QPushButton(f"●  {theme.display_name}\n{theme.description}")
            btn.setObjectName("ThemeCardButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, tid=theme.theme_id: self._set_theme(tid))
            self._theme_buttons[theme.theme_id] = btn
            tgrid.addWidget(btn, idx // 2, idx % 2)
        tl.addLayout(tgrid)
        layout.addWidget(theme_card)

        layout.addStretch(1)
        return page

    def _build_device_safety_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(16)

        title = QLabel("Device & Hardware Safety")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Strictly read-only USB/HID discovery and fail-closed hardware write accounting."
        )
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Safety Banner
        banner = QFrame()
        banner.setObjectName("SafetyBanner")
        bl = QVBoxLayout(banner)
        bl.setContentsMargins(16, 14, 16, 14)
        bl.setSpacing(4)
        b_title = QLabel("Milestone 1 Hardware Safety Boundary — Read-Only Discovery Active")
        b_title.setStyleSheet("color: #FCD34D; font-weight: 700; font-size: 13px;")
        b_desc = QLabel(
            "Physical HID writes, Stage 1/2 activation, Download Mode, and SPI flash operations "
            "are strictly disabled. All scheduler checks run fail-closed against the local "
            "MockDisplayTransport. No flash write frequency is assumed safe until verified."
        )
        b_desc.setObjectName("MutedText")
        b_desc.setWordWrap(True)
        bl.addWidget(b_title)
        bl.addWidget(b_desc)
        layout.addWidget(banner)

        # Connected HID interfaces card
        diag_card = QFrame()
        diag_card.setObjectName("Card")
        dl = QVBoxLayout(diag_card)
        dl.setContentsMargins(18, 16, 18, 16)
        dl.setSpacing(10)

        dhdr = QHBoxLayout()
        dl_title = QLabel("Detected RT82 USB/HID Interfaces (Read-Only)")
        dl_title.setObjectName("CardTitle")
        rescan_btn = QPushButton("Rescan Read-Only")
        rescan_btn.setObjectName("SecondaryButton")
        rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rescan_btn.clicked.connect(self._run_readonly_discovery)
        dhdr.addWidget(dl_title)
        dhdr.addStretch(1)
        dhdr.addWidget(rescan_btn)
        dl.addLayout(dhdr)

        self._hid_table = QTableWidget(0, 6)
        self._hid_table.setHorizontalHeaderLabels(
            ["VID:PID", "Interface", "Role", "Usage Page:Usage", "Reports (IN/OUT)", "Serial"]
        )
        self._hid_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._hid_table.verticalHeader().setVisible(False)
        self._hid_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._hid_table.setMinimumHeight(220)
        dl.addWidget(self._hid_table)
        layout.addWidget(diag_card)

        # Write ledger card
        ledger_card = QFrame()
        ledger_card.setObjectName("Card")
        ll = QVBoxLayout(ledger_card)
        ll.setContentsMargins(18, 16, 18, 16)
        ll.setSpacing(10)

        lhdr = QHBoxLayout()
        ll_title = QLabel("Persistent Hardware Write Accounting Ledger")
        ll_title.setObjectName("CardTitle")
        self._ledger_health_badge = QLabel("Ledger Healthy")
        self._ledger_health_badge.setObjectName("BadgeGreen")
        lhdr.addWidget(ll_title)
        lhdr.addStretch(1)
        lhdr.addWidget(self._ledger_health_badge)
        ll.addLayout(lhdr)

        self._ledger_stats_lbl = QLabel("")
        self._ledger_stats_lbl.setObjectName("MonoText")
        ll.addWidget(self._ledger_stats_lbl)

        self._ledger_table = QTableWidget(0, 4)
        self._ledger_table.setHorizontalHeaderLabels(["UTC Time", "Trigger", "Outcome", "Detail"])
        self._ledger_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._ledger_table.verticalHeader().setVisible(False)
        self._ledger_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._ledger_table.setMinimumHeight(160)
        ll.addWidget(self._ledger_table)
        layout.addWidget(ledger_card)

        layout.addStretch(1)
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 28)
        layout.setSpacing(16)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Configure preview cadence, media session policy, and app behavior.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Preview & Media settings card
        card1 = QFrame()
        card1.setObjectName("Card")
        c1 = QGridLayout(card1)
        c1.setContentsMargins(18, 16, 18, 16)
        c1.setSpacing(12)

        c1_hdr = QLabel("Preview & Media Session")
        c1_hdr.setObjectName("CardTitle")
        c1.addWidget(c1_hdr, 0, 0, 1, 2)

        c1.addWidget(QLabel("Virtual Preview Refresh (FPS):"), 1, 0)
        self._spin_fps = QSpinBox()
        self._spin_fps.setRange(1, 30)
        self._spin_fps.valueChanged.connect(self._on_settings_changed)
        c1.addWidget(self._spin_fps, 1, 1)

        c1.addWidget(QLabel("Overview Preview Scale:"), 2, 0)
        self._combo_scale = QComboBox()
        self._combo_scale.addItem("2× (480 × 270)", 2)
        self._combo_scale.addItem("3× (720 × 405)", 3)
        self._combo_scale.currentIndexChanged.connect(self._on_settings_changed)
        c1.addWidget(self._combo_scale, 2, 1)

        self._chk_prefer_spotify = QCheckBox("Prioritize Spotify over browser or other players")
        self._chk_prefer_spotify.toggled.connect(self._on_settings_changed)
        c1.addWidget(self._chk_prefer_spotify, 3, 0, 1, 2)

        self._chk_fallback_media = QCheckBox(
            "Show other Windows media sessions when Spotify is closed"
        )
        self._chk_fallback_media.toggled.connect(self._on_settings_changed)
        c1.addWidget(self._chk_fallback_media, 4, 0, 1, 2)
        layout.addWidget(card1)

        # Hardware Scheduler Policy card
        card2 = QFrame()
        card2.setObjectName("Card")
        c2 = QGridLayout(card2)
        c2.setContentsMargins(18, 16, 18, 16)
        c2.setSpacing(12)

        c2_hdr = QLabel("Hardware Transfer Scheduler Guardrails (Mock Only in Milestone 1)")
        c2_hdr.setObjectName("CardTitle")
        c2.addWidget(c2_hdr, 0, 0, 1, 2)

        c2.addWidget(QLabel("Hardware Write Cooldown (seconds):"), 1, 0)
        self._spin_cooldown = QDoubleSpinBox()
        self._spin_cooldown.setRange(5.0, 3600.0)
        self._spin_cooldown.setSingleStep(5.0)
        self._spin_cooldown.valueChanged.connect(self._on_settings_changed)
        c2.addWidget(self._spin_cooldown, 1, 1)

        c2.addWidget(QLabel("Daily Write Budget Cap:"), 2, 0)
        self._spin_budget = QSpinBox()
        self._spin_budget.setRange(0, 500)
        self._spin_budget.valueChanged.connect(self._on_settings_changed)
        c2.addWidget(self._spin_budget, 2, 1)

        c2.addWidget(QLabel("Trigger Policy:"), 3, 0)
        self._combo_trigger = QComboBox()
        self._combo_trigger.addItem("Manual Only (Safest)", "manual_only")
        self._combo_trigger.addItem("Track Change Only (No Progress Ticks)", "track_change_only")
        self._combo_trigger.currentIndexChanged.connect(self._on_settings_changed)
        c2.addWidget(self._combo_trigger, 3, 1)

        c2_note = QLabel(
            "Physical hardware writes remain locked OFF during Milestone 1. No SPI flash write "
            "cadence is considered safe until endurance and erase semantics are verified."
        )
        c2_note.setObjectName("MutedText")
        c2_note.setWordWrap(True)
        c2.addWidget(c2_note, 4, 0, 1, 2)
        layout.addWidget(card2)

        # Desktop integration card
        card3 = QFrame()
        card3.setObjectName("Card")
        c3 = QVBoxLayout(card3)
        c3.setContentsMargins(18, 16, 18, 16)
        c3.setSpacing(10)

        c3_hdr = QLabel("Desktop & System Tray")
        c3_hdr.setObjectName("CardTitle")
        c3.addWidget(c3_hdr)

        self._chk_tray = QCheckBox("Minimize to system tray when closing window")
        self._chk_tray.toggled.connect(self._on_settings_changed)
        c3.addWidget(self._chk_tray)

        self._chk_startup = QCheckBox("Launch RT82 Companion automatically at Windows startup")
        self._chk_startup.setEnabled(self._startup_manager.is_supported)
        self._chk_startup.toggled.connect(self._on_startup_toggled)
        c3.addWidget(self._chk_startup)

        reset_row = QHBoxLayout()
        reset_btn = QPushButton("Reset Settings to Defaults")
        reset_btn.setObjectName("SecondaryButton")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self._reset_defaults)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch(1)
        c3.addLayout(reset_row)
        layout.addWidget(card3)

        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # State Synchronization & Event Handlers
    # ------------------------------------------------------------------

    def _select_page(self, index: int) -> None:
        self._pages.setCurrentIndex(index)
        for idx, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", idx == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _sync_ui_from_config(self) -> None:
        self._updating_controls = True
        try:
            self._chk_dominant.setChecked(self._config.theme.use_dominant_accent)
            self._chk_progress.setChecked(self._config.theme.show_progress_bar)
            self._chk_album.setChecked(self._config.theme.show_album_name)
            self._spin_fps.setValue(self._config.update_policy.preview_fps)
            self._spin_cooldown.setValue(self._config.update_policy.hardware_cooldown_seconds)
            self._spin_budget.setValue(self._config.update_policy.daily_write_budget)
            self._chk_prefer_spotify.setChecked(self._config.prefer_spotify_session)
            self._chk_fallback_media.setChecked(self._config.allow_other_media_fallback)
            self._chk_tray.setChecked(self._config.gui.minimize_to_tray)
            self._chk_startup.setChecked(self._startup_manager.is_enabled())

            scale_idx = 0 if self._config.gui.preview_scale <= 2 else 1
            self._combo_scale.setCurrentIndex(scale_idx)
            self._overview_bezel.set_scale(self._config.gui.preview_scale)

            trig_idx = 0 if self._config.update_policy.hardware_trigger_mode == "manual_only" else 1
            self._combo_trigger.setCurrentIndex(trig_idx)
        finally:
            self._updating_controls = False

        self._refresh_selection_buttons()

    def _refresh_selection_buttons(self) -> None:
        for group in (self._layout_buttons, self._appearance_layout_buttons):
            for lid, btn in group.items():
                btn.setProperty("selected", lid == self._config.spotify_layout)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        for tid, btn in self._theme_buttons.items():
            btn.setProperty("selected", tid == self._config.theme.theme_id)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self._demo_toggle_btn.setProperty("selected", self._config.gui.demo_mode_enabled)
        self._demo_toggle_btn.style().unpolish(self._demo_toggle_btn)
        self._demo_toggle_btn.style().polish(self._demo_toggle_btn)
        self._next_demo_btn.setEnabled(self._config.gui.demo_mode_enabled)

    def _save_config(self) -> None:
        self._config_store.save(self._config)
        self._scheduler.update_configs(
            safety=self._config.hardware_safety,
            policy=self._config.update_policy,
        )

    def _set_spotify_layout(self, layout_id: SpotifyLayoutId) -> None:
        self._config.spotify_layout = layout_id
        self._save_config()
        self._refresh_selection_buttons()
        self._render_preview_frame()

    def _activate_spotify_layout_and_view(self, layout_id: SpotifyLayoutId) -> None:
        self._set_spotify_layout(layout_id)
        self._select_page(0)

    def _set_theme(self, theme_id: str) -> None:
        self._config.theme.theme_id = theme_id
        self._save_config()
        self._refresh_selection_buttons()
        self._render_preview_frame()

    def _on_appearance_toggle(self) -> None:
        if getattr(self, "_updating_controls", False):
            return
        self._config.theme.use_dominant_accent = self._chk_dominant.isChecked()
        self._config.theme.show_progress_bar = self._chk_progress.isChecked()
        self._config.theme.show_album_name = self._chk_album.isChecked()
        self._save_config()
        self._render_preview_frame()

    def _on_settings_changed(self) -> None:
        if getattr(self, "_updating_controls", False):
            return
        self._config.update_policy.preview_fps = self._spin_fps.value()
        self._config.update_policy.hardware_cooldown_seconds = self._spin_cooldown.value()
        self._config.update_policy.daily_write_budget = self._spin_budget.value()
        self._config.update_policy.hardware_trigger_mode = self._combo_trigger.currentData()
        self._config.prefer_spotify_session = self._chk_prefer_spotify.isChecked()
        self._config.allow_other_media_fallback = self._chk_fallback_media.isChecked()
        self._config.gui.minimize_to_tray = self._chk_tray.isChecked()

        scale = int(self._combo_scale.currentData() or 3)
        self._config.gui.preview_scale = scale
        self._overview_bezel.set_scale(scale)

        if isinstance(self._live_provider, WindowsGSMTCProvider):
            self._live_provider.set_selection_policy(
                prefer_spotify=self._config.prefer_spotify_session,
                allow_fallback=self._config.allow_other_media_fallback,
            )

        self._apply_preview_timer_interval()
        self._save_config()
        self._render_preview_frame()

    def _on_startup_toggled(self, checked: bool) -> None:
        if getattr(self, "_updating_controls", False):
            return
        actual = self._startup_manager.set_enabled(checked)
        self._config.gui.launch_at_startup = actual
        self._save_config()

    def _reset_defaults(self) -> None:
        self._config = AppConfig()
        self._save_config()
        self._sync_ui_from_config()
        self._apply_preview_timer_interval()
        self._render_preview_frame()

    def _apply_preview_timer_interval(self) -> None:
        fps = max(1, self._config.update_policy.preview_fps)
        self._preview_timer.setInterval(max(33, int(1000 / fps)))

    def _toggle_demo_mode(self) -> None:
        self._config.gui.demo_mode_enabled = not self._config.gui.demo_mode_enabled
        self._save_config()
        self._refresh_selection_buttons()
        self._render_preview_frame()

    def _advance_demo_track(self) -> None:
        self._demo_snapshot = self._demo_provider.next_demo_track()
        self._render_preview_frame()

    def _active_media_snapshot(self) -> MediaSessionSnapshot:
        if self._config.gui.demo_mode_enabled:
            return self._demo_snapshot
        return self._live_snapshot

    def _on_live_snapshot(self, snapshot: MediaSessionSnapshot) -> None:
        self._live_snapshot = snapshot
        if not self._config.gui.demo_mode_enabled:
            self._render_preview_frame()

    # ------------------------------------------------------------------
    # Rendering & Decoupled Scheduler / Read-Only Discovery
    # ------------------------------------------------------------------

    def _render_preview_frame(self) -> None:
        media = self._active_media_snapshot()
        theme = get_theme(self._config.theme.theme_id)
        widget = self._registry.get(self._config.active_widget_id)
        now_m = time.monotonic()

        ctx = WidgetContext(
            media=media,
            theme=theme,
            layout_id=self._config.spotify_layout,
            use_dominant_accent=self._config.theme.use_dominant_accent,
            show_progress_bar=self._config.theme.show_progress_bar,
            show_album_name=self._config.theme.show_album_name,
            now_monotonic=now_m,
        )
        img = widget.render(ctx)
        self._last_rendered_rgb565 = image_to_rgb565(img)

        mode_tag = "DEMO" if self._config.gui.demo_mode_enabled else "LIVE"
        meta_str = (
            f"{mode_tag} · {self._config.update_policy.preview_fps} FPS · {theme.display_name}"
        )
        self._overview_bezel.set_meta_text(meta_str)
        self._overview_bezel.update_frame(img)
        self._appearance_bezel.set_meta_text(meta_str)
        self._appearance_bezel.update_frame(img)

        # Update Spotify status card
        if media.is_active:
            self._overview_track_lbl.setText(media.title or "Untitled Track")
            artist_line = media.artist or "Unknown Artist"
            if media.album:
                artist_line = f"{artist_line} — {media.album}"
            self._overview_artist_lbl.setText(artist_line)

            src = (
                "Demo Simulator"
                if self._config.gui.demo_mode_enabled
                else (media.source_app_id or "Windows GSMTC")
            )
            self._overview_source_lbl.setText(f"Source: {src}")
            pos = format_mmss(media.interpolated_position(now_m))
            dur = format_mmss(media.duration_seconds) if media.duration_seconds > 0 else "--:--"
            self._overview_timeline_lbl.setText(f"{pos} / {dur}")

            if media.status == PlaybackStatus.PLAYING:
                self._spotify_status_badge.setText("Playing")
                self._spotify_status_badge.setObjectName("BadgeGreen")
            else:
                self._spotify_status_badge.setText("Paused")
                self._spotify_status_badge.setObjectName("BadgeAmber")

            art_img = decode_artwork(media.artwork_bytes)
            if art_img is not None:
                thumb = prepare_artwork(art_img, (64, 64), radius=8).convert("RGB")
                self._overview_art_thumb.setPixmap(QPixmap.fromImage(pil_to_qimage(thumb)))
            else:
                self._overview_art_thumb.clear()
        else:
            self._overview_track_lbl.setText("No active media session")
            self._overview_artist_lbl.setText(
                media.error_message or "Start Spotify playback or enable Demo Preview."
            )
            self._overview_source_lbl.setText("Source: Windows GSMTC (Read-Only · Zero OAuth)")
            self._overview_timeline_lbl.setText("0:00 / 0:00")
            self._spotify_status_badge.setText(media.provider_status.capitalize())
            self._spotify_status_badge.setObjectName("BadgeNeutral")
            self._overview_art_thumb.clear()

        self._spotify_status_badge.style().unpolish(self._spotify_status_badge)
        self._spotify_status_badge.style().polish(self._spotify_status_badge)
        self._last_track_key = media.track_key

    def _trigger_mock_scheduler_attempt(self) -> None:
        """Exercise the fail-closed scheduler against MockDisplayTransport (zero USB I/O)."""
        payload = self._last_rendered_rgb565 or b"empty"
        decision = self._scheduler.submit(
            payload,
            widget_id=self._config.active_widget_id,
            trigger=TransferTrigger.MANUAL,
            transport=self._mock_transport,
        )
        self._overview_last_gate_lbl.setText(
            f"Last scheduler check: [{decision.outcome.value}] {decision.reason}"
        )
        self._refresh_safety_and_ledger_ui()

    def _run_readonly_discovery(self) -> None:
        snap = self._discovery.scan()
        self._latest_discovery = snap

        if snap.state != ConnectionState.DISCONNECTED:
            self._sidebar_device_badge.setText("RT82 Connected")
            self._sidebar_device_badge.setObjectName("BadgeGreen")
            self._overview_device_badge.setText("Connected (Read-Only)")
            self._overview_device_badge.setObjectName("BadgeGreen")
            raw = snap.raw_hid_interface
            raw_info = (
                f"Raw HID MI_0{raw.interface_number} (UP=0x{raw.usage_page:04X}, "
                f"OUT={raw.output_report_bytes or '?'}B)"
                if raw is not None
                else "Raw HID interface not matched"
            )
            serial = raw.serial_number if raw and raw.serial_number else "N/A"
            self._overview_device_detail.setText(
                f"Epomaker RT82 (36B0:30A3) · Serial {serial} · {len(snap.interfaces)} HID "
                f"collections detected · {raw_info}"
            )
        else:
            self._sidebar_device_badge.setText("RT82 Not Detected")
            self._sidebar_device_badge.setObjectName("BadgeNeutral")
            self._overview_device_badge.setText("Not Detected")
            self._overview_device_badge.setObjectName("BadgeNeutral")
            self._overview_device_detail.setText(
                snap.enumeration_error
                or "No Epomaker RT82 (36B0:30A3) detected over USB. Virtual preview works offline."
            )

        for badge in (self._sidebar_device_badge, self._overview_device_badge):
            badge.style().unpolish(badge)
            badge.style().polish(badge)

        # Populate diagnostics table
        self._hid_table.setRowCount(len(snap.interfaces))
        for row, desc in enumerate(snap.interfaces):
            caps_str = (
                f"{desc.input_report_bytes} / {desc.output_report_bytes}"
                if desc.input_report_bytes is not None
                else "N/A"
            )
            values = [
                desc.vid_pid,
                str(desc.interface_number),
                desc.role.value,
                f"0x{desc.usage_page:04X}:0x{desc.usage:04X}",
                caps_str,
                desc.serial_number or "—",
            ]
            for col, text in enumerate(values):
                self._hid_table.setItem(row, col, QTableWidgetItem(text))

    def _refresh_safety_and_ledger_ui(self) -> None:
        summary = self._ledger.summary()
        self._ledger_health_badge.setText(
            "Ledger Healthy" if summary.is_healthy else "Ledger Unhealthy (Fail-Closed)"
        )
        self._ledger_health_badge.setObjectName(
            "BadgeGreen" if summary.is_healthy else "BadgeAmber"
        )
        self._ledger_health_badge.style().unpolish(self._ledger_health_badge)
        self._ledger_health_badge.style().polish(self._ledger_health_badge)

        self._ledger_stats_lbl.setText(
            f"UTC Day: {summary.day_utc}  |  Allowed: {summary.allowed_today}/"
            f"{self._config.update_policy.daily_write_budget}  |  Blocked: "
            f"{summary.blocked_today}  |  Failed: {summary.failed_today}  |  "
            f"Physical USB Writes: {self._mock_transport.physical_writes_executed}"
        )
        self._overview_safety_detail.setText(
            f"Physical USB Writes: DISABLED (0 executed) · Ledger today: "
            f"{summary.allowed_today} allowed / {summary.blocked_today} blocked"
        )

        recent = list(reversed(summary.recent_records[-15:]))
        self._ledger_table.setRowCount(len(recent))
        for row, rec in enumerate(recent):
            for col, text in enumerate(
                [rec.timestamp_utc[11:19], rec.trigger, rec.outcome.value, rec.detail]
            ):
                self._ledger_table.setItem(row, col, QTableWidgetItem(text))

    # ------------------------------------------------------------------
    # Tray & Lifecycle
    # ------------------------------------------------------------------

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_application(self) -> None:
        self._force_quit = True
        self.shutdown()
        self.close()

    def shutdown(self) -> None:
        """Stop timers, background WinRT worker, and tray cleanly."""
        self._preview_timer.stop()
        self._discovery_timer.stop()
        self._live_provider.stop()
        if self._tray is not None:
            self._tray.hide()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if (
            not self._force_quit
            and self._config.gui.minimize_to_tray
            and self._tray is not None
            and self._tray.is_visible
        ):
            self.hide()
            event.ignore()
            return
        self.shutdown()
        super().closeEvent(event)
