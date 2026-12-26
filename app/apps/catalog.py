"""One catalogue for bundled apps, plugin apps and apps installed from repositories."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, Signal

from app.widgets.icons import ICON_NAMES
from app.apps import arcade, forecast, games, home, household, internet, rooms, tools
from app.apps.kit import AppContext

REPO_MARKER = ".homepanel-repo"
CATEGORIES = ["Smart Home", "Werkzeuge", "Familie & Spiele", "Internet", "Erweiterungen"]


@dataclass(frozen=True)
class BuiltinApp:
    id: str
    name: str
    description: str
    category: str
    icon: str
    factory: Callable[[AppContext], object]
    default: bool = False


@dataclass
class AppEntry:
    id: str
    name: str
    description: str
    category: str
    icon: str
    version: str
    author: str
    source: str  # builtin | plugin | repo
    installed: bool
    error: str = ""

    @property
    def removable(self) -> bool:
        return self.source == "repo"


def _board(key: str, name: str, description: str, icon: str, default: bool = False) -> BuiltinApp:
    return BuiltinApp(f"board_{key}", name, description, "Smart Home", icon, home.board_factory(key), default)


def _devices(key: str, name: str, description: str, icon: str, default: bool = False) -> BuiltinApp:
    return BuiltinApp(f"board_{key}", name, description, "Smart Home", icon, rooms.device_board(name, home.BOARDS[key]().select), default)


BUILTIN_APPS: list[BuiltinApp] = [
    BuiltinApp("rooms", "Räume", "Licht, Rollläden, Heizung und Musik nach Zimmern sortiert.", "Smart Home", "sofa", rooms.RoomsPage, True),
    _devices("lights", "Lichter", "Alle Lampen und Lichtschalter mit Dimmer.", "bulb", True),
    _devices("switches", "Schalter", "Steckdosen und Schalter aus Home Assistant.", "power"),
    _board("scenes", "Szenen & Skripte", "Szenen und Skripte mit einem Tipp starten.", "scene", True),
    BuiltinApp("board_climate", "Heizung & Klima", "Drehrad für die Temperatur, Betriebsart und Gebläse.", "Smart Home", "thermometer", rooms.ClimatePage, True),
    _devices("covers", "Rollläden", "Rollläden öffnen, stoppen oder auf eine Höhe fahren.", "blinds", True),
    BuiltinApp("house_check", "Haus-Check", "Warnungen, offene Türen, leere Batterien, Ausfälle und Updates.", "Smart Home", "shield", household.HouseCheckPage, True),
    _board("automations", "Automationen", "Automationen ein- und ausschalten oder auslösen.", "gear"),
    _board("batteries", "Batterien", "Ladestand aller Batteriesensoren, schwächste zuerst.", "battery"),
    _board("presence", "Anwesenheit", "Wer ist zuhause? Personen und Geräte.", "person"),
    _board("security", "Sicherheit", "Türen, Fenster, Rauch, Wasser, Schlösser und Alarm.", "shield", True),
    _board("consumers", "Verbraucher", "Welche Geräte verbrauchen gerade am meisten Strom?", "flash"),
    _board("temperatures", "Temperaturen", "Alle Temperatursensoren auf einen Blick.", "thermometer"),
    BuiltinApp("logbook", "Verlauf", "Letzte Ereignisse aus dem Home-Assistant-Logbuch.", "Smart Home", "list", internet.logbook),
    BuiltinApp("calculator", "Rechner", "Taschenrechner mit Klammern und Potenzen.", "Werkzeuge", "gauge", tools.calculator, True),
    BuiltinApp("notes", "Notizen", "Gemeinsamer Notizzettel, wird automatisch gespeichert.", "Werkzeuge", "list", tools.notes, True),
    BuiltinApp("alarm_clock", "Wecker & Timer", "Wecken mit Musik, mehrere Timer gleichzeitig.", "Werkzeuge", "bell", household.AlarmPage, True),
    BuiltinApp("stopwatch_timer", "Stoppuhr", "Stoppuhr mit Runden und einfacher Timer.", "Werkzeuge", "clock", tools.stopwatch_timer, True),
    BuiltinApp("world_clock", "Weltuhr", "Uhrzeiten in zehn Städten der Welt.", "Werkzeuge", "clock", tools.world_clock),
    BuiltinApp("calendar_notes", "Kalender", "Monatskalender mit Notizen pro Tag.", "Werkzeuge", "calendar", tools.calendar_app),
    BuiltinApp("unit_converter", "Umrechner", "Länge, Gewicht, Volumen, Temperatur und mehr.", "Werkzeuge", "gauge", tools.unit_converter),
    BuiltinApp("dice", "Würfel & Zufall", "Würfel, Münze und Entscheidungshilfe.", "Familie & Spiele", "star", tools.dice),
    BuiltinApp("paint", "Zeichenbrett", "Mit dem Finger malen, in Farben und Strichstärken.", "Familie & Spiele", "smile", tools.paint),
    BuiltinApp("lists", "Listen", "Listen zum Abhaken, auch gemeinsam mit Home Assistant.", "Werkzeuge", "check", household.ListsPage, True),
    BuiltinApp("pomodoro", "Fokus-Timer", "Pomodoro: 25 Minuten Fokus, dann Pause.", "Werkzeuge", "clock", tools.pomodoro),
    BuiltinApp("cleaning", "Display reinigen", "Einfarbige Fläche zum Putzen, auch als Taschenlampe.", "Werkzeuge", "sun", tools.cleaning),
    BuiltinApp("photo_frame", "Fotorahmen", "Diashow aus einem Bilderordner.", "Familie & Spiele", "camera", tools.photo_frame),
    BuiltinApp("counters", "Zähler", "Beliebige Strichlisten und Zähler.", "Werkzeuge", "list", tools.counters),
    BuiltinApp("tictactoe", "Tic-Tac-Toe", "Gegen den Computer oder zu zweit.", "Familie & Spiele", "star", games.tictactoe),
    BuiltinApp("memory", "Memory", "Finde alle Kartenpaare in möglichst wenigen Zügen.", "Familie & Spiele", "smile", games.memory),
    BuiltinApp("game_2048", "2048", "Zahlen wischen und verbinden, bis 2048 erreicht ist.", "Familie & Spiele", "apps", arcade.Game2048, True),
    BuiltinApp("connect_four", "Vier gewinnt", "Gegen den Computer oder zu zweit.", "Familie & Spiele", "coin", arcade.ConnectFour, True),
    BuiltinApp("weather", "Wetter", "Temperaturkurve, Regen und sieben Tage für jeden Ort.", "Internet", "cloud", forecast.WeatherPage, True),
    BuiltinApp("news", "Nachrichten", "Schlagzeilen von Tagesschau und Spiegel.", "Internet", "quote", internet.news),
    BuiltinApp("network_scan", "Netzwerk-Scanner", "Aktive Geräte im Heimnetz finden (nur Ping).", "Internet", "wifi", internet.network_scan),
]
_BUILTIN_BY_ID = {app.id: app for app in BUILTIN_APPS}


@lru_cache(maxsize=None)
def _plugin_icon(plugin_dir) -> str:
    """Optional "icon" of the manifest; unknown names fall back to the apps symbol."""
    try:
        name = json.loads((Path(plugin_dir) / "manifest.json").read_text(encoding="utf-8")).get("icon")
    except (OSError, ValueError, AttributeError):
        name = None
    return name if name in ICON_NAMES else "apps"


class AppCatalog(QObject):
    changed = Signal()

    def __init__(self, db, plugin_manager, state_manager=None, parent=None):
        super().__init__(parent)
        self.db, self.plugin_manager, self.state_manager = db, plugin_manager, state_manager

    def _flag(self, app_id: str) -> str:
        return f"app.installed.{app_id}"

    def entries(self) -> list[AppEntry]:
        result = []
        for app in BUILTIN_APPS:
            installed = bool(self.db.get_setting(self._flag(app.id), app.default))
            result.append(AppEntry(app.id, app.name, app.description, app.category, app.icon,
                                   "1.0.0", "HomePanel", "builtin", installed))
        for info in self.plugin_manager.list_plugins():
            from_repo = (Path(info.plugin_dir) / REPO_MARKER).is_file()
            if info.category != "apps" and not from_repo:
                continue
            result.append(AppEntry(
                info.id, info.name, info.description, "Erweiterungen", _plugin_icon(info.plugin_dir), info.version,
                info.author or "Unbekannt", "repo" if from_repo else "plugin",
                info.state in ("enabled", "error"), info.error or "",
            ))
        return result

    def installed(self) -> list[AppEntry]:
        return [entry for entry in self.entries() if entry.installed]

    def get(self, app_id: str) -> AppEntry | None:
        return next((entry for entry in self.entries() if entry.id == app_id), None)

    def install(self, app_id: str) -> bool:
        if app_id in _BUILTIN_BY_ID:
            self.db.set_setting(self._flag(app_id), True)
            ok = True
        else:
            ok = self.plugin_manager.enable(app_id)
        self.changed.emit()
        return ok

    def remove(self, app_id: str) -> bool:
        if app_id in _BUILTIN_BY_ID:
            self.db.set_setting(self._flag(app_id), False)
        else:
            self.plugin_manager.disable(app_id)
        self.changed.emit()
        return True

    def create_view(self, app_id: str, parent=None):
        builtin = _BUILTIN_BY_ID.get(app_id)
        if builtin is not None:
            view = builtin.factory(AppContext(self.db, self.state_manager, app_id))
            if parent is not None:
                view.setParent(parent)
            return view
        plugin = self.plugin_manager.get_instance(app_id)
        return plugin.create_app_view(parent) if plugin else None
