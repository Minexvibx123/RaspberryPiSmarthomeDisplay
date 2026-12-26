"""Main application window – two-stage standby state machine.

State machine: NORMAL → DIMMED → OFF.  Any user interaction resets to NORMAL.
When ``standby_enabled`` is *False* the legacy screensaver behaviour
(plain clock overlay after ``screensaver_timeout`` minutes) is used instead.
"""
from __future__ import annotations

import glob
import json
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QFileSystemWatcher, QLocale, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QMouseEvent, QPixmap, QTouchEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from app.core.database import Database
from app.core.settings import AppSettings
from app.core.state_manager import StateManager
from app.core.service_registry import ServiceRegistry
from app.core.workflows import WorkflowEngine
from app.core.alarms import AlarmService
from app.core.registry import HomeRegistry
from app.core.dates import long_date
from app.core.notifications import HomeAssistantNotifications, NotificationCenter
from app.apps.catalog import AppCatalog
from app.apps.household import RingScreen
from app.apps.kit import AppPage
from app.apps.music import MiniPlayer
from app.plugins.manager import PluginManager
from app.ui.dashboard import DashboardCanvas
from app.ui.app_launcher import AppLauncher
from app.ui.app_store import AppStore
from app.ui.editor import EditorScreen
from app.ui.keyboard import KeyboardController
from app.ui.navigation import NavigationBar
from app.ui.settings_screen import SettingsScreen
from app.ui.setup_wizard import SetupWizard
from app.ui.shell import AppBar, GestureBar, Icon, Shell, StatusBar, Transition
from app.ui.themes import ThemeManager
from app.widgets.icons import IconGlyph, icon_qicon, set_icon_color, set_icon_pack

EDIT_HOLD_MS = 3000
CORNER_SIZE = 70

_log = logging.getLogger(__name__)

_BACKLIGHT_BL_POWER_GLOBS = ["/sys/class/backlight/*/bl_power"]
_BACKLIGHT_BRIGHTNESS_GLOBS = ["/sys/class/backlight/*/brightness"]
_BACKLIGHT_OFF = b"4"
_BACKLIGHT_ON = b"0"


class CornerGestureZone(QWidget):
    """Invisible zone in a corner - press and hold for EDIT_HOLD_MS to trigger."""

    def __init__(self, on_triggered, parent=None):
        super().__init__(parent)
        self.on_triggered = on_triggered
        self.setFixedSize(CORNER_SIZE, CORNER_SIZE)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fire)

    def mousePressEvent(self, event) -> None:
        self._timer.start(EDIT_HOLD_MS)

    def mouseReleaseEvent(self, event) -> None:
        self._timer.stop()

    def _fire(self) -> None:
        self.on_triggered()


class DashboardView(QWidget):
    """Normal (non-editor) run mode."""

    def __init__(self, db, state_manager, settings, on_request_edit, on_navigate_page, design_size, parent=None):
        super().__init__(parent)
        self.db = db
        self.settings = settings

        root = QHBoxLayout(self) if settings.navigation_style == "sidebar" else QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.canvas = DashboardCanvas(state_manager, db, design_size)
        self.canvas.set_edit_mode(False)
        self.canvas.navigate_requested.connect(on_navigate_page)
        self.canvas.page_swiped.connect(self._on_page_swiped)
        self.nav_bar = NavigationBar(style=settings.navigation_style)
        self.nav_bar.page_selected.connect(self.load_page)
        if settings.navigation_style == "sidebar":
            root.addWidget(self.nav_bar)
            root.addWidget(self.canvas, 1)
        else:
            root.addWidget(self.canvas, 1)
            root.addWidget(self.nav_bar)

        self.corner_zone = CornerGestureZone(on_request_edit, self)
        self.corner_zone.move(0, 0)
        self.corner_zone.raise_()

    def load_page(self, page_id: int) -> None:
        self.canvas.load_page(page_id)
        self.nav_bar.set_pages(self.db.list_pages(), page_id)

    def _on_page_swiped(self, page_id: int) -> None:
        if any(page.id == page_id for page in self.db.list_pages()):
            self.nav_bar.set_pages(self.db.list_pages(), page_id)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.corner_zone.raise_()


