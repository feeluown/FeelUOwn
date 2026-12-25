import logging
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, QRectF, pyqtSignal
from PyQt6.QtGui import QFont, QPainter, QPalette, QPen
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QVBoxLayout, QSizePolicy, QWidget,
)
from feeluown.gui.widgets.cover_label import CoverLabelV2, cover_accent
from feeluown.gui.widgets.sidebar_icons import draw_collection_pixel_icon

from feeluown.utils.aio import run_afn
from feeluown.gui.widgets.volume_button import VolumeButton
from feeluown.gui import festival
from feeluown.gui.widgets.festival import draw_player_bar
from feeluown.gui.widgets.progress_slider import MainProgressSlider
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


class MCPIndicator(QWidget):
    """Show MCP activity beside the source without changing the seek bar."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(47, 15)  # Include the gap after the source label.
        self._active = False
        self.hide()

    def set_activity(self, state):
        if state == "idle":
            self.hide()
            return
        self._active = state == "active"
        hint = t("mcp-active" if self._active else "mcp-recent")
        self.setToolTip(hint)
        self.setAccessibleName(hint)
        self.show()
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(12, 0)
            ink = self.palette().text().color()
            ink.setAlphaF(0.70 if self._active else 0.56)
            painter.setPen(Qt.PenStyle.NoPen if self._active else QPen(ink, 1.2))
            painter.setBrush(ink if self._active else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QRectF(0.6, 5, 5, 5))
            font = self.font()
            font.setPixelSize(11)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(ink)
            painter.drawText(QRectF(8, 0, 27, 15), Qt.AlignmentFlag.AlignCenter, "MCP")


class PlayerControlPanel(QFrame):
    accent_changed = pyqtSignal()

    def __init__(self, app: "GuiApp", parent=None):
        super().__init__(parent)
        self._app = app

        self._cover_task = None
        _button_width = 36

        # initialize sub widgets
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._listening = False

        self.media_btns = MediaButtonsV2(
            app=self._app, spacing=8, button_width=_button_width, parent=self
        )
        self.media_btns.setup_festival_colors()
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

        self.progress_slider = MainProgressSlider(app=app, parent=self)

        self.playlist_btn.setToolTip(t("playlist-show"))

        self.song_title_label = LineSongLabel(self._app)
        font = self.song_title_label.font()
        font.setPixelSize(14)
        self.song_title_label.setFont(font)
        self.song_title_label.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )
        # Now Playing moves this whole group to its header. Only the label
        # handles the source switcher's context menu.
        self.source_info = QWidget(self)
        self.song_source_label = SongSourceTag(self._app, font_size=11)
        self.mcp_indicator = MCPIndicator(self.source_info)
        app.mcp_activity_changed.connect(self.mcp_indicator.set_activity)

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
        app.player_pos_per300ms.changed.connect(self._twinkle)

    def _twinkle(self, _):
        if festival.current and self.isVisible() and self.isActiveWindow():
            center = self.pp_btn.mapTo(self, self.pp_btn.rect().center())
            self.update(center.x() - 40, center.y() - 28, 80, 56)

    def paintEvent(self, event):
        super().paintEvent(event)
        if festival.current:
            center = self.pp_btn.mapTo(self, self.pp_btn.rect().center())
            with QPainter(self) as painter:
                draw_player_bar(painter, self.rect(), center, self.palette())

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
        source_layout = QHBoxLayout(self.source_info)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.setSpacing(0)
        source_layout.addWidget(self.song_source_label)
        source_layout.addWidget(self.mcp_indicator)
        source_layout.addStretch()
        self.source_info.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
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
        self._layout.addLayout(self._browser_row())

    def _browser_row(self):
        info = QHBoxLayout()
        info.setSpacing(0)
        info.addSpacing(3)
        info.addWidget(self.song_title_label)
        info.addSpacing(14)
        info.addWidget(self.source_info)
        info.addStretch()
        info.addSpacing(10)
        info.addWidget(self.like_btn)
        for button in (self.mv_btn, self.toggle_lyric_btn, self.toggle_watch_btn):
            info.addSpacing(8)
            info.addWidget(button)
        info.addSpacing(3)

        middle = QVBoxLayout()
        middle.setSpacing(0)
        middle.addSpacing(3)
        middle.addStretch()
        middle.addLayout(info)
        middle.addStretch()
        middle.addWidget(self.progress_slider)
        middle.addStretch()

        times = QVBoxLayout()
        times.setSpacing(0)
        times.addStretch()
        times.addWidget(self.position_label)
        times.addSpacing(3)
        times.addWidget(self.duration_label)
        times.addStretch()

        row = QHBoxLayout()
        row.setSpacing(0)
        row.addSpacing(20)
        row.addWidget(self.media_btns)
        row.addSpacing(20)
        row.addWidget(self.volume_btn)
        row.addSpacing(38)
        row.addWidget(self.cover_label)
        row.addSpacing(10)
        row.addLayout(middle, 1)
        row.addSpacing(14)
        row.addLayout(times)
        row.addSpacing(18)
        row.addWidget(self.playlist_btn)
        row.addSpacing(18)
        return row

    def set_listening(self, enabled, compact=False):
        """Reflow the same transport controls without rebinding player signals."""
        self._listening = enabled
        self.media_btns.set_transport_spacing(20 if compact else 8)
        while self._layout.count():
            self._layout.takeAt(0)
        for widget in (self.cover_label, self.song_title_label, self.source_info,
                       self.like_btn, self.mv_btn, self.toggle_lyric_btn,
                       self.toggle_watch_btn):
            widget.setVisible(not enabled)
        if not enabled:
            self.like_btn.setParent(self)
            self.source_info.setParent(self)
            self.song_source_label.setForegroundRole(QPalette.ColorRole.WindowText)
            self._layout.addLayout(self._browser_row())
            self.like_btn.show()
            self.source_info.show()
            self.song_source_label.set_compact(self.width() < 840)
            return

        row = QHBoxLayout()
        row.setSpacing(0)
        row.addSpacing(12 if compact else 20)
        if not compact:
            row.addWidget(self.media_btns)
            row.addSpacing(20)
            row.addWidget(self.volume_btn)
            row.addSpacing(30)
        row.addWidget(self.position_label)
        row.addSpacing(8 if compact else 12)
        row.addWidget(self.progress_slider, 1)
        row.addSpacing(8 if compact else 14)
        row.addWidget(self.duration_label)
        if not compact:
            row.addSpacing(18)
            row.addWidget(self.playlist_btn)
        row.addSpacing(12 if compact else 18)
        self._layout.addLayout(row)
        if compact:
            controls = QHBoxLayout()
            row.setAlignment(Qt.AlignmentFlag.AlignTop)
            controls.setContentsMargins(16, 0, 16, 14)
            controls.addWidget(self.volume_btn)
            controls.addStretch()
            controls.addWidget(self.media_btns)
            controls.addStretch()
            controls.addWidget(self.playlist_btn)
            self._layout.addLayout(controls)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._listening:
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
        self._app.ui.nowplaying_overlay.open()


class TopPanel(QFrame):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self._app = app

        self._layout = QHBoxLayout(self)
        self.pc_panel = PlayerControlPanel(self._app, self)
        self.setObjectName("top_panel")

        self.setFixedHeight(64)

        self._layout.addWidget(self.pc_panel)

    def set_listening(self, enabled, compact=False):
        # The wide row must not clamp a one-step resize to the mini width.
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored if enabled else QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )
        self.setFixedHeight(80 if compact else 64)
        self.setStyleSheet("TopPanel { background: palette(base); }" if enabled else "")
        self.pc_panel.set_listening(enabled, compact)
