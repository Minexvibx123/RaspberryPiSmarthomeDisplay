"""German on-screen keyboard.

It sits in the window layout, so the page above shrinks and the text field stays
visible. Dialogs get their own keyboard because a modal dialog blocks the window.
Keys are delivered as ordinary key events; the typed text is never stored or logged.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton,
    QTextEdit, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

LETTERS = ["1234567890ß", "qwertzuiopü", "asdfghjklöä", "yxcvbnm,.-"]
SYMBOLS = ["1234567890€", "!\"§$%&/()=?", "@#+*'_:;~|^", "<>[]{}\\°-"]
SHIFT, BACKSPACE, MODE, HIDE, ENTER = "⇧", "⌫", "mode", "▼", "Enter"


def editable(widget) -> QWidget | None:
    """The text field behind *widget* (text areas receive touches on their viewport)."""
    while widget is not None and isValid(widget):
        if isinstance(widget, (QLineEdit, QTextEdit, QPlainTextEdit)):
            return None if widget.isReadOnly() or not widget.isEnabled() else widget
        parent = widget.parentWidget()
        if not isinstance(parent, (QTextEdit, QPlainTextEdit)):
            return None
        widget = parent
    return None


class Keyboard(QWidget):
    KEY_HEIGHT = 50

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("keyboard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.target: QWidget | None = None
        self.shift, self.symbols = False, False
        self._keys: list[tuple[QPushButton, int, int]] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 6)
        root.setSpacing(6)
        for row_index, row_keys in enumerate(LETTERS):
            row = QHBoxLayout()
            row.setSpacing(6)
            if row_index == 3:
                self.shift_key = self._key(SHIFT, self._toggle_shift, "keySpecial")
                row.addWidget(self.shift_key, 3)
            for column in range(len(row_keys)):
                key = self._key("", None)
                key.clicked.connect(lambda _checked=False, k=key: self._type(k.property("char")))
                self._keys.append((key, row_index, column))
                row.addWidget(key, 2)
            if row_index == 3:
                back = self._key(BACKSPACE, lambda: self._press(Qt.Key.Key_Backspace), "keySpecial")
                back.setAutoRepeat(True)
                row.addWidget(back, 3)
            root.addLayout(row)
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.mode_key = self._key("?123", self._toggle_symbols, "keySpecial")
        bottom.addWidget(self.mode_key, 3)
        bottom.addWidget(self._key("←", lambda: self._press(Qt.Key.Key_Left), "keySpecial"), 2)
        bottom.addWidget(self._key("Leertaste", lambda: self._type(" ")), 10)
        bottom.addWidget(self._key("→", lambda: self._press(Qt.Key.Key_Right), "keySpecial"), 2)
        bottom.addWidget(self._key(HIDE, self.dismiss, "keySpecial"), 2)
        bottom.addWidget(self._key(ENTER, lambda: self._press(Qt.Key.Key_Return, "\r"), "keyEnter"), 3)
        root.addLayout(bottom)
        self._relabel()
        self.hide()

    def _key(self, text: str, callback, name: str = "keyCap") -> QPushButton:
        key = QPushButton(text)
        key.setObjectName(name)
        key.setFixedHeight(self.KEY_HEIGHT)
        key.setMinimumWidth(20)
        key.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if callback:
            key.clicked.connect(lambda _checked=False: callback())
        return key

    def _relabel(self) -> None:
        layout = SYMBOLS if self.symbols else LETTERS
        for key, row, column in self._keys:
            char = layout[row][column] if column < len(layout[row]) else ""
            if self.shift and not self.symbols and char != "ß":
                char = char.upper()
            key.setProperty("char", char)
            key.setText(char.replace("&", "&&"))
            key.setEnabled(bool(char))
        self.mode_key.setText("ABC" if self.symbols else "?123")
        self.shift_key.setProperty("active", self.shift)
        self.shift_key.style().unpolish(self.shift_key)
        self.shift_key.style().polish(self.shift_key)

    def _toggle_shift(self) -> None:
        self.shift = not self.shift
        self._relabel()

    def _toggle_symbols(self) -> None:
        self.symbols = not self.symbols
        self._relabel()

    def _type(self, char: str) -> None:
        self._press(0, char)
        if self.shift:
            self.shift = False
            self._relabel()

    def _press(self, key: int, text: str = "") -> None:
        if self.target is None or not isValid(self.target):
            self.dismiss()
            return
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if isValid(self.target):  # Enter may close the page with the field
                QApplication.sendEvent(self.target, QKeyEvent(kind, int(key), Qt.KeyboardModifier.NoModifier, text))

    def open_for(self, target: QWidget, numeric: bool = False) -> None:
        self.target = target
        if not self.isVisible():
            self.shift, self.symbols = False, numeric
            self._relabel()
            self.show()

    def dismiss(self) -> None:
        self.target = None
        self.hide()


class KeyboardController(QObject):
    """Opens the keyboard when a text field is touched and closes it elsewhere."""

    def __init__(self, layout, position: int, parent=None):
        super().__init__(parent)
        self.enabled = "--windowed" not in sys.argv  # the browser view has a real keyboard
        self.main = Keyboard()
        layout.insertWidget(position, self.main)
        QApplication.instance().focusChanged.connect(self._focus_changed)

    def _focus_changed(self, _old, new) -> None:
        # The filter sits on the text field only. A filter for the whole
        # application crashes PySide together with QtWebEngine.
        field = editable(new) if self.enabled and isinstance(new, QWidget) else None
        if field is not None:
            surface = field if isinstance(field, QLineEdit) else field.viewport()
            surface.removeEventFilter(self)
            surface.installEventFilter(self)
        elif new is not self.main.target:
            self.main.dismiss()

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:
            field = editable(obj)
            if field is not None:
                QTimer.singleShot(0, lambda: self.open_for(field))
        return False

    def open_for(self, target) -> None:
        if not isValid(target):
            return
        window = target.window()
        board = self.main
        if isinstance(window, QDialog):
            board = window.findChild(Keyboard)
            if board is None:
                layout = window.layout()
                board = Keyboard(window)
                if isinstance(layout, QFormLayout):
                    layout.addRow(board)
                elif isinstance(layout, QGridLayout):
                    layout.addWidget(board, layout.rowCount(), 0, 1, max(1, layout.columnCount()))
                elif isinstance(layout, QVBoxLayout):
                    layout.addWidget(board)
                else:
                    board.deleteLater()
                    return
                window.setMinimumWidth(min(900, QApplication.primaryScreen().size().width() - 40))
        board.open_for(target, isinstance(target.parentWidget(), QAbstractSpinBox))

    def close(self) -> None:
        self.main.dismiss()