class _StandbyOverlay(QWidget):
    """Full-window overlay for DIMMED and OFF standby states."""

    interacted = Signal()

    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self._settings = settings
        self.setAutoFillBackground(True)
        self._background_label = QLabel(self)
        self._background_label.setScaledContents(True)
        self._background_label.lower()
        self._timer_label = QLabel(self)
        self._timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._timer_label.setStyleSheet("color: white; font-size: 132px; font-weight: 200;")
        self._date_label = QLabel(self)
        self._date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._date_label.setStyleSheet("color: rgba(255,255,255,190); font-size: 24px;")
        self._info_label = QLabel(self)
        self._info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._info_label.setStyleSheet("color: rgba(255,255,255,190); font-size: 16px;")
        self._notice_label = QLabel(self)
        self._notice_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._notice_label.setStyleSheet("color: rgba(255,255,255,210); font-size: 18px; padding-top: 22px;")
        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.addStretch(1)
        layout.addWidget(self._timer_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._date_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._info_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._notice_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_time)
        self._clock_timer.start(1000)
        self._info_timer = QTimer(self)
        self._info_timer.timeout.connect(self._update_info)
        self._update_time()

    def set_notice(self, count: int) -> None:
        self._notice_label.setText("" if not count else "1 neue Benachrichtigung" if count == 1 else f"{count} neue Benachrichtigungen")

    def set_darkness(self, opacity_percent: int) -> None:
        # below ~88 % the dashboard shines through the large clock
        alpha = max(225, min(255, int(opacity_percent * 255 / 100)))
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor(0, 0, 0, alpha))
        self.setPalette(pal)
        self._timer_label.setVisible(True)
        self._date_label.setVisible(True)
        self._apply_screensaver_mode()

    def set_fully_black(self) -> None:
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor(0, 0, 0, 255))
        self.setPalette(pal)
        self._timer_label.setVisible(True)
        self._date_label.setVisible(True)
        self._apply_screensaver_mode()

    def _apply_screensaver_mode(self) -> None:
        background_path = self._settings.screensaver_background_path if self._settings else ""
        pixmap = QPixmap(background_path) if background_path else None
        if pixmap and not pixmap.isNull():
            self._background_label.setPixmap(pixmap)
            self._background_label.setGeometry(self.rect())
            self._background_label.show()
        else:
            self._background_label.hide()

        mode = self._settings.screensaver_mode if self._settings else "digital_clock"
        if mode == "system_info":
            self._info_label.show()
            self._update_info()
            self._info_timer.start(5000)
        else:
            self._info_timer.stop()
            self._info_label.hide()

    def _update_info(self) -> None:
        try:
            import os

            load_percent = min(100, round(os.getloadavg()[0] * 100 / max(1, os.cpu_count() or 1)))
            meminfo = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                key, value = line.split(":", 1)
                meminfo[key] = int(value.split()[0])
            mem_percent = round(100 * (1 - meminfo.get("MemAvailable", meminfo.get("MemFree", 0)) / max(1, meminfo.get("MemTotal", 1))))
            temperature = None
            for zone in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
                try:
                    temperature = int(Path(zone).read_text(encoding="utf-8").strip()) / 1000
                    break
                except (OSError, ValueError):
                    continue
            text = f"CPU {load_percent}%  RAM {mem_percent}%"
            if temperature is not None:
                text += f"  {temperature:.1f} °C"
            self._info_label.setText(text)
        except OSError:
            self._info_label.setText("Systeminformationen nicht verfügbar")

    def _update_time(self) -> None:
        from datetime import datetime
        now = datetime.now()
        self._timer_label.setText(now.strftime("%H:%M"))
        self._date_label.setText(long_date(now))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._background_label.setGeometry(self.rect())

    def mousePressEvent(self, event) -> None:
        self.interacted.emit()

    def touchEvent(self, event: QTouchEvent) -> None:
        """Touchscreen-Wake: Wayland liefert fuer Touchscreens nur QTouchEvent
        (keine Maus-Emulation) – ohne Handling bliebe der Standby tot."""
        self.interacted.emit()
        super().touchEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self.interacted.emit()

    def mouseMoveEvent(self, event) -> None:
        self.interacted.emit()

    def wheelEvent(self, event) -> None:
        self.interacted.emit()


