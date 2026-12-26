import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget, QHBoxLayout
from feeluown.gui.widgets.selfpaint_btn import SelfPaintAbstractButton, TriagleButton

from feeluown.player import State
from feeluown.excs import ProviderIOError
from feeluown.utils.aio import run_fn
from feeluown.gui.widgets.textbtn import TextButton
from feeluown.gui.widgets import PlayPauseButton, PlayNextButton, PlayPreviousButton
from feeluown.i18n import t

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp

logger = logging.getLogger(__name__)


class LyricButton(TextButton):
    def __init__(self, app: "GuiApp", **kwargs):
        kwargs.setdefault("height", 16)
        super().__init__(t("lyric-button"), **kwargs)
        self._app = app

        font_size = 9
        self.setCheckable(True)
        self.clicked.connect(self._toggle_lyric_window)
        font = self.font()
        font.setPixelSize(font_size)
        self.setFont(font)

        self._app.ui.lyric_window.installEventFilter(self)

    def _toggle_lyric_window(self):
        lyric_window = self._app.ui.lyric_window
        if lyric_window.isVisible():
            lyric_window.hide()
        else:
            lyric_window.show()

    def eventFilter(self, _, event):
        """Event filter for lyric window"""
        if event.type() == QEvent.Type.Show:
            self.setChecked(True)
        elif event.type() == QEvent.Type.Hide:
            self.setChecked(False)
        return False


