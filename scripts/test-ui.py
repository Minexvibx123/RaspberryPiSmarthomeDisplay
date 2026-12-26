#!/usr/bin/env python3
"""Bedientest der Oberflaeche mit Touch-Ereignissen (offscreen, ohne Display).

    .venv/bin/python scripts/test-ui.py [shell,apps,nachrichten,verwaltung]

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
GROUPS = (sys.argv[1] if len(sys.argv) > 1 else "shell,apps,nachrichten,verwaltung").split(",")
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
        bar.setValue(0)
        wait(300)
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
    for name, test in (("shell", test_shell), ("apps", test_apps), ("nachrichten", test_messages), ("verwaltung", test_admin)):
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
