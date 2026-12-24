"""A floating view of the current curated radio program."""

import logging
import sys
from html import escape

from PyQt6.QtCore import QByteArray, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QImage, QKeySequence, QLinearGradient, QPainter, QShortcut, QTextLayout,
    QTextOption,
)
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)
from requests.exceptions import RequestException

from feeluown.excs import ProviderIOError, ResourceNotFound
from feeluown.gui.helpers import to_cover_media_by_source
from feeluown.gui.theme import DARK, MacOSDark
from feeluown.gui.widgets.cover_label import CoverLabel
from feeluown.gui.widgets.frameless import ResizableFramelessContainer
from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.gui.widgets.size_grip import CornerSizeGrip
from feeluown.i18n import t
from feeluown.library import reverse
from feeluown.player import State

logger = logging.getLogger(__name__)

DEFAULT_SIZE = QSize(344, 344)
ZOOM_STEP = 28


def _record_cover():
    """Placeholder for songs without artwork."""
    image = QImage(240, 240, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, 190, 240)
    gradient.setColorAt(0, QColor("#222954"))
    gradient.setColorAt(0.55, QColor("#8565a2"))
    gradient.setColorAt(1, QColor("#ff9477"))
    painter.fillRect(image.rect(), gradient)
    painter.translate(120, 120)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1d1b31"))
    painter.drawEllipse(-86, -86, 172, 172)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QColor(255, 255, 255, 40))
    for r in range(40, 85, 7):
        painter.drawEllipse(-r, -r, r * 2, r * 2)
    painter.setBrush(QColor("#ffab95"))
    painter.drawEllipse(-32, -32, 64, 64)
    painter.setBrush(QColor("#1d1b31"))
    painter.drawEllipse(-6, -6, 12, 12)
    painter.end()
    return image


def _line(name):
    label = ElidedLineLabel()
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    return label


def _set_line(label, text):
    label.set_src_text(" ".join(text.split()))
    label.setToolTip(f"<qt>{escape(text)}</qt>" if text else "")


class _ReasonLabel(ElidedLineLabel):
    """Keep up to three complete lines alongside the artwork."""

    def _auto_adjust_text(self):
        layout = QTextLayout(self._src_text, self.font())
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        # QTextLine offsets count UTF-16 code units, including surrogate pairs.
        remaining = self._src_text.encode("utf-16-le")
        lines = []
        layout.beginLayout()
        for _ in range(2):
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(self.width() - 1)
            end = line.textLength() * 2
            lines.append(remaining[:end].decode("utf-16-le").strip())
            remaining = remaining[end:]
        layout.endLayout()
        if remaining:
            lines.append(self.fontMetrics().elidedText(
                remaining.decode("utf-16-le"), Qt.TextElideMode.ElideRight, self.width(),
            ))
        self.setText("\n".join(lines))


