"""System chrome around every screen: status bar, notification shade with quick
settings, heads-up notifications, home gesture bar, app header and transitions.

All touch handling uses mouse events on purpose: none of these widgets accept
touch events, so Qt delivers touchscreen input to them as mouse events.
Animations only move widgets or blend prepared pixmaps; graphics effects on
large areas are too slow for software rendering on the Pi.
"""
from __future__ import annotations

import glob
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QScroller, QScrollerProperties,
    QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from app.core.dates import ago, long_date, short_date
from app.ui import design
from app.widgets.icons import icon_pixmap

STATUS_HEIGHT = 36
GESTURE_HEIGHT = 26
#: icon_pixmap() replaces pure white with the theme's icon colour; this stays white.
FIXED_WHITE = "#FEFEFE"


class _ScrollHelper(QObject):
    """Corrects two habits of QScroller: it takes over touches that start on a
    slider, and it swallows the next touch while a flick runs on at the end."""

    def __init__(self, area: QScrollArea):
        super().__init__(area.viewport())
        self.area = area
        self._rest = QTimer(self)
        self._rest.setSingleShot(True)
        self._rest.timeout.connect(self._stop)
        area.viewport().installEventFilter(self)
        for bar in (area.verticalScrollBar(), area.horizontalScrollBar()):
            bar.valueChanged.connect(self._check)
        QScroller.scroller(area.viewport()).stateChanged.connect(self._check)

    def _check(self, _change=None) -> None:
        if QScroller.scroller(self.area.viewport()).state() != QScroller.State.Scrolling:
            return
        bars = [b for b in (self.area.verticalScrollBar(), self.area.horizontalScrollBar()) if b.maximum() > b.minimum()]
        if all(b.value() in (b.minimum(), b.maximum()) for b in bars):
            self._rest.start(0)

    def _stop(self) -> None:
        scroller = QScroller.scroller(self.area.viewport())
        if scroller.state() == QScroller.State.Scrolling:
            scroller.stop()

    def eventFilter(self, viewport, event) -> bool:
        if event.type() == QEvent.Type.ScrollPrepare:
            child = viewport.childAt(event.startPos().toPoint())
            if child is not None and (child.property("ownsDrag") or isinstance(child, QSlider)):
                event.ignore()
                return True
        return False


def enable_touch_scroll(area: QScrollArea) -> QScrollArea:
    """Kinetic scrolling with the finger, like on a phone."""
    viewport = area.viewport()
    QScroller.grabGesture(viewport, QScroller.ScrollerGestureType.LeftMouseButtonGesture)
    scroller = QScroller.scroller(viewport)
    properties = scroller.scrollerProperties()
    metric = QScrollerProperties.ScrollMetric
    properties.setScrollMetric(metric.DragStartDistance, 0.004)
    properties.setScrollMetric(metric.DecelerationFactor, 0.35)
    off = QScrollerProperties.OvershootPolicy.OvershootAlwaysOff
    properties.setScrollMetric(metric.HorizontalOvershootPolicy, off)
    properties.setScrollMetric(metric.VerticalOvershootPolicy, off)
    scroller.setScrollerProperties(properties)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    _ScrollHelper(area)
    return area


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


class Icon(QWidget):
    """Theme-aware icon. ``role`` names a design token; it follows theme changes."""

    def __init__(self, name: str, size: int = 22, role: str = "text", parent=None):
        super().__init__(parent)
        self.name, self.role = name, role
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_icon(self, name: str, role: str | None = None) -> None:
        self.name, self.role = name, role or self.role
        self.update()

    def paintEvent(self, event) -> None:
        color = design.token(self.role) if not self.role.startswith("#") else self.role
        QPainter(self).drawPixmap(0, 0, icon_pixmap(self.name, self.width(), color))