def _paint_button_symbol(button, path, *, fill=False):
    painter = QPainter(button)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = button.palette().windowText().color()
    if button.isChecked():
        color = QColor("#d75a4a")
    elif not button.underMouse():
        color.setAlpha(200)
    painter.translate(button.width() / 2, button.height() / 2)
    scale = min(button.width(), button.height(), 18) / 24
    painter.scale(scale, scale)
    painter.translate(-12, -12)
    pen = QPen(color, 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    if fill:
        painter.setBrush(color)
    painter.drawPath(path)


class WatchButton(TextButton):
    def __init__(self, app: "GuiApp", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._app = app

        self.setToolTip(
            t("watch-mode-tooltip"),
        )

        self.setCheckable(True)
        self.setAccessibleName(self.toolTip())
        self.setFixedSize(28, 20)
        self.clicked.connect(self.on_clicked)

    def on_clicked(self):
        self._app.playlist.watch_mode = not self._app.playlist.watch_mode
        # Assume that playlist.watch_mode will only be changed by WatchButton
        if self._app.playlist.watch_mode is True:
            self.setChecked(True)
        else:
            self.setChecked(False)

    def paintEvent(self, event):
        path = QPainterPath()
        path.moveTo(6, 12)
        path.cubicTo(0, 14, 1, 20, 12, 20)
        path.cubicTo(23, 20, 24, 14, 18, 12)
        for x in (8, 12, 16):
            path.moveTo(x, 3 if x == 12 else 5)
            path.cubicTo(x - 3, 9, x + 3, 10, x, 14)
        _paint_button_symbol(self, path)

    def showEvent(self, e):
        self.setChecked(self._app.playlist.watch_mode)
        super().showEvent(e)


class FavButton(SelfPaintAbstractButton):
    def __init__(self, app: "GuiApp", size=(13, 13), parent=None):
        super().__init__(parent=parent)
        self._app = app
        self.setCheckable(True)
        self.setFixedSize(*size)

        self.clicked.connect(self.toggle_liked)
        self.toggled.connect(self.on_toggled)
        self.setObjectName("like_btn")
        self.setToolTip(t("local-liked-tracks-add"))
        self.setAccessibleName(self.toolTip())

        self._model = None

    def paintEvent(self, event):
        path = QPainterPath()
        path.moveTo(12, 20)
        path.cubicTo(10, 18.5, 3, 14, 3, 9)
        path.cubicTo(3, 4, 8.5, 2, 12, 6.5)
        path.cubicTo(15.5, 2, 21, 4, 21, 9)
        path.cubicTo(21, 14, 14, 18.5, 12, 20)
        path.closeSubpath()
        _paint_button_symbol(self, path, fill=self.isChecked())

    def set_model(self, model):
        self._model = model
        self.setDisabled(model is None)
        if model is not None:
            self.setChecked(self.already_in_library(model))

    def toggle_liked(self):
        coll_library = self._app.coll_mgr.get_coll_library()
        model = self._model
        if self.already_in_library(model):
            coll_library.remove(model)
            self._app.show_msg(t("local-liked-tracks-removed"))
        else:
            coll_library.add(model)
            self._app.show_msg(t("local-liked-tracks-added"))

    def on_toggled(self):
        if self.already_in_library(self._model):
            self.setToolTip(t("local-liked-tracks-add"))
        else:
            self.setToolTip(t("local-liked-tracks-remove"))
        self.setAccessibleName(self.toolTip())

    def already_in_library(self, model):
        coll_library = self._app.coll_mgr.get_coll_library()
        return model in coll_library.models


class LikeButton(FavButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setFixedSize(22, 22)
        self._app.playlist.song_changed_v2.connect(self.on_song_changed)

    def on_song_changed(self, song, media):
        self.set_model(song)


class SongMVTextButton(TextButton):
    def __init__(self, app: "GuiApp", song=None, text="MV", **kwargs):
        super().__init__(text, **kwargs)
        self._app = app
        self._song = None
        self._mv = None

        self.bind_song(song)
        self.setDisabled(True)
        self.clicked.connect(self.on_clicked)

    def on_clicked(self):
        if self._mv is not None:
            self._app.watch_mgr.play_video(self._mv)

    def bind_song(self, song):
        if song != self._song:
            self._song = song
            self._mv = None

    async def get_mv(self):
        if self._song is None:
            return None

        try:
            mv = await run_fn(self._app.library.song_get_mv, self._song)
        except ProviderIOError:
            logger.exception("get song mv info failed")
            mv = None
            self.setEnabled(False)
        else:
            if mv is None:
                self.setEnabled(False)
            else:
                self.setToolTip(mv.title)
                self.setEnabled(True)
        self._mv = mv
        return self._mv


class NowplayingMVTextButton(SongMVTextButton):
    def __init__(self, app: "GuiApp", parent=None, **kwargs):
        super().__init__(app, song=None, parent=parent, **kwargs)

        self.setObjectName("mv_btn")
        self._app.playlist.song_mv_changed.connect(
            self.on_song_mv_changed, aioqueue=True
        )

    def on_song_mv_changed(self, _, mv):
        self.setEnabled(mv is not None)
        self._mv = mv


class MediaButtonsV2(QWidget):
    def __init__(self, app: "GuiApp", button_width=30, spacing=0, parent=None):
        super().__init__(parent=parent)
        self._app = app

        self.previous_btn = PlayPreviousButton(parent=self, length=button_width)
        self.pp_btn = PlayPauseButton(parent=self, length=button_width)
        self.next_btn = PlayNextButton(parent=self, length=button_width)
        self.toggle_video_btn = TriagleButton(length=button_width)
        self.toggle_video_btn.hide()
        self.pp_btn.setCheckable(True)
        self.toggle_video_btn.setToolTip(t("show-track-movie"))

        self._layout = QHBoxLayout(self)
        self._layout.setSpacing(spacing)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addWidget(self.previous_btn)
        self._layout.addWidget(self.pp_btn)
        self._layout.addWidget(self.next_btn)
        self._layout.addWidget(self.toggle_video_btn)
        self._transport_layout = self._layout

        self.next_btn.clicked.connect(self._app.playlist.next)
        self.previous_btn.clicked.connect(self._app.playlist.previous)
        self.pp_btn.clicked.connect(self._app.player.toggle)
        self.next_btn.remove_and_play_next.connect(self._on_remove_and_play_next)
        self._app.player.state_changed.connect(
            self._on_player_state_changed, aioqueue=True
        )
        self._app.player.video_format_changed.connect(
            self.on_video_format_changed, aioqueue=True
        )

    def setup_festival_colors(self):
        """Group the main bar's transport buttons for festive hover colors."""
        group = QWidget(self)
        group.setAttribute(Qt.WidgetAttribute.WA_Hover)
        group.setFixedHeight(self.pp_btn.height())
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(self._layout.spacing())
        for button, role in (
            (self.previous_btn, "previous"),
            (self.pp_btn, "play"),
            (self.next_btn, "next"),
        ):
            self._layout.removeWidget(button)
            button.festival_role = role
            layout.addWidget(button)
        self._layout.insertWidget(0, group)
        self._transport_layout = layout

    def set_transport_spacing(self, spacing):
        self._transport_layout.setSpacing(spacing)

    def _on_player_state_changed(self, state):
        self.pp_btn.setChecked(state == State.playing)

    def _on_remove_and_play_next(self):
        current_song = self._app.playlist.current_song
        if current_song:
            self._app.playlist.remove(current_song, by_user=True)

    def on_video_format_changed(self, video_format):
        if video_format is None:
            self.toggle_video_btn.hide()
        else:
            self.toggle_video_btn.show()
