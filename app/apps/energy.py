"""Energy: animated live flow between sun, grid, battery and house, plus the statistics."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app.apps.kit import AppContext, number
from app.apps.rooms import LivePage, registry_of
from app.core.registry import nice_name
from app.ui import design
from app.ui.controls import ChipRow, color, draw_text
from app.widgets.icons import icon_pixmap

ROLES = {"solar": "Solar", "import": "Netzbezug", "export": "Einspeisung", "house": "Hausverbrauch", "soc": "Akkustand"}
_WORDS = {
    "solar": (("solar_leistung_gesamt", "solar_power", "pv_leistung", "pv_power", "solar_leistung"), ("next", "forecast", "production_now")),
    "import": (("leistung_bezug", "bezug_leistung", "grid_import", "netzbezug", "power_from_grid"), ()),
    "export": (("leistung_einspeisung", "einspeisung_leistung", "grid_export", "power_to_grid"), ()),
    "house": (("verbrauch_leistung", "hausverbrauch", "house_power", "home_power", "load_power"), ()),
    "soc": (("bat_zustand", "battery_soc", "akkustand", "batterie_soc", "state_of_charge"), ()),
}
COLORS = {"solar": "#F2B63C", "grid": "#5BA8F5", "battery": "#4CC38A", "house": "#B58CF0"}


def candidates(entities: list, role: str) -> list:
    units = ("%",) if role == "soc" else ("W", "kW")
    return [e for e in entities if e.domain == "sensor" and e.attributes.get("unit_of_measurement") in units]


def detect(entities: list, role: str) -> str:
    words, excluded = _WORDS[role]
    found = [e for e in candidates(entities, role) if not any(x in e.entity_id for x in excluded)]
    for word in words:
        for entity in found:
            if word in entity.entity_id:
                return entity.entity_id
    return ""


def watts(entity) -> float | None:
    value = number(entity) if entity else None
    if value is not None and entity.attributes.get("unit_of_measurement") == "kW":
        value *= 1000
    return value


def power_text(value: float | None) -> str:
    if value is None:
        return "–"
    return f"{value / 1000:.2f} kW".replace(".", ",") if abs(value) >= 1000 else f"{value:.0f} W"


def balance(solar, imported, exported, house) -> dict[str, float]:
    """Battery power from the balance: positive charges, negative discharges."""
    solar, imported, exported = max(0, solar or 0), max(0, imported or 0), max(0, exported or 0)
    if house is None:
        return {"solar": solar, "import": imported, "export": exported, "house": max(0, solar + imported - exported), "battery": 0}
    battery = solar + imported - exported - house
    # sensors are read at slightly different moments; small differences are noise
    if abs(battery) < max(60, 0.12 * max(solar, house)):
        battery = 0
    return {"solar": solar, "import": imported, "export": exported, "house": house, "battery": battery}


class FlowView(QWidget):
    """Four nodes with moving dots; the timer only runs while the page is visible."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: dict[str, float] = {}
        self.soc: float | None = None
        self.has_battery = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(360)

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def set_values(self, values: dict, soc: float | None) -> None:
        self.values, self.soc = values, soc
        self.has_battery = soc is not None or bool(values.get("battery"))
        self.update()

    def _links(self) -> list[tuple[str, str, float]]:
        v = self.values
        battery = v.get("battery", 0)
        sun_to_battery = min(max(0, battery), v.get("solar", 0))
        sun_to_grid = min(v.get("export", 0), max(0, v.get("solar", 0) - sun_to_battery))
        return [
            ("solar", "house", max(0, v.get("solar", 0) - sun_to_battery - sun_to_grid)),
            ("solar", "battery", sun_to_battery), ("solar", "grid", sun_to_grid),
            ("grid", "house", v.get("import", 0)), ("battery", "house", max(0, -battery)),
        ]

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height, radius = self.width(), self.height(), 66
        center = QPointF(width / 2, height / 2)
        spread = min(width / 2 - radius - 12, 330)
        nodes = {"solar": QPointF(center.x(), radius + 8), "grid": QPointF(center.x() - spread, center.y()),
                 "house": QPointF(center.x() + spread, center.y())}
        if self.has_battery:
            nodes["battery"] = QPointF(center.x(), height - radius - 8)
        for start, end, power in self._links():
            if start not in nodes or end not in nodes:
                continue
            path = QPainterPath(nodes[start])
            path.quadTo(center, nodes[end])
            active = power >= 5
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color(COLORS[start], 110) if active else color("tile"), 4))
            painter.drawPath(path)
            if active:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(COLORS[start]))
                dots = 2 + min(3, int(power / 900))
                for index in range(dots):
                    painter.drawEllipse(path.pointAtPercent((self._phase + index / dots) % 1.0), 6, 6)
        v = self.values
        importing = v.get("import", 0) >= v.get("export", 0)
        battery = v.get("battery", 0)
        texts = {
            "solar": ("sun", power_text(v.get("solar")), "Solar"),
            "grid": ("flash", power_text(v.get("import") if importing else v.get("export")), "Netzbezug" if importing else "Einspeisung"),
            "house": ("home", power_text(v.get("house")), "Haus"),
            "battery": ("battery", "–" if self.soc is None else f"{self.soc:.0f} %",
                        f"Lädt {power_text(battery)}" if battery > 0 else f"Gibt {power_text(-battery)}" if battery < 0 else "Akku"),
        }
        middle = Qt.AlignmentFlag.AlignCenter
        for name, point in nodes.items():
            icon, value, label = texts[name]
            box = QRectF(point.x() - radius, point.y() - radius, radius * 2, radius * 2)
            painter.setBrush(color("surface"))
            painter.setPen(QPen(color(COLORS[name], 90), 5))
            painter.drawEllipse(box)
            if name == "battery" and self.soc is not None:
                painter.setPen(QPen(color(COLORS[name]), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawArc(box, 90 * 16, int(-3.6 * 16 * self.soc))
            painter.drawPixmap(int(point.x() - 14), int(point.y() - 47), icon_pixmap(icon, 28, COLORS[name]))
            draw_text(painter, QRectF(box.left() + 6, point.y() - 14, box.width() - 12, 28), value, 21, "text", True, middle)
            draw_text(painter, QRectF(box.left() + 12, point.y() + 15, box.width() - 24, 20), label, 13, "text_secondary", False, middle)


class Tile(QWidget):
    """Value with caption, used for the summary row."""

    def __init__(self, icon: str, caption: str, tone: str = "primary", parent=None):
        super().__init__(parent)
        self.icon_name, self.caption, self.tone, self.value = icon, caption, tone, "–"
        self.setMinimumHeight(74)

    def set_value(self, value: str, caption: str | None = None) -> None:
        self.value, self.caption = value, caption or self.caption
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("surface"))
        painter.drawRoundedRect(QRectF(self.rect()), 22, 22)
        role = design.token(self.tone) if not self.tone.startswith("#") else self.tone
        painter.drawPixmap(18, (self.height() - 28) // 2, icon_pixmap(self.icon_name, 28, role))
        area = QRectF(60, 0, self.width() - 70, self.height())
        draw_text(painter, area.adjusted(0, 12, 0, -34), self.value, 21, "text", True)
        draw_text(painter, area.adjusted(0, 40, 0, -10), self.caption, 13, "text_secondary")


class EnergyPage(LivePage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Energie", ctx, parent)
        from app.widgets.energy_dashboard import EnergyDashboardWidget

        self.root.setContentsMargins(24, 0, 24, 8)
        head = QHBoxLayout()
        self.tabs = ChipRow()
        self.tabs.chosen.connect(self._show)
        assign = QPushButton("Sensoren zuordnen")
        assign.setObjectName("chip")
        assign.clicked.connect(lambda _checked=False: self._assign())
        head.addWidget(self.tabs, 1)
        head.addWidget(assign)
        self.root.addLayout(head)
        self.pages = QStackedWidget()
        live = QWidget()
        layout = QVBoxLayout(live)
        layout.setContentsMargins(0, 0, 0, 0)
        self.flow = FlowView()
        layout.addWidget(self.flow, 1)
        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.own = Tile("leaf", "Eigenversorgung gerade", COLORS["battery"])
        self.top = [Tile("power", "Verbraucher") for _ in range(3)]
        for tile in (self.own, *self.top):
            tiles.addWidget(tile, 1)
        layout.addLayout(tiles)
        self.pages.addWidget(live)
        statistics = EnergyDashboardWidget(-1001, {"name": "Energie"}, ctx.state_manager)
        # the page already has a title and a live view; the small print is made for tiles
        for label in statistics.findChildren(QLabel):
            if label is statistics.live_label:
                label.hide()
            elif label.text() == "Energie":
                label.setText("Bilanz")
        for label in (statistics.devices_label, statistics.chart_caption, statistics.status_label):
            label.setStyleSheet("font-size: 14px; border: none; background: transparent;")
        self.pages.addWidget(statistics)
        self.root.addWidget(self.pages, 1)
        self._show(0)
        self.roles = self._resolve()
        self.sync()

    def _show(self, index: int) -> None:
        self.tabs.set_options([(0, "Live"), (1, "Statistik")], index)
        self.pages.setCurrentIndex(index)

    def _resolve(self) -> dict[str, str]:
        chosen = self.ctx.load("roles", {}) or {}
        entities = self.ctx.entities()
        return {role: chosen.get(role) or detect(entities, role) for role in ROLES}

    def _assign(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Sensoren zuordnen")
        dialog.setMinimumWidth(720)
        form, combos = QFormLayout(dialog), {}
        for role, name in ROLES.items():
            combo = QComboBox()
            combo.addItem("Automatisch", "")
            for entity in sorted(candidates(self.ctx.entities(), role), key=lambda e: e.friendly_name.casefold()):
                combo.addItem(entity.friendly_name, entity.entity_id)
            combo.setCurrentIndex(max(0, combo.findData((self.ctx.load("roles", {}) or {}).get(role, ""))))
            combos[role] = combo
            form.addRow(name, combo)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.ctx.save("roles", {role: combo.currentData() for role, combo in combos.items()})
            self.roles = self._resolve()
            self.sync()

    def watches(self, entity_id: str) -> bool:
        return entity_id.startswith("sensor.")

    def sync(self) -> None:
        if not any(self.roles.values()):
            self.roles = self._resolve()  # opened before the states were loaded
        get = self.ctx.state_manager.get_entity
        value = {role: watts(get(entity_id)) if entity_id else None for role, entity_id in self.roles.items() if role != "soc"}
        soc = number(get(self.roles["soc"])) if self.roles["soc"] and get(self.roles["soc"]) else None
        flows = balance(value["solar"], value["import"], value["export"], value["house"])
        self.flow.set_values(flows, soc)
        share = 100 * (1 - min(1, flows["import"] / flows["house"])) if flows["house"] else 0
        self.own.set_value(f"{share:.0f} %")
        # total and forecast sensors are no consumers
        skip = ("solar", "bezug", "einspeisung", "production", "verbrauch", "grid", "bat_")
        used = [(watts(e) or 0, e) for e in self.ctx.entities() if e.domain == "sensor"
                and e.attributes.get("device_class") == "power" and not any(word in e.entity_id for word in skip)]
        used = sorted((item for item in used if item[0] >= 1), key=lambda item: -item[0])
        for index, tile in enumerate(self.top):
            tile.setVisible(index < len(used))
            if index < len(used):
                name = nice_name(used[index][1], registry_of(self.ctx)).replace("Leistung", "").strip()
                name = name.replace("Sensor", "Steckdose") if name.startswith("Sensor") else name
                tile.set_value(power_text(used[index][0]), name)
