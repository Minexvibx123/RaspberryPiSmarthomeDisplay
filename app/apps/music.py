"""Music: cover, transport, favourites, volume and speaker groups; plus the mini player."""
from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from app.apps.kit import AppContext, tr
from app.apps.rooms import LivePage, registry_of
from app.core.http_fetch import fetch_bytes
from app.core.registry import nice_name
from app.ui import design
from app.ui.controls import ChipRow, ElidedLabel, LevelSlider, RoundButton, color, draw_text
from app.ui.shell import enable_touch_scroll
from app.widgets.icons import icon_pixmap

SEEK, SHUFFLE, GROUPING = 2, 32768, 524288


def players(entities: list) -> list:
    """Real speakers first; wall displays without any source are left out when possible."""
    found = [e for e in entities if e.domain == "media_player"]
    real = [e for e in found if e.attributes.get("source_list") or int(e.attributes.get("supported_features") or 0) & GROUPING]
    return sorted(real or found, key=lambda e: e.friendly_name.casefold())


def preferred(entities: list):
    """The player to show without a choice: playing music, then paused, then any."""
    rank = {"playing": 0, "paused": 1, "buffering": 0}
    return min(players(entities), key=lambda e: (rank.get(e.state, 2), e.attributes.get("source") == "TV"), default=None)


def title_of(entity) -> tuple[str, str]:
    a = entity.attributes
    title = a.get("media_title") or a.get("source") or "Nichts ausgewählt"
    detail = a.get("media_artist") or a.get("media_channel") or a.get("media_playlist") or tr(entity.state)
    return str(title), "" if detail == title else str(detail)


def clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


