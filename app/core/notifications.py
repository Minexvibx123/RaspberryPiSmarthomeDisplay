"""System-wide notifications: one centre, fed by Home Assistant and by plugins.

The centre only keeps entries in memory. Home Assistant is the source of truth
for its persistent notifications and sends the current list on every connect,
so nothing has to be written to the configuration database (a write would make
the other panel instance reload its view).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal

logger = logging.getLogger(__name__)


@dataclass
class Notification:
    id: str
    title: str
    message: str
    source: str = "HomePanel"
    icon: str = "bell"
    created: datetime = field(default_factory=datetime.now)
    on_open: Optional[Callable[[], None]] = None
    on_dismiss: Optional[Callable[[], None]] = None


class NotificationCenter(QObject):
    added = Signal(object)    # Notification that should be announced to the user
    changed = Signal()        # the list changed in any way

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: dict[str, Notification] = {}
        self.do_not_disturb = False

    def items(self) -> list[Notification]:
        return sorted(self._items.values(), key=lambda item: item.created, reverse=True)

    def get(self, notification_id: str) -> Optional[Notification]:
        return self._items.get(notification_id)

    def post(self, notification_id: str, title: str, message: str, *, source: str = "HomePanel",
             icon: str = "bell", created: Optional[datetime] = None, announce: bool = True,
             on_open: Optional[Callable[[], None]] = None,
             on_dismiss: Optional[Callable[[], None]] = None) -> Notification:
        item = Notification(notification_id, title, message, source, icon,
                            created or datetime.now(), on_open, on_dismiss)
        self._items[notification_id] = item
        self.changed.emit()
        if announce and not self.do_not_disturb:
            self.added.emit(item)
        return item

    def remove(self, notification_id: str) -> None:
        """Forget an entry without telling its source (the source removed it itself)."""
        if self._items.pop(notification_id, None) is not None:
            self.changed.emit()

    def dismiss(self, notification_id: str) -> None:
        """The user swiped the entry away: remove it and inform its source."""
        item = self._items.pop(notification_id, None)
        if item is None:
            return
        self.changed.emit()
        if item.on_dismiss:
            try:
                item.on_dismiss()
            except Exception:  # noqa: BLE001 - a faulty source must not break the shade
                logger.exception("Dismiss callback of '%s' failed", notification_id)

    def dismiss_all(self) -> None:
        for notification_id in list(self._items):
            self.dismiss(notification_id)

    def set_do_not_disturb(self, enabled: bool) -> None:
        if self.do_not_disturb != enabled:
            self.do_not_disturb = enabled
            self.changed.emit()


def _parse_time(value) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError:
        return datetime.now()


class HomeAssistantNotifications(QObject):
    """Mirrors Home Assistant's persistent notifications into the centre.

    Plugins can claim ids with a prefix (see ``register_handler``); those
    entries are handed to the plugin instead of being shown generically.
    """

    PREFIX = "ha:"

    def __init__(self, state_manager, center: NotificationCenter, parent=None):
        super().__init__(parent)
        self.state_manager, self.center = state_manager, center
        self._handlers: dict[str, tuple[Callable, Callable]] = {}
        self._known: dict[str, dict] = {}
        state_manager.connection_status_changed.connect(self._on_connection)
        if state_manager.connected:
            self._on_connection(True)

    def register_handler(self, prefix: str, on_message: Callable[[dict, bool], None],
                         on_removed: Callable[[str], None]) -> None:
        """``on_message(raw, is_new)`` gets every notification whose id starts with *prefix*."""
        self._handlers[prefix] = (on_message, on_removed)
        for raw in list(self._known.values()):
            if str(raw.get("notification_id", "")).startswith(prefix):
                self.center.remove(self.PREFIX + raw["notification_id"])
                on_message(raw, False)

    def unregister_handler(self, prefix: str) -> None:
        self._handlers.pop(prefix, None)

    def dismiss(self, notification_id: str) -> None:
        self.state_manager.call_service("persistent_notification", "dismiss", notification_id=notification_id)

    def _handler(self, notification_id: str):
        return next((h for prefix, h in self._handlers.items() if notification_id.startswith(prefix)), None)

    def _on_connection(self, connected: bool) -> None:
        if connected and not self.state_manager.demo_mode:
            self.state_manager.subscribe({"type": "persistent_notification/subscribe"}, self._on_event)

    def _on_event(self, event: dict) -> None:
        kind = event.get("type")
        entries = event.get("notifications") or {}
        if not isinstance(entries, dict):
            return
        if kind == "removed":
            for notification_id in entries:
                self._remove(notification_id)
            return
        if kind == "current":
            for notification_id in set(self._known) - set(entries):
                self._remove(notification_id)
        for notification_id, raw in entries.items():
            self._add(notification_id, dict(raw or {}), kind)

    def _remove(self, notification_id: str) -> None:
        if self._known.pop(notification_id, None) is None:
            return
        handler = self._handler(notification_id)
        if handler:
            handler[1](notification_id)
        self.center.remove(self.PREFIX + notification_id)

    def _add(self, notification_id: str, raw: dict, kind: str) -> None:
        raw["notification_id"] = notification_id
        previous = self._known.get(notification_id)
        if previous == raw:
            return  # reconnect: the user has already seen this one
        self._known[notification_id] = raw
        is_new = kind in ("added", "updated")
        handler = self._handler(notification_id)
        if handler:
            handler[0](raw, is_new)
            return
        self.center.post(
            self.PREFIX + notification_id, raw.get("title") or "Home Assistant", raw.get("message") or "",
            source="Home Assistant", icon="home", created=_parse_time(raw.get("created_at")), announce=is_new,
            on_dismiss=lambda nid=notification_id: self.dismiss(nid),
        )