def _backlight_set_state(off: bool, saved_state: dict) -> None:
    """Best-effort backlight control via sysfs.  *saved_state* is mutated
    to remember the original brightness for later restoration."""
    # Nur die Display-Instanz darf das echte Backlight steuern. Die
    # Browser-View (--windowed) wuerde sonst mit ihrem eigenen gespeicherten
    # Zustand (oft 0) den Wert der Display-Instanz nach deren Wake ueberschreiben.
    if "--windowed" in sys.argv:
        return
    try:
        for pattern in _BACKLIGHT_BL_POWER_GLOBS:
            for path in glob.glob(pattern):
                if off:
                    try:
                        orig = Path(path).read_bytes().strip()
                        saved_state.setdefault("bl_power", {})[path] = orig
                    except OSError:
                        pass
                    try:
                        Path(path).write_bytes(_BACKLIGHT_OFF)
                    except OSError as exc:
                        _log.warning("Cannot write %s: %s", path, exc)
                else:
                    try:
                        Path(path).write_bytes(_BACKLIGHT_ON)
                    except OSError:
                        pass
        for pattern in _BACKLIGHT_BRIGHTNESS_GLOBS:
            for path in glob.glob(pattern):
                if off:
                    try:
                        orig = Path(path).read_bytes().strip()
                        saved_state.setdefault("brightness", {})[path] = orig
                    except OSError:
                        pass
                    try:
                        Path(path).write_bytes(b"0")
                    except OSError:
                        pass
                else:
                    restored = saved_state.get("brightness", {}).get(path)
                    if restored is not None:
                        try:
                            Path(path).write_bytes(restored)
                        except OSError:
                            pass
                    else:
                        # Kein gespeicherter Wert (z. B. App-Neustart waehrend
                        # OFF): auf max_brightness zurueck, sonst bleibt das
                        # Display nach dem Wake dauerhaft schwarz.
                        try:
                            maximum = Path(path).with_name("max_brightness").read_bytes().strip() or b"31"
                            Path(path).write_bytes(maximum)
                        except OSError:
                            pass
    except Exception:
        if not saved_state.get("_warned"):
            _log.warning("Backlight sysfs control unavailable, relying on black overlay", exc_info=True)
            saved_state["_warned"] = True


def _theme_json(theme: dict) -> str:
    """Kanonischer Fingerprint des aktiven Themes (vergleicht ohne Anwendung)."""
    try:
        return json.dumps(theme, sort_keys=True, default=str)
    except Exception:
        return ""


