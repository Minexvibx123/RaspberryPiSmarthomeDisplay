"""App drawer: icon grid with category chips, opened by swiping up."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.apps.catalog import CATEGORIES
from app.ui.shell import AppBar, AppIcon, enable_touch_scroll

CELL_WIDTH = 168
ALL = "Alle"


def _tile(entry, callback) -> QPushButton:
    tile = QPushButton()
    tile.setObjectName("launcherTile")
    tile.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    tile.setAccessibleName(entry.name)
    layout = QVBoxLayout(tile)
    layout.setContentsMargins(6, 12, 6, 8)
    layout.setSpacing(9)
    name = QLabel(entry.name)
    name.setObjectName("launcherLabel")
    name.setWordWrap(True)
    name.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
    name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    layout.addWidget(AppIcon(entry.id, entry.icon, 68), 0, Qt.AlignmentFlag.AlignHCenter)
    layout.addWidget(name, 1)
    tile.clicked.connect(lambda _checked=False, app_id=entry.id: callback(app_id))
    return tile


class AppLauncher(QWidget):
    exit_requested = Signal()
    store_requested = Signal()

    def __init__(self, catalog, open_app, parent=None):
        super().__init__(parent)
        self.catalog, self.open_app = catalog, open_app
        self._category = ALL
        self._columns = 7
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)
        store = QPushButton("App-Store")
        store.setObjectName("chip")
        store.clicked.connect(self.store_requested.emit)
        bar = AppBar("Apps", [store])
        bar.back.connect(self.exit_requested.emit)
        root.addWidget(bar)

        chips = QHBoxLayout()
        chips.setContentsMargins(24, 2, 24, 6)
        chips.setSpacing(10)
        self._chips = QButtonGroup(self)
        for category in [ALL] + CATEGORIES:
            chip = QPushButton(category.replace("&", "&&"))
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(category == ALL)
            chip.clicked.connect(lambda _checked=False, c=category: self._select(c))
            self._chips.addButton(chip)
            chips.addWidget(chip)
        chips.addStretch(1)
        root.addLayout(chips)

        self.scroll = enable_touch_scroll(QScrollArea())
        self.scroll.setWidgetResizable(True)
        root.addWidget(self.scroll, 1)
        catalog.changed.connect(self.refresh)
        self.refresh()

    def _select(self, category: str) -> None:
        self._category = category
        self.refresh()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        columns = max(3, (self.width() - 40) // CELL_WIDTH)
        if columns != self._columns:
            self._columns = columns
            self.refresh()

    def sizeHint(self) -> QSize:
        return QSize(1024, 600)

    def refresh(self) -> None:
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(20, 4, 20, 16)
        grid.setSpacing(6)
        entries = sorted(self.catalog.installed(), key=lambda entry: entry.name.casefold())
        shown = [entry for entry in entries if self._category in (ALL, entry.category)]
        for index, entry in enumerate(shown):
            grid.addWidget(_tile(entry, self.open_app), index // self._columns, index % self._columns)
        if not shown:
            text = "Hier ist noch keine App installiert. Im App-Store findest du weitere."
            grid.addWidget(QLabel(text), 0, 0, 1, self._columns, Qt.AlignmentFlag.AlignCenter)
        for column in range(self._columns):
            grid.setColumnStretch(column, 1)
        grid.setRowStretch(len(shown) // self._columns + 1, 1)
        self.scroll.setWidget(container)
