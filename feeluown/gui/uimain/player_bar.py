import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QVBoxLayout, QSizePolicy,
)
from feeluown.gui.widgets.cover_label import CoverLabelV2, cover_accent
from feeluown.gui.widgets.sidebar_icons import draw_collection_pixel_icon

from feeluown.utils.aio import run_afn
from feeluown.gui.widgets.volume_button import VolumeButton
from feeluown.gui.widgets.progress_slider import ProgressSlider
from feeluown.gui.widgets.labels import ProgressLabel, DurationLabel
from feeluown.gui.components import (
    LineSongLabel,
    MediaButtonsV2,
    LyricButton,
    WatchButton,
    LikeButton,
    NowplayingMVTextButton,
    PlaylistButton,
    SongSourceTag,
)
from feeluown.i18n import t
from feeluown.gui.helpers import IS_MACOS, ClickableMixin

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp

logger = logging.getLogger(__name__)


class ClickableCover(ClickableMixin, CoverLabelV2):
    image_changed = pyqtSignal()

    def __init__(self, app, **kwargs):
        super().__init__(app=app, **kwargs)

    def show_img(self, img):
        super().show_img(img)
        self.image_changed.emit()

    def paintEvent(self, event):
        if self.drawer.get_img() is not None:
            super().paintEvent(event)
            return
        # A missing cover during a track change is not an empty player.
        idle = (
            self._app.playlist.current_song is None
            and self._app.player.current_media is None
        )
        with QPainter(self) as painter:
            draw_collection_pixel_icon(
                painter, "vinyl", self.width() / 2, self.height() / 2,
                size=24, palette=self.palette(), festive=None if idle else False,
            )


