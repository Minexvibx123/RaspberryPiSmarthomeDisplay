"""Painted games: 2048 and Connect Four."""
from __future__ import annotations

import random

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.apps.kit import AppContext, AppPage, big_button
from app.ui import design
from app.ui.controls import color, draw_text

SIZE = 4
TILE_COLORS = ["#3B4A5C", "#3F6078", "#2F7F8C", "#2C9A7A", "#5DA648", "#C79A2B", "#DB7B2B", "#D9553F", "#C43D77", "#8B4BC9", "#5B5BE0"]


def slide(row: list[int]) -> tuple[list[int], int]:
    """Move one row to the left; every tile merges at most once."""
    values, result, points = [v for v in row if v], [], 0
    while values:
        value = values.pop(0)
        if values and values[0] == value:
            value += values.pop(0)
            points += value
        result.append(value)
    return result + [0] * (len(row) - len(result)), points


def shift(board: list[list[int]], direction: str) -> tuple[list[list[int]], int]:
    rows = [list(r) for r in (zip(*board) if direction in ("up", "down") else board)]
    flip = direction in ("right", "down")
    moved, points = [], 0
    for row in rows:
        line, gained = slide(row[::-1] if flip else row)
        moved.append(line[::-1] if flip else line)
        points += gained
    return ([list(r) for r in zip(*moved)] if direction in ("up", "down") else moved), points


def movable(board: list[list[int]]) -> bool:
    return any(shift(board, d)[0] != board for d in ("left", "right", "up", "down"))


class Board2048(QWidget):
    swiped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.board = [[0] * SIZE for _ in range(SIZE)]
        self._origin: QPointF | None = None
        self.setMinimumSize(360, 360)

    def mousePressEvent(self, event) -> None:
        self._origin = event.position()

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is None:
            return
        offset = event.position() - self._origin
        self._origin = None
        if max(abs(offset.x()), abs(offset.y())) < 30:
            return
        horizontal = abs(offset.x()) > abs(offset.y())
        self.swiped.emit(("right" if offset.x() > 0 else "left") if horizontal else ("down" if offset.y() > 0 else "up"))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        left, top = (self.width() - side) / 2, (self.height() - side) / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("surface"))
        painter.drawRoundedRect(QRectF(left, top, side, side), 26, 26)
        gap = 12
        cell = (side - gap * (SIZE + 1)) / SIZE
        for y, row in enumerate(self.board):
            for x, value in enumerate(row):
                box = QRectF(left + gap + x * (cell + gap), top + gap + y * (cell + gap), cell, cell)
                tone = TILE_COLORS[min(len(TILE_COLORS) - 1, value.bit_length() - 2)] if value else "tile"
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(tone))
                painter.drawRoundedRect(box, 18, 18)
                if value:
                    size = 44 if value < 100 else 38 if value < 1000 else 30
                    draw_text(painter, box, str(value), size, design.readable("#FFFFFF", tone), True, Qt.AlignmentFlag.AlignCenter)