# ---------------------------------------------------------------------- #
# transitions
# ---------------------------------------------------------------------- #
class Transition(QWidget):
    """Blends two prepared screenshots: the new screen rises, the old one sinks."""

    DURATION = 230

    def __init__(self, parent, old, new, opening: bool):
        super().__init__(parent)
        self._old, self._new, self._opening, self._progress = old, new, opening, 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setGeometry(parent.rect())
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(self.DURATION)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._step)
        self._animation.finished.connect(self.finish)

    def start(self) -> None:
        self.show()
        self.raise_()
        self._animation.start()

    def finish(self) -> None:
        self._animation.stop()
        self.hide()
        self.deleteLater()

    def _step(self, value) -> None:
        self._progress = float(value)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(design.token("background")))
        travel = self.height() * 0.12
        bottom, top = (self._old, self._new) if self._opening else (self._new, self._old)
        visible = self._progress if self._opening else 1 - self._progress
        painter.drawPixmap(0, 0, bottom)
        painter.setOpacity(visible)
        painter.drawPixmap(QPoint(0, int((1 - visible) * travel)), top)


# ---------------------------------------------------------------------- #
# status bar and gesture bar
# ---------------------------------------------------------------------- #
class StatusBar(QWidget):
    """Always visible at the top. Tap or pull down opens the shade."""

    pull_started = Signal()
    pulled = Signal(int)
    pull_finished = Signal(int)

    def __init__(self, state_manager, center, parent=None):
        super().__init__(parent)
        self.setFixedHeight(STATUS_HEIGHT)
        self.setObjectName("statusBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.state_manager, self.center = state_manager, center
        self._origin: QPoint | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 0, 22, 0)
        layout.setSpacing(10)
        self.clock = QLabel()
        self.clock.setObjectName("statusClock")
        self.date = QLabel()
        self.date.setObjectName("statusMuted")
        self.preview = QLabel()
        self.preview.setObjectName("statusMuted")
        self.preview_icon = Icon("bell", 18, "text_secondary")
        self.dnd = Icon("night", 18, "text_secondary")
        self.connection_text = QLabel()
        self.connection_text.setObjectName("statusBad")
        self.connection = Icon("home", 19)
        for widget in (self.clock, self.date):
            layout.addWidget(widget)
        layout.addSpacing(14)
        layout.addWidget(self.preview_icon)
        layout.addWidget(self.preview, 1)
        for widget in (self.connection_text, self.dnd, self.connection):
            layout.addWidget(widget)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        center.changed.connect(self.refresh)
        state_manager.connection_status_changed.connect(lambda _connected: self.refresh())
        self._tick()
        self.refresh()

    def _tick(self) -> None:
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M"))
        self.date.setText(short_date(now))

    def refresh(self) -> None:
        items = self.center.items()
        self.preview_icon.setVisible(bool(items))
        if not items:
            self.preview.setText("")
        elif len(items) == 1:
            self.preview.setText(items[0].title[:60])
        else:
            self.preview.setText(f"{len(items)} Benachrichtigungen")
        self.dnd.setVisible(self.center.do_not_disturb)
        connected = self.state_manager.connected
        self.connection.set_icon("home", "text" if connected else "danger")
        self.connection_text.setText("" if connected else "Home Assistant getrennt")

    def mousePressEvent(self, event) -> None:
        self._origin = event.globalPosition().toPoint()
        self.pull_started.emit()

    def mouseMoveEvent(self, event) -> None:
        if self._origin is not None:
            self.pulled.emit(event.globalPosition().toPoint().y() - self._origin.y())

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is not None:
            distance = event.globalPosition().toPoint().y() - self._origin.y()
            self._origin = None
            self.pull_finished.emit(distance)