class PlayerControlPanel(QFrame):
    accent_changed = pyqtSignal()

    def __init__(self, app: "GuiApp", parent=None):
        super().__init__(parent)
        self._app = app

        self._cover_task = None
        _button_width = 36

        # initialize sub widgets
        self._layout = QHBoxLayout(self)

        self.media_btns = MediaButtonsV2(
            app=self._app, spacing=8, button_width=_button_width, parent=self
        )
        self.media_btns.setup_sunrise()
        self.previous_btn = self.media_btns.previous_btn
        self.pp_btn = self.media_btns.pp_btn
        self.next_btn = self.media_btns.next_btn
        self.volume_btn = VolumeButton(length=_button_width, parent=self)
        self.playlist_btn = PlaylistButton(self._app, length=_button_width, parent=self)
        #: mark song as favorite button
        self.like_btn = LikeButton(self._app, parent=self)
        self.mv_btn = NowplayingMVTextButton(app=self._app, parent=self)
        self.toggle_lyric_btn = LyricButton(self._app, parent=self)
        self.toggle_watch_btn = WatchButton(self._app, self)

        self.playlist_btn.setObjectName("playlist_btn")

        self.progress_slider = ProgressSlider(app=app, parent=self)

        self.playlist_btn.setToolTip(t("playlist-show"))

        self.song_title_label = LineSongLabel(self._app)
        font = self.song_title_label.font()
        font.setPixelSize(14)
        self.song_title_label.setFont(font)
        self.song_title_label.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )
        self.song_source_label = SongSourceTag(self._app, font_size=11, parent=self)

        self.cover_label = ClickableCover(app)
        self.duration_label = DurationLabel(app, parent=self)
        self.position_label = ProgressLabel(app, parent=self)

        # we should enable focus since we want to have shortcut keys
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.volume_btn.change_volume_needed.connect(
            lambda volume: setattr(self._app.player, "volume", volume)
        )
        self._app.player.video_format_changed.connect(
            self.on_video_format_changed, aioqueue=True
        )
        player = self._app.player
        player.metadata_changed.connect(self.on_metadata_changed, aioqueue=True)
        player.volume_changed.connect(self.volume_btn.on_volume_changed, aioqueue=True)
        self.cover_label.clicked.connect(self.show_nowplaying_overlay)
        self.cover_label.image_changed.connect(self._update_accent)
        self._app.theme_mgr.theme_changed.connect(self._update_accent)

        self._setup_ui()
        self._update_accent()

    def _update_accent(self):
        self.accent = cover_accent(self.cover_label.drawer.get_img(), self.palette())
        # QSS resolves palette(highlight) when the application style is loaded.
        self.progress_slider.setStyleSheet(
            "ProgressSlider::sub-page:horizontal, ProgressSlider::handle:horizontal"
            f" {{ background-color: {self.accent.name()}; }}"
        )
        self.accent_changed.emit()

    def _setup_ui(self):
        self.cover_label.setFixedSize(44, 44)
        self.song_source_label.setFixedHeight(15)
        if IS_MACOS:
            self.progress_slider.setFixedHeight(25)  # half of parent height
        else:
            self.progress_slider.setFixedHeight(20)  # half of parent height
        for label in (self.position_label, self.duration_label):
            label.setFixedWidth(50)
            font = label.font()
            font.setPixelSize(12)
            label.setFont(font)
        self.position_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.duration_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for button in (self.mv_btn, self.toggle_lyric_btn, self.toggle_watch_btn):
            button.setFixedSize(30, 22)

        self.progress_slider.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self._sub_layout = QVBoxLayout()
        self._sub_top_layout = QHBoxLayout()
        self._progress_v_layout = QVBoxLayout()
        self._cover_v_layout = QVBoxLayout()

        # add space to make top layout align with progress slider
        self._sub_top_layout.addSpacing(3)
        self._sub_top_layout.addWidget(self.song_title_label)
        self._sub_top_layout.addSpacing(14)
        self._sub_top_layout.addWidget(self.song_source_label)
        self._sub_top_layout.addStretch()
        self._sub_top_layout.addSpacing(10)
        self._sub_top_layout.addWidget(self.like_btn)
        self._sub_top_layout.addSpacing(8)
        self._sub_top_layout.addWidget(self.mv_btn)
        self._sub_top_layout.addSpacing(8)
        self._sub_top_layout.addWidget(self.toggle_lyric_btn)
        self._sub_top_layout.addSpacing(8)
        self._sub_top_layout.addWidget(self.toggle_watch_btn)
        self._sub_top_layout.addSpacing(3)

        self._sub_layout.addSpacing(3)
        self._sub_layout.addStretch(0)
        self._sub_layout.addLayout(self._sub_top_layout)
        self._sub_layout.addStretch(0)
        self._sub_layout.addWidget(self.progress_slider)
        self._sub_layout.addStretch(0)

        self._progress_v_layout.addStretch(0)
        self._progress_v_layout.addWidget(self.position_label)
        self._progress_v_layout.addSpacing(3)
        self._progress_v_layout.addWidget(self.duration_label)
        self._progress_v_layout.addStretch(0)

        # Put the cover_label in a vboxlayout and add strech around it,
        # so that cover_label's sizehint is respected.
        self._cover_v_layout.addStretch(0)
        self._cover_v_layout.addWidget(self.cover_label)
        self._cover_v_layout.addStretch(0)

        self._layout.addSpacing(20)
        self._layout.addWidget(self.media_btns)
        self._layout.addSpacing(20)
        self._layout.addWidget(self.volume_btn)
        self._layout.addSpacing(38)
        self._layout.addLayout(self._cover_v_layout)
        self._layout.addSpacing(10)
        self._layout.addLayout(self._sub_layout)
        self._layout.setStretchFactor(self._sub_layout, 1)
        self._layout.addSpacing(14)
        self._layout.addLayout(self._progress_v_layout)
        self._layout.addStretch(0)
        self._layout.addSpacing(18)
        self._layout.addWidget(self.playlist_btn)
        self._layout.addSpacing(18)
        self._layout.setSpacing(0)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Keep the source switcher accessible when the title needs more room.
        self.song_source_label.set_compact(event.size().width() < 840)

    def on_metadata_changed(self, metadata):
        metadata = metadata or {}
        released = metadata.get("released", "")
        if released:
            self.cover_label.setToolTip(t("album-released-at", released=released))
        else:
            self.cover_label.setToolTip("")
        # Set song artwork.
        artwork = metadata.get("artwork", "")
        source = metadata.get("source", "")
        artwork_uid = metadata.get("uri", artwork)
        # A slow response for the previous song must not recolor the new one.
        if self._cover_task is not None:
            self._cover_task.cancel()
            self._cover_task = None
        self.cover_label.show_img(None)
        if artwork:
            self._cover_task = run_afn(
                self.cover_label.show_cover_with_source, artwork, source, artwork_uid
            )

    def on_video_format_changed(self, video_format):
        if video_format is None:
            self.media_btns.toggle_video_btn.hide()
        else:
            self.media_btns.toggle_video_btn.show()

    def show_nowplaying_overlay(self):
        self._app.ui.nowplaying_overlay.show()
        self._app.ui.nowplaying_overlay.raise_()


class TopPanel(QFrame):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self._app = app

        self._layout = QHBoxLayout(self)
        self.pc_panel = PlayerControlPanel(self._app, self)
        self.setObjectName("top_panel")

        self.setFixedHeight(64)

        self._layout.addWidget(self.pc_panel)
