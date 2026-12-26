"""Rooms and devices as configured in Home Assistant (area, device and entity registry)."""
from __future__ import annotations

import re

from PySide6.QtCore import QObject, Signal

_TECHNICAL = re.compile(r"(shelly\w*|sbht)[-_ ][0-9a-f]{4,}", re.IGNORECASE)
_KIND = {"light": "Licht", "switch": "Schalter", "cover": "Rollladen", "climate": "Thermostat",
         "media_player": "Lautsprecher", "sensor": "Sensor"}


class HomeRegistry(QObject):
    changed = Signal()

    def __init__(self, state_manager, parent=None):
        super().__init__(parent)
        self.state_manager = state_manager
        self.areas: dict[str, str] = {}
        self.entities: dict[str, dict] = {}
        self.devices: dict[str, dict] = {}
        self.error = ""
        self._raw: dict[str, list] = {}
        state_manager.connection_status_changed.connect(self._load)
        if state_manager.connected:
            self._load(True)

    @property
    def ready(self) -> bool:
        return bool(self.entities)

    def _load(self, connected: bool) -> None:
        if not connected or self.state_manager.demo_mode:
            return
        self._raw = {}
        for kind in ("area", "device", "entity"):
            self.state_manager.send_websocket_command(
                {"type": f"config/{kind}_registry/list"},
                lambda ok, result, error, k=kind: self._received(k, ok, result, error))

    def _received(self, kind: str, ok: bool, result, error: str) -> None:
        if not ok or not isinstance(result, list):
            self.error = error or "Raumliste nicht verfügbar"
            self.changed.emit()
            return
        self._raw[kind] = result
        if len(self._raw) < 3:
            return
        self.error = ""
        self.areas = {a["area_id"]: a["name"] for a in self._raw["area"]}
        self.devices = {d["id"]: d for d in self._raw["device"]}
        self.entities = {e["entity_id"]: e for e in self._raw["entity"]}
        self._raw = {}
        self.changed.emit()

    def area_of(self, entity_id: str) -> str:
        entry = self.entities.get(entity_id) or {}
        device = self.devices.get(entry.get("device_id")) or {}
        return self.areas.get(entry.get("area_id") or device.get("area_id") or "", "")

    def device_name(self, entity_id: str) -> str:
        entry = self.entities.get(entity_id) or {}
        device = self.devices.get(entry.get("device_id")) or {}
        return device.get("name_by_user") or device.get("name") or ""

    def is_control(self, entity_id: str) -> bool:
        """False for hidden entities and for settings or diagnostics of a device."""
        entry = self.entities.get(entity_id) or {}
        return not (entry.get("hidden_by") or entry.get("disabled_by") or entry.get("entity_category"))


def distinct_names(entities: list, registry: HomeRegistry | None = None) -> dict[str, str]:
    """Names by entity id; equal ones are numbered."""
    result, seen = {}, {}
    for entity in sorted(entities, key=lambda e: e.entity_id):
        name = nice_name(entity, registry)
        seen[name] = seen.get(name, 0) + 1
        result[entity.entity_id] = f"{name} {seen[name]}" if seen[name] > 1 else name
    return result


def nice_name(entity, registry: HomeRegistry | None = None) -> str:
    """Readable name: no serial numbers, no doubled words, no underscores."""
    name = entity.friendly_name.replace("_", " ").strip()
    if _TECHNICAL.search(name):
        area = registry.area_of(entity.entity_id) if registry else ""
        return f"{_KIND.get(entity.domain, 'Gerät')} {area}".strip()
    words = ["Rollladen" if word == "Rolladen" else word for word in name.split()]
    half = len(words) // 2
    if len(words) % 2 == 0 and half:
        left, right = (" ".join(part).casefold().replace("lll", "ll") for part in (words[:half], words[half:]))
        if left == right:
            words = words[:half]
    return " ".join(words)