class GestureBar(QWidget):
    """Home pill at the bottom: tap goes home, swipe up opens the app drawer."""

    home = Signal()
    drawer = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(GESTURE_HEIGHT)
        self.setObjectName("gestureBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._origin: QPoint | None = None
        self._lift = 0

    def mousePressEvent(self, event) -> None:
        self._origin = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if self._origin is not None:
            self._lift = max(0, min(8, (self._origin.y() - event.globalPosition().toPoint().y()) // 6))
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is None:
            return
        rise = self._origin.y() - event.globalPosition().toPoint().y()
        self._origin, self._lift = None, 0
        self.update()
        (self.drawer if rise > 45 else self.home).emit()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(design.token("text"))
        color.setAlpha(170)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        width = 150
        painter.drawRoundedRect(QRectF((self.width() - width) / 2, self.height() / 2 - 2.5 - self._lift, width, 5), 2.5, 2.5)


class AppBar(QWidget):
    """Header of every full-screen view: back arrow, title and optional actions."""

    back = Signal()

    def __init__(self, title: str, actions: list[QWidget] | None = None, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 18, 6)
        layout.setSpacing(12)
        button = QPushButton()
        button.setObjectName("iconButton")
        button.setProperty("homepanelIconName", "back")
        button.setFixedSize(48, 48)
        button.setIconSize(QSize(26, 26))
        button.setIcon(design.themed_icon("back"))
        button.setAccessibleName("Zurück")
        button.clicked.connect(lambda _checked=False: self.back.emit())
        self.title = QLabel(title)
        self.title.setObjectName("screenTitle")
        layout.addWidget(button)
        layout.addWidget(self.title, 1)
        for action in actions or []:
            layout.addWidget(action)


# ---------------------------------------------------------------------- #
# app icons
# ---------------------------------------------------------------------- #
_ICON_COLORS = ["#2E7DD7", "#1E9E77", "#C7642B", "#8456C9", "#C24A78", "#2A93A8", "#A9801B", "#5B6BC8", "#B84C45", "#4F8A34"]


class AppIcon(QWidget):
    """Rounded coloured launcher icon; the colour is stable per app id."""

    def __init__(self, app_id: str, icon: str, size: int = 64, parent=None):
        super().__init__(parent)
        self.icon = icon
        self.color = QColor(_ICON_COLORS[sum(app_id.encode("utf-8")) % len(_ICON_COLORS)])
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, self.color.lighter(116))
        gradient.setColorAt(1, self.color.darker(112))
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self.width() * 0.3, self.width() * 0.3)
        painter.fillPath(path, gradient)
        inner = int(self.width() * 0.52)
        offset = (self.width() - inner) // 2
        painter.drawPixmap(offset, offset, icon_pixmap(self.icon, inner, FIXED_WHITE))


# ---------------------------------------------------------------------- #
# notifications
# ---------------------------------------------------------------------- #
class NotificationCard(QFrame):
    """One notification. Tap opens it, a horizontal swipe or the button dismisses it."""

    opened = Signal(str)
    dismissed = Signal(str)

    def __init__(self, item, compact: bool = False, parent=None):
        super().__init__(parent)
        self.item_id = item.id
        self.setObjectName("notificationCard")
        self._origin: QPoint | None = None
        self._start_x = 0
        self._moved = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 10, 12)
        layout.setSpacing(14)
        icon = Icon(item.icon, 26, "primary")
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        meta = QLabel(f"{item.source} · {ago(item.created)}")
        meta.setObjectName("cardMuted")
        title = QLabel(item.title)
        title.setObjectName("cardTitle")
        message = QLabel(item.message if not compact else item.message[:180])
        message.setObjectName("cardText")
        for label in (meta, title, message):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            texts.addWidget(label)
        message.setVisible(bool(item.message))
        layout.addLayout(texts, 1)
        close = QPushButton("✕")
        close.setObjectName("iconButton")
        close.setFixedSize(44, 44)
        close.setAccessibleName("Benachrichtigung schließen")
        close.clicked.connect(lambda _checked=False: self.dismissed.emit(self.item_id))
        layout.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)

    def mousePressEvent(self, event) -> None:
        self._origin, self._start_x, self._moved = event.globalPosition().toPoint(), self.x(), False

    def mouseMoveEvent(self, event) -> None:
        if self._origin is None:
            return
        offset = event.globalPosition().toPoint() - self._origin
        delta = offset.x()
        if abs(delta) > 4000:
            return  # the scroll area took over and parks the pointer far outside
        if self._moved or (abs(delta) > 14 and abs(delta) > abs(offset.y())):
            self._moved = True
            self.move(self._start_x + delta, self.y())

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is None:
            return
        offset = event.globalPosition().toPoint() - self._origin
        delta = offset.x()
        self._origin = None
        if abs(delta) > 4000 or (not self._moved and offset.manhattanLength() > 24):
            self.move(self._start_x, self.y())  # that was scrolling, not a tap
        elif not self._moved:
            self.opened.emit(self.item_id)
        elif abs(delta) > self.width() * 0.3:
            self.dismissed.emit(self.item_id)
        else:
            self.move(self._start_x, self.y())


