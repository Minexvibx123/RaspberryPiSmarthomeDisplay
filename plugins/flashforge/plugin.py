from __future__ import annotations

import sys

from app.plugins.api import Plugin as PluginBase, PluginSettingDef
from app.widgets.registry import register_widget_class

from .app_view import PrinterPage
from .monitor import PrinterMonitor
from .widgets import FlashforgeCameraWidget, PrintControlWidget, PrinterStatusWidget

DEFAULT_HOST = "192.168.178.112"


class Plugin(PluginBase):
    settings_schema = [
        PluginSettingDef("host", "Drucker-IP", "text", DEFAULT_HOST),
        PluginSettingDef("port", "TCP-Port", "number", 8899),
        PluginSettingDef("power_switch", "Steckdose (switch.…, leer = automatisch)", "text", ""),
    ]
    monitor: PrinterMonitor | None = None

    def register_widgets(self):
        register_widget_class(PrinterStatusWidget)
        register_widget_class(PrintControlWidget)
        register_widget_class(FlashforgeCameraWidget)

    def on_load(self):
        self.on_unload()
        # only the display asks in the background, the browser view would double the requests
        self.monitor = PrinterMonitor(self._host(), int(self.settings.get("port", 8899) or 8899), self._is_off, "--windowed" not in sys.argv)
        self.monitor.finished.connect(self._print_finished)

    def on_unload(self):
        if self.monitor is not None:
            self.monitor.stop()
            self.monitor.deleteLater()
            self.monitor = None

    def _host(self) -> str:
        return str(self.settings.get("host", DEFAULT_HOST) or DEFAULT_HOST).strip()

    def _states(self):
        try:
            return self.services.resolve("state_manager")
        except KeyError:
            return None

    def power_switch(self) -> str:
        chosen = str(self.settings.get("power_switch", "") or "").strip()
        states = self._states()
        if chosen or states is None:
            return chosen
        switches = [e for e in states.entities.values() if e.domain == "switch"]
        for word in ("adventurer", "flashforge", "3d-drucker", "3d drucker"):
            for entity in switches:
                if word in entity.friendly_name.casefold():
                    return entity.entity_id
        return ""

    def _is_off(self) -> bool:
        entity_id, states = self.power_switch(), self._states()
        entity = states.get_entity(entity_id) if entity_id and states else None
        return entity is not None and entity.state == "off"

    def _print_finished(self, name: str, completed: bool) -> None:
        try:
            center, window = self.services.resolve("notifications"), self.services.resolve("window")
        except KeyError:
            return
        center.post("flashforge_finished", "Druck fertig" if completed else "Druck beendet",
                    name or ("Das Teil kann entnommen werden." if completed else "Der Druck wurde vorzeitig beendet."),
                    source="3D-Drucker", icon="printer", on_open=lambda: window._open_app("flashforge"))

    def create_app_view(self, parent=None):
        if self.monitor is None:
            self.on_load()
        # follow a changed address without a restart
        self.monitor.host, self.monitor.port = self._host(), int(self.settings.get("port", 8899) or 8899)
        return PrinterPage(self.monitor, self._states(), self.power_switch, f"http://{self._host()}:8080/?action=stream", parent)