class MainWindow(QMainWindow):
    woke = Signal()  # the display was woken up from any standby state

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("HomePanel")
        self.db = Database()
        self.settings = AppSettings(self.db)
        if self.settings.language == "de":  # calendar and dates; the Pi itself runs in English
            QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))
        set_icon_pack(self.db.get_setting("icon_pack", "mdi6"))
        self.theme_manager = ThemeManager(self.db)
        self.theme_manager.apply(self.app, self.theme_manager.active())

        self.auto_check_timer = QTimer(self)
        self.auto_check_timer.timeout.connect(self._check_auto_theme)
        self.auto_check_timer.start(300000)
        self.theme_manager.check_auto_mode(self.app, self.db)
        set_icon_color(self.theme_manager.active().get("text", "#F2F6F3"))

        # Cross-Instanz-Sync: Display- und Browser-View (VNC) teilen dieselbe
        # SQLite-DB. Da im Normalbetrieb nie in die DB geschrieben wird,
        # signalisiert jede DB-Aenderung eine Konfig-Aenderung der jeweils
        # anderen Instanz -> aktuellen Stand uebernehmen (Seiten, Theme,
        # Standby-Settings).
        self._db_watcher = QFileSystemWatcher([str(self.db.path)], self)
        self._db_watcher.fileChanged.connect(self._on_db_file_changed)
        self._db_sync_timer = QTimer(self)
        self._db_sync_timer.setSingleShot(True)
        self._db_sync_timer.setInterval(400)
        self._db_sync_timer.timeout.connect(self._sync_from_db)
        self._applied_theme_json = _theme_json(self.theme_manager.active())

        self.stack = QStackedWidget()
        self._frame = QWidget()
        self._frame_layout = QVBoxLayout(self._frame)
        self._frame_layout.setContentsMargins(0, 0, 0, 0)
        self._frame_layout.setSpacing(0)
        self._frame_layout.addWidget(self.stack, 1)
        self.setCentralWidget(self._frame)

        self._standby_state = "NORMAL"
        self._touch_cursor_hidden = False
        self._saved_backlight: dict = {}
        # Backlight beim Start IMMER wieder an (max_brightness): Wenn der
        # Standby-OFF (Backlight 0) des letzten Laufs noch aktiv war (App-/
        # Session-Neustart waehrend OFF), bleibt das Panel sonst dauerhaft
        # schwarz, obwohl die App normal laeuft und rendert (Screenshot via
        # grim zeigt Inhalt, Display bleibt physikalisch dunkel).
        _backlight_set_state(False, self._saved_backlight)
        self._overlay = _StandbyOverlay(self, settings=self.settings)
        self._overlay.interacted.connect(self.wake_from_standby)
        self._overlay.hide()

        self._dim_timer = QTimer(self)
        self._dim_timer.setSingleShot(True)
        self._dim_timer.timeout.connect(self._enter_dimmed)

        self._off_timer = QTimer(self)
        self._off_timer.setSingleShot(True)
        self._off_timer.timeout.connect(self._enter_off)

        self._screensaver_timeout_minutes = self.settings.db.get_setting("screensaver_timeout", 10)
        self._legacy_timer = QTimer(self)
        self._legacy_timer.setSingleShot(True)
        self._legacy_timer.timeout.connect(self._show_legacy_screensaver)
        self._legacy_overlay = _StandbyOverlay(self, settings=self.settings)
        self._legacy_overlay.interacted.connect(self._wake_legacy)
        self._legacy_overlay.hide()
        self._legacy_active = False

        # Window-weiter Event-Filter: Jede Interaktion im eigenen Fenster-
        # baum (inkl. Touch auf beliebigen Widgets wie dem Web-Widget) weckt
        # den Standby bzw. setzt die Timer zurueck. Bewusst NICHT app-weit:
        # QtWebEngine erzeugt interne Helper-/Offscreen-Objekte (v.a. unter
        # Wayland). Ein app-weiter Python-Filter sieht deren Events und stuerzt
        # in PySide6::getWrapperForQObject ab ("browser app bringt alles zum
        # Crashen" – Stack-Overflow in sendThroughApplicationEventFilters).
        # Der Filter auf dem MainWindow sieht auch alle Kind-Widget-Events.
        self.installEventFilter(self)

        self._reset_standby_timer()

        if not self.settings.setup_complete:
            self.wizard = SetupWizard()
            self.wizard.finished.connect(self._on_setup_finished)
            self.stack.addWidget(self.wizard)
            self.stack.setCurrentWidget(self.wizard)
        else:
            self._start_runtime()

    def _on_setup_finished(self, data: dict) -> None:
        self.settings.language = data.get("language", "de")
        self.settings.ha_url = data.get("ha_url", "")
        self.settings.ha_token = data.get("ha_token", "")
        self.settings.demo_mode = data.get("demo_mode", False)
        self.settings.setup_complete = True
        self._start_runtime()

    def _start_runtime(self) -> None:
        self.state_manager = StateManager(self.settings)
        self.state_manager.home_registry = HomeRegistry(self.state_manager, self)
        self.alarms = AlarmService(self.db, self.state_manager, self)
        self.alarms.ringing.connect(self._ring)
        self.state_manager.alarms = self.alarms
        self._ring_screen = None
        self.state_manager.start()

        self.services = ServiceRegistry()
        self.services.register("database", self.db)
        self.services.register("settings", self.settings)
        self.services.register("state_manager", self.state_manager)
        self.notification_center = NotificationCenter(self)
        self.notification_center.do_not_disturb = bool(self.db.get_setting("do_not_disturb", False))
        self.state_manager.notification_center = self.notification_center
        self.ha_notifications = HomeAssistantNotifications(self.state_manager, self.notification_center, self)
        self.services.register("window", self)
        self.services.register("notifications", self.notification_center)
        self.services.register("ha_notifications", self.ha_notifications)
        self.notification_center.changed.connect(self._update_standby_notice)
        self._build_shell()
        plugins_root = Path(__file__).resolve().parent.parent.parent / "plugins"
        self.plugin_manager = PluginManager(self.db, self.services, plugins_root)
        self.plugin_manager.load_all()
        self.services.register("plugin_manager", self.plugin_manager)

        self.workflow_engine = WorkflowEngine(self.db, self.state_manager)
        self.services.register("workflow_engine", self.workflow_engine)

        design_size = self.settings.effective_design_resolution
        pages = self.db.list_pages()
        first_page_id = pages[0].id if pages else self.db.create_page("Home").id

        self.dashboard_view = DashboardView(
            self.db, self.state_manager, self.settings,
            on_request_edit=self._request_edit_mode,
            on_navigate_page=self._navigate_to_page_name,
            design_size=design_size,
        )
        self.editor_screen = EditorScreen(self.db, self.state_manager, design_size)
        self.editor_screen.exit_requested.connect(self._on_editor_exit)

        self.settings_screen = SettingsScreen(
            self.db, self.settings, self.theme_manager, self.app,
            on_theme_applied=self._refresh_theme,
            plugin_manager=self.plugin_manager,
            on_icon_pack_changed=self._apply_icon_pack,
        )
        settings_wrap = QWidget()
        wrap_layout = QVBoxLayout(settings_wrap)
        wrap_layout.setContentsMargins(0, 0, 0, 0)
        settings_bar = AppBar("Einstellungen")
        settings_bar.back.connect(self._go_home)
        wrap_layout.addWidget(settings_bar)
        wrap_layout.addWidget(self.settings_screen, 1)

        for w in (self.dashboard_view, self.editor_screen, settings_wrap):
            self.stack.addWidget(w)
        self.settings_wrap = settings_wrap
        self.app_catalog = AppCatalog(self.db, self.plugin_manager, self.state_manager)
        self.app_launcher = AppLauncher(self.app_catalog, self._open_app)
        self.app_launcher.exit_requested.connect(self._go_home)
        self.stack.addWidget(self.app_launcher)
        self.app_store = AppStore(self.app_catalog)
        self.app_launcher.store_requested.connect(lambda: self._switch_to(self.app_store))
        self.app_store.exit_requested.connect(lambda: self._switch_to(self.app_launcher, opening=False))
        self.stack.addWidget(self.app_store)
        for i in range(self.stack.count()):
            self.stack.widget(i).setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

        self.dashboard_view.load_page(first_page_id)
        self.stack.setCurrentWidget(self.dashboard_view)

    # ------------------------------------------------------------------ #
    # system chrome
    # ------------------------------------------------------------------ #
    def _build_shell(self) -> None:
        self.status_bar = StatusBar(self.state_manager, self.notification_center)
        self.gesture_bar = GestureBar()
        self.gesture_bar.home.connect(self._go_home)
        self.gesture_bar.drawer.connect(self._show_apps)
        self._frame_layout.insertWidget(0, self.status_bar)
        self._frame_layout.addWidget(self.gesture_bar)
        self.keyboard = KeyboardController(self._frame_layout, 2, self)
        self.shell = Shell(self, self.notification_center)
        self.shell.connect_status_bar(self.status_bar)
        shade = self.shell.shade

        def leaving(action):
            def run() -> None:
                shade.close_shade()
                action()
            return run

        shade.add_tile("ha", "home", "Home Assistant", leaving(lambda: self._show_settings(1)))
        shade.add_tile("theme", "palette", "Dunkles Design", self._toggle_dark)
        shade.add_tile("dnd", "bell", "Nicht stören", self._toggle_do_not_disturb)
        shade.add_tile("lights", "bulb", "Lichter", leaving(lambda: self._open_app("board_lights")))
        shade.add_tile("edit", "edit", "Bearbeiten", leaving(self._request_edit_mode))
        shade.add_tile("settings", "gear", "Einstellungen", leaving(self._show_settings))
        shade.add_tile("apps", "apps", "Alle Apps", leaving(self._show_apps))
        shade.add_tile("sleep", "night", "Display aus", leaving(self._sleep_now))
        shade.refresh_tiles = self._refresh_tiles
        self.mini_player = MiniPlayer(self.state_manager, lambda: self.settings.ha_url)
        self.mini_player.opened.connect(leaving(lambda: self._open_app("media_center")))
        shade.set_media(self.mini_player)

    def _refresh_tiles(self) -> None:
        tiles = self.shell.shade.tiles
        connected = self.state_manager.connected
        tiles["ha"].set_state(connected, "Verbunden" if connected else "Getrennt")
        dark = self.theme_manager.active().get("mode", "dark") == "dark"
        tiles["theme"].set_state(dark, "An" if dark else "Aus")
        quiet = self.notification_center.do_not_disturb
        tiles["dnd"].set_state(quiet, "An" if quiet else "Aus")
        lights = sum(1 for e in self.state_manager.entities.values() if e.domain == "light" and e.state == "on")
        tiles["lights"].set_state(lights > 0, f"{lights} an" if lights else "Alle aus")

    # ------------------------------------------------------------------ #
    # alarm clock
    # ------------------------------------------------------------------ #
    def _ring(self, alarm: dict) -> None:
        self._close_ring()
        if self._standby_state != "NORMAL":
            self.wake_from_standby()
        elif self._legacy_active:
            self._wake_legacy()
        self.keyboard.close()
        screen = self._ring_screen = RingScreen(alarm, self)
        screen.stopped.connect(lambda a: self._end_ring(self.alarms.stop, a))
        screen.snoozed.connect(lambda a: self._end_ring(self.alarms.snooze, a))
        # nobody at home: do not play music for hours
        QTimer.singleShot(10 * 60_000, screen, lambda: self._end_ring(self.alarms.stop, alarm))
        screen.show()
        screen.raise_()

    def _end_ring(self, action, alarm: dict) -> None:
        action(alarm)
        self._close_ring()
        self._reset_standby_timer()

    def _close_ring(self) -> None:
        if self._ring_screen is not None:
            self._ring_screen.hide()
            self._ring_screen.deleteLater()
            self._ring_screen = None

    def _toggle_dark(self) -> None:
        current = self.theme_manager.active()
        mode = current.get("mode", "dark")
        wanted = "light" if mode == "dark" else "dark"
        self.db.set_setting(f"last_{mode}_theme", current.get("name", ""))
        remembered = self.db.get_setting(f"last_{wanted}_theme", "")
        choices = [t for t in self.theme_manager.all_themes() if t.config.get("mode", "dark") == wanted]
        if not choices:
            return
        theme = next((t for t in choices if t.name == remembered), choices[0])
        self.settings.theme_mode = wanted
        self.theme_manager.set_active(theme.id)
        self.theme_manager.apply(self.app, theme.config)
        self._refresh_theme()
        self.settings_screen.refresh_themes()
        self._refresh_tiles()

    def _toggle_do_not_disturb(self) -> None:
        enabled = not self.notification_center.do_not_disturb
        self.db.set_setting("do_not_disturb", enabled)
        self.notification_center.set_do_not_disturb(enabled)
        self._refresh_tiles()

    def _update_standby_notice(self) -> None:
        count = len(self.notification_center.items())
        for overlay in (self._overlay, self._legacy_overlay):
            overlay.set_notice(count)

    def is_standby(self) -> bool:
        return self._standby_state != "NORMAL" or self._legacy_active

    def _sleep_now(self) -> None:
        """Deliberate standby from the shade; the delay lets the tap finish first."""
        if self.settings.standby_enabled:
            QTimer.singleShot(400, self._enter_off)
        else:
            QTimer.singleShot(400, self._show_legacy_screensaver)

    def _switch_to(self, target: QWidget, opening: bool = True) -> None:
        current = self.stack.currentWidget()
        if current is target:
            return
        running = getattr(self, "_transition", None)
        if running is not None:
            try:
                running.finish()
            except RuntimeError:  # already deleted by Qt
                pass
            self._transition = None
        old = self.stack.grab() if self.isVisible() else None
        self.stack.setCurrentWidget(target)
        if old is None or old.isNull():
            return
        self._transition = Transition(self.stack, old, self.stack.grab(), opening)
        self._transition.start()

    def _go_home(self) -> None:
        self.shell.close_shade()
        if self.stack.currentWidget() is self.editor_screen:
            return  # the editor has its own save/discard buttons
        if self.stack.currentWidget() is self.dashboard_view:
            pages = self.db.list_pages()
            if pages and self.dashboard_view.canvas.current_page_id != pages[0].id:
                self.dashboard_view.load_page(pages[0].id)
            return
        self._switch_to(self.dashboard_view, opening=False)

    def _apply_icon_pack(self, pack_id: str) -> None:
        set_icon_pack(pack_id)
        self._refresh_theme()

    def _request_edit_mode(self) -> None:
        if self.settings.edit_pin:
            pin, ok = QInputDialog.getText(self, "PIN erforderlich", "Editor-PIN eingeben:", QLineEdit.EchoMode.Password)
            if not ok or pin != self.settings.edit_pin:
                if ok:
                    QMessageBox.warning(self, "Falsche PIN", "Der Editor-Modus wurde nicht entsperrt.")
                return
        current_page = self.dashboard_view.canvas.current_page_id
        if current_page is not None:
            self.editor_screen.enter(current_page)
            self.stack.setCurrentWidget(self.editor_screen)

    def _on_editor_exit(self, saved: bool) -> None:
        current_page = self.editor_screen.current_page_id
        if current_page is not None:
            self.dashboard_view.load_page(current_page)
        self.stack.setCurrentWidget(self.dashboard_view)

    def _on_db_file_changed(self, path: str) -> None:
        """DB-Writes der anderen Instanz (Editor/Settings) gebuendelt verarbeiten."""
        self._db_sync_timer.start()

    def _sync_from_db(self) -> None:
        """Live-Uebernahme der Konfig der anderen Instanz (Display <-> VNC)."""
        # Im Editor verwaltet diese Instanz ihren Canvas selbst -> keine
        # Rueckkopplung (weder auf eigene noch auf fremde Schreibvorgaenge).
        if self.stack.currentWidget() is self.editor_screen:
            return
        _log.info("Cross-Instanz-Sync: DB-Aenderung erkannt, Ansicht wird aktualisiert")
        theme_json = _theme_json(self.theme_manager.active())
        if theme_json and theme_json != self._applied_theme_json:
            self.theme_manager.apply(self.app, self.theme_manager.active())
            self._refresh_theme()
            self._applied_theme_json = theme_json
        self._reset_standby_timer()
        self.alarms.changed.emit()
        page_ids = [p.id for p in self.db.list_pages()]
        current = self.dashboard_view.canvas.current_page_id
        if current not in page_ids:
            current = page_ids[0] if page_ids else None
        if current is not None:
            self.dashboard_view.load_page(current)

    def _show_settings(self, section: int | None = None) -> None:
        if section is not None:
            self.settings_screen.show_section(section)
        self._switch_to(self.settings_wrap)

    def _show_apps(self) -> None:
        if self.stack.currentWidget() is not self.editor_screen:
            self._switch_to(self.app_launcher)

    def _open_app(self, app_id: str) -> None:
        view = self.app_catalog.create_view(app_id, self)
        if view is None:
            self.app_launcher.refresh()
            return
        previous = getattr(self, "_app_window", None)
        app_wrap = QWidget()
        app_wrap.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        wrap_layout = QVBoxLayout(app_wrap)
        wrap_layout.setContentsMargins(0, 0, 0, 0)
        wrap_layout.setSpacing(0)
        entry = self.app_catalog.get(app_id)
        bar = AppBar(entry.name if entry else app_id)
        bar.back.connect(lambda: self._switch_to(self.app_launcher, opening=False))
        if isinstance(view, AppPage):
            view.title_label.hide()  # the app bar already shows the name
        wrap_layout.addWidget(bar)
        wrap_layout.addWidget(view, 1)
        self.stack.addWidget(app_wrap)
        self._app_window = app_wrap
        self._switch_to(app_wrap)
        if previous is not None:
            self.stack.removeWidget(previous)
            previous.hide()
            previous.deleteLater()

    def _navigate_to_page_name(self, page_name: str) -> None:
        for page in self.db.list_pages():
            if page.name == page_name:
                self.dashboard_view.load_page(page.id)
                self.stack.setCurrentWidget(self.dashboard_view)
                return

    def _refresh_theme(self) -> None:
        theme = self.theme_manager.active()
        icon_color = theme.get("text", "#F2F6F3")
        set_icon_color(icon_color)
        for glyph in self.findChildren(IconGlyph):
            glyph.update()
        for widget in self.findChildren(Icon):
            widget.update()
        for button in self.findChildren(QPushButton):
            icon_name = button.property("homepanelIconName")
            if icon_name:
                button.setIcon(icon_qicon(str(icon_name), 40, icon_color))
        self._applied_theme_json = _theme_json(theme)
        dashboard = getattr(self, "dashboard_view", None)
        if dashboard is not None and dashboard.canvas.current_page_id is not None \
                and self.stack.currentWidget() is not self.editor_screen:
            dashboard.load_page(dashboard.canvas.current_page_id)

    def _check_auto_theme(self) -> None:
        before = _theme_json(self.theme_manager.active())
        self.theme_manager.check_auto_mode(self.app, self.db)
        if _theme_json(self.theme_manager.active()) != before:
            self._refresh_theme()

    def _reset_standby_timer(self) -> None:
        self._dim_timer.stop()
        self._off_timer.stop()
        if self.settings.standby_enabled:
            self._dim_timer.start(self.settings.standby_dim_minutes * 60_000)
        else:
            self._legacy_timer.start(self._screensaver_timeout_minutes * 60_000)

    def _enter_dimmed(self) -> None:
        if not self.settings.standby_enabled:
            return
        if getattr(self, "_ring_screen", None) is not None:
            self._reset_standby_timer()
            return
        self._standby_state = "DIMMED"
        self._overlay.set_darkness(self.settings.standby_dim_opacity)
        self._overlay.resize(self.size())
        self._overlay.show()
        self._overlay.raise_()
        self._off_timer.start(self.settings.standby_off_minutes * 60_000)

    def _enter_off(self) -> None:
        if not self.settings.standby_enabled:
            return
        self._standby_state = "OFF"
        _backlight_set_state(True, self._saved_backlight)
        self._overlay.set_fully_black()
        self._overlay.resize(self.size())
        self._overlay.show()
        self._overlay.raise_()

    def wake_from_standby(self) -> None:
        was_off = self._standby_state == "OFF"
        self._standby_state = "NORMAL"
        self._dim_timer.stop()
        self._off_timer.stop()
        self._overlay.hide()
        if was_off:
            _backlight_set_state(False, self._saved_backlight)
            self._saved_backlight.clear()
        self._reset_standby_timer()
        self.woke.emit()

    def _show_legacy_screensaver(self) -> None:
        self._legacy_active = True
        self._legacy_overlay.set_darkness(80)
        self._legacy_overlay.resize(self.size())
        self._legacy_overlay.show()
        self._legacy_overlay.raise_()

    def _wake_legacy(self) -> None:
        if self._legacy_active:
            self._legacy_active = False
            self._legacy_overlay.hide()
            self.woke.emit()
        self._reset_standby_timer()

    def mouseMoveEvent(self, event) -> None:
        self._wake_or_reset()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._wake_or_reset()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._wake_or_reset()
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        self._wake_or_reset()
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:
        self._wake_or_reset()
        super().keyPressEvent(event)

    def _wake_or_reset(self) -> None:
        if self._standby_state != "NORMAL":
            self.wake_from_standby()
        elif self._legacy_active:
            self._wake_legacy()
        else:
            self._reset_standby_timer()

    def eventFilter(self, obj, event) -> bool:
        t = event.type()
        if t == QEvent.Type.TouchBegin:
            self._hide_cursor_for_touch()
        elif (
            t == QEvent.Type.MouseMove
            and self._touch_cursor_hidden
            and isinstance(event, QMouseEvent)
            and event.source() == Qt.MouseEventSource.MouseEventNotSynthesized
        ):
            self._restore_cursor_after_mouse()
        if t in (QEvent.Type.TouchBegin, QEvent.Type.MouseButtonPress,
                 QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseMove,
                 QEvent.Type.Wheel, QEvent.Type.KeyPress):
            self._handle_input_event()
        return super().eventFilter(obj, event)

    def _hide_cursor_for_touch(self) -> None:
        if self._touch_cursor_hidden:
            return
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.BlankCursor))
        self._touch_cursor_hidden = True

    def _restore_cursor_after_mouse(self) -> None:
        if not self._touch_cursor_hidden:
            return
        QApplication.restoreOverrideCursor()
        self._touch_cursor_hidden = False

    def _handle_input_event(self) -> None:
        # Re-Entrancy-Guard: Falls eine Aktion waehrend der Event-Zustellung
        # selbst Events ausloest (z.B. Property-Aenderungen durch QtWebEngine),
        # darf der Filter nicht rekursiv erneut zusagen.
        if getattr(self, "_in_input_handler", False):
            return
        self._in_input_handler = True
        try:
            self._wake_or_reset()
        finally:
            self._in_input_handler = False

    def touchEvent(self, event: QTouchEvent) -> None:
        self._handle_input_event()
        super().touchEvent(event)

    def resizeEvent(self, event) -> None:
        if hasattr(self, "_overlay"):
            self._overlay.resize(self.size())
        if hasattr(self, "_legacy_overlay"):
            self._legacy_overlay.resize(self.size())
        if hasattr(self, "shell"):
            self.shell.resize(self)
        if getattr(self, "_ring_screen", None) is not None:
            self._ring_screen.setGeometry(self.rect())
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:
        if hasattr(self, "workflow_engine"):
            self.workflow_engine.stop()
        if hasattr(self, "plugin_manager"):
            self.plugin_manager.unload_all()
        if hasattr(self, "state_manager"):
            self.state_manager.stop()
        if hasattr(self, "db"):
            self.db.close()
        self._restore_cursor_after_mouse()
        _backlight_set_state(False, self._saved_backlight)
        super().closeEvent(event)