class Cover(QWidget):
    _cache: dict[str, QPixmap] = {}

    def __init__(self, size: int, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.url, self.pixmap = "", None

    def load(self, base: str, path: str) -> None:
        url = path if path.startswith("http") else f"{base.rstrip('/')}{path}" if path else ""
        if url == self.url:
            return
        self.url, self.pixmap = url, self._cache.get(url)
        self.update()
        if url and self.pixmap is None:
            fetch_bytes(url, lambda data, u=url: self._loaded(u, data))

    def _loaded(self, url: str, data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return
        if len(self._cache) > 24:
            self._cache.pop(next(iter(self._cache)))
        self._cache[url] = pixmap.scaled(360, 360, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        if url == self.url:
            self.pixmap = self._cache[url]
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self.width() * 0.1, self.width() * 0.1)
        painter.setClipPath(path)
        if self.pixmap:
            painter.drawPixmap(self.rect(), self.pixmap)
            return
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, color("tonal"))
        gradient.setColorAt(1, color("tile"))
        painter.fillPath(path, gradient)
        inner = self.width() // 3
        painter.drawPixmap((self.width() - inner) // 2, (self.height() - inner) // 2, icon_pixmap("note", inner, design.token("on_tonal")))


class Progress(QWidget):
    seek = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        self.position, self.duration, self.seekable = 0.0, 0.0, False

    def set_state(self, position: float, duration: float, seekable: bool) -> None:
        self.position, self.duration, self.seekable = min(position, duration or position), duration, seekable
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self.seekable and self.duration and 0 <= event.position().x() <= self.width():
            self.position = event.position().x() / self.width() * self.duration
            self.update()
            self.seek.emit(self.position)

    def paintEvent(self, event) -> None:
        if not self.duration:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color("tonal"))
        painter.drawRoundedRect(QRectF(0, 8, self.width(), 6), 3, 3)
        painter.setBrush(color("primary"))
        done = self.width() * self.position / self.duration
        painter.drawRoundedRect(QRectF(0, 8, done, 6), 3, 3)
        if self.seekable:
            painter.drawEllipse(QRectF(min(max(0, done - 7), self.width() - 14), 4, 14, 14))
        line = QRectF(0, 20, self.width(), 18)
        draw_text(painter, line, clock(self.position), 13, "text_secondary")
        draw_text(painter, line, clock(self.duration), 13, "text_secondary", False, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


class SpeakerRow(QFrame):
    def __init__(self, page: "MusicPage", entity_id: str, name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("appCard")
        self.page, self.entity_id = page, entity_id
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(14)
        self.link = RoundButton("link", lambda: page.toggle_group(entity_id), 46, label=f"{name} verbinden")
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.name, self.status = ElidedLabel(name), ElidedLabel()
        self.name.setObjectName("cardTitle")
        self.status.setObjectName("cardMuted")
        texts.addWidget(self.name)
        texts.addWidget(self.status)
        self.volume = LevelSlider("volume")
        self.volume.released.connect(lambda v: page.call(entity_id, "volume_set", {"volume_level": v / 100}))
        layout.addWidget(self.link)
        layout.addLayout(texts, 2)
        layout.addWidget(self.volume, 3)

    def sync(self, entity, group: list[str], master: str) -> None:
        together = self.entity_id in group and len(group) > 1
        self.link.set_variant("primary" if together or self.entity_id == master else "tonal")
        self.link.set_icon("speaker" if self.entity_id == master else "link")
        title, _detail = title_of(entity)
        text = "Ausgewählt" if self.entity_id == master else "Spielt mit" if together else f"{tr(entity.state)} · {title}"
        self.status.setText(text)
        self.volume.set_value((entity.attributes.get("volume_level") or 0) * 100)


class MusicPage(LivePage):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__("Musik", ctx, parent)
        self.registry = registry_of(ctx)
        first = preferred(ctx.entities())
        self.current = first.entity_id if first else ""
        self.speakers: dict[str, SpeakerRow] = {}
        self._sources: tuple = ()
        self.root.setContentsMargins(24, 0, 24, 8)
        self.chips = ChipRow()
        self.chips.chosen.connect(self.show_player)
        self.root.addWidget(self.chips)
        row = QHBoxLayout()
        row.setSpacing(30)
        self.root.addLayout(row, 1)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.cover = Cover(250)
        self.title, self.artist = ElidedLabel(), ElidedLabel()
        self.title.setObjectName("screenTitle")
        self.artist.setObjectName("statusMuted")
        for label in (self.title, self.artist):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress = Progress()
        self.progress.seek.connect(lambda position: self.call(self.current, "media_seek", {"seek_position": round(position)}))
        controls = QHBoxLayout()
        controls.setSpacing(14)
        self.shuffle = RoundButton("shuffle", self._toggle_shuffle, 48, "plain", "Zufall")
        self.play = RoundButton("play", lambda: self.call(self.current, "media_play_pause"), 72, "primary", "Wiedergabe")
        self.mute = RoundButton("volume", self._toggle_mute, 48, "plain", "Stumm")
        controls.addStretch(1)
        controls.addWidget(self.shuffle)
        controls.addWidget(RoundButton("previous", lambda: self.call(self.current, "media_previous_track"), 56, label="Zurück"))
        controls.addWidget(self.play)
        controls.addWidget(RoundButton("next", lambda: self.call(self.current, "media_next_track"), 56, label="Weiter"))
        controls.addWidget(self.mute)
        controls.addStretch(1)
        self.volume = LevelSlider("volume")
        self.volume.released.connect(lambda v: self.call(self.current, "volume_set", {"volume_level": v / 100}))
        left.addStretch(1)
        left.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignHCenter)
        left.addWidget(self.title)
        left.addWidget(self.artist)
        left.addWidget(self.progress)
        left.addLayout(controls)
        left.addWidget(self.volume)
        left.addStretch(1)
        row.addLayout(left, 5)

        right = QVBoxLayout()
        self.tabs = ChipRow()
        self.tabs.chosen.connect(self._show_tab)
        self.pages = QStackedWidget()
        self.favourites, self.speaker_scroll = enable_touch_scroll(QScrollArea()), enable_touch_scroll(QScrollArea())
        for scroll in (self.favourites, self.speaker_scroll):
            scroll.setWidgetResizable(True)
            self.pages.addWidget(scroll)
        right.addWidget(self.tabs)
        right.addWidget(self.pages, 1)
        row.addLayout(right, 6)
        self._show_tab(0)
        self._second = QTimer(self)
        self._second.timeout.connect(self._move_progress)
        self._second.start(1000)
        self.sync()

    def watches(self, entity_id: str) -> bool:
        return entity_id.startswith("media_player.")

    def _show_tab(self, index: int) -> None:
        self.tabs.set_options([(0, "Favoriten"), (1, "Lautsprecher")], index)
        self.pages.setCurrentIndex(index)

    def show_player(self, entity_id: str) -> None:
        self.current = entity_id
        self.sync()

    def _entity(self):
        return self.ctx.state_manager.get_entity(self.current) if self.ctx.state_manager else None

    def _toggle_shuffle(self) -> None:
        entity = self._entity()
        if entity:
            self.call(self.current, "shuffle_set", {"shuffle": not entity.attributes.get("shuffle")})

    def _toggle_mute(self) -> None:
        entity = self._entity()
        if entity:
            self.call(self.current, "volume_mute", {"is_volume_muted": not entity.attributes.get("is_volume_muted")})

    def toggle_group(self, other: str) -> None:
        entity = self._entity()
        if other == self.current:
            return
        if entity and other in (entity.attributes.get("group_members") or []):
            self.call(other, "unjoin")
        else:
            self.call(self.current, "join", {"group_members": [other]})

    def _build_favourites(self, sources: tuple) -> None:
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 4, 6, 8)
        grid.setSpacing(10)
        for index, source in enumerate(sources):
            button = QPushButton(source.replace("&", "&&"))
            button.setObjectName("favourite")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setText(button.fontMetrics().elidedText(button.text(), Qt.TextElideMode.ElideRight, 215))
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            button.setIcon(design.themed_icon("television" if source == "TV" else "note"))
            button.clicked.connect(lambda _checked=False, s=source: self.call(self.current, "select_source", {"source": s}))
            grid.addWidget(button, index // 2, index % 2)
        if not sources:
            grid.addWidget(QLabel("Dieser Lautsprecher meldet keine Favoriten."), 0, 0, 1, 2)
        grid.setRowStretch(len(sources), 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.favourites.setWidget(host)

    def _build_speakers(self, found: list) -> None:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 4, 6, 8)
        layout.setSpacing(10)
        self.speakers = {e.entity_id: SpeakerRow(self, e.entity_id, nice_name(e, self.registry)) for e in found}
        for item in self.speakers.values():
            layout.addWidget(item)
        layout.addStretch(1)
        self.speaker_scroll.setWidget(host)

    def _move_progress(self) -> None:
        entity = self._entity()
        if entity is None or not self.isVisible():
            return
        a = entity.attributes
        position = float(a.get("media_position") or 0)
        if entity.state == "playing" and a.get("media_position_updated_at"):
            try:
                updated = datetime.fromisoformat(str(a["media_position_updated_at"]).replace("Z", "+00:00"))
                position += (datetime.now(timezone.utc) - updated).total_seconds()
            except (ValueError, TypeError):
                pass
        self.progress.set_state(position, float(a.get("media_duration") or 0), bool(int(a.get("supported_features") or 0) & SEEK))

    def sync(self) -> None:
        found = players(self.ctx.entities())
        entity = next((e for e in found if e.entity_id == self.current), found[0] if found else None)
        if entity is None:
            self.title.setText("Kein Lautsprecher gefunden")
            return
        self.current = entity.entity_id
        a = entity.attributes
        self.chips.set_options([(e.entity_id, nice_name(e, self.registry)) for e in found], self.current)
        title, detail = title_of(entity)
        self.title.setText(title)
        self.artist.setText(detail)
        self.cover.load(self.ctx.db.get_setting("ha_url", ""), a.get("entity_picture") or "")
        self.play.set_icon("pause" if entity.state == "playing" else "play")
        self.shuffle.set_variant("tonal" if a.get("shuffle") else "plain")
        self.mute.set_icon("mute" if a.get("is_volume_muted") else "volume")
        self.volume.set_value((a.get("volume_level") or 0) * 100)
        sources = tuple(str(s) for s in a.get("source_list") or [])
        if sources != self._sources or self.favourites.widget() is None:
            self._sources = sources
            self._build_favourites(sources)
        if list(self.speakers) != [e.entity_id for e in found]:
            self._build_speakers(found)
        group = a.get("group_members") or [self.current]
        for e in found:
            self.speakers[e.entity_id].sync(e, group, self.current)
        self._move_progress()


class MiniPlayer(QFrame):
    """Card in the quick settings; a tap opens the music app."""

    opened = Signal()

    def __init__(self, state_manager, base_url, parent=None):
        super().__init__(parent)
        self.setObjectName("notificationCard")
        self.state_manager, self.base_url, self.current = state_manager, base_url, ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)
        self.cover = Cover(56)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.title, self.detail = ElidedLabel(), ElidedLabel()
        self.title.setObjectName("cardTitle")
        self.detail.setObjectName("cardMuted")
        for label in (self.title, self.detail):
            texts.addWidget(label)
        self.play = RoundButton("play", lambda: self._call("media_play_pause"), 48, "primary", "Wiedergabe")
        layout.addWidget(self.cover)
        layout.addLayout(texts, 1)
        layout.addWidget(RoundButton("previous", lambda: self._call("media_previous_track"), 44, "plain", "Zurück"))
        layout.addWidget(self.play)
        layout.addWidget(RoundButton("next", lambda: self._call("media_next_track"), 44, "plain", "Weiter"))
        state_manager.entity_updated.connect(self._changed)

    def _call(self, service: str) -> None:
        self.state_manager.run_service_actions([
            {"domain": "media_player", "service": service, "entity_id": self.current, "data": {}}])

    def _changed(self, entity_id: str, _state) -> None:
        if entity_id.startswith("media_player.") and self.isVisible():
            self.sync()

    def sync(self) -> None:
        entity = preferred(list(self.state_manager.entities.values()))
        self.setVisible(entity is not None)
        if entity is None:
            return
        self.current = entity.entity_id
        title, detail = title_of(entity)
        for label, text in ((self.title, title), (self.detail, " · ".join(p for p in (nice_name(entity), detail) if p))):
            label.setText(text)
        self.cover.load(self.base_url(), entity.attributes.get("entity_picture") or "")
        self.play.set_icon("pause" if entity.state == "playing" else "play")

    def mousePressEvent(self, event) -> None:
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self.rect().contains(event.position().toPoint()):
            self.opened.emit()
