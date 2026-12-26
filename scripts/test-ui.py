#!/usr/bin/env python3
"""Bedientest der Oberflaeche mit Touch-Ereignissen (offscreen, ohne Display).

    .venv/bin/python scripts/test-ui.py [shell,apps,nachrichten,verwaltung,neu,drucker]

Nur in einer Entwicklungskopie starten: der Test schaltet Design und Modus um.
Dienstaufrufe an Home Assistant werden abgefangen, im Haus schaltet nichts.
"""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
GROUPS = (sys.argv[1] if len(sys.argv) > 1 else "shell,apps,nachrichten,verwaltung,neu,drucker").split(",")
sys.argv = [sys.argv[0], "--windowed"]

from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

import readonly_mode  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

readonly_mode.activate()  # nichts im Haus schalten

failures: list[str] = []
passed = 0


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def check(name: str, ok: bool, detail: object = "") -> None:
    global passed
    if ok:
        passed += 1
    else:
        failures.append(name)
        print(f"FEHLER {name} {detail}", flush=True)


class Finger:
    def __init__(self, window):
        self.window, self.device = window, QTest.createTouchDevice()

    def drag(self, start: QPoint, end: QPoint, steps: int = 10, pause: int = 12) -> None:
        handle = self.window.windowHandle()
        QTest.touchEvent(handle, self.device).press(0, start).commit()
        for step in range(1, steps + 1):
            QTest.qWait(pause)
            point = start + (end - start) * (step / steps)
            QTest.touchEvent(handle, self.device).move(0, point).commit()
        QTest.qWait(pause)
        QTest.touchEvent(handle, self.device).release(0, end).commit()
        wait(420)

    def tap(self, target) -> None:
        point = target if isinstance(target, QPoint) else target.mapTo(self.window, target.rect().center())
        handle = self.window.windowHandle()
        QTest.touchEvent(handle, self.device).press(0, point).commit()
        QTest.qWait(40)
        QTest.touchEvent(handle, self.device).release(0, point).commit()
        wait(420)


def test_shell(window, finger) -> None:
    shade, stack = window.shell.shade, window.stack
    finger.drag(QPoint(640, 10), QPoint(640, 400))
    check("Leiste herunterziehen", shade.isVisible() and shade._reveal == 1.0, shade._reveal)
    finger.tap(QPoint(640, 700))
    check("Tippen daneben schliesst Leiste", not shade.isVisible())
    finger.drag(QPoint(640, 10), QPoint(640, 40))
    check("kurzes Ziehen schliesst wieder", not shade.isVisible())
    finger.tap(QPoint(300, 15))
    check("Tippen auf Statusleiste oeffnet", shade.isVisible())
    before = window.notification_center.do_not_disturb
    finger.tap(shade.tiles["dnd"])
    check("Nicht stoeren umgeschaltet", window.notification_center.do_not_disturb != before)
    window.notification_center.post("t1", "Stumm", "")
    check("kein Banner bei Nicht stoeren", not window.shell.heads_up.isVisible())
    finger.tap(shade.tiles["dnd"])
    check("Nicht stoeren zurueck", window.notification_center.do_not_disturb == before)
    mode = window.theme_manager.active().get("mode")
    name = window.theme_manager.active().get("name")
    finger.tap(shade.tiles["theme"])
    wait(600)
    check("helles Design", window.theme_manager.active().get("mode") != mode)
    window.grab().save("/tmp/ui-neu/hell-leiste.png")
    finger.tap(shade.tiles["theme"])
    wait(600)
    check("Design zurueck", window.theme_manager.active().get("name") == name, window.theme_manager.active().get("name"))
    for index in range(12):
        window.notification_center.post(f"n{index}", f"Meldung {index}", "Text", announce=False)
    wait(200)
    bar = shade.scroll.verticalScrollBar()
    finger.drag(QPoint(900, 450), QPoint(900, 200))
    check("Benachrichtigungen scrollen", bar.value() > 50, bar.value())
    count = len(window.notification_center.items())
    bar.setValue(0)
    wait(300)
    card = shade.list.itemAt(0).widget()
    y = card.mapTo(window, card.rect().center()).y()
    finger.drag(QPoint(750, y), QPoint(1240, y))
    check("Benachrichtigung wegwischen", len(window.notification_center.items()) == count - 1, len(window.notification_center.items()))
    finger.tap(shade.clear_button)
    check("Alle loeschen", not window.notification_center.items())
    finger.drag(QPoint(200, 540), QPoint(200, 200))
    check("Leiste hochschieben", not shade.isVisible())
    window.notification_center.post("t2", "Banner", "Hallo")
    wait(350)
    check("Banner erscheint", window.shell.heads_up.isVisible())
    finger.tap(QPoint(640, 50))
    check("Banner antippen oeffnet Leiste", shade.isVisible() and not window.shell.heads_up.isVisible())
    window._go_home()
    wait(400)
    window.notification_center.dismiss_all()
    finger.drag(QPoint(640, 708), QPoint(640, 500))
    check("Hochwischen oeffnet Apps", stack.currentWidget() is window.app_launcher)
    finger.tap(QPoint(640, 708))
    check("Home-Leiste", stack.currentWidget() is window.dashboard_view)
    second = window.db.list_pages()[1].id
    finger.tap(window.dashboard_view.nav_bar._buttons[second])
    wait(500)
    check("Seitenwechsel", window.dashboard_view.canvas.current_page_id == second)
    finger.tap(QPoint(640, 708))
    wait(400)
    check("Home fuehrt zur ersten Seite", window.dashboard_view.canvas.current_page_id == window.db.list_pages()[0].id)
    window._sleep_now()
    wait(700)
    check("Display aus", window.is_standby())
    finger.tap(QPoint(400, 400))
    check("Antippen weckt", not window.is_standby())
    check("Wecken loest nichts aus", stack.currentWidget() is window.dashboard_view)