class HeadsUp(QWidget):
    """Short banner at the top edge for new notifications."""

    WIDTH = 620
    VISIBLE_MS = 7000

    def __init__(self, center, on_open, parent):
        super().__init__(parent)
        self.center, self.on_open = center, on_open
        self.card: NotificationCard | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.close_banner)
        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(240)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()

    def show_item(self, item) -> None:
        clear_layout(self._layout)
        self.card = NotificationCard(item, compact=True)
        self.card.setProperty("floating", True)
        self.card.opened.connect(self._open)
        self.card.dismissed.connect(self._dismiss)
        self._layout.addWidget(self.card)
        width = min(self.WIDTH, self.parentWidget().width() - 40)
        self.setFixedWidth(width)
        self.setFixedHeight(max(84, self._layout.heightForWidth(width)))
        x = (self.parentWidget().width() - width) // 2
        self._animation.stop()
        self.move(x, -self.height())
        self.show()
        self.raise_()
        self._animation.setStartValue(QPoint(x, -self.height()))
        self._animation.setEndValue(QPoint(x, 12))
        self._animation.start()
        self._timer.start(self.VISIBLE_MS)

    def _open(self, item_id: str) -> None:
        self.close_banner()
        self.on_open(item_id)

    def _dismiss(self, item_id: str) -> None:
        self.close_banner()
        self.center.dismiss(item_id)

    def close_banner(self) -> None:
        self._timer.stop()
        self._animation.stop()
        self.hide()


