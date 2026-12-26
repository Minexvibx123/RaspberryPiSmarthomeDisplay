"""Alarm clock and kitchen timers. They run in the background, independent of any page.

Both live in the settings table, so either panel instance can edit them. Only the
display instance rings, otherwise the browser view would start the music twice.
"""
from __future__ import annotations

import sys
import time
import uuid
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
SNOOZE_MINUTES = 9


def next_ring(alarm: dict, now: datetime) -> datetime | None:
    if not alarm.get("enabled"):
        return None
    hour, minute = map(int, alarm["time"].split(":"))
    for offset in range(8):
        moment = (now + timedelta(days=offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if moment > now and (not alarm.get("days") or moment.weekday() in alarm["days"]):
            return moment
    return None


def due(alarm: dict, last: datetime, now: datetime) -> bool:
    """True if the alarm time lies in (last, now]."""
    moment = next_ring(alarm, last)
    return moment is not None and moment <= now


class AlarmService(QObject):
    ringing = Signal(dict)  # {"kind", "label", "time", ...alarm}
    changed = Signal()
    tick = Signal()

    def __init__(self, db, state_manager, parent=None):
        super().__init__(parent)
        self.db, self.state_manager = db, state_manager
        self.rings = "--windowed" not in sys.argv
        self._last = datetime.now()
        self._snoozed: list[tuple[datetime, dict]] = []
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.check)
        self._timer.start(1000)

    # -- storage ----------------------------------------------------------- #
    def alarms(self) -> list[dict]:
        return self.db.get_setting("alarms", []) or []

    def timers(self) -> list[dict]:
        return self.db.get_setting("timers", []) or []

    def save_alarm(self, alarm: dict) -> None:
        alarm.setdefault("id", uuid.uuid4().hex[:8])
        others = [a for a in self.alarms() if a["id"] != alarm["id"]]
        self.db.set_setting("alarms", sorted(others + [alarm], key=lambda a: a["time"]))
        self.changed.emit()

    def delete_alarm(self, alarm_id: str) -> None:
        self.db.set_setting("alarms", [a for a in self.alarms() if a["id"] != alarm_id])
        self.changed.emit()

    def start_timer(self, seconds: int, label: str = "") -> None:
        entry = {"id": uuid.uuid4().hex[:8], "label": label or "Timer", "end": time.time() + seconds, "total": seconds}
        self.db.set_setting("timers", self.timers() + [entry])
        self.changed.emit()

    def cancel_timer(self, timer_id: str) -> None:
        self.db.set_setting("timers", [t for t in self.timers() if t["id"] != timer_id])
        self.changed.emit()

    # -- clock --------------------------------------------------------------- #
    def check(self, now: datetime | None = None) -> None:
        now = now or datetime.now()
        # after a clock change or a long pause only the last minute counts
        last = max(self._last, now - timedelta(seconds=60)) if self._last <= now else now
        self._last = now
        if self.rings:
            for alarm in self.alarms():
                if due(alarm, last, now):
                    if not alarm.get("days"):
                        self.save_alarm({**alarm, "enabled": False})  # one-time alarm
                    self._ring({**alarm, "kind": "alarm"})
            for moment, alarm in list(self._snoozed):
                if moment <= now:
                    self._snoozed.remove((moment, alarm))
                    self._ring(alarm)
            for entry in self.timers():
                if entry["end"] <= now.timestamp():
                    self.cancel_timer(entry["id"])
                    self._ring({"kind": "timer", "label": entry["label"], "time": now.strftime("%H:%M")})
        self.tick.emit()

    def _ring(self, alarm: dict) -> None:
        self.ringing.emit(alarm)
        player = alarm.get("player")
        if player:
            actions = [("volume_set", {"volume_level": max(1, min(60, int(alarm.get("volume", 15)))) / 100})]
            if alarm.get("source"):
                actions.append(("select_source", {"source": alarm["source"]}))  # starts playing by itself
            else:
                actions.append(("media_play", {}))
            self._call(player, actions)

    def _call(self, player: str, actions: list[tuple[str, dict]]) -> None:
        self.state_manager.run_service_actions([
            {"domain": "media_player", "service": service, "entity_id": player, "data": data} for service, data in actions])

    def stop(self, alarm: dict) -> None:
        if alarm.get("player"):
            self._call(alarm["player"], [("media_pause", {})])

    def snooze(self, alarm: dict) -> None:
        self.stop(alarm)
        self._snoozed.append((datetime.now() + timedelta(minutes=SNOOZE_MINUTES), alarm))