def test_apps(window, finger) -> None:
    window._show_apps()
    wait(400)
    launcher = window.app_launcher
    bar = launcher.scroll.verticalScrollBar()
    if bar.maximum() > 0:
        finger.drag(QPoint(640, 600), QPoint(640, 300))
        check("Apps scrollen ohne zu oeffnen", bar.value() > 0 and window.stack.currentWidget() is launcher, bar.value())
        finger.drag(QPoint(640, 300), QPoint(640, 650))
        wait(900)
    tile = launcher.scroll.widget().findChildren(QPushButton)[0]
    finger.tap(tile)
    wait(300)
    check("App per Tipp geoeffnet", window.stack.currentWidget() is getattr(window, "_app_window", None))
    for entry in window.app_catalog.installed():
        try:
            window._open_app(entry.id)
            wait(260)
            check(f"App {entry.id}", window.stack.currentWidget() is window._app_window)
        except Exception:  # noqa: BLE001
            check(f"App {entry.id}", False, traceback.format_exc())
    before = window.stack.count()
    window._open_app("calculator")
    wait(300)
    check("alte App-Fenster werden entfernt", window.stack.count() == before, window.stack.count())
    window._go_home()


def test_messages(window, finger) -> None:
    from plugins.claude_messages import protocol

    check("Antworten lesen", protocol.parse("Text [[Ja|Nein]]") == ("Text", ["Ja", "Nein"]))
    check("ohne Antworten", protocol.parse("Text") == ("Text", ["OK"]))
    check("Antwort max. 255", len(protocol.reply("x" * 300, "y" * 300, datetime.now())) <= 255)
    check("Nachtruhe", protocol.is_quiet(time(23), 22, 7) and protocol.is_quiet(time(3), 22, 7)
          and not protocol.is_quiet(time(7), 22, 7) and not protocol.is_quiet(time(12), 0, 0))
    plugin = window.plugin_manager.get_instance("claude_messages")
    check("Plugin geladen", plugin is not None)
    if plugin is None:
        return
    calls, services = [], []
    result = {"ok": True}

    def run(actions, on_finished=None, **_kwargs):
        calls.append(actions)
        QTimer.singleShot(20, lambda: on_finished(result["ok"], "" if result["ok"] else "Test"))

    window.state_manager.run_service_actions = run
    window.state_manager.call_service = lambda *args, **kwargs: services.append((args, kwargs))
    event = window.ha_notifications._on_event

    def send(kind, nid, text, title="Titel"):
        event({"type": kind, "notifications": {nid: {
            "title": title, "message": text, "notification_id": nid, "created_at": datetime.now().astimezone().isoformat()}}})

    quiet = plugin._quiet
    plugin._quiet = lambda: False
    window._enter_off()
    send("added", "claude_a", "<b>Frage?</b> [[Ja|Nein|Später]]")
    wait(500)
    check("Nachricht weckt Display", not window.is_standby() and plugin.dialog is not None)
    finger.tap(QPoint(60, 660))
    check("darunter nicht bedienbar", plugin.dialog is not None)
    result["ok"] = False
    finger.tap(plugin.dialog.buttons[1])
    check("Fehler haelt Nachricht offen", plugin.dialog is not None and plugin.dialog.error.isVisible() and plugin.dialog.buttons[1].isEnabled())
    result["ok"] = True
    finger.tap(plugin.dialog.buttons[1])
    value = calls[-1][0]["data"]["value"] if calls else ""
    check("Antwort gesendet", value.startswith("claude_a|Nein|"), value)
    check("Fenster geschlossen", plugin.dialog is None and not plugin.pending)
    check("Benachrichtigung in HA geschlossen", any(kw.get("notification_id") == "claude_a" for _a, kw in services), services)
    check("Verlauf enthaelt Antwort", plugin.history.entries[-1]["answer"] == "Nein")
    send("added", "claude_b", "Eins")
    send("added", "claude_c", "Zwei")
    wait(350)
    check("aelteste zuerst", plugin.dialog is not None and plugin.dialog.message_id == "claude_b")
    event({"type": "removed", "notifications": {"claude_b": {}}})
    check("Loeschen in HA schliesst Fenster", plugin.dialog is None or plugin.dialog.message_id != "claude_b")
    event({"type": "current", "notifications": {}})
    check("Neuverbindung gleicht ab", not plugin.pending)
    plugin._quiet = lambda: True
    window._enter_off()
    send("added", "claude_d", "Nachts")
    wait(300)
    check("Nachtruhe bleibt dunkel", window.is_standby() and plugin.dialog is None)
    window.wake_from_standby()
    wait(400)
    check("erscheint nach dem Wecken", plugin.dialog is not None and plugin.dialog.message_id == "claude_d")
    event({"type": "removed", "notifications": {"claude_d": {}}})
    plugin._quiet = quiet
    send("added", "haustuer", "Es hat geklingelt")
    wait(300)
    check("normale HA-Meldung als Banner", window.shell.heads_up.isVisible() and plugin.dialog is None)
    window.notification_center.dismiss_all()
    check("Loeschen geht an HA", services[-1][1].get("notification_id") == "haustuer", services[-1:])


