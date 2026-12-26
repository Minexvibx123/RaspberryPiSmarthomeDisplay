"""Touch controls shared by the larger apps; everything is painted from the active theme."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QWidget

from app.ui import design
from app.widgets.icons import icon_pixmap

#: while a scroll area takes over a touch, Qt parks the pointer far outside the widget
FAR_AWAY = 4000


def color(name: str, alpha: int = 255) -> QColor:
    result = QColor(name if name.startswith("#") else design.token(name))
    result.setAlpha(alpha)
    return result


def text_font(widget: QWidget, size: int, bold: bool = False) -> QFont:
    font = QFont(widget.font())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return font


def draw_text(painter: QPainter, rect: QRectF, text: str, size: int, role: str = "text", bold: bool = False,
              align=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter) -> None:
    font = QFont(painter.font())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    painter.setFont(font)
    painter.setPen(color(role))
    elided = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()))
    painter.drawText(rect, int(align), elided)


class ElidedLabel(QLabel):
    """One line of text, shortened to the width the layout grants."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text: str) -> None:
        self._full = text
        self._fit()

    def _fit(self) -> None:
        super().setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.contentsRect().width())))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()


class RoundButton(QPushButton):
    """Circular icon button in three weights: plain, tonal, primary."""

    def __init__(self, icon: str, callback=None, size: int = 52, variant: str = "tonal", label: str = "", parent=None):
        super().__init__(parent)
        self.icon_name, self.variant = icon, variant
        self.setObjectName("roundButton")
        # the application stylesheet would otherwise dictate its own minimum height
        self.setStyleSheet(f"min-width: {size}px; max-width: {size}px; min-height: {size}px; max-height: {size}px;"
                           " padding: 0; border: none; background: transparent;")
        self.setFixedSize(size, size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(label or icon)
        if callback:
            self.clicked.connect(lambda _checked=False: callback())

    def set_icon(self, name: str) -> None:
        if name != self.icon_name:
            self.icon_name = name
            self.update()

    def set_variant(self, variant: str) -> None:
        if variant != self.variant:
            self.variant = variant
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background, foreground = {"primary": ("primary", "on_primary"), "tonal": ("tonal", "on_tonal")}.get(
            self.variant, (None, "text"))
        painter.setOpacity(1.0 if self.isEnabled() else 0.35)
        if self.isDown():
            painter.setOpacity(0.7)
        if background:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color(background))
            painter.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        inner = int(self.width() * 0.46)
        offset = (self.width() - inner) // 2
        painter.drawPixmap(offset, offset, icon_pixmap(self.icon_name, inner, design.token(foreground)))


