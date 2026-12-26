"""Full-screen printer app: camera, progress, temperatures, axes and power."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from app.apps.energy import Tile, power_text, watts
from app.apps.kit import AppPage
from app.ui import design
from app.ui.controls import ChipRow, ElidedLabel, RoundButton, color, draw_text
from app.widgets.icons import icon_pixmap

from .widgets import start_reader, stop_reader

STATES = {"connecting": "Verbinde …", "off": "Ausgeschaltet", "offline": "Nicht erreichbar", "ready": "Bereit",
          "printing": "Druckt", "paused": "Pausiert", "done": "Fertig", "busy": "Beschäftigt"}
REACHABLE = ("ready", "printing", "paused", "done", "busy")
NOZZLE, BED = "#F2843C", "#F2B63C"


def duration(seconds: int) -> str:
    hours, minutes = seconds // 3600, seconds % 3600 // 60
    return f"{hours} Std. {minutes} Min." if hours else f"{max(1, minutes)} Min."


class CameraView(QWidget):
    def __init__(self, url: str, parent=None):
        super().__init__(parent)
        self.url, self.image, self.reader = url, None, None
        self.message, self._shown = "", 0.0

    def set_active(self, active: bool, message: str) -> None:
        self.message = message
        if active and self.reader is None:
            self.reader = start_reader(self.url, self._frame, self._offline)
        elif not active and self.reader is not None:
            stop_reader(self.reader)
            self.reader = self.image = None
        self.update()

    def _frame(self, data: bytes) -> None:
        # ten pictures a second are plenty, and none are needed in standby
        now, window = time.monotonic(), self.window()
        if self.reader is None or now - self._shown < 0.1 or getattr(window, "is_standby", lambda: False)():
            return
        image = QImage.fromData(data)
        if not image.isNull():
            self._shown, self.image = now, image
            self.update()

    def _offline(self) -> None:
        self.image, self.message = None, "Kamera nicht erreichbar"
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 28, 28)
        painter.fillPath(path, color("surface"))
        painter.setClipPath(path)
        if self.image is not None:
            size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            painter.drawImage(QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                                     size.width(), size.height()), self.image)
            return
        side = 84
        painter.drawPixmap((self.width() - side) // 2, self.height() // 2 - side, icon_pixmap("printer", side, design.token("text_secondary")))
        draw_text(painter, QRectF(20, self.height() / 2 + 14, self.width() - 40, 30), self.message or "Kamera wird geladen …", 18,
                  "text_secondary", False, Qt.AlignmentFlag.AlignCenter)


class ProgressRing(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.progress, self.title, self.lines, self.tone = None, "", [], "primary"
        self.setMinimumHeight(170)

    def set_state(self, progress, title: str, lines: list[str], tone: str) -> None:
        self.progress, self.title, self.lines, self.tone = progress, title, lines, tone
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.height() - 20, 170)
        box = QRectF(12, (self.height() - side) / 2, side, side)
        painter.setPen(QPen(color("tile"), 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(box)
        if self.progress:
            painter.setPen(QPen(color(self.tone), 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(box, 90 * 16, int(-3.6 * 16 * self.progress))
        if self.progress is None:
            painter.drawPixmap(int(box.center().x() - 28), int(box.center().y() - 28), icon_pixmap("printer", 56, design.token("text")))
        else:
            draw_text(painter, box, f"{self.progress:.0f} %", 38, "text", True, Qt.AlignmentFlag.AlignCenter)
        left = box.right() + 28
        top = self.height() / 2 - 20 - 13 * len(self.lines)
        draw_text(painter, QRectF(left, top, self.width() - left, 36), self.title, 27, "text", True)
        for index, line in enumerate(self.lines):
            draw_text(painter, QRectF(left, top + 40 + index * 26, self.width() - left, 24), line, 16, "text_secondary")


class PrinterPage(AppPage):
    def __init__(self, monitor, state_manager, power_switch, camera_url: str, parent=None):
        super().__init__("3D-Drucker", parent)
        self.monitor, self.state_manager, self.power_switch = monitor, state_manager, power_switch
        self._question = None
        self._watching = False
        self.step = 10
        self.root.setContentsMargins(24, 0, 24, 8)
        columns = QHBoxLayout()
        columns.setSpacing(24)
        self.root.addLayout(columns, 1)
        self.camera = CameraView(camera_url)
        columns.addWidget(self.camera, 6)
        side = QVBoxLayout()
        side.setSpacing(12)
        columns.addLayout(side, 5)
        self.tabs = ChipRow()
        self.tabs.chosen.connect(self._show_tab)
        side.addWidget(self.tabs)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_print())
        self.pages.addWidget(self._build_axes())
        side.addWidget(self.pages, 1)
        side.addWidget(self._build_power())
        self.ask = self._build_question()
        side.addWidget(self.ask)
        self._show_tab(0)
        monitor.changed.connect(self.sync)
        monitor.command_failed.connect(self._failed)
        if state_manager:
            state_manager.entity_updated.connect(self._entity_changed)
        self.sync()

    # -- construction --------------------------------------------------------- #
    def _button(self, text: str, callback, variant: str = "") -> QPushButton:
        button = QPushButton(text)
        button.setStyleSheet("min-height: 48px;")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if variant:
            button.setProperty("variant", variant)
        button.clicked.connect(lambda _checked=False: callback())
        return button

    def _build_print(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.ring = ProgressRing()
        layout.addWidget(self.ring, 1)
        temperatures = QHBoxLayout()
        temperatures.setSpacing(12)
        self.nozzle, self.bed = Tile("thermometer", "Düse", NOZZLE), Tile("thermometer", "Druckbett", BED)
        temperatures.addWidget(self.nozzle)
        temperatures.addWidget(self.bed)
        layout.addLayout(temperatures)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.pause = self._button("Pause", self._toggle_pause, "primary")
        self.cancel = self._button("Abbrechen", lambda: self._confirm("Druck wirklich abbrechen?", "Ja, abbrechen", self.monitor.cancel), "danger")
        row.addWidget(self.pause)
        row.addWidget(self.cancel)
        layout.addLayout(row)
        return page

    def _build_axes(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.steps = ChipRow()
        self.steps.chosen.connect(self._set_step)
        layout.addWidget(self.steps)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.axis_buttons = {}
        for axis, sign, icon, row, column in (("Y", 1, "up", 0, 1), ("X", -1, "previous_axis", 1, 0), ("X", 1, "next_axis", 1, 2),
                                              ("Y", -1, "down", 2, 1), ("Z", 1, "up", 0, 4), ("Z", -1, "down", 2, 4)):
            button = RoundButton(icon, lambda a=axis, s=sign: self._move(a, s), 72, label=f"{axis} {'plus' if sign > 0 else 'minus'}")
            self.axis_buttons[axis, sign] = button
            grid.addWidget(button, row, column, Qt.AlignmentFlag.AlignCenter)
        self.home = RoundButton("home", self.monitor.home, 72, "primary", "Alle Achsen auf Startposition")
        grid.addWidget(self.home, 1, 1, Qt.AlignmentFlag.AlignCenter)
        for text, column in (("Z", 4),):
            label = QLabel(text)
            label.setObjectName("screenTitle")
            grid.addWidget(label, 1, column, Qt.AlignmentFlag.AlignCenter)
        grid.setColumnMinimumWidth(3, 30)
        layout.addStretch(1)
        layout.addLayout(grid)
        layout.addStretch(1)
        self.axis_hint = QLabel()
        self.axis_hint.setObjectName("statusMuted")
        self.axis_hint.setWordWrap(True)
        layout.addWidget(self.axis_hint)
        self._set_step(self.step)
        return page

    def _build_power(self) -> QFrame:
        self.power_card = QFrame()
        self.power_card.setObjectName("appCard")
        row = QHBoxLayout(self.power_card)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(14)
        self.power = RoundButton("power", self._toggle_power, 50, label="Steckdose")
        texts = QVBoxLayout()
        texts.setSpacing(1)
        title, self.power_text = QLabel("Steckdose"), ElidedLabel()
        title.setObjectName("cardTitle")
        self.power_text.setObjectName("cardMuted")
        texts.addWidget(title)
        texts.addWidget(self.power_text)
        row.addWidget(self.power)
        row.addLayout(texts, 1)
        return self.power_card

    def _build_question(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("appCard")
        layout = QVBoxLayout(frame)
        self.question_text = QLabel()
        self.question_text.setObjectName("cardTitle")
        self.question_text.setWordWrap(True)
        row = QHBoxLayout()
        self.yes = self._button("", self._accept, "danger")
        self.no = self._button("Nein", self._dismiss)
        row.addWidget(self.yes)
        row.addWidget(self.no)
        layout.addWidget(self.question_text)
        layout.addLayout(row)
        frame.hide()
        return frame

    # -- questions and errors ---------------------------------------------------- #
    def _confirm(self, text: str, yes: str, action) -> None:
        self._question = action
        self.question_text.setText(text)
        self.yes.setText(yes)
        self.yes.setVisible(action is not None)
        self.no.setText("Nein" if action else "OK")
        self.power_card.hide()
        self.ask.show()

    def _dismiss(self) -> None:
        self._question = None
        self.ask.hide()
        self.sync()

    def _accept(self) -> None:
        action = self._question
        self._dismiss()
        if action:
            action()

    def _failed(self, error: str) -> None:
        if self._watching:
            self._confirm("Der Drucker hat den Befehl nicht bestätigt. Läuft gerade ein anderes Programm mit dem Drucker?"
                          if "control" in error.lower() else "Der Drucker hat nicht geantwortet. Prüfe am Gerät, ob der Befehl ausgeführt wurde.", "", None)

    # -- actions ------------------------------------------------------------------ #
    def _show_tab(self, index: int) -> None:
        self.tabs.set_options([(0, "Druck"), (1, "Bewegen")], index)
        self.pages.setCurrentIndex(index)

    def _set_step(self, step: int) -> None:
        self.step = step
        self.steps.set_options([(1, "1 mm"), (10, "10 mm"), (50, "50 mm")], step)

    def _toggle_pause(self) -> None:
        (self.monitor.resume if self.monitor.state == "paused" else self.monitor.pause)()

    def _move(self, axis: str, sign: int) -> None:
        if self.monitor.state in ("ready", "done"):
            # the nozzle can hit the bed, so the height only moves in small steps
            self.monitor.move(axis, float(sign * (min(self.step, 10) if axis == "Z" else self.step)))

    def _switch(self):
        entity_id = self.power_switch()
        return self.state_manager.get_entity(entity_id) if entity_id and self.state_manager else None

    def _watts(self, switch) -> float | None:
        name = switch.entity_id.split(".", 1)[1]
        for suffix in ("_power", "_leistung"):
            value = watts(self.state_manager.get_entity(f"sensor.{name}{suffix}"))
            if value is not None:
                return value
        return None

    def _locked(self, switch) -> str:
        """Why the socket must stay on right now, "" if it may be switched off."""
        if self.monitor.state in ("printing", "paused", "busy"):
            return "Während des Drucks gesperrt"
        if self.monitor.state not in REACHABLE and (self._watts(switch) or 0) >= 40:
            return "Gesperrt: Drucker arbeitet noch"
        return ""

    def _set_power(self, on: bool) -> None:
        switch = self._switch()
        if switch is None or (not on and self._locked(switch)):
            return  # the situation may have changed while the question was open
        self.state_manager.run_service_actions([{"domain": "switch", "service": "turn_on" if on else "turn_off",
                                                 "entity_id": switch.entity_id, "data": {}}])

    def _toggle_power(self) -> None:
        switch = self._switch()
        if switch is None:
            return
        if switch.state != "on":
            self._set_power(True)
        elif not self._locked(switch):
            nozzle = self.monitor.data.get("nozzle")
            text = "Drucker ausschalten?"
            if nozzle and nozzle[0] >= 50:
                text = f"Die Düse ist noch {nozzle[0]:.0f}° heiß und wird vom Lüfter gekühlt. Trotzdem ausschalten?"
            elif self.monitor.state not in REACHABLE:
                text = "Der Drucker antwortet nicht. Sicher, dass er nicht druckt?"
            self._confirm(text, "Ausschalten", lambda: self._set_power(False))

    # -- display -------------------------------------------------------------------- #
    def _entity_changed(self, entity_id: str, _state) -> None:
        switch = self.power_switch()
        if switch and entity_id.split(".", 1)[1].startswith(switch.split(".", 1)[1]):
            self.sync()
            if entity_id == switch:
                self.monitor.refresh()

    @staticmethod
    def _temperature(tile: Tile, name: str, pair) -> None:
        heating = pair and pair[1] > 0
        tile.set_value(f"{pair[0]:.0f}°" if pair else "–", f"{name} · Ziel {pair[1]:.0f}°" if heating else name)

    def sync(self) -> None:
        monitor, data = self.monitor, self.monitor.data
        state = monitor.state
        job = state in ("printing", "paused")
        lines = []
        if job:
            lines = [data["file"]] if data.get("file") else []
            if data.get("layer"):
                lines.append("Schicht {} von {}".format(*data["layer"]))
            left = monitor.remaining()
            lines.append(f"Noch etwa {duration(left)}" if left else "Restzeit wird berechnet" if state == "printing" else "Druck angehalten")
        elif state == "off":
            lines = ["Schalte ihn unten ein."] if self._switch() else []
        elif state == "offline":
            lines = ["Startet er gerade? Das dauert einen Moment."]
        self.ring.set_state(100 if state == "done" else data["progress"] if job else None, STATES[state], lines,
                            NOZZLE if state == "paused" else "primary")
        self._temperature(self.nozzle, "Düse", data.get("nozzle"))
        self._temperature(self.bed, "Druckbett", data.get("bed"))
        self.pause.setText("Fortsetzen" if state == "paused" else "Pause")
        for button in (self.pause, self.cancel):
            button.setVisible(job)
            button.setEnabled(not monitor.busy)
        free = state in ("ready", "done")
        for button in (*self.axis_buttons.values(), self.home):
            button.setEnabled(free and not monitor.busy)
        self.axis_hint.setText("Während des Drucks gesperrt." if job else "Drucker bewegt sich …" if monitor.busy
                               else "Z bewegt sich höchstens 10 mm auf einmal." if free else "Der Drucker ist nicht bereit.")
        switch = self._switch()
        self.power_card.setVisible(switch is not None and not self.ask.isVisibleTo(self))
        if switch is not None:
            on, used, locked = switch.state == "on", self._watts(switch), ""
            if on:
                locked = self._locked(switch)
            self.power.set_variant("primary" if on else "tonal")
            self.power.setEnabled(not locked and switch.state in ("on", "off"))
            self.power_text.setText(" · ".join(p for p in ("An" if on else "Aus" if switch.state == "off" else "Nicht erreichbar",
                                                          power_text(used) if on and used is not None else "", locked) if p))
        self._sync_camera()

    def _sync_camera(self) -> None:
        reachable = self.monitor.state in REACHABLE
        self.camera.set_active(self._watching and reachable, "" if reachable else STATES[self.monitor.state])

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._watching:
            self._watching = True
            self.monitor.watch(True)
            self._sync_camera()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._watching:
            self._watching = False
            self.monitor.watch(False)
            self._sync_camera()