# ---------------------------------------------------------------------- #
# quick settings and shade
# ---------------------------------------------------------------------- #
class QuickTile(QPushButton):
    """Large pill tile with icon, title and state text."""

    def __init__(self, icon: str, title: str, callback, parent=None):
        super().__init__(parent)
        self.setObjectName("quickTile")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(title)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 14, 8)
        layout.setSpacing(13)
        self.glyph = Icon(icon, 26, "on_tile")
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addStretch(1)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("tileTitle")
        self.state_label = QLabel()
        self.state_label.setObjectName("tileState")
        for label in (self.title_label, self.state_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            texts.addWidget(label)
        texts.addStretch(1)
        layout.addWidget(self.glyph)
        layout.addLayout(texts, 1)
        self.clicked.connect(lambda _checked=False: callback())
        self.set_state(False, "")

    def set_state(self, active: bool, text: str) -> None:
        self.state_label.setText(text)
        self.state_label.setVisible(bool(text))
        self.glyph.set_icon(self.glyph.name, "on_primary" if active else "on_tile")
        for widget in (self, self.title_label, self.state_label):
            if widget.property("active") != active:
                widget.setProperty("active", active)
                widget.style().unpolish(widget)
                widget.style().polish(widget)


class Backlight:
    """Panel brightness through sysfs; unavailable in the browser view and on a PC."""

    def __init__(self):
        paths = [] if "--windowed" in sys.argv else sorted(glob.glob("/sys/class/backlight/*/brightness"))
        self.path = Path(paths[0]) if paths else None
        self.maximum = self._read(self.path.with_name("max_brightness")) if self.path else 0

    @staticmethod
    def _read(path: Path) -> int:
        try:
            return int(path.read_text().strip())
        except (OSError, ValueError):
            return 0

    @property
    def available(self) -> bool:
        return self.maximum > 0

    def percent(self) -> int:
        return round(self._read(self.path) * 100 / self.maximum) if self.available else 100

    def set_percent(self, percent: int) -> None:
        if not self.available:
            return
        try:  # never completely dark: the shade would be unreachable
            self.path.write_text(str(max(1, round(self.maximum * max(5, min(100, percent)) / 100))))
        except OSError:
            pass


class Shade(QWidget):
    """Pull-down panel: quick settings on the left, notifications on the right."""

    RATIO = 0.8

    def __init__(self, center, on_open, parent):
        super().__init__(parent)
        self.center, self.on_open = center, on_open
        self.tiles: dict[str, QuickTile] = {}
        self.refresh_tiles = lambda: None
        self._reveal = 0.0
        self._drag_from: float | None = None
        self._press: QPoint | None = None
        self.panel = QFrame(self)
        self.panel.setObjectName("shadePanel")
        columns = QHBoxLayout(self.panel)
        columns.setContentsMargins(28, 22, 28, 20)
        columns.setSpacing(28)

        left = QVBoxLayout()
        left.setSpacing(12)
        self.clock = QLabel()
        self.clock.setObjectName("shadeClock")
        self.date = QLabel()
        self.date.setObjectName("statusMuted")
        left.addWidget(self.clock)
        left.addWidget(self.date)
        left.addSpacing(6)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        left.addLayout(self.grid)
        self.backlight = Backlight()
        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.brightness.setRange(5, 100)
        self.brightness.setAccessibleName("Helligkeit")
        self.brightness.valueChanged.connect(self.backlight.set_percent)
        brightness_row = QWidget()
        row = QHBoxLayout(brightness_row)
        row.setContentsMargins(6, 8, 6, 0)
        row.setSpacing(14)
        row.addWidget(Icon("sun", 24))
        row.addWidget(self.brightness, 1)
        brightness_row.setVisible(self.backlight.available)
        left.addWidget(brightness_row)
        left.addStretch(1)
        columns.addLayout(left, 5)

        right = QVBoxLayout()
        right.setSpacing(10)
        head = QHBoxLayout()
        heading = QLabel("Benachrichtigungen")
        heading.setObjectName("sectionTitle")
        self.clear_button = QPushButton("Alle löschen")
        self.clear_button.setObjectName("chip")
        self.clear_button.clicked.connect(lambda _checked=False: center.dismiss_all())
        head.addWidget(heading, 1)
        head.addWidget(self.clear_button)
        self.media: QWidget | None = None
        self.right = right
        right.addLayout(head)
        self.scroll = enable_touch_scroll(QScrollArea())
        self.scroll.setWidgetResizable(True)
        scroller = QScroller.scroller(self.scroll.viewport())
        properties = scroller.scrollerProperties()
        properties.setScrollMetric(QScrollerProperties.ScrollMetric.MousePressEventDelay, 0.0)
        scroller.setScrollerProperties(properties)
        self.list_host = QWidget()
        self.list_host.setObjectName("shadeList")
        self.list = QVBoxLayout(self.list_host)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(10)
        self.scroll.setWidget(self.list_host)
        right.addWidget(self.scroll, 1)
        columns.addLayout(right, 6)

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(240)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(lambda value: self._set_reveal(float(value)))
        self._animation.finished.connect(self._settled)
        center.changed.connect(self._refresh_if_visible)
        self.hide()

    def add_tile(self, key: str, icon: str, title: str, callback) -> None:
        tile = QuickTile(icon, title, callback)
        index = len(self.tiles)
        self.tiles[key] = tile
        self.grid.addWidget(tile, index // 2, index % 2)

    def set_media(self, widget) -> None:
        """Mini player above the notifications; it needs a sync() method."""
        self.media = widget
        self.right.insertWidget(0, widget)

    # -- content --------------------------------------------------------- #
    def _refresh_if_visible(self) -> None:
        if self.isVisible():
            self.refresh()

    def refresh(self) -> None:
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M"))
        self.date.setText(long_date(now))
        self.refresh_tiles()
        if self.media is not None:
            self.media.sync()
        if self.backlight.available:
            self.brightness.blockSignals(True)
            self.brightness.setValue(self.backlight.percent())
            self.brightness.blockSignals(False)
        clear_layout(self.list)
        items = self.center.items()
        self.clear_button.setVisible(bool(items))
        for item in items:
            card = NotificationCard(item)
            card.opened.connect(self._open)
            card.dismissed.connect(self.center.dismiss)
            self.list.addWidget(card)
        if not items:
            empty = QLabel("Keine neuen Benachrichtigungen")
            empty.setObjectName("statusMuted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(140)
            self.list.addWidget(empty)
        self.list.addStretch(1)

    def _open(self, item_id: str) -> None:
        self.close_shade()
        self.on_open(item_id)

    # -- movement -------------------------------------------------------- #
    def panel_height(self) -> int:
        return int(self.height() * self.RATIO)

    def _set_reveal(self, value: float) -> None:
        self._reveal = max(0.0, min(1.0, value))
        self.panel.move(0, int((self._reveal - 1) * self.panel_height()))
        self.update()

    def _prepare(self) -> None:
        if not self.isVisible():
            self.setGeometry(self.parentWidget().rect())
            self.panel.resize(self.width(), self.panel_height())
            self._set_reveal(0.0)
            self.show()
            self.refresh()
        self.raise_()

    def begin_pull(self) -> None:
        self._animation.stop()
        self._prepare()

    def pull(self, distance: int) -> None:
        self._set_reveal(distance / max(1, self.panel_height()))

    def end_pull(self, distance: int) -> None:
        # a plain tap on the status bar opens the shade as well
        self._animate(1.0 if abs(distance) < 12 or distance > 70 else 0.0)

    def open_shade(self) -> None:
        self.begin_pull()
        self._animate(1.0)

    def close_shade(self) -> None:
        if self.isVisible():
            self._animate(0.0)

    def _animate(self, target: float) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._reveal)
        self._animation.setEndValue(target)
        self._animation.start()

    def _settled(self) -> None:
        if self._reveal <= 0.01:
            self.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.panel.resize(self.width(), self.panel_height())
        self._set_reveal(self._reveal)

    def mousePressEvent(self, event) -> None:
        self._press = event.globalPosition().toPoint()
        self._drag_from = self._reveal

    def mouseMoveEvent(self, event) -> None:
        if self._press is not None:
            delta = event.globalPosition().toPoint().y() - self._press.y()
            self._set_reveal(self._drag_from + min(0, delta) / max(1, self.panel_height()))

    def mouseReleaseEvent(self, event) -> None:
        if self._press is None:
            return
        delta = event.globalPosition().toPoint().y() - self._press.y()
        outside = event.position().y() > self.panel.geometry().bottom()
        self._press = None
        self._animate(0.0 if delta < -50 or (outside and abs(delta) < 12) else 1.0)

    def paintEvent(self, event) -> None:
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, int(150 * self._reveal)))


class Shell:
    """Bundles the overlays that belong to one main window."""

    def __init__(self, window, center):
        self.center = center
        self.shade = Shade(center, self.open_notification, window)
        self.heads_up = HeadsUp(center, self.open_notification, window)
        center.added.connect(self._announce)

    def connect_status_bar(self, bar: StatusBar) -> None:
        bar.pull_started.connect(self.shade.begin_pull)
        bar.pulled.connect(self.shade.pull)
        bar.pull_finished.connect(self.shade.end_pull)

    def _announce(self, item) -> None:
        if not self.shade.isVisible():
            self.heads_up.show_item(item)

    def open_notification(self, item_id: str) -> None:
        item = self.center.get(item_id)
        if item and item.on_open:
            item.on_open()
        elif item:
            self.open_shade()

    def open_shade(self) -> None:
        self.heads_up.close_banner()
        self.shade.open_shade()

    def close_shade(self) -> None:
        self.shade.close_shade()

    def resize(self, window) -> None:
        self.shade.setGeometry(window.rect())
