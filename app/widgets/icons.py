"""Self-contained vector icon set, drawn with QPainter.

Why not fonts/emoji: Raspberry Pi OS Lite ships no color-emoji or icon font
by default, so Unicode glyphs like the ones used in earlier iterations show
up as empty boxes. Drawing icons as simple vector shapes guarantees crisp,
consistent rendering on every system, at any size, with no font dependency.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

try:
    import qtawesome as qta
except ImportError:  # keep the built-in vector pack usable without optional fonts
    qta = None

ICON_PACKS = {
    "homepanel": "HomePanel Line",
    "fa6s": "Font Awesome 6 Solid",
    "mdi6": "Material Design Icons",
    "ph": "Phosphor",
    "ri": "Remix Icons",
}
_ACTIVE_ICON_PACK = "mdi6"
_ACTIVE_ICON_COLOR = "#F2F6F3"

_ICON_ALIASES = {
    "bulb": {"fa6s": "lightbulb", "mdi6": "lightbulb", "ph": "lightbulb", "ri": "lightbulb-flash-line"},
    "power": {"fa6s": "power-off", "mdi6": "power", "ph": "power", "ri": "shut-down-line"},
    "thermometer": {"fa6s": "temperature-half", "mdi6": "thermometer", "ph": "thermometer", "ri": "temp-hot-line"},
    "gauge": {"fa6s": "gauge-high", "mdi6": "gauge", "ph": "gauge", "ri": "dashboard-3-line"},
    "blinds": {"fa6s": "blinds", "mdi6": "blinds", "ph": "blinds", "ri": "blinds-line"},
    "sun": {"fa6s": "sun", "mdi6": "weather-sunny", "ph": "sun", "ri": "sun-line"},
    "cloud": {"fa6s": "cloud", "mdi6": "weather-cloudy", "ph": "cloud", "ri": "cloud-line"},
    "rain": {"fa6s": "cloud-rain", "mdi6": "weather-rainy", "ph": "cloud-rain", "ri": "rainy-line"},
    "snow": {"fa6s": "snowflake", "mdi6": "weather-snowy", "ph": "snowflake", "ri": "snowflake-line"},
    "storm": {"fa6s": "cloud-bolt", "mdi6": "weather-lightning", "ph": "cloud-lightning", "ri": "thunderstorms-line"},
    "night": {"fa6s": "moon", "mdi6": "weather-night", "ph": "moon", "ri": "moon-line"},
    "clock": {"fa6s": "clock", "mdi6": "clock-outline", "ph": "clock", "ri": "time-line"},
    "camera": {"fa6s": "camera", "mdi6": "camera", "ph": "camera", "ri": "camera-line"},
    "chart": {"fa6s": "chart-line", "mdi6": "chart-line", "ph": "chart-line-up", "ri": "line-chart-line"},
    "battery": {"fa6s": "battery-full", "mdi6": "battery", "ph": "battery-full", "ri": "battery-2-charge-line"},
    "door": {"fa6s": "door-closed", "mdi6": "door", "ph": "door", "ri": "door-closed-line"},
    "star": {"fa6s": "star", "mdi6": "star", "ph": "star", "ri": "star-line"},
    "home": {"fa6s": "house", "mdi6": "home", "ph": "house", "ri": "home-5-line"},
    "sofa": {"fa6s": "couch", "mdi6": "sofa", "ph": "couch", "ri": "sofa-line"},
    "kitchen": {"fa6s": "utensils", "mdi6": "silverware-fork-knife", "ph": "fork-knife", "ri": "restaurant-line"},
    "bed": {"fa6s": "bed", "mdi6": "bed", "ph": "bed", "ri": "hotel-bed-line"},
    "flash": {"fa6s": "bolt", "mdi6": "flash", "ph": "lightning", "ri": "flashlight-line"},
    "list": {"fa6s": "list", "mdi6": "format-list-bulleted", "ph": "list-bullets", "ri": "list-check-3"},
    "gear": {"fa6s": "gear", "mdi6": "cog", "ph": "gear", "ri": "settings-3-line"},
    "media": {"fa6s": "circle-play", "mdi6": "play-circle", "ph": "play-circle", "ri": "play-circle-line"},
    "scene": {"fa6s": "clapperboard", "mdi6": "creation", "ph": "sparkle", "ri": "landscape-line"},
    "drop": {"fa6s": "droplet", "mdi6": "water", "ph": "drop", "ri": "drop-line"},
    "wind": {"fa6s": "wind", "mdi6": "weather-windy", "ph": "wind", "ri": "windy-line"},
    "leaf": {"fa6s": "leaf", "mdi6": "leaf", "ph": "leaf", "ri": "leaf-line"},
    "speaker": {"fa6s": "volume-high", "mdi6": "speaker", "ph": "speaker-high", "ri": "volume-up-line"},
    "wifi": {"fa6s": "wifi", "mdi6": "wifi", "ph": "wifi-high", "ri": "wifi-line"},
    "cpu": {"fa6s": "microchip", "mdi6": "cpu-64-bit", "ph": "cpu", "ri": "cpu-line"},
    "calendar": {"fa6s": "calendar-days", "mdi6": "calendar", "ph": "calendar-dots", "ri": "calendar-line"},
    "shield": {"fa6s": "shield-halved", "mdi6": "shield", "ph": "shield", "ri": "shield-line"},
    "vacuum": {"fa6s": "robot", "mdi6": "robot-vacuum", "ph": "robot", "ri": "robot-line"},
    "fan": {"fa6s": "fan", "mdi6": "fan", "ph": "fan", "ri": "windy-line"},
    "lock": {"fa6s": "lock", "mdi6": "lock", "ph": "lock-key", "ri": "lock-line"},
    "person": {"fa6s": "user", "mdi6": "account", "ph": "user", "ri": "user-line"},
    "coin": {"fa6s": "coins", "mdi6": "cash-multiple", "ph": "coins", "ri": "coins-line"},
    "quote": {"fa6s": "quote-left", "mdi6": "format-quote-open", "ph": "quotes", "ri": "quote-text"},
    "smile": {"fa6s": "face-smile", "mdi6": "emoticon-happy", "ph": "smiley", "ri": "emotion-happy-line"},
    "back": {"fa6s": "arrow-left", "mdi6": "arrow-left", "ph": "arrow-left", "ri": "arrow-left-line"},
    "globe": {"fa6s": "globe", "mdi6": "web", "ph": "globe", "ri": "global-line"},
    "bell": {"fa6s": "bell", "mdi6": "bell-outline", "ph": "bell", "ri": "notification-3-line"},
    "message": {"fa6s": "message", "mdi6": "message-text-outline", "ph": "chat-text", "ri": "message-2-line"},
    "edit": {"fa6s": "pen", "mdi6": "pencil-outline", "ph": "pencil-simple", "ri": "pencil-line"},
    "palette": {"fa6s": "palette", "mdi6": "palette-outline", "ph": "palette", "ri": "palette-line"},
    "apps": {"fa6s": "table-cells", "mdi6": "apps", "ph": "dots-nine", "ri": "apps-2-line"},
    "archive": {"fa6s": "box-archive", "mdi6": "archive-outline", "ph": "archive", "ri": "archive-line"},
    "currency": {"fa6s": "dollar-sign", "mdi6": "currency-usd", "ph": "currency-dollar", "ri": "money-dollar-circle-line"},
}


def set_icon_pack(pack: str) -> str:
    """Select a bundled icon font pack and return the active pack id."""
    global _ACTIVE_ICON_PACK
    _ACTIVE_ICON_PACK = pack if pack in ICON_PACKS else "homepanel"
    return _ACTIVE_ICON_PACK


def set_icon_color(color: str) -> None:
    """Set the foreground used by interface icons without an explicit color."""
    global _ACTIVE_ICON_COLOR
    _ACTIVE_ICON_COLOR = color or "#F2F6F3"

ICON_NAMES: list[str] = [
    "bulb", "power", "thermometer", "gauge", "blinds", "sun", "cloud", "rain",
    "snow", "storm", "night", "clock", "camera", "chart", "battery", "door",
    "star", "home", "sofa", "kitchen", "bed", "flash", "list", "gear",
    "media", "scene", "drop", "wind", "leaf", "speaker",
    "wifi", "cpu", "calendar", "shield", "vacuum", "fan", "lock", "person",
    "coin", "quote", "smile", "currency",
    "back", "bell", "message", "edit", "palette", "apps", "archive", "globe",
    "up", "down", "stop", "minus", "plus", "close", "check", "play", "pause", "next", "previous",
    "shuffle", "volume", "mute", "note", "link", "refresh", "television", "keyboard",
    "printer", "previous_axis", "next_axis",
]


def _pen(color: QColor, width: float = 2.2) -> QPen:
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def paint_icon(painter: QPainter, name: str, rect: QRectF, color: QColor) -> None:
    """Draw `name` centered/scaled inside `rect` using `color`."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    side = min(rect.width(), rect.height())
    cx, cy = rect.center().x(), rect.center().y()
    r = side / 2 * 0.8
    painter.setPen(_pen(color, side * 0.09))
    painter.setBrush(Qt.NoBrush)

    if name == "bulb":
        painter.drawEllipse(QPointF(cx, cy - r * 0.15), r * 0.65, r * 0.65)
        painter.drawLine(QPointF(cx - r * 0.3, cy + r * 0.55), QPointF(cx + r * 0.3, cy + r * 0.55))
        painter.drawLine(QPointF(cx - r * 0.22, cy + r * 0.8), QPointF(cx + r * 0.22, cy + r * 0.8))
    elif name == "power":
        painter.drawRoundedRect(QRectF(cx - r * 0.55, cy - r * 0.15, r * 1.1, r * 1.0), r * 0.15, r * 0.15)
        painter.drawLine(QPointF(cx, cy - r * 0.15), QPointF(cx, cy - r * 0.75))
        painter.drawLine(QPointF(cx - r * 0.3, cy - r * 0.75), QPointF(cx + r * 0.3, cy - r * 0.75))
    elif name == "thermometer":
        painter.drawRoundedRect(QRectF(cx - r * 0.2, cy - r * 0.85, r * 0.4, r * 1.3), r * 0.2, r * 0.2)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy + r * 0.6), r * 0.32, r * 0.32)
    elif name == "gauge":
        painter.drawArc(QRectF(cx - r * 0.75, cy - r * 0.6, r * 1.5, r * 1.5), 30 * 16, 300 * 16)
        painter.drawLine(QPointF(cx, cy), QPointF(cx + r * 0.4, cy - r * 0.35))
    elif name == "blinds":
        for i in range(4):
            y = cy - r * 0.6 + i * (r * 0.4)
            painter.drawLine(QPointF(cx - r * 0.7, y), QPointF(cx + r * 0.7, y))
        painter.drawLine(QPointF(cx - r * 0.7, cy - r * 0.6), QPointF(cx - r * 0.7, cy + r * 0.6))
        painter.drawLine(QPointF(cx + r * 0.7, cy - r * 0.6), QPointF(cx + r * 0.7, cy + r * 0.6))
    elif name in ("sun",):
        painter.drawEllipse(QPointF(cx, cy), r * 0.45, r * 0.45)
        for angle in range(0, 360, 45):
            path = QPainterPath()
            import math
            rad = math.radians(angle)
            path.moveTo(cx + math.cos(rad) * r * 0.65, cy + math.sin(rad) * r * 0.65)
            path.lineTo(cx + math.cos(rad) * r * 0.95, cy + math.sin(rad) * r * 0.95)
            painter.drawPath(path)
    elif name in ("cloud", "storm", "rain", "snow"):
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        path.addEllipse(QPointF(cx - r * 0.35, cy), r * 0.4, r * 0.4)
        path.addEllipse(QPointF(cx + r * 0.15, cy - r * 0.15), r * 0.5, r * 0.5)
        path.addEllipse(QPointF(cx + r * 0.55, cy + r * 0.05), r * 0.35, r * 0.35)
        path.addRect(QRectF(cx - r * 0.35, cy, r * 1.0, r * 0.4))
        painter.drawPath(path.simplified())
        if name == "rain":
            for dx in (-0.2, 0.15, 0.5):
                painter.drawLine(QPointF(cx + r * dx, cy + r * 0.55), QPointF(cx + r * dx - r * 0.1, cy + r * 0.9))
        elif name == "snow":
            for dx in (-0.2, 0.15, 0.5):
                painter.drawEllipse(QPointF(cx + r * dx, cy + r * 0.75), r * 0.05, r * 0.05)
        elif name == "storm":
            bolt = QPainterPath()
            bolt.moveTo(cx + r * 0.1, cy + r * 0.5)
            bolt.lineTo(cx - r * 0.15, cy + r * 0.95)
            bolt.lineTo(cx + r * 0.05, cy + r * 0.85)
            bolt.lineTo(cx - r * 0.1, cy + r * 1.15)
            painter.setBrush(color)
            painter.drawPath(bolt)
    elif name == "night":
        path = QPainterPath()
        path.addEllipse(QRectF(cx - r * 0.6, cy - r * 0.6, r * 1.2, r * 1.2))
        cut = QPainterPath()
        cut.addEllipse(QRectF(cx - r * 0.3, cy - r * 0.75, r * 1.2, r * 1.2))
        painter.drawPath(path.subtracted(cut))
    elif name == "clock":
        painter.drawEllipse(QPointF(cx, cy), r * 0.8, r * 0.8)
        painter.drawLine(QPointF(cx, cy), QPointF(cx, cy - r * 0.45))
        painter.drawLine(QPointF(cx, cy), QPointF(cx + r * 0.35, cy + r * 0.1))
    elif name == "camera":
        painter.drawRoundedRect(QRectF(cx - r * 0.75, cy - r * 0.45, r * 1.5, r * 0.95), r * 0.15, r * 0.15)
        painter.drawEllipse(QPointF(cx, cy + r * 0.02), r * 0.32, r * 0.32)
        painter.drawRect(QRectF(cx - r * 0.25, cy - r * 0.75, r * 0.5, r * 0.3))
    elif name == "chart":
        painter.drawLine(QPointF(cx - r * 0.8, cy + r * 0.8), QPointF(cx + r * 0.8, cy + r * 0.8))
        painter.drawLine(QPointF(cx - r * 0.8, cy + r * 0.8), QPointF(cx - r * 0.8, cy - r * 0.8))
        path = QPainterPath()
        path.moveTo(cx - r * 0.7, cy + r * 0.3)
        path.lineTo(cx - r * 0.25, cy - r * 0.2)
        path.lineTo(cx + r * 0.15, cy + r * 0.1)
        path.lineTo(cx + r * 0.7, cy - r * 0.6)
        painter.drawPath(path)
    elif name == "battery":
        painter.drawRoundedRect(QRectF(cx - r * 0.75, cy - r * 0.45, r * 1.35, r * 0.9), r * 0.15, r * 0.15)
        painter.drawRect(QRectF(cx + r * 0.62, cy - r * 0.18, r * 0.15, r * 0.36))
        painter.setBrush(color)
        painter.drawRect(QRectF(cx - r * 0.6, cy - r * 0.28, r * 0.9, r * 0.56))
    elif name == "door":
        painter.drawRoundedRect(QRectF(cx - r * 0.5, cy - r * 0.85, r * 1.0, r * 1.7), r * 0.08, r * 0.08)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx + r * 0.25, cy), r * 0.08, r * 0.08)
    elif name == "star":
        path = QPainterPath()
        import math
        points = []
        for i in range(10):
            angle = math.radians(-90 + i * 36)
            radius = r * (0.95 if i % 2 == 0 else 0.4)
            points.append(QPointF(cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))
        path.moveTo(points[0])
        for p in points[1:]:
            path.lineTo(p)
        path.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(path)
    elif name == "home":
        path = QPainterPath()
        path.moveTo(cx - r * 0.8, cy + r * 0.1)
        path.lineTo(cx, cy - r * 0.8)
        path.lineTo(cx + r * 0.8, cy + r * 0.1)
        painter.drawPath(path)
        painter.drawRect(QRectF(cx - r * 0.55, cy + r * 0.1, r * 1.1, r * 0.7))
    elif name in ("sofa", "kitchen", "bed"):
        painter.drawRoundedRect(QRectF(cx - r * 0.8, cy - r * 0.1, r * 1.6, r * 0.75), r * 0.15, r * 0.15)
        painter.drawRoundedRect(QRectF(cx - r * 0.8, cy - r * 0.7, r * 1.6, r * 0.55), r * 0.15, r * 0.15)
    elif name == "flash":
        path = QPainterPath()
        path.moveTo(cx + r * 0.15, cy - r * 0.85)
        path.lineTo(cx - r * 0.45, cy + r * 0.15)
        path.lineTo(cx, cy + r * 0.15)
        path.lineTo(cx - r * 0.15, cy + r * 0.85)
        path.lineTo(cx + r * 0.5, cy - r * 0.1)
        path.lineTo(cx + r * 0.05, cy - r * 0.1)
        path.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(path)
    elif name == "list":
        for i, dy in enumerate((-0.5, 0, 0.5)):
            painter.drawEllipse(QPointF(cx - r * 0.7, cy + r * dy), r * 0.08, r * 0.08)
            painter.drawLine(QPointF(cx - r * 0.45, cy + r * dy), QPointF(cx + r * 0.75, cy + r * dy))
    elif name == "gear":
        import math
        outline = QPainterPath()
        for step in range(32):
            radius = r * (0.88 if step % 4 in (0, 1) else 0.64)
            angle = math.radians(step * 11.25 - 5.6)
            point = QPointF(cx + radius * math.cos(angle), cy + radius * math.sin(angle))
            outline.moveTo(point) if step == 0 else outline.lineTo(point)
        outline.closeSubpath()
        painter.drawPath(outline)
        painter.drawEllipse(QPointF(cx, cy), r * 0.26, r * 0.26)
    elif name == "media":
        painter.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        path = QPainterPath()
        path.moveTo(cx - r * 0.25, cy - r * 0.4)
        path.lineTo(cx - r * 0.25, cy + r * 0.4)
        path.lineTo(cx + r * 0.45, cy)
        path.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(path)
    elif name == "scene":
        painter.drawEllipse(QPointF(cx - r * 0.25, cy - r * 0.25), r * 0.5, r * 0.5)
        painter.drawEllipse(QPointF(cx + r * 0.3, cy + r * 0.3), r * 0.35, r * 0.35)
    elif name == "drop":
        path = QPainterPath()
        path.moveTo(cx, cy - r * 0.85)
        path.cubicTo(cx + r * 0.8, cy + r * 0.1, cx + r * 0.5, cy + r * 0.85, cx, cy + r * 0.85)
        path.cubicTo(cx - r * 0.5, cy + r * 0.85, cx - r * 0.8, cy + r * 0.1, cx, cy - r * 0.85)
        painter.drawPath(path)
    elif name == "wind":
        for dy in (-0.3, 0, 0.3):
            painter.drawLine(QPointF(cx - r * 0.8, cy + r * dy), QPointF(cx + r * 0.6, cy + r * dy))
    elif name == "leaf":
        path = QPainterPath()
        path.moveTo(cx - r * 0.7, cy + r * 0.7)
        path.cubicTo(cx - r * 0.9, cy - r * 0.3, cx + r * 0.3, cy - r * 0.9, cx + r * 0.8, cy - r * 0.8)
        path.cubicTo(cx + r * 0.7, cy - r * 0.1, cx + r * 0.1, cy + r * 0.6, cx - r * 0.7, cy + r * 0.7)
        painter.drawPath(path)
    elif name == "speaker":
        painter.drawRoundedRect(QRectF(cx - r * 0.3, cy - r * 0.75, r * 0.6, r * 1.5), r * 0.15, r * 0.15)
        painter.drawEllipse(QPointF(cx, cy - r * 0.4), r * 0.15, r * 0.15)
        painter.drawEllipse(QPointF(cx, cy + r * 0.25), r * 0.22, r * 0.22)
    elif name == "wifi":
        for i, radius in enumerate((0.9, 0.6, 0.3)):
            span = 100 + i * 10
            painter.drawArc(QRectF(cx - r * radius, cy - r * radius, r * radius * 2, r * radius * 2), (90 - span // 2) * 16, span * 16)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy + r * 0.75), r * 0.1, r * 0.1)
    elif name == "cpu":
        painter.drawRoundedRect(QRectF(cx - r * 0.5, cy - r * 0.5, r * 1.0, r * 1.0), r * 0.1, r * 0.1)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(cx - r * 0.22, cy - r * 0.22, r * 0.44, r * 0.44), r * 0.05, r * 0.05)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            painter.drawLine(
                QPointF(cx + dx * r * 0.5, cy + dy * r * 0.5),
                QPointF(cx + dx * r * 0.85, cy + dy * r * 0.85),
            )
    elif name in ("calendar", "holiday"):
        painter.drawRoundedRect(QRectF(cx - r * 0.8, cy - r * 0.6, r * 1.6, r * 1.4), r * 0.12, r * 0.12)
        painter.drawLine(QPointF(cx - r * 0.8, cy - r * 0.15), QPointF(cx + r * 0.8, cy - r * 0.15))
        painter.drawLine(QPointF(cx - r * 0.4, cy - r * 0.75), QPointF(cx - r * 0.4, cy - r * 0.45))
        painter.drawLine(QPointF(cx + r * 0.4, cy - r * 0.75), QPointF(cx + r * 0.4, cy - r * 0.45))
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(cx, cy - r * 0.9)
        path.cubicTo(cx + r * 0.7, cy - r * 0.65, cx + r * 0.7, cy - r * 0.65, cx + r * 0.7, cy - r * 0.2)
        path.cubicTo(cx + r * 0.7, cy + r * 0.55, cx + r * 0.3, cy + r * 0.85, cx, cy + r * 0.95)
        path.cubicTo(cx - r * 0.3, cy + r * 0.85, cx - r * 0.7, cy + r * 0.55, cx - r * 0.7, cy - r * 0.2)
        path.cubicTo(cx - r * 0.7, cy - r * 0.65, cx - r * 0.7, cy - r * 0.65, cx, cy - r * 0.9)
        painter.drawPath(path)
    elif name == "vacuum":
        painter.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy), r * 0.28, r * 0.28)
    elif name == "fan":
        import math
        painter.setBrush(color)
        for i in range(3):
            angle = math.radians(i * 120)
            path = QPainterPath()
            path.moveTo(cx, cy)
            path.quadTo(
                cx + math.cos(angle - 0.4) * r * 0.9, cy + math.sin(angle - 0.4) * r * 0.9,
                cx + math.cos(angle) * r * 0.95, cy + math.sin(angle) * r * 0.95,
            )
            path.quadTo(
                cx + math.cos(angle + 0.4) * r * 0.9, cy + math.sin(angle + 0.4) * r * 0.9,
                cx, cy,
            )
            painter.drawPath(path)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r * 0.15, r * 0.15)
    elif name == "lock":
        painter.drawRoundedRect(QRectF(cx - r * 0.55, cy - r * 0.05, r * 1.1, r * 0.9), r * 0.12, r * 0.12)
        painter.drawArc(QRectF(cx - r * 0.35, cy - r * 0.75, r * 0.7, r * 0.85), 0, 180 * 16)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy + r * 0.35), r * 0.1, r * 0.1)
    elif name == "person":
        painter.drawEllipse(QPointF(cx, cy - r * 0.4), r * 0.32, r * 0.32)
        path = QPainterPath()
        path.moveTo(cx - r * 0.55, cy + r * 0.85)
        path.cubicTo(cx - r * 0.55, cy + r * 0.15, cx + r * 0.55, cy + r * 0.15, cx + r * 0.55, cy + r * 0.85)
        painter.drawPath(path)
    elif name == "coin":
        painter.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        painter.drawEllipse(QPointF(cx, cy), r * 0.55, r * 0.55)
    elif name == "quote":
        painter.setBrush(color)
        for dx in (-0.4, 0.25):
            path = QPainterPath()
            path.moveTo(cx + r * dx, cy - r * 0.3)
            path.cubicTo(cx + r * (dx - 0.35), cy - r * 0.1, cx + r * (dx - 0.35), cy + r * 0.4, cx + r * dx, cy + r * 0.55)
            path.cubicTo(cx + r * (dx + 0.05), cy + r * 0.35, cx + r * (dx + 0.05), cy - r * 0.15, cx + r * dx, cy - r * 0.3)
            painter.drawPath(path)
    elif name == "smile":
        painter.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx - r * 0.3, cy - r * 0.15), r * 0.08, r * 0.08)
        painter.drawEllipse(QPointF(cx + r * 0.3, cy - r * 0.15), r * 0.08, r * 0.08)
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(QRectF(cx - r * 0.45, cy - r * 0.15, r * 0.9, r * 0.7), 200 * 16, 140 * 16)
    elif name == "currency":
        painter.drawArc(QRectF(cx - r * 0.8, cy - r * 0.55, r * 1.2, r * 1.0), 30 * 16, 200 * 16)
        painter.drawArc(QRectF(cx - r * 0.4, cy - r * 0.45, r * 1.2, r * 1.0), 210 * 16, 200 * 16)
    elif name == "back":
        painter.drawLine(QPointF(cx - r * 0.75, cy), QPointF(cx + r * 0.75, cy))
        painter.drawPolyline([QPointF(cx - r * 0.1, cy - r * 0.65), QPointF(cx - r * 0.75, cy), QPointF(cx - r * 0.1, cy + r * 0.65)])
    elif name == "bell":
        body = QPainterPath(QPointF(cx - r * 0.75, cy + r * 0.45))
        body.lineTo(cx + r * 0.75, cy + r * 0.45)
        body.quadTo(cx + r * 0.55, cy + r * 0.2, cx + r * 0.55, cy - r * 0.2)
        body.cubicTo(cx + r * 0.55, cy - r * 1.0, cx - r * 0.55, cy - r * 1.0, cx - r * 0.55, cy - r * 0.2)
        body.quadTo(cx - r * 0.55, cy + r * 0.2, cx - r * 0.75, cy + r * 0.45)
        painter.drawPath(body)
        painter.drawArc(QRectF(cx - r * 0.25, cy + r * 0.45, r * 0.5, r * 0.45), 180 * 16, 180 * 16)
    elif name == "message":
        bubble = QPainterPath()
        bubble.addRoundedRect(QRectF(cx - r * 0.85, cy - r * 0.75, r * 1.7, r * 1.25), r * 0.3, r * 0.3)
        painter.drawPath(bubble)
        painter.drawPolyline([QPointF(cx - r * 0.4, cy + r * 0.5), QPointF(cx - r * 0.4, cy + r * 0.9), QPointF(cx + r * 0.05, cy + r * 0.5)])
        painter.drawLine(QPointF(cx - r * 0.45, cy - r * 0.32), QPointF(cx + r * 0.45, cy - r * 0.32))
        painter.drawLine(QPointF(cx - r * 0.45, cy + r * 0.06), QPointF(cx + r * 0.15, cy + r * 0.06))
    elif name == "edit":
        painter.drawPolygon([QPointF(cx - r * 0.75, cy + r * 0.75), QPointF(cx - r * 0.65, cy + r * 0.25), QPointF(cx + r * 0.35, cy - r * 0.75),
                             QPointF(cx + r * 0.75, cy - r * 0.35), QPointF(cx - r * 0.25, cy + r * 0.65)])
    elif name == "palette":
        painter.drawEllipse(QPointF(cx, cy), r * 0.82, r * 0.82)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        for dx, dy in ((-0.4, -0.15), (0.0, -0.45), (0.4, -0.15), (0.25, 0.35)):
            painter.drawEllipse(QPointF(cx + r * dx, cy + r * dy), r * 0.13, r * 0.13)
    elif name == "apps":
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        for dx in (-0.62, 0.0, 0.62):
            for dy in (-0.62, 0.0, 0.62):
                painter.drawEllipse(QPointF(cx + r * dx, cy + r * dy), r * 0.17, r * 0.17)
    elif name == "globe":
        painter.drawEllipse(QPointF(cx, cy), r * 0.85, r * 0.85)
        painter.drawEllipse(QPointF(cx, cy), r * 0.36, r * 0.85)
        painter.drawLine(QPointF(cx - r * 0.85, cy), QPointF(cx + r * 0.85, cy))
    elif name == "archive":
        painter.drawRoundedRect(QRectF(cx - r * 0.85, cy - r * 0.75, r * 1.7, r * 0.45), r * 0.1, r * 0.1)
        painter.drawRoundedRect(QRectF(cx - r * 0.7, cy - r * 0.3, r * 1.4, r * 1.05), r * 0.1, r * 0.1)
        painter.drawLine(QPointF(cx - r * 0.25, cy + r * 0.05), QPointF(cx + r * 0.25, cy + r * 0.05))
    elif name in ("up", "down"):
        s = -1 if name == "up" else 1
        painter.drawPolyline([QPointF(cx - r * 0.65, cy - s * r * 0.32), QPointF(cx, cy + s * r * 0.35), QPointF(cx + r * 0.65, cy - s * r * 0.32)])
    elif name in ("minus", "plus"):
        painter.drawLine(QPointF(cx - r * 0.7, cy), QPointF(cx + r * 0.7, cy))
        if name == "plus":
            painter.drawLine(QPointF(cx, cy - r * 0.7), QPointF(cx, cy + r * 0.7))
    elif name == "close":
        painter.drawLine(QPointF(cx - r * 0.55, cy - r * 0.55), QPointF(cx + r * 0.55, cy + r * 0.55))
        painter.drawLine(QPointF(cx + r * 0.55, cy - r * 0.55), QPointF(cx - r * 0.55, cy + r * 0.55))
    elif name == "check":
        painter.drawPolyline([QPointF(cx - r * 0.7, cy + r * 0.05), QPointF(cx - r * 0.2, cy + r * 0.55), QPointF(cx + r * 0.7, cy - r * 0.5)])
    elif name in ("play", "stop", "pause", "next", "previous"):
        painter.setBrush(color)
        painter.setPen(_pen(color, side * 0.05))
        if name == "play":
            painter.drawPolygon([QPointF(cx - r * 0.45, cy - r * 0.72), QPointF(cx + r * 0.75, cy), QPointF(cx - r * 0.45, cy + r * 0.72)])
        elif name == "stop":
            painter.drawRoundedRect(QRectF(cx - r * 0.5, cy - r * 0.5, r, r), r * 0.1, r * 0.1)
        elif name == "pause":
            for x in (-0.58, 0.2):
                painter.drawRoundedRect(QRectF(cx + r * x, cy - r * 0.68, r * 0.38, r * 1.36), r * 0.08, r * 0.08)
        else:
            s = 1 if name == "next" else -1
            painter.drawPolygon([QPointF(cx - s * r * 0.65, cy - r * 0.62), QPointF(cx + s * r * 0.35, cy), QPointF(cx - s * r * 0.65, cy + r * 0.62)])
            painter.drawRect(QRectF(cx + s * r * 0.55 - r * 0.07, cy - r * 0.6, r * 0.14, r * 1.2))
    elif name == "shuffle":
        for s in (1, -1):
            path = QPainterPath(QPointF(cx - r * 0.85, cy - s * r * 0.45))
            path.cubicTo(cx, cy - s * r * 0.45, cx, cy + s * r * 0.45, cx + r * 0.8, cy + s * r * 0.45)
            painter.drawPath(path)
            painter.drawPolyline([QPointF(cx + r * 0.5, cy + s * r * 0.45 - r * 0.28), QPointF(cx + r * 0.82, cy + s * r * 0.45),
                                  QPointF(cx + r * 0.5, cy + s * r * 0.45 + r * 0.28)])
    elif name in ("volume", "mute"):
        painter.setBrush(color)
        painter.drawPolygon([QPointF(cx - r * 0.85, cy - r * 0.25), QPointF(cx - r * 0.5, cy - r * 0.25), QPointF(cx - r * 0.05, cy - r * 0.65),
                             QPointF(cx - r * 0.05, cy + r * 0.65), QPointF(cx - r * 0.5, cy + r * 0.25), QPointF(cx - r * 0.85, cy + r * 0.25)])
        painter.setBrush(Qt.NoBrush)
        if name == "volume":
            painter.drawArc(QRectF(cx - r * 0.2, cy - r * 0.35, r * 0.7, r * 0.7), -55 * 16, 110 * 16)
            painter.drawArc(QRectF(cx - r * 0.35, cy - r * 0.65, r * 1.3, r * 1.3), -50 * 16, 100 * 16)
        else:
            painter.drawLine(QPointF(cx + r * 0.32, cy - r * 0.28), QPointF(cx + r * 0.85, cy + r * 0.28))
            painter.drawLine(QPointF(cx + r * 0.85, cy - r * 0.28), QPointF(cx + r * 0.32, cy + r * 0.28))
    elif name == "note":
        painter.drawPolyline([QPointF(cx - r * 0.3, cy + r * 0.55), QPointF(cx - r * 0.3, cy - r * 0.6), QPointF(cx + r * 0.65, cy - r * 0.8), QPointF(cx + r * 0.65, cy + r * 0.35)])
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx - r * 0.53, cy + r * 0.57), r * 0.22, r * 0.18)
        painter.drawEllipse(QPointF(cx + r * 0.42, cy + r * 0.37), r * 0.22, r * 0.18)
    elif name == "link":
        painter.drawRoundedRect(QRectF(cx - r * 0.9, cy - r * 0.32, r * 1.0, r * 0.64), r * 0.32, r * 0.32)
        painter.drawRoundedRect(QRectF(cx - r * 0.1, cy - r * 0.32, r * 1.0, r * 0.64), r * 0.32, r * 0.32)
    elif name == "refresh":
        painter.drawArc(QRectF(cx - r * 0.68, cy - r * 0.68, r * 1.36, r * 1.36), 50 * 16, 290 * 16)
        painter.drawPolyline([QPointF(cx + r * 0.1, cy - r * 0.55), QPointF(cx + r * 0.5, cy - r * 0.5), QPointF(cx + r * 0.52, cy - r * 0.9)])
    elif name == "television":
        painter.drawRoundedRect(QRectF(cx - r * 0.9, cy - r * 0.65, r * 1.8, r * 1.1), r * 0.12, r * 0.12)
        painter.drawLine(QPointF(cx - r * 0.4, cy + r * 0.75), QPointF(cx + r * 0.4, cy + r * 0.75))
    elif name in ("previous_axis", "next_axis"):
        s = -1 if name == "previous_axis" else 1
        painter.drawPolyline([QPointF(cx - s * r * 0.32, cy - r * 0.65), QPointF(cx + s * r * 0.35, cy), QPointF(cx - s * r * 0.32, cy + r * 0.65)])
    elif name == "printer":
        painter.drawRoundedRect(QRectF(cx - r * 0.85, cy - r * 0.85, r * 1.7, r * 1.7), r * 0.16, r * 0.16)
        painter.drawLine(QPointF(cx - r * 0.85, cy - r * 0.42), QPointF(cx + r * 0.85, cy - r * 0.42))
        painter.drawPolyline([QPointF(cx - r * 0.2, cy - r * 0.42), QPointF(cx - r * 0.2, cy - r * 0.18), QPointF(cx, cy + r * 0.05),
                              QPointF(cx + r * 0.2, cy - r * 0.18), QPointF(cx + r * 0.2, cy - r * 0.42)])
        painter.drawLine(QPointF(cx - r * 0.5, cy + r * 0.48), QPointF(cx + r * 0.5, cy + r * 0.48))
    elif name == "keyboard":
        painter.drawRoundedRect(QRectF(cx - r * 0.92, cy - r * 0.6, r * 1.84, r * 1.2), r * 0.16, r * 0.16)
        for dx in (-0.5, 0.0, 0.5):
            painter.drawPoint(QPointF(cx + r * dx, cy - r * 0.18))
        painter.drawLine(QPointF(cx - r * 0.4, cy + r * 0.22), QPointF(cx + r * 0.4, cy + r * 0.22))
    else:
        # generic fallback: rounded square
        painter.drawRoundedRect(QRectF(cx - r * 0.7, cy - r * 0.7, r * 1.4, r * 1.4), r * 0.25, r * 0.25)

    painter.restore()