class LevelSlider(QWidget):
    """Thick rounded slider with icon and value, as in Android's quick settings."""

    released = Signal(int)

    def __init__(self, icon: str = "", value: int = 0, suffix: str = " %", parent=None):
        super().__init__(parent)
        self.icon_name, self.suffix = icon, suffix
        self.value = value
        self._before = value
        self._origin: QPointF | None = None
        self._dragging = False
        self.setProperty("ownsDrag", True)
        self.setFixedHeight(46)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value: float) -> None:
        if self._origin is None and round(value) != self.value:
            self.value = max(0, min(100, round(value)))
            self.update()

    def _apply(self, x: float) -> None:
        self.value = max(0, min(100, round((x - 20) * 100 / max(1, self.width() - 40))))
        self.update()

    def mousePressEvent(self, event) -> None:
        self._origin, self._before, self._dragging = event.position(), self.value, False

    def mouseMoveEvent(self, event) -> None:
        if self._origin is None:
            return
        offset = event.position() - self._origin
        if abs(offset.x()) > FAR_AWAY:
            return
        if self._dragging or (abs(offset.x()) > 8 and abs(offset.x()) > abs(offset.y())):
            self._dragging = True
            self._apply(event.position().x())

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is None:
            return
        offset = event.position() - self._origin
        self._origin = None
        if abs(offset.x()) > FAR_AWAY or (not self._dragging and offset.manhattanLength() > 16):
            self.value = self._before  # the page was scrolled, nothing was set
            self.update()
            return
        self._apply(event.position().x())
        self.released.emit(self.value)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0, 3, 0, -3)
        track = QPainterPath()
        track.addRoundedRect(rect, 20, 20)
        painter.fillPath(track, color("tonal", 130))
        painter.setClipPath(track)
        edge = 20 + (self.width() - 40) * self.value / 100 if self.value else 0
        fill = QPainterPath()
        fill.addRoundedRect(QRectF(rect.left(), rect.top(), edge + (20 if self.value else 0), rect.height()), 20, 20)
        painter.fillPath(fill, color("primary") if self.isEnabled() else color("text_secondary"))
        painter.setClipping(False)
        if self.icon_name:
            role = "on_primary" if self.value > 6 else "text"
            painter.drawPixmap(14, (self.height() - 22) // 2, icon_pixmap(self.icon_name, 22, design.token(role)))
        role = "on_primary" if self.value > 90 else "text"
        draw_text(painter, rect.adjusted(0, 0, -16, 0), f"{self.value}{self.suffix}", 14, role, True,
                  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


class Dial(QWidget):
    """Thermostat ring: drag the handle to change the target temperature."""

    released = Signal(float)
    START, SPAN = 225, 270  # degrees, clockwise from the lower left

    def __init__(self, parent=None):
        super().__init__(parent)
        self.minimum, self.maximum, self.step = 5.0, 30.0, 0.5
        self.target: float | None = None
        self.current: float | None = None
        self.caption, self.active, self._drag = "", False, False
        self.setMinimumSize(300, 300)

    def configure(self, minimum: float, maximum: float, step: float) -> None:
        self.minimum, self.maximum, self.step = minimum, max(minimum + 1, maximum), step or 0.5

    def set_state(self, target, current, caption: str, active: bool) -> None:
        if not self._drag:
            self.target = target
        self.current, self.caption, self.active = current, caption, active
        self.update()

    def _circle(self) -> tuple[QPointF, float]:
        side = min(self.width(), self.height())
        return QPointF(self.width() / 2, self.height() / 2), side / 2 - 26

    def _angle(self, value: float) -> float:
        share = (max(self.minimum, min(self.maximum, value)) - self.minimum) / (self.maximum - self.minimum)
        return self.START - share * self.SPAN

    def _point(self, value: float, radius: float) -> QPointF:
        center, _radius = self._circle()
        angle = math.radians(self._angle(value))
        return QPointF(center.x() + radius * math.cos(angle), center.y() - radius * math.sin(angle))

    def _apply(self, position: QPointF) -> None:
        center, _radius = self._circle()
        angle = math.degrees(math.atan2(center.y() - position.y(), position.x() - center.x()))
        travelled = (self.START - angle) % 360
        if travelled > self.SPAN:  # in the gap at the bottom: stay at the nearer end
            travelled = self.SPAN if travelled < self.SPAN + 45 else 0
        value = self.minimum + travelled / self.SPAN * (self.maximum - self.minimum)
        grid = max(0.5, self.step)
        self.target = round(max(self.minimum, min(self.maximum, round(value / grid) * grid)), 1)
        self.update()

    def mousePressEvent(self, event) -> None:
        center, radius = self._circle()
        distance = math.hypot(event.position().x() - center.x(), event.position().y() - center.y())
        if self.target is not None and abs(distance - radius) < 40:
            self._drag = True
            self._apply(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._drag:
            self._apply(event.position())

    def mouseReleaseEvent(self, event) -> None:
        if self._drag:
            self._drag = False
            self.released.emit(self.target)

    def nudge(self, direction: int) -> None:
        if self.target is not None:
            step = max(self.step, 0.5)
            self.target = round(max(self.minimum, min(self.maximum, self.target + direction * step)), 1)
            self.update()
            self.released.emit(self.target)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, radius = self._circle()
        box = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        painter.setPen(QPen(color("tile"), 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(box, self.START * 16, -self.SPAN * 16)
        tone = "primary" if self.active else "text_secondary"
        if self.target is not None:
            painter.setPen(QPen(color(tone), 26, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(box, self.START * 16, int((self._angle(self.target) - self.START) * 16))
            painter.setPen(QPen(color(tone), 5))
            painter.setBrush(color("text"))
            painter.drawEllipse(self._point(self.target, radius), 17, 17)
        if self.current is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("text_secondary"))
            painter.drawEllipse(self._point(self.current, radius - 28), 5, 5)
        middle = Qt.AlignmentFlag.AlignCenter
        value = "–" if self.target is None else f"{self.target:.1f}°".replace(".", ",")
        draw_text(painter, QRectF(center.x() - radius, center.y() - 84, radius * 2, 24), self.caption, 17, "text_secondary", False, middle)
        draw_text(painter, QRectF(center.x() - radius, center.y() - 52, radius * 2, 84), value, 68, "text", True, middle)
        if self.current is not None:
            text = f"Aktuell {self.current:.1f}°".replace(".", ",")
            draw_text(painter, QRectF(center.x() - radius, center.y() + 38, radius * 2, 24), text, 17, "text_secondary", False, middle)


class ChipRow(QScrollArea):
    """Horizontally scrollable single choice."""

    chosen = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        from app.ui.shell import enable_touch_scroll

        enable_touch_scroll(self)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.setFixedHeight(48)
        self._options: list[tuple] = []
        self._group: QButtonGroup | None = None

    def set_options(self, options: list[tuple], current=None) -> None:
        """*options* are (value, label) pairs."""
        if options != self._options:
            self._options = list(options)
            host = QWidget()
            row = QHBoxLayout(host)
            row.setContentsMargins(0, 2, 0, 2)
            row.setSpacing(10)
            self._group = QButtonGroup(host)
            for index, (value, label) in enumerate(options):
                chip = QPushButton(str(label).replace("&", "&&"))
                chip.setObjectName("chip")
                chip.setCheckable(True)
                chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                chip.clicked.connect(lambda _checked=False, v=value: self.chosen.emit(v))
                self._group.addButton(chip, index)
                row.addWidget(chip)
            row.addStretch(1)
            self.setWidget(host)
        self._group.setExclusive(False)
        for index, (value, _label) in enumerate(self._options):
            self._group.button(index).setChecked(value == current)
        self._group.setExclusive(current is not None)

    def sizeHint(self) -> QSize:
        return QSize(300, 48)
