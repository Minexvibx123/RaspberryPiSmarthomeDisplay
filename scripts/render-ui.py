#!/usr/bin/env python3
"""Rendert HomePanel-Ansichten unsichtbar in PNG-Dateien (fuer UI-Vergleiche).

    QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/render-ui.py /tmp/bilder [groesse] [seiten,apps,einstellungen,system]

Nutzt die Datenbank des Projektordners. Nur in einer Entwicklungskopie verwenden:
Es wird eine zweite App-Instanz gestartet, das Backlight bleibt unberuehrt.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/homepanel-ui")
SIZE = tuple(int(v) for v in (sys.argv[2] if len(sys.argv) > 2 else "1280x720").split("x"))
GROUPS = set((sys.argv[3] if len(sys.argv) > 3 else "seiten,apps,einstellungen,system").split(","))
sys.argv = [sys.argv[0], "--windowed"]  # --windowed: kein Zugriff auf das Backlight

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QStackedWidget, QTabWidget  # noqa: E402

import readonly_mode  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

readonly_mode.activate()  # nichts im Haus schalten


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    window = MainWindow(app)
    window.resize(*SIZE)
    window.show()
    wait(3500)

    def shot(name: str, delay: int = 450) -> None:
        wait(delay)
        window.grab().save(str(OUT / f"{name}.png"))
        print(name, flush=True)

    for index, page in enumerate(window.db.list_pages() if "seiten" in GROUPS else []):
        window.dashboard_view.load_page(page.id)
        shot(f"seite{index}-{page.name}", 700)
    window.dashboard_view.load_page(window.db.list_pages()[0].id)
    if "apps" in GROUPS:
        window._show_apps()
        shot("apps")
    for app_id in ("calculator", "board_lights", "weather") if "apps" in GROUPS else ():
        window._open_app(app_id)
        shot(f"app-{app_id}", 900)
    if "einstellungen" in GROUPS:
        window._show_settings()
        shot("einstellungen")
    tabs = window.settings_screen.findChild(QTabWidget) or window.settings_screen.findChild(QStackedWidget)
    if tabs is not None and "einstellungen" in GROUPS:
        for index in (2, 3, 4):
            getattr(window.settings_screen, "show_section", tabs.setCurrentIndex)(index)
            shot(f"einstellungen{index}")
    shell = getattr(window, "shell", None)
    if shell is not None and "system" in GROUPS:
        window._go_home()
        center = window.notification_center
        center.post("test", "Waschmaschine", "Die Wäsche ist fertig.", source="Home Assistant")
        shot("heads-up")
        shell.open_shade()
        shot("schnelleinstellungen", 700)
        shell.close_shade()
        wait(400)
        plugin = window.plugin_manager.get_instance("claude_messages")
        if plugin is not None:
            plugin.show_message("claude_test", "Klimaanlage", "Die Klimaanlage in der Garage läuft wieder. "
                                "Soll ich sie um 22 Uhr ausschalten?", ["Ja", "Nein", "Später"])
            shot("claude-nachricht", 700)
            plugin.close_message()
    if "system" in GROUPS:
        window._enter_dimmed()
        shot("standby")
        window.wake_from_standby()
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
