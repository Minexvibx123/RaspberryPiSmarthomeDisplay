"""Pop-up, history app and dashboard widget for Claude messages."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from app.apps.kit import AppPage, card
from app.core.dates import ago
from app.ui.shell import AppIcon, clear_layout, enable_touch_scroll
from app.widgets.base import BaseWidget, PropertyDef


def _plain(text: str, name: str = "", wrap: bool = True) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)  # messages are data, never markup
    label.setWordWrap(wrap)
    if name:
        label.setObjectName(name)
    return label


class MessageDialog(QWidget):
    """Modal sheet above every screen. "Später" is always possible."""

    answered = Signal(str, str)
    later = Signal()

    def __init__(self, window, message: dict):
        super().__init__(window)
        self.message_id = message["id"]
        self.setGeometry(window.rect())
        self.sheet = QFrame(self)
        self.sheet.setObjectName("messageSheet")
        layout = QVBoxLayout(self.sheet)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(AppIcon("claude_messages", "message", 52))
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(_plain(f"Claude · {ago(datetime.fromisoformat(message['created']))}", "cardMuted"))
        titles.addWidget(_plain(message["title"], "messageTitle"))
        head.addLayout(titles, 1)
        close = QPushButton("✕")
        close.setObjectName("iconButton")
        close.setFixedSize(48, 48)
        close.setAccessibleName("Später ansehen")
        close.clicked.connect(lambda _checked=False: self.later.emit())
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)
        scroll = enable_touch_scroll(QScrollArea())
        scroll.setWidgetResizable(True)
        text = _plain(message["text"], "messageText")
        text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        scroll.setWidget(text)
        layout.addWidget(scroll, 1)
        self.error = _plain("", "statusBad")
        self.error.hide()
        layout.addWidget(self.error)
        self.buttons: list[QPushButton] = []
        row = QHBoxLayout()
        row.setSpacing(12)
        for index, answer in enumerate(message["answers"]):
            button = QPushButton(answer.replace("&", "&&"))
            button.setMinimumHeight(62)
            button.setProperty("variant", "primary" if index == 0 else "tonal")
            button.clicked.connect(lambda _checked=False, a=answer: self.answered.emit(self.message_id, a))
            self.buttons.append(button)
            row.addWidget(button, 1)
        layout.addLayout(row)
        self._text_length = len(message["text"])
        self._place()

    def _place(self) -> None:
        width = min(760, self.width() - 60)
        lines = self._text_length // 55 + 1
        height = min(self.height() - 60, 268 + 28 * min(lines, 12))
        self.sheet.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)

    def open_animated(self) -> None:
        self.show()
        self.raise_()
        target = self.sheet.pos()
        self._animation = QPropertyAnimation(self.sheet, b"pos", self)
        self._animation.setDuration(260)
        self._animation.setStartValue(target + QPoint(0, 90))
        self._animation.setEndValue(target)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.start()

    def set_busy(self, busy: bool) -> None:
        for button in self.buttons:
            button.setEnabled(not busy)

    def set_error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def mousePressEvent(self, event) -> None:
        event.accept()  # nothing below may react while a message is open

    def paintEvent(self, event) -> None:
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 165))


def _status(entry: dict) -> str:
    age = ago(datetime.fromisoformat(entry["created"]))
    return f"{age} · Deine Antwort: {entry['answer']}" if entry["answer"] else age


class ClaudeHistoryView(AppPage):
    def __init__(self, history, parent=None):
        super().__init__("Claude Nachrichten", parent)
        self.history = history
        scroll = enable_touch_scroll(QScrollArea())
        scroll.setWidgetResizable(True)
        host = QWidget()
        self.list = QVBoxLayout(host)
        self.list.setSpacing(12)
        scroll.setWidget(host)
        self.root.addWidget(scroll, 1)
        history.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        clear_layout(self.list)
        for entry in reversed(self.history.entries):
            frame, layout = card()
            layout.addWidget(_plain(entry["title"], "cardTitle"))
            layout.addWidget(_plain(entry["text"], "cardText"))
            layout.addWidget(_plain(_status(entry), "cardMuted"))
            self.list.addWidget(frame)
        if not self.history.entries:
            self.list.addWidget(_plain("Noch keine Nachrichten. Sobald Claude dir etwas schickt, steht es hier."))
        self.list.addStretch(1)


class ClaudeMessagesWidget(BaseWidget):
    type_name = "claude_messages"
    display_name = "Claude Nachrichten"
    category = "Anzeige"
    icon = "message"
    default_size = (320, 200)
    history = None  # set by the plugin while it is loaded

    PROPERTY_SCHEMA = [PropertyDef("max_items", "Max. Anzahl", "number", 3, min=1, max=10, group="Inhalt")]

    def build_ui(self) -> None:
        clear_layout(self.content_layout)
        self.items = QVBoxLayout()
        self.content_layout.addLayout(self.items)
        self.content_layout.addStretch(1)
        if self.history is not None and not getattr(self, "_connected", False):
            self.history.changed.connect(self.refresh_from_state)
            self._connected = True

    def refresh_from_state(self) -> None:
        clear_layout(self.items)
        color, size = self.get_prop("text_color"), int(self.get_prop("font_size", 16))
        heading = _plain(self.get_prop("name") or "Claude", wrap=False)
        heading.setStyleSheet(f"color: {self.get_prop('accent_color')}; font-size: {size}px; font-weight: 700;")
        self.items.addWidget(heading)
        entries = list(self.history.entries)[-int(self.get_prop("max_items", 3)):] if self.history else []
        for entry in reversed(entries):
            line = _plain(f"{entry['title']}: {entry['text']}")
            line.setStyleSheet(f"color: {color}; font-size: {size - 1}px;")
            meta = _plain(_status(entry), "cardMuted")
            self.items.addWidget(line)
            self.items.addWidget(meta)
        if not entries:
            empty = _plain("Keine Nachrichten")
            empty.setStyleSheet(f"color: {color}; font-size: {size - 1}px;")
            self.items.addWidget(empty)
