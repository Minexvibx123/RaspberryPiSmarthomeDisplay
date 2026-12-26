"""Household apps: shared lists, alarm clock with timers, and the house check."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app.apps.energy import Tile
from app.apps.kit import AppContext, AppPage, card, number
from app.apps.music import players
from app.apps.rooms import LivePage, registry_of
from app.core.alarms import DAYS, SNOOZE_MINUTES, next_ring
from app.core.registry import nice_name
from app.ui.controls import ChipRow, LevelSlider, RoundButton, color, draw_text
from app.ui.shell import clear_layout, enable_touch_scroll
from app.widgets.icons import icon_pixmap
from app.ui import design


def _scroll() -> tuple[QScrollArea, QVBoxLayout]:
    area = enable_touch_scroll(QScrollArea())
    area.setWidgetResizable(True)
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 4, 6, 10)
    layout.setSpacing(8)
    area.setWidget(host)
    return area, layout


# ---------------------------------------------------------------------- #
# lists
# ---------------------------------------------------------------------- #
class ListItem(QPushButton):
    removed = Signal()

    def __init__(self, text: str, done: bool, toggle, parent=None):
        super().__init__(parent)
        self.text_, self.done = text, done
        self.setObjectName("listItem")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName(text)
        self.clicked.connect(lambda _checked=False: toggle())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.addStretch(1)
        remove = RoundButton("close", self.removed.emit, 42, "plain", f"{text} löschen")
        layout.addWidget(remove)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QRectF(18, self.height() / 2 - 13, 26, 26)
        if self.done:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color("primary"))
            painter.drawEllipse(circle)
            painter.drawPixmap(22, self.height() // 2 - 9, icon_pixmap("check", 18, design.token("on_primary")))
        else:
            pen = painter.pen()
            pen.setColor(color("text_secondary"))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.drawEllipse(circle)
        font = painter.font()
        font.setStrikeOut(self.done)
        painter.setFont(font)
        draw_text(painter, QRectF(60, 0, self.width() - 125, self.height()), self.text_, 18, "text_secondary" if self.done else "text")


class ListsPage(LivePage):
    """Home Assistant to-do lists (also on the phone) next to lists kept on the panel."""

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Listen", ctx, parent)
        self.root.setContentsMargins(24, 0, 24, 8)
        self.local: dict = ctx.load("lists", {"Einkaufen": [], "Aufgaben": []})
        self.remote: list[dict] = []
        self.chips = ChipRow()
        self.chips.chosen.connect(self.show_list)
        self.root.addWidget(self.chips)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Neuer Eintrag")
        self.entry.setMaxLength(200)
        self.entry.returnPressed.connect(self._add)
        self.clear_done = QPushButton("Erledigte löschen")
        self.clear_done.clicked.connect(lambda _checked=False: self._clear_done())
        row.addWidget(self.entry, 1)
        row.addWidget(RoundButton("plus", self._add, 48, "primary", "Hinzufügen"))
        row.addWidget(self.clear_done)
        self.root.addLayout(row)
        self.status = QLabel()
        self.status.setObjectName("statusMuted")
        self.root.addWidget(self.status)
        area, self.list = _scroll()
        self.root.addWidget(area, 1)
        self.current = ctx.load("current", "")
        self._choose_default()
        self.sync()

    def watches(self, entity_id: str) -> bool:
        return entity_id.startswith("todo.")

    def _choose_default(self) -> None:
        names = [e.entity_id for e in self.ctx.entities() if e.domain == "todo"] + list(self.local)
        if self.current not in names:
            self.current = names[0] if names else ""

    @property
    def shared(self) -> bool:
        return self.current.startswith("todo.")

    def show_list(self, name: str) -> None:
        self.current, self.remote = name, []
        self.ctx.save("current", name)
        self.sync()

    def sync(self) -> None:
        remote = sorted((e for e in self.ctx.entities() if e.domain == "todo"), key=lambda e: e.friendly_name.casefold())
        self.chips.set_options([(e.entity_id, f"{e.friendly_name} (geteilt)") for e in remote]
                               + [(name, name) for name in self.local], self.current)
        if self.shared:
            entity_id = self.current
            self.ctx.state_manager.send_websocket_command(
                {"type": "todo/item/list", "entity_id": entity_id},
                lambda ok, result, error: self._received(entity_id, ok, result, error))
        else:
            self._render([(text, done) for text, done in self.local.get(self.current, [])])

    def _received(self, entity_id: str, ok: bool, result, error: str) -> None:
        try:
            if entity_id != self.current:
                return
            if not ok:
                self.status.setText(f"Liste nicht verfügbar: {error}")
                return
            self.remote = (result or {}).get("items") or []
            self._render([(item.get("summary", ""), item.get("status") == "completed") for item in self.remote])
        except RuntimeError:  # the page was closed while Home Assistant answered
            pass

    def _render(self, items: list[tuple[str, bool]]) -> None:
        clear_layout(self.list)
        for index in sorted(range(len(items)), key=lambda i: items[i][1]):
            text, done = items[index]
            row = ListItem(text, done, lambda i=index: self._toggle(i))
            row.removed.connect(lambda i=index: self._remove([i]))
            self.list.addWidget(row)
        self.list.addStretch(1)
        remaining = sum(1 for _text, done in items if not done)
        self.status.setText("Alles erledigt." if items and not remaining else f"{remaining} offen" if items else "Die Liste ist leer.")
        self.clear_done.setVisible(any(done for _text, done in items))

    def _service(self, service: str, data: dict) -> None:
        self.call(self.current, service, data)
        self._live.start(700)  # Home Assistant needs a moment

    def _save(self) -> None:
        self.ctx.save("lists", self.local)
        self.sync()

    def _add(self) -> None:
        text = self.entry.text().strip()
        if not text:
            return
        self.entry.clear()
        if self.shared:
            self._service("add_item", {"item": text})
        else:
            self.local[self.current] = self.local.get(self.current, []) + [[text, False]]
            self._save()

    def _toggle(self, index: int) -> None:
        if self.shared:
            item = self.remote[index]
            done = item.get("status") == "completed"
            self._service("update_item", {"item": item["uid"], "status": "needs_action" if done else "completed"})
        else:
            entry = self.local[self.current][index]
            self.local[self.current][index] = [entry[0], not entry[1]]
            self._save()

    def _remove(self, indexes: list[int]) -> None:
        if self.shared:
            self._service("remove_item", {"item": [self.remote[i]["uid"] for i in indexes]})
        else:
            self.local[self.current] = [e for i, e in enumerate(self.local[self.current]) if i not in indexes]
            self._save()

    def _clear_done(self) -> None:
        source = [i.get("status") == "completed" for i in self.remote] if self.shared else [e[1] for e in self.local[self.current]]
        self._remove([index for index, done in enumerate(source) if done])


# ---------------------------------------------------------------------- #
# alarm clock and timers
# ---------------------------------------------------------------------- #
class Stepper(QWidget):
    """Large two-digit field with arrows, for hours and minutes."""

    def __init__(self, value: int, modulo: int, step: int = 1, parent=None):
        super().__init__(parent)
        self.value, self.modulo, self.step = value, modulo, step
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        self.label = QLabel()
        self.label.setObjectName("bigDigits")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        up, down = RoundButton("up", lambda: self.move_by(1), 58, label="Mehr"), RoundButton("down", lambda: self.move_by(-1), 58, label="Weniger")
        layout.addStretch(1)
        for button in (up, down):
            button.setAutoRepeat(True)
        layout.addWidget(up, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.label)
        layout.addWidget(down, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.move_by(0)

    def move_by(self, direction: int) -> None:
        # with a step of 5, 7 becomes 10 or 5
        if direction and self.step > 1 and self.value % self.step:
            self.value = (self.value // self.step + (1 if direction > 0 else 0)) * self.step % self.modulo
        else:
            self.value = (self.value + direction * self.step) % self.modulo
        self.label.setText(f"{self.value:02d}")


class AlarmRow(QFrame):
    def __init__(self, page: "AlarmPage", alarm: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("appCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 10, 14, 10)
        layout.setSpacing(18)
        clock = QLabel(alarm["time"])
        clock.setObjectName("alarmTime" if alarm.get("enabled") else "alarmTimeOff")
        days = alarm.get("days") or []
        when = "Täglich" if len(days) == 7 else "Mo–Fr" if days == [0, 1, 2, 3, 4] else "Sa, So" if days == [5, 6] \
            else ", ".join(DAYS[d] for d in days) if days else "Einmal"
        sound = f"{alarm.get('source') or 'letzte Musik'} · {alarm.get('volume', 15)} %" if alarm.get("player") else "Nur Anzeige"
        texts = QVBoxLayout()
        title, detail = QLabel(alarm.get("label") or when), QLabel(f"{when} · {sound}")
        title.setObjectName("cardTitle")
        detail.setObjectName("cardMuted")
        texts.addWidget(title)
        texts.addWidget(detail)
        layout.addWidget(clock)
        layout.addLayout(texts, 1)
        layout.addWidget(RoundButton("edit", lambda: page.edit(alarm), 48, "plain", "Bearbeiten"))
        layout.addWidget(RoundButton("bell", lambda: page.service.save_alarm({**alarm, "enabled": not alarm.get("enabled")}), 52,
                                     "primary" if alarm.get("enabled") else "tonal", "Ein oder aus"))


class AlarmPage(AppPage):
    PRESETS = (1, 3, 5, 10, 15, 20, 30, 45, 60)

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Wecker & Timer", parent)
        self.ctx, self.service = ctx, ctx.state_manager.alarms
        self.root.setContentsMargins(24, 0, 24, 8)
        self.tabs = ChipRow()
        self.tabs.chosen.connect(self._show)
        self.pages = QStackedWidget()
        self.root.addWidget(self.tabs)
        self.root.addWidget(self.pages, 1)

        overview = QWidget()
        layout = QVBoxLayout(overview)
        layout.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.next_label = QLabel()
        self.next_label.setObjectName("sectionTitle")
        add = QPushButton("Neuer Wecker")
        add.setProperty("variant", "primary")
        add.clicked.connect(lambda _checked=False: self.edit({"time": "07:00", "days": [0, 1, 2, 3, 4], "enabled": True, "volume": 15}))
        head.addWidget(self.next_label, 1)
        head.addWidget(add)
        layout.addLayout(head)
        area, self.alarm_list = _scroll()
        layout.addWidget(area, 1)
        self.pages.addWidget(overview)

        timers = QWidget()
        layout = QVBoxLayout(timers)
        layout.setContentsMargins(0, 0, 0, 0)
        grid = QGridLayout()
        grid.setSpacing(10)
        for index, minutes in enumerate(self.PRESETS):
            button = QPushButton(f"{minutes} min")
            button.setObjectName("choice")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, m=minutes: self.service.start_timer(m * 60, f"{m} Minuten"))
            grid.addWidget(button, index // 9, index % 9)
        layout.addLayout(grid)
        area, self.timer_list = _scroll()
        layout.addWidget(area, 1)
        self.pages.addWidget(timers)
        self.editor = QWidget()
        self.editor_layout = QVBoxLayout(self.editor)
        self.pages.addWidget(self.editor)
        self._timer_labels: dict[str, tuple[QLabel, float]] = {}
        self.service.changed.connect(self.refresh)
        self.service.tick.connect(self._tick)
        self._show(0)
        self.refresh()

    def _show(self, index: int) -> None:
        self.tabs.set_options([(0, "Wecker"), (1, "Timer")], index)
        self.pages.setCurrentIndex(index)

    def refresh(self) -> None:
        clear_layout(self.alarm_list)
        alarms, now = self.service.alarms(), datetime.now()
        for alarm in alarms:
            self.alarm_list.addWidget(AlarmRow(self, alarm))
        self.alarm_list.addStretch(1)
        moments = [m for m in (next_ring(a, now) for a in alarms) if m]
        if moments:
            total = int((min(moments) - now).total_seconds() // 60) + 1
            days, hours, minutes = total // 1440, total % 1440 // 60, total % 60
            self.next_label.setText("Klingelt in " + " ".join(
                t for t in ("1 Tag" if days == 1 else f"{days} Tagen" if days else "", f"{hours} Std." if hours else "", f"{minutes} Min.") if t))
        else:
            self.next_label.setText("Kein Wecker aktiv")
        clear_layout(self.timer_list)
        self._timer_labels = {}
        for entry in sorted(self.service.timers(), key=lambda t: t["end"]):
            frame, layout = card()
            row = QHBoxLayout()
            name, left = QLabel(entry["label"]), QLabel()
            name.setObjectName("cardTitle")
            left.setObjectName("alarmTime")
            row.addWidget(name, 1)
            row.addWidget(left)
            row.addWidget(RoundButton("close", lambda i=entry["id"]: self.service.cancel_timer(i), 48, "tonal", "Timer abbrechen"))
            layout.addLayout(row)
            self.timer_list.addWidget(frame)
            self._timer_labels[entry["id"]] = (left, entry["end"])
        if not self._timer_labels:
            hint = QLabel("Tippe oben auf eine Zeit. Der Timer läuft weiter, auch wenn du die App verlässt.")
            hint.setObjectName("statusMuted")
            self.timer_list.addWidget(hint)
        self.timer_list.addStretch(1)
        self._tick()

    def _tick(self) -> None:
        for label, end in self._timer_labels.values():
            left = max(0, round(end - time.time()))
            hours = f"{left // 3600}:" if left >= 3600 else ""
            label.setText(f"{hours}{left % 3600 // 60:02d}:{left % 60:02d}")

    def edit(self, alarm: dict) -> None:
        clear_layout(self.editor_layout)
        hour, minute = map(int, alarm["time"].split(":"))
        row = QHBoxLayout()
        hours, minutes = Stepper(hour, 24), Stepper(minute, 60, 5)
        colon = QLabel(":")
        colon.setObjectName("bigDigits")
        row.addSpacing(30)
        row.addWidget(hours)
        row.addWidget(colon)
        row.addWidget(minutes)
        row.addSpacing(40)
        options = QVBoxLayout()
        options.setSpacing(10)
        day_row, days = QHBoxLayout(), []
        for index, name in enumerate(DAYS):
            button = QPushButton(name)
            button.setObjectName("choice")
            button.setCheckable(True)
            button.setChecked(index in (alarm.get("days") or []))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            days.append(button)
            day_row.addWidget(button)
        options.addLayout(day_row)
        name = QLineEdit(alarm.get("label", ""))
        name.setPlaceholderText("Name, zum Beispiel Schule")
        name.setMaxLength(40)
        options.addWidget(name)
        choice = {"player": alarm.get("player", ""), "source": alarm.get("source", "")}
        found = players(self.ctx.entities())
        speaker, source = ChipRow(), ChipRow()
        volume = LevelSlider("volume", int(alarm.get("volume", 15)))

        def update() -> None:
            speaker.set_options([("", "Nur Anzeige")] + [(e.entity_id, nice_name(e, registry_of(self.ctx))) for e in found], choice["player"])
            entity = next((e for e in found if e.entity_id == choice["player"]), None)
            sources = [s for s in (entity.attributes.get("source_list") or []) if s != "TV"] if entity else []
            source.set_options([("", "Letzte Musik")] + [(s, s) for s in sources], choice["source"])
            source.setVisible(entity is not None)
            volume.setVisible(entity is not None)

        def pick(key: str, value: str) -> None:
            choice[key] = value
            if key == "player":
                choice["source"] = ""
            update()

        speaker.chosen.connect(lambda v: pick("player", v))
        source.chosen.connect(lambda v: pick("source", v))
        hint = QLabel("Musik beim Wecken")
        hint.setObjectName("statusMuted")
        for widget in (hint, speaker, source, volume):
            options.addWidget(widget)
        options.addStretch(1)
        row.addLayout(options, 1)
        self.editor_layout.addLayout(row, 1)
        update()

        def save() -> None:
            self.service.save_alarm({**alarm, **choice, "time": f"{hours.value:02d}:{minutes.value:02d}", "enabled": True,
                                     "days": [i for i, b in enumerate(days) if b.isChecked()],
                                     "label": name.text().strip(), "volume": volume.value})
            self._show(0)

        def delete() -> None:
            self.service.delete_alarm(alarm["id"])
            self._show(0)

        buttons = QHBoxLayout()
        for text, callback, variant in (("Speichern", save, "primary"), ("Abbrechen", lambda: self._show(0), ""),
                                        *((("Löschen", delete, "danger"),) if alarm.get("id") else ())):
            button = QPushButton(text)
            button.setMinimumHeight(54)
            button.setProperty("variant", variant)
            button.clicked.connect(lambda _checked=False, c=callback: c())
            buttons.addWidget(button)
        self.editor_layout.addLayout(buttons)
        self.pages.setCurrentIndex(2)


class RingScreen(QWidget):
    """Covers the whole panel until the alarm is stopped or snoozed."""

    stopped = Signal(dict)
    snoozed = Signal(dict)

    def __init__(self, alarm: dict, window):
        super().__init__(window)
        self.alarm, self._phase = alarm, 0
        self.setGeometry(window.rect())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(120, 60, 120, 60)
        layout.setSpacing(12)
        self.clock = QLabel()
        self.clock.setObjectName("ringClock")
        label = QLabel(alarm.get("label") or "Aufwachen!")
        label.setObjectName("ringLabel")
        label.setTextFormat(Qt.TextFormat.PlainText)
        for widget in (self.clock, label):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(2)
        layout.addWidget(self.clock)
        layout.addWidget(label)
        layout.addStretch(1)
        stop = QPushButton("Stopp")
        stop.setProperty("variant", "primary")
        stop.setStyleSheet("min-height: 76px; font-size: 24px;")
        stop.clicked.connect(lambda _checked=False: self.stopped.emit(self.alarm))
        layout.addWidget(stop)
        if alarm.get("kind") == "alarm":
            snooze = QPushButton(f"Schlummern ({SNOOZE_MINUTES} Min.)")
            snooze.setStyleSheet("min-height: 62px; font-size: 20px;")
            snooze.clicked.connect(lambda _checked=False: self.snoozed.emit(self.alarm))
            layout.addWidget(snooze)
        layout.addStretch(1)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pulse)
        self._timer.start(600)
        self._pulse()

    def _pulse(self) -> None:
        self._phase += 1
        self.clock.setText(datetime.now().strftime("%H:%M"))
        self.update()

    def mousePressEvent(self, event) -> None:
        event.accept()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), color("background"))
        painter.fillRect(self.rect(), color("primary", 70 if self._phase % 2 else 20))


# ---------------------------------------------------------------------- #
# house check
# ---------------------------------------------------------------------- #
OPENINGS = ("door", "window", "opening", "garage_door")
ALERTS = ("smoke", "moisture", "gas", "carbon_monoxide", "problem", "tamper", "safety", "heat")


def findings(entities: list, registry=None) -> dict[str, list[tuple[str, str]]]:
    """What deserves attention: group name -> (device, detail)."""
    result: dict[str, list[tuple[str, str]]] = {"alerts": [], "open": [], "battery": [], "offline": [], "updates": []}
    offline: dict[str, int] = {}
    for e in entities:
        kind, name = e.attributes.get("device_class"), nice_name(e, registry)
        if e.state == "unavailable":
            if e.domain in ("update", "button", "event", "scene"):
                continue
            device = (registry.device_name(e.entity_id) if registry else "") or name
            offline[device] = offline.get(device, 0) + 1
        elif e.domain == "binary_sensor" and e.state == "on" and kind in ALERTS:
            result["alerts"].append((name, "Bitte prüfen"))
        elif e.domain == "binary_sensor" and e.state == "on" and kind in OPENINGS:
            result["open"].append((name, "Offen"))
        elif e.domain == "sensor" and kind == "battery" and e.attributes.get("unit_of_measurement") == "%":
            level = number(e)
            # home storage and change rates are no replaceable batteries
            if level is not None and level < 25 and not any(w in e.entity_id for w in ("sma_", "zustand", "soc")):
                result["battery"].append((name, f"{level:.0f} %"))
        elif e.domain == "update" and e.state == "on":
            result["updates"].append((name, f"Version {e.attributes.get('latest_version', '')}".strip()))
    result["offline"] = [(name, f"{count} Werte fehlen" if count > 1 else "Ein Wert fehlt") for name, count in offline.items()]
    return {group: sorted(rows) for group, rows in result.items()}


class HouseCheckPage(LivePage):
    GROUPS = (("alerts", "shield", "Warnungen", "danger"), ("open", "door", "Offen", "#F2B63C"),
              ("battery", "battery", "Batterien schwach", "#F2B63C"), ("offline", "wifi", "Nicht erreichbar", "text_secondary"),
              ("updates", "archive", "Updates", "primary"))

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Haus-Check", ctx, parent)
        self._live.setInterval(1500)
        self.root.setContentsMargins(24, 0, 24, 8)
        self.summary = QLabel()
        self.summary.setObjectName("sectionTitle")
        self.root.addWidget(self.summary)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.tiles = {}
        for key, icon, name, tone in self.GROUPS:
            self.tiles[key] = Tile(icon, name, tone)
            row.addWidget(self.tiles[key], 1)
        self.root.addLayout(row)
        area, self.list = _scroll()
        self.root.addWidget(area, 1)
        self._shown = None
        self.sync()

    def sync(self) -> None:
        data = findings(self.ctx.entities(), registry_of(self.ctx))
        if data == self._shown:
            return
        self._shown = data
        urgent = len(data["alerts"])
        total = sum(len(rows) for rows in data.values())
        self.summary.setText(f"{urgent} Warnungen, bitte prüfen" if urgent else "Alles in Ordnung" if not total
                             else "Keine Warnungen, aber ein paar Hinweise")
        clear_layout(self.list)
        for key, icon, name, tone in self.GROUPS:
            self.tiles[key].set_value(str(len(data[key])))
            if not data[key]:
                continue
            frame, layout = card()
            heading = QLabel(name)
            heading.setObjectName("sectionTitle")
            layout.addWidget(heading)
            for device, detail in data[key]:
                line = QHBoxLayout()
                left, right = QLabel(device), QLabel(detail)
                left.setObjectName("cardText")
                right.setObjectName("cardMuted")
                line.addWidget(left, 1)
                line.addWidget(right)
                layout.addLayout(line)
            self.list.addWidget(frame)
        self.list.addStretch(1)
