"""A floating view of the current curated radio program."""

import logging
import sys
from html import escape

from PyQt6.QtCore import QByteArray, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QImage, QLinearGradient, QPainter, QTextLayout, QTextOption,
)
from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)
from requests.exceptions import RequestException

from feeluown.excs import ProviderIOError, ResourceNotFound
from feeluown.gui.helpers import to_cover_media_by_source
from feeluown.gui.theme import DARK, MacOSDark
from feeluown.gui.widgets.cover_label import CoverLabel
from feeluown.gui.widgets.frameless import ResizableFramelessContainer
from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.i18n import t
from feeluown.library import reverse
from feeluown.player import State

logger = logging.getLogger(__name__)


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


def _wrap_reason(label, reason):
    """Keep up to three complete lines alongside the artwork."""
    text = " ".join(reason.split())
    layout = QTextLayout(text, label.font())
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    # QTextLine offsets count UTF-16 code units, including surrogate pairs.
    remaining = text.encode("utf-16-le")
    lines = []
    layout.beginLayout()
    for _ in range(2):
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(label.width() - 1)
        end = line.textLength() * 2
        lines.append(remaining[:end].decode("utf-16-le").strip())
        remaining = remaining[end:]
    layout.endLayout()
    if remaining:
        lines.append(label.fontMetrics().elidedText(
            remaining.decode("utf-16-le"), Qt.TextElideMode.ElideRight, label.width(),
        ))
    label.setText("\n".join(lines))
    label.setToolTip(f"<qt>{escape(reason)}</qt>" if reason else "")
    label.setVisible(bool(reason))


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
        self._reason = QLabel()
        self._buttons = {}
        self._next = QLabel()
        self._rows = []
        if sys.platform != "darwin":
            self.setWindowFlag(Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(t("radio-card-title"))
        self._setup_ui()
        self._setup_style(app.theme_mgr.theme)
        app.theme_mgr.theme_changed.connect(
            self._setup_style, Qt.ConnectionType.QueuedConnection,
        )
        app.fm.curated_radio_changed.connect(self._refresh, aioqueue=True)
        app.player.metadata_changed.connect(self._refresh, aioqueue=True)
        app.player.state_changed.connect(self._refresh, aioqueue=True)

    def dump_state(self):
        return {"geometry": bytes(self.saveGeometry().toBase64()).decode("ascii")}

    def apply_state(self, state):
        if state.get("geometry"):
            data = QByteArray.fromBase64(state["geometry"].encode("ascii"))
            self.restoreGeometry(data)

    def _setup_ui(self):
        body = QWidget()
        body.setObjectName("radioCard")
        body.setFixedWidth(408)
        self.attach_widget(body)
        self._layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(10)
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
        layout.addSpacing(5)
        self._intent = _line("secondary")
        layout.addWidget(self._intent)
        layout.addSpacing(18)
        layout.addLayout(self._current_song_layout())
        layout.addSpacing(18)
        layout.addLayout(self._feedback_buttons())
        layout.addSpacing(18)
        self._setup_upcoming(layout)

    def _current_song_layout(self):
        current = QHBoxLayout()
        current.setSpacing(16)
        self._cover.setFixedSize(116, 116)
        self._cover.show_img(self._placeholder)
        current.addWidget(self._cover)
        info = QVBoxLayout()
        info.setSpacing(4)
        self._reason.setObjectName("reason")
        self._reason.setTextFormat(Qt.TextFormat.PlainText)
        self._reason.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._reason.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        info.addStretch()
        info.addWidget(self._song_title)
        info.addWidget(self._artist)
        info.addSpacing(6)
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
            row.setFixedHeight(30)
            number = QLabel(f"{index + 1:02}")
            number.setObjectName("number")
            number.setFixedWidth(17)
            title = _line("upcoming")
            artist = _line("secondary")
            artist.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            line.addWidget(number)
            line.addWidget(title, 2)
            line.addWidget(artist, 1)
            layout.addWidget(row)
            self._rows.append((row, title, artist))

    def _feedback_buttons(self):
        actions = QHBoxLayout()
        actions.setSpacing(8)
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
            button.setFixedHeight(36)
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
        _wrap_reason(self._reason, reason)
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
        if theme in (DARK, MacOSDark):
            bg, tint, fg, secondary = "#191922", "#34283b", "#faf9ff", "#b8b4c7"
            accent, line, hover = "#ffaca6", "#28ffffff", "#18ffffff"
        else:
            bg, tint, fg, secondary = "#fcfbff", "#f9e8e6", "#231f33", "#6d687e"
            accent, line, hover = "#af3945", "#24231f33", "#10231f33"
        self.setStyleSheet(f"""
            QWidget#radioCard {{
                background: qlineargradient(x1:1, y1:0, x2:0.7, y2:1,
                    stop:0 {tint}, stop:0.65 {bg});
                border: 1px solid {line}; border-radius: 20px;
            }}
            QLabel, QPushButton {{
                color: {fg}; background: transparent; font-size: 13px;
            }}
            QLabel#program {{ font-size: 21px; font-weight: bold; }}
            QLabel#song {{ font-size: 18px; font-weight: bold; }}
            QLabel#secondary {{ color: {secondary}; }}
            QLabel#reason {{ font-size: 14px; }}
            QLabel#status {{ color: {accent}; font-size: 12px; font-weight: bold; }}
            QLabel#next {{ border-top: 1px solid {line}; padding: 13px 0 6px;
                           font-size: 14px; font-weight: bold; }}
            QLabel#number {{ color: {accent}; font-size: 12px; }}
            QLabel#upcoming {{ font-size: 14px; }}
            QPushButton {{ border: 1px solid {line}; border-radius: 10px; }}
            QPushButton#close {{ border: none; font-size: 20px; color: {secondary}; }}
            QPushButton:hover, QPushButton:focus {{ background: {hover}; }}
            QPushButton:checked {{ color: {accent}; border-color: {accent}; }}
            QPushButton:pressed {{ background: {line}; }}
            QPushButton:disabled {{ color: {secondary}; }}
        """)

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
