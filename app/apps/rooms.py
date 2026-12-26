"""Rooms: everything in one room on one page. Also the climate app with its dial."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.apps.home import _SWITCH_NOISE, _text
from app.apps.kit import AppContext, AppPage, card, number, tr
from app.core.registry import distinct_names, nice_name
from app.ui import design
from app.ui.controls import ChipRow, Dial, ElidedLabel, LevelSlider, RoundButton, color, draw_text
from app.ui.shell import clear_layout, enable_touch_scroll
from app.widgets.icons import icon_pixmap

ORDER = ["light", "cover", "climate", "media_player", "switch"]
_ROOM_ICONS = (("wohn", "sofa"), ("küche", "kitchen"), ("bad", "drop"), ("schlaf", "bed"), ("zimmer", "bed"),
               ("garage", "door"), ("terras", "leaf"), ("garten", "leaf"), ("heiz", "thermometer"), ("party", "media"))
MODES = {"heat": "Heizen", "cool": "Kühlen", "auto": "Automatik", "heat_cool": "Auto", "dry": "Trocknen",
         "fan_only": "Lüften", "off": "Aus"}
FAN = {"auto": "Auto", "quiet": "Leise", "low": "Niedrig", "medlow": "Mittel −", "medium": "Mittel", "medhigh": "Mittel +",
       "high": "Hoch", "strong": "Turbo"}


def registry_of(ctx: AppContext):
    return getattr(ctx.state_manager, "home_registry", None)


def degrees(value) -> str:
    return "–" if value is None else f"{float(value):.1f}°".replace(".", ",")


class LivePage(AppPage):
    """App page that refreshes at most four times a second when a watched entity changes."""

    def __init__(self, title: str, ctx: AppContext, parent=None):
        super().__init__(title, parent)
        self.ctx = ctx
        self._live = QTimer(self)
        self._live.setSingleShot(True)
        self._live.setInterval(250)
        self._live.timeout.connect(self.sync)
        if ctx.state_manager:
            ctx.state_manager.entity_updated.connect(self._entity_changed)
            ctx.state_manager.entities_loaded.connect(self._live.start)

    def watches(self, entity_id: str) -> bool:
        return True

    def _entity_changed(self, entity_id: str, _state) -> None:
        if not self._live.isActive() and self.watches(entity_id):
            self._live.start()

    def sync(self) -> None:
        raise NotImplementedError

    def call(self, entity_id: str, service: str, data: dict | None = None, domain: str = "") -> None:
        self.ctx.call([{"domain": domain or entity_id.split(".")[0], "service": service,
                        "entity_id": entity_id, "data": data or {}}])


class DeviceCard(QFrame):
    """Card for one entity; the controls depend on its domain."""

    ICONS = {"light": "bulb", "switch": "power", "cover": "blinds", "climate": "thermometer", "media_player": "speaker"}

    def __init__(self, page: LivePage, entity_id: str, name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("appCard")
        self.page, self.entity_id, self.domain = page, entity_id, entity_id.split(".")[0]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 14, 13)
        layout.setSpacing(9)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.button = RoundButton(self.ICONS.get(self.domain, "power"), self._primary, 48, label=name)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.name, self.status = ElidedLabel(name), ElidedLabel()
        self.name.setObjectName("cardTitle")
        self.status.setObjectName("cardMuted")
        texts.addWidget(self.name)
        texts.addWidget(self.status)
        head.addWidget(self.button)
        head.addLayout(texts, 1)
        layout.addLayout(head)
        self.slider: LevelSlider | None = None
        if self.domain == "cover":
            for icon, service in (("up", "open_cover"), ("stop", "stop_cover"), ("down", "close_cover")):
                head.addWidget(RoundButton(icon, lambda s=service: page.call(entity_id, s), 44, label=service))
            self._add_slider(layout, "blinds", lambda v: page.call(entity_id, "set_cover_position", {"position": v}))
        elif self.domain == "climate":
            head.addWidget(RoundButton("minus", lambda: self._temperature(-1), 44, label="Kälter"))
            self.target = QLabel()
            self.target.setObjectName("sectionTitle")
            self.target.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.target.setMinimumWidth(66)
            head.addWidget(self.target)
            head.addWidget(RoundButton("plus", lambda: self._temperature(1), 44, label="Wärmer"))
        elif self.domain == "media_player":
            head.addWidget(RoundButton("next", lambda: page.call(entity_id, "media_next_track"), 44, "plain", "Weiter"))
            self._add_slider(layout, "volume", lambda v: page.call(entity_id, "volume_set", {"volume_level": v / 100}))
        elif self.domain == "light":
            entity = page.ctx.state_manager.get_entity(entity_id)
            modes = entity.attributes.get("supported_color_modes") or [] if entity else []
            if any(mode != "onoff" for mode in modes):
                self._add_slider(layout, "sun", self._brightness)
        layout.addStretch(1)

    def _add_slider(self, layout, icon: str, callback) -> None:
        self.slider = LevelSlider(icon)
        self.slider.released.connect(callback)
        layout.addWidget(self.slider)

    def _brightness(self, value: int) -> None:
        self.page.call(self.entity_id, "turn_on" if value else "turn_off", {"brightness_pct": value} if value else {})

    def _entity(self):
        return self.page.ctx.state_manager.get_entity(self.entity_id)

    def _primary(self) -> None:
        entity = self._entity()
        if entity is None:
            return
        service = {"cover": "close_cover" if entity.state == "open" else "open_cover", "media_player": "media_play_pause",
                   "climate": "turn_on" if entity.state == "off" else "turn_off"}.get(self.domain, "toggle")
        self.page.call(self.entity_id, service)

    def _temperature(self, direction: int) -> None:
        entity = self._entity()
        value = entity.attributes.get("temperature") if entity else None
        if value is not None:
            a = entity.attributes
            target = max(a.get("min_temp", 5), min(a.get("max_temp", 30), float(value) + direction * 0.5))
            self.page.call(self.entity_id, "set_temperature", {"temperature": round(target, 1)})

    def sync(self) -> None:
        entity = self._entity()
        if entity is None:
            return
        a, state = entity.attributes, entity.state
        reachable = state not in ("unavailable", "unknown")
        active = state in ("on", "playing", "opening", "closing") or (self.domain == "climate" and reachable and state != "off")
        text = tr(state)
        if self.domain == "cover" and a.get("current_position") is not None:
            text += f" · {a['current_position']} %"
            self.slider.set_value(a["current_position"])
        elif self.domain == "climate":
            text = f"{MODES.get(state, tr(state))} · aktuell {degrees(a.get('current_temperature'))}"
            self.target.setText(degrees(a.get("temperature")))
        elif self.domain == "media_player":
            title = a.get("media_title") or a.get("media_channel") or a.get("source")
            text += f" · {title}" if title else ""
            self.slider.set_value((a.get("volume_level") or 0) * 100)
            self.button.set_icon("pause" if state == "playing" else "play")
        elif self.slider is not None:
            self.slider.set_value((a.get("brightness") or 0) / 2.55 if state == "on" else 0)
        self.status.setText(text)
        self.button.set_variant("primary" if active else "tonal")
        self.setEnabled(reachable or self.domain == "media_player")


class RoomRow(QPushButton):
    def __init__(self, name: str, callback, parent=None):
        super().__init__(parent)
        self.room, self.info, self.lit = name, "", False
        folded = name.casefold()
        self.icon_name = next((icon for word, icon in _ROOM_ICONS if word in folded), "home")
        self.setObjectName("settingsRow")
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(name)
        self.clicked.connect(lambda _checked=False: callback(name))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(18, (self.height() - 26) // 2, icon_pixmap(self.icon_name, 26, design.token("text")))
        width = self.width() - 88
        draw_text(painter, QRectF(58, 7, width, 24), self.room, 16, "text", True)
        draw_text(painter, QRectF(58, 29, width, 20), self.info, 13, "text_secondary")
        if self.lit:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("primary"))
            painter.drawEllipse(self.width() - 27, self.height() // 2 - 5, 10, 10)


class RoomsPage(LivePage):
    OTHER = "Weitere Geräte"

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Räume", ctx, parent)
        self.registry = registry_of(ctx)
        self.rooms: dict[str, list[str]] = {}
        self.climate: dict[str, tuple[str, str]] = {}
        self.current = ""
        self.cards: list[DeviceCard] = []
        self.rows: dict[str, RoomRow] = {}
        self.root.setContentsMargins(20, 0, 20, 8)
        columns = QHBoxLayout()
        columns.setSpacing(18)
        self.root.addLayout(columns, 1)
        self.menu_scroll = enable_touch_scroll(QScrollArea())
        self.menu_scroll.setWidgetResizable(True)
        self.menu_scroll.setFixedWidth(270)
        columns.addWidget(self.menu_scroll)
        right = QVBoxLayout()
        head = QHBoxLayout()
        self.heading, self.values = QLabel(), QLabel()
        self.heading.setObjectName("screenTitle")
        self.values.setObjectName("statusMuted")
        self.all_off = QPushButton("Lichter aus")
        self.all_off.setObjectName("chip")
        self.all_off.clicked.connect(lambda _checked=False: self._lights_off())
        head.addWidget(self.heading)
        head.addWidget(self.values, 1)
        head.addWidget(self.all_off)
        right.addLayout(head)
        self.scroll = enable_touch_scroll(QScrollArea())
        self.scroll.setWidgetResizable(True)
        right.addWidget(self.scroll, 1)
        columns.addLayout(right, 1)
        if self.registry:
            self.registry.changed.connect(self.rebuild)
        self.rebuild()

    def watches(self, entity_id: str) -> bool:
        return entity_id.split(".")[0] in ORDER or entity_id.startswith("sensor.")

    def _collect(self) -> None:
        self.rooms, self.climate, sensors = {}, {}, {}
        for entity in self.ctx.entities():
            entity_id = entity.entity_id
            if not self.registry.is_control(entity_id) or entity_id not in self.registry.entities:
                continue
            area = self.registry.area_of(entity_id)
            kind = entity.attributes.get("device_class")
            if entity.domain == "sensor":
                if kind in ("temperature", "humidity") and area and number(entity) is not None:
                    device = self.registry.entities[entity_id].get("device_id") or entity_id
                    sensors.setdefault((area, device), {})[kind] = entity_id
                continue
            if entity.domain not in ORDER or (entity.domain == "switch" and any(n in _text(entity) for n in _SWITCH_NOISE)):
                continue
            if entity.domain == "media_player" and not entity.attributes.get("source_list"):
                continue  # wall displays report a player that cannot play anything
            self.rooms.setdefault(area or self.OTHER, []).append(entity_id)
        # Only a device that measures both describes the air in a room; single
        # temperature sensors sit in boilers and storage tanks.
        for (area, _device), found in sorted(sensors.items()):
            if len(found) == 2:
                self.climate.setdefault(area, (found["temperature"], found["humidity"]))

    def rebuild(self) -> None:
        host = QWidget()
        menu = QVBoxLayout(host)
        menu.setContentsMargins(0, 0, 0, 0)
        menu.setSpacing(4)
        self.rows = {}
        if self.registry is None or not self.registry.ready:
            error = self.registry.error if self.registry else ""
            self.heading.setText("Räume werden geladen …" if not error else "Räume nicht verfügbar")
            self.values.setText(error)
            self.all_off.hide()
            self.menu_scroll.setWidget(host)
            return
        self._collect()
        names = sorted(self.rooms, key=lambda name: (name == self.OTHER, name.casefold()))
        for name in names:
            self.rows[name] = RoomRow(name, self.show_room)
            menu.addWidget(self.rows[name])
        menu.addStretch(1)
        self.menu_scroll.setWidget(host)
        if names:
            wanted = self.current or self.ctx.load("room", "")
            self.show_room(wanted if wanted in self.rooms else names[0], remember=False)
        else:
            self.heading.setText("Noch keine Räume")
            self.values.setText("Ordne Geräte in Home Assistant einem Bereich zu.")

    def show_room(self, name: str, remember: bool = True) -> None:
        self.current = name
        self.heading.setText(name)
        for room, row in self.rows.items():
            row.setChecked(room == name)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 4, 6, 12)
        grid.setSpacing(12)
        entities = [self.ctx.state_manager.get_entity(e) for e in self.rooms[name]]
        entities = sorted((e for e in entities if e), key=lambda e: (ORDER.index(e.domain), e.friendly_name.casefold()))
        names = distinct_names(entities, self.registry)
        # inside a room its name is redundant: "Thermostat Wohnzimmer" -> "Thermostat"
        self.cards = [DeviceCard(self, e.entity_id, names[e.entity_id].removesuffix(f" {name}")) for e in entities]
        for index, item in enumerate(self.cards):
            grid.addWidget(item, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(len(self.cards), 1)
        self.scroll.setWidget(host)
        if remember and self.ctx.load("room", "") != name:
            self.ctx.save("room", name)
        self.sync()

    def _lights(self, name: str) -> list:
        entities = (self.ctx.state_manager.get_entity(e) for e in self.rooms.get(name, []))
        return [e for e in entities if e and e.state == "on" and (e.domain == "light" or (
            e.domain == "switch" and any(w in _text(e) for w in ("licht", "lampe", "leuchte"))))]

    def _lights_off(self) -> None:
        self.ctx.call([{"domain": e.domain, "service": "turn_off", "entity_id": e.entity_id, "data": {}}
                       for e in self._lights(self.current)])

    def _values(self, name: str) -> str:
        parts = []
        for entity_id, unit in zip(self.climate.get(name, ()), ("°", " %")):
            entity = self.ctx.state_manager.get_entity(entity_id) if entity_id else None
            value = number(entity) if entity else None
            if value is not None:
                parts.append(degrees(value) if unit == "°" else f"{value:.0f} %")
        if not parts:
            for entity_id in self.rooms.get(name, []):
                entity = self.ctx.state_manager.get_entity(entity_id)
                if entity and entity.domain == "climate" and entity.attributes.get("current_temperature") is not None:
                    return degrees(entity.attributes["current_temperature"])
        return "  ·  ".join(parts)

    def sync(self) -> None:
        for item in self.cards:
            item.sync()
        for name, row in self.rows.items():
            on = len(self._lights(name))
            values = self._values(name)
            row.info = " · ".join(p for p in (values.replace("  ", " "), f"{on} Licht an" if on == 1 else f"{on} Lichter an" if on else "") if p) \
                or ("1 Gerät" if len(self.rooms[name]) == 1 else f"{len(self.rooms[name])} Geräte")
            row.lit = bool(on)
            row.update()
        if self.current:
            self.values.setText(self._values(self.current))
            self.all_off.setVisible(bool(self._lights(self.current)))


class ClimatePage(LivePage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Heizung & Klima", ctx, parent)
        self.registry = registry_of(ctx)
        self.root.setContentsMargins(24, 0, 24, 8)
        self.chips = ChipRow()
        self.chips.chosen.connect(self.show_device)
        self.root.addWidget(self.chips)
        row = QHBoxLayout()
        row.setSpacing(28)
        self.root.addLayout(row, 1)
        self.minus = RoundButton("minus", lambda: self.dial.nudge(-1), 68, label="Kälter")
        self.plus = RoundButton("plus", lambda: self.dial.nudge(1), 68, label="Wärmer")
        self.dial = Dial()
        self.dial.released.connect(self._set_temperature)
        row.addWidget(self.minus)
        row.addWidget(self.dial, 5)
        row.addWidget(self.plus)
        panel, side = card()
        self.name = QLabel()
        self.name.setObjectName("sectionTitle")
        self.info = QLabel()
        self.info.setObjectName("cardMuted")
        self.info.setWordWrap(True)
        side.addWidget(self.name)
        side.addWidget(self.info)
        self.mode_grid, self.fan_title, self.fan_grid = QGridLayout(), QLabel("Gebläse"), QGridLayout()
        self.fan_title.setObjectName("cardMuted")
        side.addLayout(self.mode_grid)
        side.addWidget(self.fan_title)
        side.addLayout(self.fan_grid)
        side.addStretch(1)
        panel.setMinimumWidth(380)
        row.addWidget(panel, 4)
        self.current = ctx.load("device", "")
        self._built = None
        if self.registry:
            self.registry.changed.connect(self.sync)
        self.sync()

    def watches(self, entity_id: str) -> bool:
        return entity_id.startswith("climate.")

    def show_device(self, entity_id: str) -> None:
        self.current = entity_id
        self.ctx.save("device", entity_id)
        self.sync()

    def _set_temperature(self, value: float) -> None:
        self.call(self.current, "set_temperature", {"temperature": value})

    def _choices(self, grid: QGridLayout, values: list, names: dict, active, service: str, key: str) -> None:
        clear_layout(grid)
        for index, value in enumerate(values):
            button = QPushButton(names.get(value, str(value)))
            button.setObjectName("choice")
            button.setCheckable(True)
            button.setChecked(value == active)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, v=value: self.call(self.current, service, {key: v}))
            grid.addWidget(button, index // 3, index % 3)

    def sync(self) -> None:
        devices = sorted((e for e in self.ctx.entities() if e.domain == "climate"), key=lambda e: e.friendly_name.casefold())
        if not devices:
            self.name.setText("Kein Thermostat gefunden")
            return
        entity = next((e for e in devices if e.entity_id == self.current), devices[0])
        self.current = entity.entity_id
        self.chips.set_options([(e.entity_id, nice_name(e, self.registry)) for e in devices], self.current)
        a = entity.attributes
        reachable = entity.state not in ("unavailable", "unknown")
        # some thermostats report steps of 0.1, which cannot be hit with a finger
        self.dial.configure(float(a.get("min_temp", 5)), float(a.get("max_temp", 30)), float(a.get("target_temp_step") or 0.5))
        action = {"heating": "Heizt gerade", "cooling": "Kühlt gerade", "idle": "Zieltemperatur erreicht",
                  "drying": "Entfeuchtet"}.get(a.get("hvac_action"), "")
        self.dial.set_state(a.get("temperature"), a.get("current_temperature"),
                            MODES.get(entity.state, tr(entity.state)), reachable and entity.state != "off")
        area = self.registry.area_of(self.current) if self.registry else ""
        self.name.setText(nice_name(entity, self.registry))
        self.info.setText(" · ".join(p for p in (area, action) if p) or tr(entity.state))
        for control in (self.dial, self.minus, self.plus):
            control.setEnabled(reachable)
        fans = a.get("fan_modes") or []
        signature = (self.current, entity.state, a.get("fan_mode"), tuple(a.get("hvac_modes") or []), tuple(fans))
        if signature != self._built:
            self._built = signature
            self._choices(self.mode_grid, a.get("hvac_modes") or [], MODES, entity.state, "set_hvac_mode", "hvac_mode")
            self._choices(self.fan_grid, fans, FAN, a.get("fan_mode"), "set_fan_mode", "fan_mode")
            self.fan_title.setVisible(bool(fans))


class DeviceBoardPage(LivePage):
    """All devices of one kind as cards with their own controls."""

    def __init__(self, ctx: AppContext, title: str, select, parent=None):
        super().__init__(title, ctx, parent)
        self.select, self.cards = select, []
        self.registry = registry_of(ctx)
        self.root.setContentsMargins(24, 0, 24, 8)
        self.scroll = enable_touch_scroll(QScrollArea())
        self.scroll.setWidgetResizable(True)
        self.root.addWidget(self.scroll, 1)
        if self.registry:
            self.registry.changed.connect(self.rebuild)
        self.rebuild()

    def watches(self, entity_id: str) -> bool:
        return entity_id.split(".")[0] in (*ORDER, "input_boolean")

    def _found(self) -> list:
        return sorted((e for e in self.ctx.entities() if self.select(e)), key=lambda e: nice_name(e, self.registry).casefold())

    def rebuild(self) -> None:
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 4, 6, 12)
        grid.setSpacing(12)
        found = self._found()
        names = distinct_names(found, self.registry)
        self.cards = [DeviceCard(self, e.entity_id, names[e.entity_id]) for e in found]
        for index, item in enumerate(self.cards):
            grid.addWidget(item, index // 2, index % 2)
        if not found:
            grid.addWidget(QLabel("Keine passenden Geräte gefunden."), 0, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(len(found) + 1, 1)
        self.scroll.setWidget(host)
        for item in self.cards:
            item.sync()

    def sync(self) -> None:
        if {e.entity_id for e in self._found()} != {item.entity_id for item in self.cards}:
            self.rebuild()
            return
        for item in self.cards:
            item.sync()


def device_board(title: str, select):
    return lambda ctx: DeviceBoardPage(ctx, title, select)
