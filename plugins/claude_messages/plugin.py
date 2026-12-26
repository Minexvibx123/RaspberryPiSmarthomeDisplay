"""Claude messages: full-size pop-ups with answer buttons.

Transport is a Home Assistant persistent notification whose id starts with
``claude_``; the answer goes into the helper ``input_text.claude_antwort``.
"""
from __future__ import annotations

import json
import logging
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from app.core.notifications import _parse_time
from app.plugins.api import Plugin as PluginBase, PluginSettingDef
from app.widgets.registry import register_widget_class

from . import protocol
from .view import ClaudeHistoryView, ClaudeMessagesWidget, MessageDialog

logger = logging.getLogger(__name__)
SOURCE = "Claude"
CENTER_PREFIX = "claude:"


class History(QObject):
    """Last messages. Only the display instance writes the file."""

    changed = Signal()

    def __init__(self, path: Path, writable: bool):
        super().__init__()
        self.path, self.writable = path, writable
        self.entries: deque[dict] = deque(maxlen=50)
        try:
            self.entries.extend(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass

    def find(self, message_id: str, created: str) -> dict | None:
        return next((e for e in self.entries if e["id"] == message_id and e["created"] == created), None)

    def add(self, entry: dict) -> None:
        self.entries.append(entry)
        self.save()

    def save(self) -> None:
        self.changed.emit()
        if not self.writable:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(list(self.entries), ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)
        except OSError as exc:
            logger.warning("Nachrichtenverlauf nicht gespeichert: %s", exc)


class Plugin(PluginBase):
    settings_schema = [
        PluginSettingDef("reply_entity", "Antwort-Helfer", "text", "input_text.claude_antwort"),
        PluginSettingDef("quiet_start", "Nachtruhe ab (Uhr)", "number", 22),
        PluginSettingDef("quiet_end", "Nachtruhe bis (Uhr)", "number", 7),
    ]

    def register_widgets(self) -> None:
        register_widget_class(ClaudeMessagesWidget)

    def on_load(self) -> None:
        self.window = self.services.resolve("window")
        self.center = self.services.resolve("notifications")
        self.source = self.services.resolve("ha_notifications")
        self.state_manager = self.services.resolve("state_manager")
        data = Path(self.plugin_dir).resolve().parent.parent / "data" / "claude_messages.json"
        self.history = History(data, writable="--windowed" not in sys.argv)
        ClaudeMessagesWidget.history = self.history
        self.pending: dict[str, dict] = {}
        self.dialog: MessageDialog | None = None
        self.window.woke.connect(self._show_next)
        self.source.register_handler(protocol.PREFIX, self._on_message, self._on_removed)

    def on_unload(self) -> None:
        self.source.unregister_handler(protocol.PREFIX)
        try:
            self.window.woke.disconnect(self._show_next)
        except RuntimeError:
            pass
        self.close_message()
        for message_id in self.pending:
            self.center.remove(CENTER_PREFIX + message_id)
        ClaudeMessagesWidget.history = None

    def create_app_view(self, parent=None):
        return ClaudeHistoryView(self.history, parent)

    # -- incoming ---------------------------------------------------------- #
    def _on_message(self, raw: dict, _is_new: bool) -> None:
        text, answers = protocol.parse(str(raw.get("message") or ""))
        self.show_message(raw["notification_id"], str(raw.get("title") or SOURCE), text, answers,
                          _parse_time(raw.get("created_at")))

    def show_message(self, message_id: str, title: str, text: str, answers: list[str],
                     created: datetime | None = None) -> None:
        created = created or datetime.now()
        stamp = created.isoformat(timespec="seconds")
        entry = {"id": message_id, "title": title, "text": text, "created": stamp, "answer": ""}
        self.pending[message_id] = {**entry, "answers": answers}
        self.center.post(
            CENTER_PREFIX + message_id, title, text, source=SOURCE, icon="message", created=created, announce=False,
            on_open=lambda mid=message_id: self._open(mid), on_dismiss=lambda mid=message_id: self._dismissed(mid),
        )
        if self.history.find(message_id, stamp) is None:
            self.history.add(entry)
        if self.dialog is not None and self.dialog.message_id == message_id:
            self.close_message()
        if self._quiet():
            return  # stays in the shade and appears when somebody uses the display
        self.window.wake_from_standby()
        self._show_next()

    def _quiet(self) -> bool:
        def hour(key: str, default: int) -> int:
            value = self.settings.get(key, default)
            return int(default if value is None else value) % 24
        quiet = protocol.is_quiet(datetime.now().time(), hour("quiet_start", 22), hour("quiet_end", 7))
        return self.center.do_not_disturb or (quiet and self.window.is_standby())

    def _show_next(self) -> None:
        if self.dialog is None and self.pending:
            self._open(min(self.pending, key=lambda mid: self.pending[mid]["created"]))

    def _open(self, message_id: str) -> None:
        message = self.pending.get(message_id)
        if message is None:
            return
        self.close_message()
        self.dialog = MessageDialog(self.window, message)
        self.dialog.answered.connect(self._answer)
        self.dialog.later.connect(self.close_message)
        self.dialog.open_animated()

    def close_message(self) -> None:
        if self.dialog is not None:
            self.dialog.hide()
            self.dialog.deleteLater()
            self.dialog = None

    # -- outgoing ---------------------------------------------------------- #
    def _answer(self, message_id: str, answer: str) -> None:
        entity_id = str(self.settings.get("reply_entity", None) or "input_text.claude_antwort")
        value = protocol.reply(message_id, answer, datetime.now())
        if self.dialog is not None:
            self.dialog.set_busy(True)
        self.state_manager.run_service_actions(
            [{"domain": "input_text", "service": "set_value", "entity_id": entity_id, "data": {"value": value}}],
            on_finished=lambda ok, error: self._answer_sent(message_id, answer, ok, error),
        )

    def _answer_sent(self, message_id: str, answer: str, ok: bool, error: str) -> None:
        if not ok:  # keep the message open so the answer is not lost
            logger.warning("Antwort nicht gesendet: %s", error)
            if self.dialog is not None:
                self.dialog.set_busy(False)
                self.dialog.set_error("Antwort konnte nicht gesendet werden. Bitte noch einmal tippen.")
            return
        message = self.pending.get(message_id)
        if message:
            entry = self.history.find(message_id, message["created"])
            if entry:
                entry["answer"] = answer
                self.history.save()
        self._forget(message_id)
        self.source.dismiss(message_id)
        self._show_next()

    def _dismissed(self, message_id: str) -> None:
        self._forget(message_id)
        self.source.dismiss(message_id)

    def _on_removed(self, message_id: str) -> None:
        self._forget(message_id)

    def _forget(self, message_id: str) -> None:
        self.pending.pop(message_id, None)
        self.center.remove(CENTER_PREFIX + message_id)
        if self.dialog is not None and self.dialog.message_id == message_id:
            self.close_message()
