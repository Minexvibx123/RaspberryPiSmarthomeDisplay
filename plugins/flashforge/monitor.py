"""Background access to the printer: polling, commands and the "print finished" notice.

Every request takes control of the printer for a moment (M601/M602). A lock keeps
the panel's own requests apart, and nothing here ever blocks the user interface.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from .api import FlashforgeClient

ACTIVE_MS, BACKGROUND_MS = 4_000, 30_000
_TASKS: set = set()  # a QThread must stay referenced until it has finished
_LOCK = threading.Lock()


class _Task(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, client: FlashforgeClient, work: Callable):
        super().__init__()
        self.client, self.work = client, work
        _TASKS.add(self)
        self.finished.connect(self._release)

    def _release(self) -> None:
        _TASKS.discard(self)

    def run(self) -> None:
        try:
            with _LOCK:
                result = self.work(self.client)
            self.done.emit(result)
        except Exception as exc:  # noqa: BLE001 - shown to the user, never raised
            self.failed.emit(str(exc))


class PrinterMonitor(QObject):
    changed = Signal()
    command_failed = Signal(str)
    finished = Signal(str, bool)  # file name, completed (False: ended early)

    def __init__(self, host: str, port: int, is_off: Callable[[], bool], background: bool, parent=None):
        super().__init__(parent)
        self.host, self.port, self.is_off, self.background = host, port, is_off, background
        self.state = "connecting"  # connecting, off, offline, ready, printing, paused, done, busy
        self.data: dict = {}
        self.busy = False  # a command is running
        self._polling = None
        self._cancelled = False
        self._watchers = 0
        self._sample: tuple[float, float] | None = None
        self._last_progress = 0.0
        self._job = ""  # file of the running print, "" if there is none
        self._printing = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._schedule()

    def _schedule(self) -> None:
        if self._watchers:
            self._timer.start(ACTIVE_MS)
        elif self.background:
            self._timer.start(BACKGROUND_MS)
        else:
            self._timer.stop()

    def watch(self, visible: bool) -> None:
        self._watchers = max(0, self._watchers + (1 if visible else -1))
        self._schedule()
        if visible:
            self.refresh()

    def stop(self) -> None:
        self._timer.stop()

    # -- status ------------------------------------------------------------ #
    def refresh(self) -> None:
        if self._polling is not None or self.busy:
            return
        if self.is_off():
            self._sample = None
            self._set("off", {})
            return
        self._polling = _Task(FlashforgeClient(self.host, self.port), lambda client: client.status())
        self._polling.done.connect(self._received)
        self._polling.failed.connect(self._unreachable)
        self._polling.start()

    def _unreachable(self, _error: str) -> None:
        self._polling = None
        self._set("off" if self.is_off() else "offline", {})

    def _received(self, data: dict) -> None:
        self._polling = None
        state, progress = data["state"], float(data["progress"])
        if state in ("printing", "paused"):
            if state == "paused" or self._sample is None or progress < self._sample[1]:
                self._sample = (time.monotonic(), progress)
            self._printing, self._job, self._last_progress = True, data.get("file") or self._job, progress
        elif state in ("ready", "done") and self._printing:
            completed = state == "done" or self._last_progress >= 99
            if not self._cancelled:
                self.finished.emit(self._job, completed)
            self._printing, self._cancelled, self._sample, self._job = False, False, None, ""
        self._set(state, data)

    def _set(self, state: str, data: dict) -> None:
        self.state, self.data = state, data
        self.changed.emit()

    def remaining(self) -> int | None:
        """Estimated seconds left, once enough progress was seen; None before."""
        if self.state != "printing" or self._sample is None:
            return None
        started, first = self._sample
        gained = float(self.data["progress"]) - first
        elapsed = time.monotonic() - started
        if gained < 2 or elapsed < 60:
            return None
        return int(elapsed / gained * (100 - float(self.data["progress"])))

    # -- commands ----------------------------------------------------------- #
    def run(self, work: Callable, timeout: float = 10) -> bool:
        if self.busy:
            return False
        self.busy = True
        task = _Task(FlashforgeClient(self.host, self.port, timeout), work)
        task.done.connect(self._command_done)
        task.failed.connect(self._command_failed)
        task.start()
        self.changed.emit()
        return True

    def _command_done(self, _result) -> None:
        self.busy = False
        self.changed.emit()
        self.refresh()

    def _command_failed(self, error: str) -> None:
        self.busy = self._cancelled = False
        self.changed.emit()
        self.command_failed.emit(error)

    def pause(self) -> None:
        self.run(lambda client: client.pause())

    def resume(self) -> None:
        self.run(lambda client: client.resume())

    def cancel(self) -> None:
        if self.run(lambda client: client.cancel()):
            self._cancelled = True

    def home(self) -> None:
        self.run(lambda client: client.home(), 90)

    def move(self, axis: str, distance: float) -> None:
        self.run(lambda client: client.move(**{f"d{axis.lower()}": distance}), 40)