def test_admin(window, finger) -> None:
    window._show_settings()
    wait(400)
    for index in range(8):
        finger.tap(window.settings_screen._rows.button(index))
        check(f"Einstellungen {index}", window.settings_screen.pages.currentIndex() == index)
        window.grab().save(f"/tmp/ui-neu/einstellungen{index}.png")
    window._switch_to(window.app_store)
    wait(500)
    window.grab().save("/tmp/ui-neu/app-store.png")
    window.app_store.exit_requested.emit()
    wait(400)
    check("Store zurueck", window.stack.currentWidget() is window.app_launcher)
    window._go_home()
    wait(400)
    window._request_edit_mode()
    wait(900)
    check("Editor offen", window.stack.currentWidget() is window.editor_screen)
    window.grab().save("/tmp/ui-neu/editor.png")
    finger.tap(QPoint(640, 708))
    check("Home verwirft Editor nicht", window.stack.currentWidget() is window.editor_screen)


def test_new(window, finger) -> None:
    """Neue Apps: Tastatur, Raeume, Musik, Klima, Energie, Wecker, Spiele."""
    from datetime import timedelta

    from app.apps import arcade, energy, household
    from app.apps.rooms import DeviceCard
    from app.core import alarms
    from app.core.homeassistant import Entity

    calls: list[dict] = []
    manager = window.state_manager
    manager.run_service_actions = lambda actions, on_finished=None: calls.extend(actions)
    states = {e.entity_id: e for e in manager.entities.values()}

    def open_app(app_id: str):
        window._open_app(app_id)
        wait(700)
        view = window._app_window.layout().itemAt(1).widget()
        window.grab().save(f"/tmp/ui-neu/neu-{app_id}.png")
        return view

    def key(char: str):
        board = window.keyboard.main
        return next(k for k, _r, _c in board._keys if k.property("char") == char)

    # Rechenregeln ohne Oberflaeche
    check("2048 verbindet nur einmal", arcade.slide([2, 2, 2, 2]) == ([4, 4, 0, 0], 8) and arcade.slide([4, 0, 2, 2]) == ([4, 4, 0, 0], 4))
    check("2048 Richtungen", arcade.shift([[2, 0], [2, 0]], "down")[0] == [[0, 0], [4, 0]] and arcade.shift([[2, 0], [0, 0]], "right")[0] == [[0, 2], [0, 0]])
    grid = [[""] * 7 for _ in range(6)]
    for column in (0, 1, 2):
        arcade.drop(grid, column, "A")
    check("Computer blockt Dreier", arcade.best_column(grid) == 3, arcade.best_column(grid))
    arcade.drop(grid, 3, "A")
    check("Vier erkannt", len(arcade.four(grid)) == 4)
    flow = energy.balance(3000, 0, 500, 1000)
    check("Akku laedt aus Bilanz", flow["battery"] == 1500, flow)
    check("Messrauschen wird ignoriert", energy.balance(441, 154, 0, 595)["battery"] == 0)
    now = datetime(2026, 12, 28, 6, 59, 59)  # Montag
    alarm = {"id": "x", "time": "07:00", "days": [0], "enabled": True}
    check("Wecker faellig", alarms.due(alarm, now, now + timedelta(seconds=1)) and not alarms.due(alarm, now - timedelta(seconds=5), now))
    check("Wecker naechste Woche", alarms.next_ring(alarm, now + timedelta(seconds=2)).day == 4)
    check("Wecker falscher Tag", not alarms.due({**alarm, "days": [1]}, now, now + timedelta(seconds=1)))
    check("Wecker aus", alarms.next_ring({**alarm, "enabled": False}, now) is None)
    found = household.findings([
        Entity("binary_sensor.rauch", "on", {"device_class": "smoke"}), Entity("binary_sensor.tuer", "on", {"device_class": "door"}),
        Entity("sensor.b", "9", {"device_class": "battery", "unit_of_measurement": "%"}), Entity("light.weg", "unavailable", {}),
        Entity("update.u", "on", {})])
    check("Haus-Check sortiert", [len(v) for v in found.values()] == [1, 1, 1, 1, 1], found)

    # Listen mit Bildschirmtastatur
    window.keyboard.enabled = True
    page = open_app("lists")
    page.local["Probe"] = []
    page.show_list("Probe")
    wait(300)
    finger.tap(page.entry)
    board = window.keyboard.main
    check("Tastatur erscheint", board.isVisible())
    window.grab().save("/tmp/ui-neu/neu-tastatur.png")
    check("Feld bleibt sichtbar", page.entry.mapTo(window, QPoint(0, page.entry.height())).y() < board.mapTo(window, QPoint(0, 0)).y())
    finger.tap(board.shift_key)
    finger.tap(key("M"))
    for char in "ilch":
        finger.tap(key(char))
    check("Tippen schreibt", page.entry.text() == "Milch", page.entry.text())
    enter = next(b for b in board.findChildren(QPushButton) if b.text() == "Enter")
    finger.tap(enter)
    check("Eintrag gespeichert", page.local["Probe"] == [["Milch", False]], page.local.get("Probe"))
    row = page.list.itemAt(0).widget()
    finger.tap(QPoint(300, row.mapTo(window, row.rect().center()).y()))
    check("Eintrag abhaken", page.local["Probe"] == [["Milch", True]], page.local.get("Probe"))
    page._clear_done()
    check("Erledigte loeschen", page.local["Probe"] == [])
    del page.local["Probe"]
    page.ctx.save("lists", page.local)
    if any(i.startswith("todo.") for i in states):
        page.show_list(next(i for i in states if i.startswith("todo.")))
        page.entry.setText("Brot")
        page._add()
        check("geteilte Liste", calls[-1]["service"] == "add_item" and calls[-1]["data"] == {"item": "Brot"}, calls[-1:])
    finger.tap(page.entry)
    window._go_home()
    wait(500)
    check("Tastatur schliesst beim Verlassen", not board.isVisible())
    window.keyboard.enabled = False

    # Raeume
    page = open_app("rooms")
    check("Raeume geladen", len(page.rooms) >= 3, list(page.rooms))
    covers = next((name for name, ids in page.rooms.items() if any(i.startswith("cover.") for i in ids)), None)
    if covers:
        finger.tap(page.rows[covers])
        check("Raum gewechselt", page.current == covers)
        item = next(c for c in page.findChildren(DeviceCard) if c.domain == "cover" and c.isVisible())
        page.scroll.ensureWidgetVisible(item)
        wait(200)
        calls.clear()
        middle = item.slider.mapTo(window, item.slider.rect().center())
        finger.drag(middle + QPoint(80, 0), middle)
        check("Rollladen auf Hoehe", calls and calls[-1]["service"] == "set_cover_position" and 44 <= calls[-1]["data"]["position"] <= 56, calls)
        calls.clear()
        finger.drag(middle, middle - QPoint(0, 90))
        check("Scrollen stellt nichts um", not calls, calls)
        window.grab().save("/tmp/ui-neu/neu-raum.png")
    for app_id in ("board_lights", "board_covers", "board_switches"):
        page = open_app(app_id)
        check(f"Karten {app_id}", bool(page.cards))

    # Klima
    page = open_app("board_climate")
    calls.clear()
    finger.tap(page.plus)
    check("Waermer", calls and calls[-1]["service"] == "set_temperature", calls)
    before = page.dial.target
    calls.clear()
    point = page.dial._point(page.dial.target, page.dial._circle()[1])
    start = page.dial.mapTo(window, point.toPoint())
    goal = page.dial.mapTo(window, page.dial._point(page.dial.minimum + (page.dial.maximum - page.dial.minimum) / 2, page.dial._circle()[1]).toPoint())
    finger.drag(start, goal)
    middle = (page.dial.minimum + page.dial.maximum) / 2
    check("Drehrad", calls and abs(calls[-1]["data"]["temperature"] - middle) <= 1, (before, calls))
    air = next((e for e in states.values() if e.domain == "climate" and e.attributes.get("fan_modes")), None)
    if air:
        page.show_device(air.entity_id)
        wait(400)
        window.grab().save("/tmp/ui-neu/neu-klimaanlage.png")
        check("Geblaesestufen", page.fan_grid.count() == len(air.attributes["fan_modes"]))

    # Musik
    page = open_app("media_center")
    wait(900)
    window.grab().save("/tmp/ui-neu/neu-media_center.png")
    calls.clear()
    finger.tap(page.play)
    check("Wiedergabe", calls and calls[-1]["service"] == "media_play_pause", calls)
    buttons = [b for b in page.favourites.widget().findChildren(QPushButton)]
    finger.tap(buttons[0])
    check("Favorit", calls[-1]["service"] == "select_source", calls[-1:])
    page._show_tab(1)
    wait(300)
    window.grab().save("/tmp/ui-neu/neu-lautsprecher.png")
    other = next(i for i in page.speakers if i != page.current)
    finger.tap(page.speakers[other].link)
    check("Lautsprecher verbinden", calls[-1]["service"] in ("join", "unjoin"), calls[-1:])
    window.shell.open_shade()
    wait(600)
    window.grab().save("/tmp/ui-neu/neu-leiste.png")
    check("Mini-Player", window.mini_player.isVisible())
    window._go_home()
    wait(400)
    window.shell.open_shade()
    wait(500)
    finger.tap(window.mini_player.title)
    wait(500)
    check("Mini-Player oeffnet Musik", window.stack.currentWidget() is getattr(window, "_app_window", None))

    # Energie, Haus-Check, Wetter
    page = open_app("energy_app")
    check("Energiesensoren erkannt", all(page.roles.values()), page.roles)
    page._show(1)
    wait(1500)
    window.grab().save("/tmp/ui-neu/neu-energie-statistik.png")
    open_app("house_check")
    page = open_app("weather")
    wait(2500)
    window.grab().save("/tmp/ui-neu/neu-weather.png")
    check("Wetterdaten", bool(page.now.data), page.now.place)

    # Wecker und Timer
    service = window.alarms
    backup = (service.alarms(), service.timers())
    page = open_app("alarm_clock")
    speaker = next((e.entity_id for e in states.values() if e.domain == "media_player" and e.attributes.get("source_list")), "")
    page.edit({"time": "07:00", "days": [0, 1, 2, 3, 4], "volume": 15, "player": speaker})
    wait(400)
    window.grab().save("/tmp/ui-neu/neu-wecker-stellen.png")
    finger.tap(next(b for b in page.editor.findChildren(QPushButton) if b.text() == "Speichern"))
    check("Wecker gespeichert", len(service.alarms()) == len(backup[0]) + 1)
    window.grab().save("/tmp/ui-neu/neu-wecker.png")
    page._show(1)
    finger.tap(next(b for b in page.findChildren(QPushButton) if b.text() == "5 min"))
    check("Timer laeuft", len(service.timers()) == len(backup[1]) + 1)
    window.grab().save("/tmp/ui-neu/neu-timer.png")
    service.rings = True
    window._enter_off()
    calls.clear()
    service._ring({"kind": "alarm", "label": "Schule", "time": "07:00", "player": "media_player.x", "source": "Radio", "volume": 95})
    wait(300)
    window.grab().save("/tmp/ui-neu/neu-klingelt.png")
    check("Wecker weckt Display", not window.is_standby() and window._ring_screen is not None)
    check("Lautstaerke begrenzt", calls[0]["data"] == {"volume_level": 0.6} and calls[1]["service"] == "select_source", calls)
    finger.tap(next(b for b in window._ring_screen.findChildren(QPushButton) if b.text().startswith("Schlummern")))
    check("Schlummern pausiert", calls[-1]["service"] == "media_pause" and window._ring_screen is None and len(service._snoozed) == 1)
    service.check(datetime.now() + timedelta(minutes=10))
    check("klingelt nach dem Schlummern", window._ring_screen is not None)
    finger.tap(next(b for b in window._ring_screen.findChildren(QPushButton) if b.text() == "Stopp"))
    check("Stopp", window._ring_screen is None)
    service._snoozed.clear()
    service.rings = False
    service.db.set_setting("alarms", backup[0])
    service.db.set_setting("timers", backup[1])

    # Spiele
    page = open_app("game_2048")
    page.field.board, page.score = [[2, 2, 0, 0]] + [[0] * 4 for _ in range(3)], 0
    centre = page.field.mapTo(window, page.field.rect().center())
    finger.drag(centre + QPoint(100, 0), centre - QPoint(100, 0))
    check("2048 wischen", page.field.board[0][0] == 4 and page.score == 4, page.field.board)
    window.grab().save("/tmp/ui-neu/neu-game_2048.png")
    page = open_app("connect_four")
    finger.tap(page.board)
    wait(900)
    stones = [cell for line in page.board.grid for cell in line if cell]
    check("Computer antwortet", sorted(stones) == ["A", "B"] and page.turn == "A", stones)
    window.grab().save("/tmp/ui-neu/neu-connect_four.png")

    # helles Design
    window._toggle_dark()
    wait(500)
    for app_id in ("rooms", "board_climate", "media_center", "energy_app", "alarm_clock"):
        window._open_app(app_id)
        wait(900)
        window.grab().save(f"/tmp/ui-neu/hell-{app_id}.png")
    window._toggle_dark()
    wait(400)
    window._go_home()