class DesktopRadioCard(ResizableFramelessContainer):
    """A desktop window that follows the program independently of the queue panel."""

    visibility_changed = pyqtSignal(bool)

    def __init__(self, app):
        super().__init__()
        self._app = app
        self._radio = self._song = None
        self._cover_key = None
        self._placeholder = _record_cover()
        self._cover = CoverLabel(radius=12)
        self._song_title = _line("song")
        self._artist = _line("secondary")
        self._reason = _ReasonLabel()
        self._buttons = {}
        self._next = QLabel()
        self._rows = []
        if sys.platform != "darwin":
            self.setWindowFlag(Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(t("radio-card-title"))
        self.setMinimumSize(284, 288)
        self.resize(DEFAULT_SIZE)
        self._setup_ui()
        self._setup_style(app.theme_mgr.theme)
        app.theme_mgr.theme_changed.connect(
            self._setup_style, Qt.ConnectionType.QueuedConnection,
        )
        app.fm.curated_radio_changed.connect(self._refresh, aioqueue=True)
        app.player.metadata_changed.connect(self._refresh, aioqueue=True)
        app.player.state_changed.connect(self._refresh, aioqueue=True)

    def dump_state(self):
        return {"window_geometry": bytes(self.saveGeometry().toBase64()).decode("ascii")}

    def apply_state(self, state):
        geometry = state.get("window_geometry") or state.get("geometry")
        if geometry:
            data = QByteArray.fromBase64(geometry.encode("ascii"))
            self.restoreGeometry(data)
            # Older cards saved a fixed, content-dependent size. Keep only
            # their position so the compact default also applies on upgrade.
            if "window_geometry" not in state:
                self.resize(DEFAULT_SIZE)

    def _setup_ui(self):
        body = QWidget()
        body.setObjectName("radioCard")
        self.attach_widget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._title = _line("program")
        self._title.setCursor(Qt.CursorShape.SizeAllCursor)
        self._status = QLabel()
        self._status.setObjectName("status")
        close = QPushButton("×")
        close.setFixedSize(24, 24)
        close.setObjectName("close")
        close.setToolTip(t("radio-card-hide"))
        close.setAccessibleName(close.toolTip())
        close.clicked.connect(self.hide)
        header.addWidget(self._title, 1)
        header.addWidget(self._status)
        header.addWidget(close)
        layout.addLayout(header)
        layout.addSpacing(3)
        self._intent = _line("secondary")
        layout.addWidget(self._intent)
        layout.addSpacing(6)
        layout.addLayout(self._current_song_layout(), 4)
        layout.addSpacing(6)
        layout.addLayout(self._feedback_buttons())
        layout.addSpacing(9)
        self._setup_upcoming(layout)
        self._grip = CornerSizeGrip(self)
        self._grip.setFixedSize(18, 18)
        for key, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1)):
            QShortcut(QKeySequence(key), self).activated.connect(
                lambda step=step: self._zoom(step)
            )
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(
            lambda: self.resize(DEFAULT_SIZE)
        )

    def _current_song_layout(self):
        current = QHBoxLayout()
        current.setSpacing(12)
        self._cover.setFixedSize(96, 96)
        self._cover.show_img(self._placeholder)
        current.addWidget(self._cover)
        info = QVBoxLayout()
        info.setSpacing(2)
        self._reason.setObjectName("reason")
        self._reason.setTextFormat(Qt.TextFormat.PlainText)
        self._reason.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._reason.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        info.addStretch()
        info.addWidget(self._song_title)
        info.addWidget(self._artist)
        info.addSpacing(3)
        info.addWidget(self._reason)
        info.addStretch()
        current.addLayout(info, 1)
        return current

    def _setup_upcoming(self, layout):
        self._next.setObjectName("next")
        layout.addWidget(self._next)
        for index in range(3):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            number = QLabel(f"{index + 1:02}")
            number.setObjectName("number")
            title = _line("upcoming")
            artist = _line("secondary")
            artist.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            line.addWidget(number)
            line.addWidget(title, 2)
            line.addWidget(artist, 1)
            layout.addWidget(row, 1)
            self._rows.append((row, title, artist))

    def _feedback_buttons(self):
        actions = QHBoxLayout()
        actions.setSpacing(6)
        for kind, icon, key, width in (
            ("liked", "♡", "like", 5),
            ("disliked", "⊘", "dislike", 6),
            ("more_like_this", "↻", "more", 8),
        ):
            label = t(f"radio-card-{key}")
            button = QPushButton(f"{icon}  {label}")
            button.setAccessibleName(label)
            button.setToolTip(t(f"radio-card-{key}-hint"))
            button.setCheckable(kind != "disliked")
            button.clicked.connect(
                lambda checked, kind=kind: self._give_feedback(kind, checked)
            )
            self._buttons[kind] = button
            actions.addWidget(button, width)
        return actions

    def _give_feedback(self, kind, checked):
        self._app.fm.give_curated_feedback(
            self._radio, self._song, kind, enabled=checked or kind == "disliked",
        )
        self._refresh()

    def _refresh(self, *_):
        if not self.isVisible():
            return
        fm = self._app.fm
        radio = fm.curated_radio
        if radio is None or not radio.active:
            self.hide()
            return
        song = self._app.playlist.current_song
        self._radio, self._song = radio, song
        _set_line(self._title, radio.title or t("radio-program-title"))
        _set_line(self._intent, radio.intent)
        self._intent.setVisible(bool(radio.intent))
        state = self._app.player.state
        if song is None or state == State.stopped:
            self._status.setText(t("radio-card-loading"))
        elif state == State.paused:
            self._status.setText("Ⅱ  " + t("radio-card-paused"))
        else:
            self._status.setText("●  " + t("radio-card-live"))

        _set_line(self._song_title, song.title if song else t("radio-card-loading"))
        _set_line(self._artist, song.artists_name if song else "")
        reason = radio.reason_for(song) if song else ""
        _set_line(self._reason, reason)
        self._reason.setVisible(bool(reason))
        self._update_cover(song)

        for kind, button in self._buttons.items():
            button.setEnabled(song is not None)
            if button.isCheckable():
                button.setChecked(radio.feedback_for(song, kind) is not None)
        more = self._buttons["more_like_this"]
        more.setText(
            "✓  " + t("radio-card-saved") if more.isChecked()
            else "↻  " + t("radio-card-more")
        )

        upcoming = fm.candidates.list_candidates()
        self._next.setText(t("radio-card-next" if upcoming else "radio-program-last"))
        for index, (row, title, artist) in enumerate(self._rows):
            row.setVisible(index < len(upcoming))
            if index < len(upcoming):
                _set_line(title, upcoming[index].title)
                _set_line(artist, upcoming[index].artists_name)

    def _update_cover(self, song):
        metadata = self._app.player.current_metadata
        artwork = metadata.get("artwork")
        # The playlist cursor may move before the new metadata arrives.
        uid = reverse(song) if song else None
        if not uid or metadata.get("uri", uid) != uid:
            artwork = None
        key = (uid, artwork)
        if key == self._cover_key:
            return
        self._cover_key = key
        self._cover.show_img(self._placeholder)
        if artwork:
            self._app.task_mgr.run_afn_preemptive(self._load_cover, key, song.source)

    async def _load_cover(self, key, source):
        uid, artwork = key
        try:
            media = to_cover_media_by_source(self._app.library, source, artwork)
            data = await self._app.img_mgr.get(media, uid)
        except (ProviderIOError, ResourceNotFound, RequestException, OSError):
            logger.warning("Failed to load radio artwork for %s", uid, exc_info=True)
            return
        if data and key == self._cover_key:
            image = QImage.fromData(data)
            if not image.isNull():
                self._cover.show_img(image)

    def _setup_style(self, theme):
        size = self._text_size(self.size())
        for button in self._buttons.values():
            button.setFixedHeight(round(size * 2.5))
        for row, _, _ in self._rows:
            row.setMinimumHeight(size * 2 - 3)
        if theme in (DARK, MacOSDark):
            bg, fg, secondary = "#161616", "#fafafa", "#b5b5b5"
            accent, line, hover = "#ffaca6", "#28ffffff", "#18ffffff"
        else:
            bg, fg, secondary = "#ffffff", "#1c1c1c", "#666666"
            accent, line, hover = "#af3945", "#26000000", "#10000000"
        self.setStyleSheet(f"""
            QWidget#radioCard {{
                background: {bg}; border: 1px solid {line}; border-radius: 16px;
            }}
            QLabel, QPushButton {{
                color: {fg}; background: transparent; font-size: {size}px;
            }}
            QLabel#program {{ font-size: {size + 6}px; font-weight: bold; }}
            QLabel#song {{ font-size: {size + 4}px; font-weight: bold; }}
            QLabel#secondary, QSizeGrip {{ color: {secondary}; }}
            QLabel#reason, QLabel#upcoming {{ font-size: {size + 1}px; }}
            QLabel#status {{ color: {accent}; font-weight: bold; }}
            QLabel#next {{ border-top: 1px solid {line}; padding: 9px 0 4px;
                           font-size: {size + 1}px; font-weight: bold; }}
            QLabel#number {{ color: {secondary}; min-width: {size + 4}px; }}
            QPushButton {{
                border: 1px solid {line}; border-radius: 8px; padding: 0 4px;
            }}
            QPushButton#close {{
                border: none; font-size: 20px; color: {secondary}; padding: 0;
            }}
            QPushButton:hover, QPushButton:focus {{ background: {hover}; }}
            QPushButton:checked {{ color: {accent}; border-color: {accent}; }}
            QPushButton:pressed {{ background: {line}; }}
            QPushButton:disabled {{ color: {secondary}; }}
        """)

    @staticmethod
    def _text_size(size):
        return max(11, min(size.width(), size.height()) // ZOOM_STEP)

    def _zoom(self, step):
        delta = step * ZOOM_STEP
        self.resize(self.size() + QSize(delta, delta))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._grip.move(self.width() - 24, self.height() - 24)
        side = round(min(self.width() * 0.32, self.height() * 0.28))
        self._cover.setFixedSize(side, side)
        # Only repolish the card when its font size changes during a drag.
        if self._text_size(e.size()) != self._text_size(e.oldSize()):
            self._setup_style(self._app.theme_mgr.theme)

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh()
        self.visibility_changed.emit(self.isVisible())

    def hideEvent(self, event):
        super().hideEvent(event)
        self._old_pos = None
        self._radio = self._song = None
        self._cover_key = None
        self._cover.show_img(self._placeholder)
        self.visibility_changed.emit(False)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if not self.windowHandle().startSystemMove():
                super().mousePressEvent(e)
            e.accept()