class Game2048(AppPage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("2048", parent)
        self.ctx, self.score = ctx, 0
        self.root.setContentsMargins(24, 0, 24, 8)
        row = QHBoxLayout()
        row.setSpacing(30)
        self.field = Board2048()
        self.field.swiped.connect(self.move_tiles)
        side = QVBoxLayout()
        self.points, self.best, self.hint = QLabel(), QLabel(), QLabel()
        self.points.setObjectName("bigDigits")
        self.best.setObjectName("statusMuted")
        self.hint.setObjectName("sectionTitle")
        self.hint.setWordWrap(True)
        for widget in (self.points, self.best, self.hint):
            side.addWidget(widget)
        side.addStretch(1)
        side.addWidget(big_button("Neues Spiel", self.new_game, "primary"))
        row.addWidget(self.field, 3)
        row.addLayout(side, 1)
        self.root.addLayout(row, 1)
        saved = ctx.load("game")
        if saved and movable(saved["board"]):
            self.field.board, self.score = saved["board"], saved["score"]
            self._show("Weiter geht's!")
        else:
            self.new_game()

    def _spawn(self) -> None:
        free = [(x, y) for y in range(SIZE) for x in range(SIZE) if not self.field.board[y][x]]
        x, y = random.choice(free)
        self.field.board[y][x] = 4 if random.random() < 0.1 else 2

    def new_game(self) -> None:
        self.field.board, self.score = [[0] * SIZE for _ in range(SIZE)], 0
        self._spawn()
        self._spawn()
        self._show("Wische, um gleiche Zahlen zu verbinden.")

    def move_tiles(self, direction: str) -> None:
        board, points = shift(self.field.board, direction)
        if board == self.field.board:
            return
        self.field.board = board
        self.score += points
        self._spawn()
        over = not movable(self.field.board)
        self._show("Kein Zug mehr möglich." if over else "Geschafft: 2048!" if max(map(max, board)) >= 2048 else "")
        if over:
            self._store()

    def _show(self, text: str) -> None:
        self.points.setText(str(self.score))
        self.best.setText(f"Punkte · Rekord {max(self.score, self.ctx.load('best', 0))}")
        self.hint.setText(text)
        self.field.update()

    def _store(self) -> None:
        # one write when leaving instead of one per move
        self.ctx.save("best", max(self.score, self.ctx.load("best", 0)))
        self.ctx.save("game", {"board": self.field.board, "score": self.score})

    def hideEvent(self, event) -> None:
        self._store()
        super().hideEvent(event)


COLUMNS, ROWS = 7, 6


def drop(grid: list[list[str]], column: int, player: str) -> int | None:
    for row in range(ROWS - 1, -1, -1):
        if not grid[row][column]:
            grid[row][column] = player
            return row
    return None


def four(grid: list[list[str]]) -> list[tuple[int, int]]:
    """Cells of a winning line, empty if there is none."""
    for y in range(ROWS):
        for x in range(COLUMNS):
            if not grid[y][x]:
                continue
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                cells = [(x + i * dx, y + i * dy) for i in range(4)]
                if all(0 <= cx < COLUMNS and 0 <= cy < ROWS and grid[cy][cx] == grid[y][x] for cx, cy in cells):
                    return cells
    return []


def _rate(grid: list[list[str]]) -> int:
    total = sum((grid[y][3] == "B") - (grid[y][3] == "A") for y in range(ROWS)) * 3
    for y in range(ROWS):
        for x in range(COLUMNS):
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                if not (0 <= x + 3 * dx < COLUMNS and 0 <= y + 3 * dy < ROWS):
                    continue
                line = [grid[y + i * dy][x + i * dx] for i in range(4)]
                mine, other = line.count("B"), line.count("A")
                if not other:
                    total += (0, 1, 4, 16, 0)[mine]
                elif not mine:
                    total -= (0, 1, 4, 18, 0)[other]
    return total


def _search(grid, depth: int, alpha: int, beta: int, computer: bool) -> int:
    if four(grid):
        return (-10000 - depth) if computer else (10000 + depth)
    free = [c for c in (3, 2, 4, 1, 5, 0, 6) if not grid[0][c]]
    if not free or depth == 0:
        return _rate(grid) if free else 0
    for column in free:
        row = drop(grid, column, "B" if computer else "A")
        value = _search(grid, depth - 1, alpha, beta, not computer)
        grid[row][column] = ""
        if computer:
            alpha = max(alpha, value)
        else:
            beta = min(beta, value)
        if alpha >= beta:
            break
    return alpha if computer else beta


def best_column(grid: list[list[str]], depth: int = 3) -> int:
    ranked = []
    for column in (3, 2, 4, 1, 5, 0, 6):
        if grid[0][column]:
            continue
        row = drop(grid, column, "B")
        ranked.append((_search(grid, depth - 1, -99999, 99999, False), column))
        grid[row][column] = ""
    return max(ranked, key=lambda item: item[0])[1]


class FourBoard(QWidget):
    chosen = Signal(int)
    TONES = {"A": "#F2C53C", "B": "#E5564A"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = [[""] * COLUMNS for _ in range(ROWS)]
        self.line: list[tuple[int, int]] = []
        self.setMinimumSize(420, 360)

    def _geometry(self) -> tuple[float, float, float]:
        cell = min((self.width() - 20) / COLUMNS, (self.height() - 20) / ROWS)
        return cell, (self.width() - cell * COLUMNS) / 2, (self.height() - cell * ROWS) / 2

    def mouseReleaseEvent(self, event) -> None:
        cell, left, _top = self._geometry()
        column = int((event.position().x() - left) // cell)
        if 0 <= column < COLUMNS:
            self.chosen.emit(column)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cell, left, top = self._geometry()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("#2B5FB8"))
        painter.drawRoundedRect(QRectF(left - 8, top - 8, cell * COLUMNS + 16, cell * ROWS + 16), 26, 26)
        for y, row in enumerate(self.grid):
            for x, player in enumerate(row):
                box = QRectF(left + x * cell + 6, top + y * cell + 6, cell - 12, cell - 12)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(color(self.TONES[player]) if player else color("background"))
                painter.drawEllipse(box)
                if (x, y) in self.line:
                    pen = painter.pen()
                    pen.setStyle(Qt.PenStyle.SolidLine)
                    pen.setColor(color("#FFFFFF"))
                    pen.setWidth(5)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawEllipse(box.adjusted(6, 6, -6, -6))


class ConnectFour(AppPage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Vier gewinnt", parent)
        self.root.setContentsMargins(24, 0, 24, 8)
        self.two_players, self.turn, self.over, self.wins = False, "A", False, {"A": 0, "B": 0}
        self.board = FourBoard()
        self.board.chosen.connect(self.play)
        row, side = QHBoxLayout(), QVBoxLayout()
        self.status, self.score = QLabel(), QLabel()
        self.status.setObjectName("screenTitle")
        self.status.setWordWrap(True)
        self.score.setObjectName("statusMuted")
        self.mode = QPushButton("Zu zweit spielen")
        self.mode.setMinimumHeight(54)
        self.mode.clicked.connect(lambda _checked=False: self._switch_mode())
        side.addWidget(self.status)
        side.addWidget(self.score)
        side.addStretch(1)
        side.addWidget(self.mode)
        side.addWidget(big_button("Neues Spiel", self.new_game, "primary"))
        row.addWidget(self.board, 3)
        row.addLayout(side, 1)
        self.root.addLayout(row, 1)
        self._thinking = QTimer(self)
        self._thinking.setSingleShot(True)
        self._thinking.setInterval(350)
        self._thinking.timeout.connect(self._computer)
        self.new_game()

    def _switch_mode(self) -> None:
        self.two_players = not self.two_players
        self.mode.setText("Gegen Computer" if self.two_players else "Zu zweit spielen")
        self.wins = {"A": 0, "B": 0}
        self.new_game()

    def new_game(self) -> None:
        self._thinking.stop()
        self.board.grid, self.board.line = [[""] * COLUMNS for _ in range(ROWS)], []
        self.turn, self.over = "A", False
        self._show()

    def _show(self) -> None:
        names = {"A": "Gelb", "B": "Rot"}
        if self.board.line:
            text = f"{names[self.turn]} gewinnt!"
        elif self.over:
            text = "Unentschieden"
        else:
            text = f"{names[self.turn]} ist dran" if self.two_players else "Du bist dran" if self.turn == "A" else "Computer denkt …"
        self.status.setText(text)
        self.score.setText(f"Gelb {self.wins['A']} : {self.wins['B']} Rot")
        self.board.update()

    def play(self, column: int) -> None:
        if not self.over and (self.two_players or self.turn == "A"):
            self._put(column)

    def _computer(self) -> None:
        self._put(best_column(self.board.grid))

    def _put(self, column: int) -> None:
        if drop(self.board.grid, column, self.turn) is None:
            return
        self.board.line = four(self.board.grid)
        if self.board.line:
            self.over = True
            self.wins[self.turn] += 1
        elif all(self.board.grid[0]):
            self.over = True
        else:
            self.turn = "B" if self.turn == "A" else "A"
        self._show()
        if not self.over and self.turn == "B" and not self.two_players:
            self._thinking.start()
