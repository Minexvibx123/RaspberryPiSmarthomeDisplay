"""Weather: current conditions, the next 24 hours as a curve and seven days."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from app.apps.internet import _WEATHER, _home_location
from app.apps.kit import AppContext, AppPage
from app.core.dates import WEEKDAYS
from app.core.http_fetch import fetch
from app.ui import design
from app.ui.controls import RoundButton, color, draw_text
from app.widgets.icons import icon_pixmap

RAIN = "#5BA8F5"


def icon_for(code, night: bool = False) -> tuple[str, str]:
    code = int(code or 0)
    if code <= 1:
        return ("night", "#C9D3F2") if night else ("sun", "#F2B63C")
    if code in (71, 73, 75, 77, 85, 86):
        return "snow", "#BFE3FF"
    if code >= 95:
        return "storm", "#F2B63C"
    if code >= 51:
        return "rain", RAIN
    return "cloud", "#AEB9C6"


def _short(value) -> str:
    return f"{round(value)}°" if value is not None else "–"


class Panel(QWidget):
    def __init__(self, height: int = 0, parent=None):
        super().__init__(parent)
        self.data: dict = {}
        self.place = ""
        if height:
            self.setFixedHeight(height)

    def set_data(self, data: dict, place: str) -> None:
        self.data, self.place = data, place
        self.update()

    def begin(self) -> QPainter:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("surface"))
        painter.drawRoundedRect(QRectF(self.rect()), 26, 26)
        return painter


class NowPanel(Panel):
    def paintEvent(self, event) -> None:
        painter = self.begin()
        current, daily = self.data.get("current") or {}, self.data.get("daily") or {}
        draw_text(painter, QRectF(26, 18, self.width() - 52, 24), self.place or "Wetter wird geladen …", 17, "text_secondary")
        if not current:
            return
        icon, tone = icon_for(current.get("weather_code"), not current.get("is_day", 1))
        painter.drawPixmap(self.width() - 134, 46, icon_pixmap(icon, 104, tone))
        draw_text(painter, QRectF(24, 46, 230, 96), _short(current.get("temperature_2m")), 82, "text", True)
        draw_text(painter, QRectF(26, 146, self.width() - 52, 28), _WEATHER.get(current.get("weather_code"), "–"), 20, "text", True)
        rows = [("Gefühlt", _short(current.get("apparent_temperature"))),
                ("Wind", f"{round(current.get('wind_speed_10m') or 0)} km/h"),
                ("Feuchte", f"{round(current.get('relative_humidity_2m') or 0)} %")]
        if daily.get("sunrise"):
            rows += [("Sonne", f"{daily['sunrise'][0][-5:]} – {daily['sunset'][0][-5:]}")]
        y, line = 190, max(28, (self.height() - 206) // len(rows))
        for name, value in rows:
            draw_text(painter, QRectF(26, y, 150, line), name, 16, "text_secondary")
            draw_text(painter, QRectF(120, y, self.width() - 146, line), value, 16, "text", True, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            y += line


class HoursPanel(Panel):
    def paintEvent(self, event) -> None:
        painter = self.begin()
        hourly = self.data.get("hourly") or {}
        draw_text(painter, QRectF(22, 12, 300, 22), "Nächste 24 Stunden", 15, "text_secondary", True)
        times = hourly.get("time") or []
        now = (self.data.get("current") or {}).get("time", "")[:13]
        start = next((i for i, t in enumerate(times) if t[:13] >= now), 0)
        temps = (hourly.get("temperature_2m") or [])[start:start + 25]
        if len(temps) < 2 or any(t is None for t in temps):
            return
        rain = (hourly.get("precipitation") or [])[start:start + 25]
        codes = (hourly.get("weather_code") or [])[start:start + 25]
        day = (hourly.get("is_day") or [1] * 200)[start:start + 25]
        left, right, top, bottom = 34, self.width() - 34, 82, self.height() - 34
        low, high = min(temps), max(temps)
        spread = max(2.0, high - low)
        step = (right - left) / (len(temps) - 1)
        points = [QPointF(left + i * step, bottom - 12 - (t - low) / spread * (bottom - top - 18)) for i, t in enumerate(temps)]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color(RAIN, 150))
        for index, amount in enumerate(rain):
            if amount:
                height = min(1.0, amount / 4) * (bottom - top) * 0.7 + 4
                painter.drawRoundedRect(QRectF(points[index].x() - step * 0.32, bottom - height, step * 0.64, height), 4, 4)
        line = QPainterPath(points[0])
        for a, b in zip(points, points[1:]):
            middle = (a.x() + b.x()) / 2
            line.cubicTo(middle, a.y(), middle, b.y(), b.x(), b.y())
        area = QPainterPath(line)
        area.lineTo(points[-1].x(), bottom)
        area.lineTo(points[0].x(), bottom)
        gradient = QLinearGradient(0, top, 0, bottom)
        gradient.setColorAt(0, color("#F2B63C", 90))
        gradient.setColorAt(1, color("#F2B63C", 0))
        painter.fillPath(area, gradient)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(color("#F2B63C"), 3))
        painter.drawPath(line)
        middle = Qt.AlignmentFlag.AlignCenter
        for index in range(0, len(points), 3):
            x = points[index].x()
            draw_text(painter, QRectF(x - 30, points[index].y() - 25, 60, 20), _short(temps[index]), 14, "text", True, middle)
            draw_text(painter, QRectF(x - 30, bottom + 6, 60, 20), times[start + index][11:16], 13, "text_secondary", False, middle)
            icon, tone = icon_for(codes[index], not day[index])
            painter.drawPixmap(int(x - 12), 36, icon_pixmap(icon, 24, tone))


class DaysPanel(Panel):
    def paintEvent(self, event) -> None:
        painter = self.begin()
        daily = self.data.get("daily") or {}
        days = (daily.get("time") or [])[:7]
        if not days:
            return
        lows, highs = daily["temperature_2m_min"][:7], daily["temperature_2m_max"][:7]
        floor, span = min(lows), max(1.0, max(highs) - min(lows))
        line = (self.height() - 20) / len(days)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for index, day in enumerate(days):
            y = 10 + index * line
            name = "Heute" if index == 0 else WEEKDAYS[datetime.fromisoformat(day).weekday()]
            draw_text(painter, QRectF(24, y, 120, line), name, 16, "text", index == 0)
            icon, tone = icon_for(daily["weather_code"][index])
            painter.drawPixmap(150, int(y + line / 2 - 13), icon_pixmap(icon, 26, tone))
            amount = daily["precipitation_sum"][index] or 0
            draw_text(painter, QRectF(188, y, 84, line), f"{amount:.1f} mm".replace(".", ",") if amount >= 0.1 else "", 14, RAIN)
            draw_text(painter, QRectF(268, y, 52, line), _short(lows[index]), 16, "text_secondary", False, right)
            start, end = 336, self.width() - 82
            bar = QRectF(start, y + line / 2 - 4, end - start, 8)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("tile"))
            painter.drawRoundedRect(bar, 4, 4)
            a, b = (lows[index] - floor) / span, (highs[index] - floor) / span
            gradient = QLinearGradient(bar.left(), 0, bar.right(), 0)
            gradient.setColorAt(0, color("#5BA8F5"))
            gradient.setColorAt(1, color("#F2B63C"))
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(bar.left() + a * bar.width(), bar.top(), max(10, (b - a) * bar.width()), 8), 4, 4)
            draw_text(painter, QRectF(self.width() - 74, y, 50, line), _short(highs[index]), 16, "text", True, right)


class WeatherPage(AppPage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Wetter", parent)
        self.ctx = ctx
        self.root.setContentsMargins(24, 0, 24, 8)
        head = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Anderen Ort suchen")
        self.search.returnPressed.connect(self._find)
        head.addWidget(self.search, 1)
        head.addWidget(RoundButton("home", self._home, 48, "tonal", "Zuhause"))
        head.addWidget(RoundButton("refresh", self.load, 48, "tonal", "Aktualisieren"))
        self.root.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.now, self.hours, self.days = NowPanel(), HoursPanel(), DaysPanel()
        self.now.setFixedWidth(370)
        right = QVBoxLayout()
        right.setSpacing(14)
        right.addWidget(self.hours, 5)
        right.addWidget(self.days, 6)
        row.addWidget(self.now)
        row.addLayout(right, 1)
        self.root.addLayout(row, 1)
        self.load()

    def _error(self, text: str) -> None:
        self.now.set_data({}, text)

    def _show(self, data: dict, place: str) -> None:
        for panel in (self.now, self.hours, self.days):
            panel.set_data(data, place)

    def load(self) -> None:
        lat, lon, place = _home_location(self.ctx)
        fetch("https://api.open-meteo.com/v1/forecast", lambda data: self._show(data, place),
              lambda _error: self._error("Wetter gerade nicht verfügbar"), params={
                  "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
                  "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day",
                  "hourly": "temperature_2m,precipitation,weather_code,is_day",
                  "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset"})

    def _home(self) -> None:
        self.ctx.save("lat", None)
        self.load()

    def _find(self) -> None:
        name = self.search.text().strip()
        if name:
            fetch("https://geocoding-api.open-meteo.com/v1/search", self._found, lambda _error: self._error("Suche fehlgeschlagen"),
                  params={"name": name, "count": 1, "language": "de"})

    def _found(self, data: dict) -> None:
        results = data.get("results") or []
        if not results:
            self._error("Ort nicht gefunden")
            return
        first = results[0]
        for key, value in (("lon", first["longitude"]), ("place", first["name"]), ("lat", first["latitude"])):
            self.ctx.save(key, value)
        self.search.clear()
        self.load()