class FakePrinter:
    """Simulated printer on localhost: raw TCP protocol and an MJPEG camera."""

    def __init__(self):
        import http.server
        import socketserver
        import threading

        from PySide6.QtCore import QBuffer, QByteArray
        from PySide6.QtGui import QColor, QImage

        self.machine, self.done, self.commands, self.refuse = "BUILDING_FROM_SD", 20, [], False
        fake = self
        image = QImage(640, 480, QImage.Format.Format_RGB32)
        image.fill(QColor("#3A5F4A"))
        raw = QByteArray()
        buffer = QBuffer(raw)
        buffer.open(QBuffer.OpenModeFlag.WriteOnly)
        image.save(buffer, "JPG")
        picture = bytes(raw)

        class Control(socketserver.StreamRequestHandler):
            def handle(self):
                try:
                    for line in self.rfile:
                        self.wfile.write(fake.answer(line.decode().strip().lstrip("~")).encode())
                except OSError:
                    pass  # the client hangs up without waiting for the last answer

        class Camera(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=x")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(b"--x\r\n\r\n" + picture + b"\r\n")
                        threading.Event().wait(0.1)
                except OSError:
                    pass

            def log_message(self, *_args):
                pass

        self.servers = []
        for handler in (Control, Camera):
            server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.servers.append(server)
        self.port, self.camera = (s.server_address[1] for s in self.servers)

    def answer(self, command: str) -> str:
        if command.startswith("M601"):
            return f"CMD M601 Received.\r\n{'Control failed' if self.refuse else 'Control Success'}.\r\nok\r\n"
        if command == "M119":
            return f"CMD M119 Received.\r\nMachineStatus: {self.machine}\r\nMoveMode: MOVING\r\nLED: 1\r\nCurrentFile: halter.gcode\r\nok\r\n"
        if command == "M27":
            return f"CMD M27 Received.\r\nSD printing byte {self.done}/100\r\nLayer: {self.done}/100\r\nok\r\n"
        if command == "M105":
            return "CMD M105 Received.\r\nT0:210.5/210.0 T1:0.0/0.0 B:60.2/60.0\r\nok\r\n"
        if command == "M602":  # control released after every batch
            return "CMD M602 Received.\r\nControl Release.\r\nok\r\n"
        self.commands.append(command)
        self.machine = {"M25": "PAUSED", "M24": "BUILDING_FROM_SD", "M26": "READY"}.get(command, self.machine)
        return f"CMD {command} Received.\r\nok\r\n"

    def close(self):
        for server in self.servers:
            server.shutdown()


def test_printer(window, finger) -> None:
    """Drucker-App gegen einen simulierten Drucker; der echte wird nie angesprochen."""
    import time as clock

    plugin = window.plugin_manager.get_instance("flashforge")
    check("Drucker-Plugin geladen", plugin is not None)
    if plugin is None:
        return
    fake, monitor, manager = FakePrinter(), plugin.monitor, window.state_manager
    calls: list[dict] = []
    manager.run_service_actions = lambda actions, on_finished=None: calls.extend(actions)
    plugin._host = lambda: "127.0.0.1"
    real_get = plugin.settings.get
    plugin.settings.get = lambda key, default=None: fake.port if key == "port" else real_get(key, default)
    entry = window.app_catalog.get("flashforge")
    check("im App-Menue", entry is not None and entry.installed and entry.icon == "printer", entry)
    switch = manager.get_entity(plugin.power_switch())
    check("Steckdose erkannt", switch is not None)

    def poll(ms: int = 500) -> None:
        monitor.refresh()
        wait(ms)

    def shot(name: str) -> None:
        window.grab().save(f"/tmp/ui-neu/drucker-{name}.png")

    before = switch.state
    switch.state = "off"
    window._open_app("flashforge")
    wait(600)
    page = window._app_window.layout().itemAt(1).widget()
    page.camera.url = f"http://127.0.0.1:{fake.camera}/"
    check("aus erkannt", monitor.state == "off" and page.camera.reader is None, monitor.state)
    shot("aus")
    finger.tap(page.power)
    check("einschalten ohne Rueckfrage", calls and calls[-1]["service"] == "turn_on", calls)
    switch.state = "on"
    poll(900)
    check("Druck erkannt", monitor.state == "printing" and monitor.data["layer"] == (20, 100) and monitor.data["file"] == "halter.gcode", (monitor.state, monitor.data))
    check("Kamerabild", page.camera.image is not None)
    calls.clear()
    finger.tap(page.power)
    page._set_power(False)
    check("Ausschalten beim Druck gesperrt", not calls and not page.power.isEnabled(), calls)
    monitor._sample = (clock.monotonic() - 600, 10.0)
    check("Restzeit", 4700 <= (monitor.remaining() or 0) <= 4900, monitor.remaining())
    page.sync()
    shot("druckt")
    finger.tap(page.pause)
    wait(500)
    check("Pause", fake.commands == ["M25"] and monitor.state == "paused" and page.pause.text() == "Fortsetzen", (fake.commands, monitor.state))
    shot("pausiert")
    finger.tap(page.pause)
    wait(500)
    check("Fortsetzen", fake.commands[-1] == "M24" and monitor.state == "printing")
    fake.commands.clear()
    page._move("X", 1)
    check("Achsen beim Druck gesperrt", not fake.commands and not page.home.isEnabled())
    finger.tap(page.cancel)
    shot("frage")
    check("Abbrechen fragt nach", page.ask.isVisible() and not fake.commands)
    finger.tap(page.no)
    check("Nein laesst den Druck laufen", not page.ask.isVisible() and not fake.commands)
    window.notification_center.dismiss_all()
    finger.tap(page.cancel)
    finger.tap(page.yes)
    wait(600)
    check("Abbrechen", fake.commands == ["M26"] and monitor.state == "ready", (fake.commands, monitor.state))
    check("eigener Abbruch ohne Meldung", not any(i.id == "flashforge_finished" for i in window.notification_center.items()))
    page._show_tab(1)
    page._set_step(50)
    wait(300)
    shot("bewegen")
    fake.commands.clear()
    finger.tap(page.axis_buttons["X", -1])
    wait(400)
    finger.tap(page.axis_buttons["Z", -1])
    wait(400)
    moves = [c for c in fake.commands if c.startswith("G1 ")]
    check("Achsen, Z hoechstens 10 mm", [m.split()[1] for m in moves] == ["X-50", "Z-10"], fake.commands)
    finger.tap(page.home)
    wait(400)
    check("Startposition", fake.commands[-1] == "G28")
    fake.refuse = True
    finger.tap(page.home)
    wait(500)
    check("Fehler wird gezeigt", page.ask.isVisible() and not monitor.busy and not page.yes.isVisible())
    finger.tap(page.no)
    fake.refuse = False
    poll()
    calls.clear()
    finger.tap(page.power)
    check("Ausschalten fragt nach", not calls and page.ask.isVisible() and "210" in page.question_text.text(), page.question_text.text())
    finger.tap(page.yes)
    check("ausgeschaltet", calls and calls[-1]["service"] == "turn_off", calls)
    # fertiger Druck, waehrend eine andere Seite offen ist
    fake.machine, fake.done = "BUILDING_FROM_SD", 100
    poll()
    window._go_home()
    wait(500)
    check("Kamera stoppt beim Verlassen", page.camera.reader is None)
    fake.machine = "BUILDING_COMPLETED"
    poll()
    items = [i for i in window.notification_center.items() if i.id == "flashforge_finished"]
    check("Meldung Druck fertig", len(items) == 1 and items[0].title == "Druck fertig", items)
    poll()
    check("nur eine Meldung", sum(i.id == "flashforge_finished" for i in window.notification_center.items()) == 1)
    shot("fertig-meldung")
    items[0].on_open()
    wait(500)
    check("Meldung oeffnet die App", window.stack.currentWidget() is window._app_window)
    # Kamera haengt: Verlassen darf das Panel nicht anhalten oder abstuerzen
    view = window._app_window.layout().itemAt(1).widget()
    view.camera.set_active(False, "")
    view.camera.url = "http://10.255.255.1:9/"
    view.camera.set_active(True, "")
    wait(300)
    started = clock.monotonic()
    window._go_home()
    window._open_app("calculator")
    check("haengende Kamera blockiert nicht", clock.monotonic() - started < 1.0, clock.monotonic() - started)
    wait(7000)
    window.notification_center.dismiss_all()
    switch.state = before
    fake.close()
    window._go_home()


def main() -> int:
    app = QApplication(sys.argv)
    errors: list[str] = []

    def hook(kind, value, trace) -> None:
        errors.append("".join(traceback.format_exception(kind, value, trace)))

    sys.excepthook = hook
    Path("/tmp/ui-neu").mkdir(exist_ok=True)
    window = MainWindow(app)
    window.resize(1280, 720)
    window.show()
    wait(3000)
    finger = Finger(window)
    for name, test in (("shell", test_shell), ("apps", test_apps), ("nachrichten", test_messages), ("verwaltung", test_admin), ("neu", test_new), ("drucker", test_printer)):
        if name in GROUPS:
            try:
                test(window, finger)
            except Exception:  # noqa: BLE001
                check(name, False, traceback.format_exc())
    for error in errors:
        print("AUSNAHME", error)
    print(f"{','.join(GROUPS)}: {passed} bestanden, {len(failures)} fehlgeschlagen, {len(errors)} Ausnahmen", flush=True)
    window.close()
    return 1 if failures or errors else 0


if __name__ == "__main__":
    sys.exit(main())
