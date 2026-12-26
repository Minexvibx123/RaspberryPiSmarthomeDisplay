"""Bottom / side navigation bar for switching between pages.

Purely data-driven: it reflects whatever pages exist in the database. Adding
a page in the editor immediately adds a nav entry - no code change needed.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from app.ui import design
from app.widgets.icons import icon_pixmap

PAGE_ICON_FALLBACK = "home"


class NavItem(QPushButton):
    """Icon in a pill with the page name below; the pill marks the active page."""

    def __init__(self, icon: str, text: str, active: bool, parent=None):
        super().__init__(parent)
        self.icon_name, self.label, self.active = icon, text, active
        self.setObjectName("navItem")
        self.setAccessibleName(text)
        self.setMinimumSize(64, 58)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = self.width() / 2
        pill = QRectF(center - 32, 3, 64, 31)
        if self.active or self.isDown():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(design.token("tonal" if self.active else "surface_alt")))
            painter.drawRoundedRect(pill, 15.5, 15.5)
        icon_color = design.token("on_tonal" if self.active else "text_secondary")
        painter.drawPixmap(int(center - 12), 6, icon_pixmap(self.icon_name, 24, icon_color))
        font = self.font()
        font.setPixelSize(13)
        font.setBold(self.active)
        painter.setFont(font)
        painter.setPen(QColor(design.token("text" if self.active else "text_secondary")))
        text = painter.fontMetrics().elidedText(self.label, Qt.TextElideMode.ElideRight, self.width() - 6)
        painter.drawText(QRectF(0, 36, self.width(), 20), Qt.AlignmentFlag.AlignCenter, text)


class NavigationBar(QWidget):
    page_selected = Signal(int)
    add_page_requested = Signal()
    page_delete_requested = Signal(int)

    def __init__(self, style: str = "bottom", parent=None):
        super().__init__(parent)
        self.style_mode = style  # "bottom" | "sidebar"
        self.setObjectName("navBar")
        self._buttons: dict[int, QPushButton] = {}
        self._active_id: int | None = None
        self._edit_mode = False

        if style == "sidebar":
            self.layout = QVBoxLayout(self)
            self.setFixedWidth(96)
        else:
            self.layout = QHBoxLayout(self)
            self.setFixedHeight(64)
        self.layout.setContentsMargins(12, 3, 12, 3)
        self.layout.setSpacing(4)

    def set_edit_mode(self, enabled: bool) -> None:
        self._edit_mode = enabled
        self._render_add_button()

    def set_pages(self, pages: list, active_id: int) -> None:
        while self.layout.count():
            item = self.layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self._add_btn = None
        self._buttons.clear()
        self._active_id = active_id
        for page in pages:
            btn = NavItem(page.icon or PAGE_ICON_FALLBACK, page.name, page.id == active_id)
            btn.clicked.connect(lambda checked=False, pid=page.id: self.page_selected.emit(pid))
            self.layout.addWidget(btn, 1)
            self._buttons[page.id] = btn
            if self._edit_mode:
                del_btn = QPushButton("✕")
                del_btn.setObjectName("navDeleteButton")
                del_btn.setAccessibleName(f"Seite {page.name} löschen")
                if self.style_mode == "sidebar":
                    del_btn.setFixedHeight(30)
                else:
                    del_btn.setFixedSize(34, 34)
                del_btn.clicked.connect(
                    lambda checked=False, pid=page.id: self.page_delete_requested.emit(pid)
                )
                self.layout.addWidget(del_btn)
        self._render_add_button()

    def _render_add_button(self) -> None:
        existing = getattr(self, "_add_btn", None)
        if existing:
            self.layout.removeWidget(existing)
            existing.hide()
            existing.deleteLater()
            self._add_btn = None
        if self._edit_mode:
            self._add_btn = QPushButton("+")
            self._add_btn.setObjectName("iconButton")
            self._add_btn.setFixedSize(44, 44)
            self._add_btn.setAccessibleName("Seite hinzufügen")
            self._add_btn.clicked.connect(self.add_page_requested.emit)
            self.layout.addWidget(self._add_btn)