def _vector_icon_pixmap(name: str, size: int, color: str) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    paint_icon(painter, name, QRectF(0, 0, size, size), QColor(color))
    painter.end()
    return pixmap


def _qtawesome_icon(name: str, color: str) -> QIcon | None:
    if _ACTIVE_ICON_PACK == "homepanel" or qta is None:
        return None
    glyph = _ICON_ALIASES.get(name, {}).get(_ACTIVE_ICON_PACK)
    if not glyph:
        return None
    try:
        return qta.icon(f"{_ACTIVE_ICON_PACK}.{glyph}", color=color)
    except Exception:  # fall back when a bundled font lacks an icon alias
        return None


def icon_pixmap(name: str, size: int = 48, color: str = "#FFFFFF") -> QPixmap:
    if color == "#FFFFFF":
        color = _ACTIVE_ICON_COLOR
    icon = _qtawesome_icon(name, color)
    if icon:
        return icon.pixmap(size, size)
    return _vector_icon_pixmap(name, size, color)


def icon_qicon(name: str, size: int = 48, color: str = "#FFFFFF") -> QIcon:
    if color == "#FFFFFF":
        color = _ACTIVE_ICON_COLOR
    return _qtawesome_icon(name, color) or QIcon(_vector_icon_pixmap(name, size, color))


class IconGlyph(QWidget):
    """A tiny widget that paints a single vector icon, scaling with its size."""

    def __init__(self, name: str = "star", color: str = "#FFFFFF", parent=None):
        super().__init__(parent)
        self.name = name
        self.color = QColor(color)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

    def set_icon(self, name: str) -> None:
        self.name = name
        self.update()

    def set_color(self, color: str) -> None:
        self.color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        icon_qicon(self.name, max(1, min(self.width(), self.height())), self.color.name()).paint(
            painter, self.rect(),
        )
