"""Notification widget for displaying Home Assistant persistent notifications."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from app.core.dates import ago
from app.ui import design
from app.ui.shell import enable_touch_scroll
from app.widgets.base import BaseWidget, PropertyDef


class NotificationWidget(BaseWidget):
    type_name = "notification"
    display_name = "Benachrichtigungen"
    category = "Anzeige"
    icon = "shield"
    default_size = (280, 220)
    requires_entity = False

    PROPERTY_SCHEMA = [
        PropertyDef("max_items", "Max. Anzahl", "number", 5, min=1, max=20, group="Inhalt"),
    ]

    def build_ui(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item:
                w = item.widget()
                if w:
                    w.deleteLater()

        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)

        # Header
        header = QWidget()
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 12, 8)
        
        title_layout = QVBoxLayout()
        self.title_label = QLabel(self.get_prop("name") or "Benachrichtigungen")
        self.title_label.setStyleSheet(
            f"color: {self.get_prop('text_color', '#FFFFFF')}; font-size: {int(self.get_prop('font_size', 16))}px; font-weight: 600;"
        )
        title_layout.addWidget(self.title_label)
        header_layout.addLayout(title_layout)
        
        self.content_layout.addWidget(header)

        # Scroll Area for notifications
        self.scroll_area = enable_touch_scroll(QScrollArea())
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        self.scroll_content = QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(12, 0, 12, 12)
        self.scroll_layout.setSpacing(8)
        self.scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        self.scroll_area.setWidget(self.scroll_content)
        self.content_layout.addWidget(self.scroll_area, 1)

        self.center = getattr(self.state_manager, "notification_center", None)
        if self.center is not None and not getattr(self, "_connected", False):
            self.center.changed.connect(self.refresh_from_state)
            self._connected = True

    def refresh_from_state(self) -> None:
        self.title_label.setText(self.get_prop("name") or "Benachrichtigungen")
        while self.scroll_layout.count():
            entry = self.scroll_layout.takeAt(0)
            if entry.widget():
                entry.widget().hide()
                entry.widget().deleteLater()
        items = self.center.items()[: int(self.get_prop("max_items", 5))] if self.center else []
        color, size = self.get_prop("text_color"), int(self.get_prop("font_size", 16))
        if not items:
            self.scroll_layout.addWidget(self._label("Keine Benachrichtigungen", color, size - 2))
        for item in items:
            box = QWidget()
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(0, 4, 0, 6)
            box_layout.setSpacing(2)
            box_layout.addWidget(self._label(item.title, self.get_prop("accent_color"), size - 1, 700))
            if item.message:
                box_layout.addWidget(self._label(item.message, color, size - 2))
            box_layout.addWidget(self._label(f"{item.source} · {ago(item.created)}", design.token("text_secondary"), size - 4))
            self.scroll_layout.addWidget(box)

    @staticmethod
    def _label(text: str, color: str, size: int, weight: int = 400) -> QLabel:
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {color}; font-size: {size}px; font-weight: {weight}; background: transparent;")
        return label
