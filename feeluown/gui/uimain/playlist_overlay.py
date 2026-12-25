from PyQt6.QtCore import Qt, QRect, QEvent, QPointF
from PyQt6.QtWidgets import (
    QWidget,
    QStackedLayout,
    QVBoxLayout,
    QHBoxLayout,
    QApplication,
)
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPalette,
    QPainter,
)

from feeluown.i18n import t
from feeluown.player import PlaybackMode, SongsRadio
from feeluown.gui.helpers import fetch_cover_wrapper, esc_hide_widget
from feeluown.gui.components.curated_radio import CuratedRadioView
from feeluown.gui.components.player_playlist import (
    PlayerPlaylistView,
    FMCandidatePlaylistDelegate,
)
from feeluown.gui.widgets.textbtn import TextButton
from feeluown.gui.widgets.selfpaint_btn import RightArrowButton
from feeluown.gui.widgets.tabbar import TabBar
from feeluown.gui.widgets.song_minicard_list import (
    SongMiniCardListView,
    SongMiniCardListModel,
    SongMiniCardListDelegate,
)
from feeluown.utils.reader import create_reader


PlaybackModeName = {
    PlaybackMode.one_loop: t("playback-mode-single-repeat"),
    PlaybackMode.sequential: t("playback-mode-sequential"),
    PlaybackMode.loop: t("playback-mode-loop"),
    PlaybackMode.random: t("playback-mode-random"),
}
PlaybackModes = list(PlaybackModeName.keys())


def acolor(s, a):
    """Create color with it's name and alpha"""
    color = QColor(s)
    color.setAlpha(a)
    return color


class PlaylistOverlay(QWidget):
    def __init__(self, app, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self._app = app
        self._tabbar = TabBar(self)
        self._clear_playlist_btn = TextButton(t("playlist-clear"))
        self._playback_mode_switch = PlaybackModeSwitch(app)
        self._goto_current_song_btn = TextButton(t("jump-to-playing-track"))
        self._songs_radio_btn = TextButton(t("song-radio-mode"))
        self._ai_radio_btn = None
        self._ai_radio_config_view = None
        # Please update the list when you add new buttons.
        self._btns = [
            self._clear_playlist_btn,
            self._playback_mode_switch,
            self._goto_current_song_btn,
            self._songs_radio_btn,
        ]
        self._stacked_layout = QStackedLayout()
        self._shadow_width = 15
        self._view_options = dict(row_height=60, no_scroll_v=False)
        self._player_playlist_view = PlayerPlaylistView(self._app, **self._view_options)
        self._curated_radio_view = CuratedRadioView(app, self)
        app.fm.curated_radio_changed.connect(
            self._update_curated_radio_view, aioqueue=True
        )

        # AutoFillBackground should be disabled for PlaylistOverlay so that shadow
        # effects can be simulated. AutoFillBackground should be enabled for tabbar.
        self._tabbar.setAutoFillBackground(True)

        self._clear_playlist_btn.clicked.connect(self._app.playlist.clear)
        self._goto_current_song_btn.clicked.connect(self.goto_current_song)
        self._songs_radio_btn.clicked.connect(self.enter_songs_radio)
        esc_hide_widget(self)
        q_app = QApplication.instance()
        assert q_app is not None  # make type checker happy.
        # type ignore: q_app has focusChanged signal, but type checker can't find it.
        q_app.focusChanged.connect(self.on_focus_changed)  # type: ignore
        self._app.installEventFilter(self)
        self._tabbar.currentChanged.connect(self.show_tab)

        self.setup_ui()
        self._update_ai_radio_config_visibility()

    def setup_ui(self):
        self._layout = QVBoxLayout(self)
        self._btn_layout = QHBoxLayout()
        self._btn_layout2 = QHBoxLayout()
        self._layout.setContentsMargins(self._shadow_width, 0, 0, 0)
        self._layout.setSpacing(0)
        self._btn_layout.setContentsMargins(7, 7, 7, 7)
        self._btn_layout.setSpacing(7)
        self._btn_layout2.setContentsMargins(7, 0, 7, 7)
        self._btn_layout2.setSpacing(7)

        self._tabbar.setDocumentMode(True)
        self._tabbar.addTab(t("playlist"))
        self._tabbar.addTab(t("recently-played"))
        self._close_btn = RightArrowButton(length=28)
        self._close_btn.setToolTip(t("playlist-hide"))
        self._close_btn.setAccessibleName(t("playlist-hide"))
        self._close_btn.clicked.connect(self.hide)
        header = QHBoxLayout()
        header.addWidget(self._tabbar, 1)
        header.addWidget(self._close_btn)
        self._layout.addLayout(header)
        self._layout.addLayout(self._btn_layout)
        self._layout.addLayout(self._btn_layout2)
        self._layout.addWidget(self._curated_radio_view)
        self._layout.addLayout(self._stacked_layout)

        self._btn_layout.addWidget(self._clear_playlist_btn)
        self._btn_layout.addWidget(self._playback_mode_switch)
        self._btn_layout.addWidget(self._goto_current_song_btn)
        self._btn_layout2.addWidget(self._songs_radio_btn)
        # Keep the MCP program view independent of the legacy AI radio
        # controls, which will be removed in the next major release.
        if self._app.config.ENABLE_INTERNAL_AI_CLIENT:
            self._setup_internal_ai_radio()
        self._btn_layout.addStretch(0)
        self._btn_layout2.addStretch(0)

    def _setup_internal_ai_radio(self):
        self._ai_radio_btn = TextButton(t("ai-radio-title"))
        self._btns.append(self._ai_radio_btn)
        self._btn_layout2.addWidget(self._ai_radio_btn)
        if self._app.ai is None:
            self._ai_radio_btn.setDisabled(True)
            self._ai_radio_btn.setToolTip(t("ai-configure-tooltip"))
            return

        from feeluown.gui.components.ai_radio_config import AIRadioConfigView

        self._ai_radio_btn.clicked.connect(self.enter_ai_radio)
        self._ai_radio_btn.setToolTip(t("ai-radio-activate-tooltip"))
        self._ai_radio_config_view = AIRadioConfigView(self._app, self)
        self._layout.addWidget(self._ai_radio_config_view)
        self._app.playlist.mode_changed.connect(
            self._update_ai_radio_config_visibility
        )

    def on_focus_changed(self, _, new):
        """
        Hide the widget when it loses focus.
        """
        if not self.isVisible():
            return
        # When the app is losing focus, the new is None.
        if new is None or new is self or new in self.findChildren(QWidget):
            return
        self.hide()

    def goto_current_song(self):
        view = self._stacked_layout.currentWidget()
        assert isinstance(view, PlayerPlaylistView)
        view.scroll_to_current_song()

    def enter_songs_radio(self):
        songs = self._app.playlist.list()
        if not songs:
            self._app.show_msg(t("song-radio-mode-empty-playlist"))
        else:
            radio = SongsRadio(self._app, songs)
            self._app.fm.activate(radio.fetch_songs_func, reset=False)
            self._app.show_msg(t("song-radio-mode-activated"))

    def enter_ai_radio(self):
        self._app.ai.activate_radio()
        self._app.show_msg(t("ai-radio-activated"))
        self._show_ai_chat_overlay()

    def _update_ai_radio_config_visibility(self, *_):
        if self._ai_radio_config_view is None:
            return
        radio_active = self._app.ai.get_active_radio() is not None
        self._ai_radio_config_view.set_visible(
            radio_active and self._tabbar.currentIndex() == 0
        )

    def _update_curated_radio_view(self):
        self._curated_radio_view.refresh(self._tabbar.currentIndex() == 0)

    def _show_ai_chat_overlay(self):
        overlay = self._app.ui.ai_chat_overlay
        if overlay is not None:
            overlay.show()
            overlay.raise_()

    def show_tab(self, index):
        if not self.isVisible():
            return

        view: SongMiniCardListView
        delegate: SongMiniCardListDelegate
        if index == 0:
            self._show_btns()
            view = self._player_playlist_view
            delegate = FMCandidatePlaylistDelegate(
                self._app,
                view,
                card_min_width=self.width() - self.width() // 6,
                card_height=40,
                card_padding=(5 + SongMiniCardListDelegate.img_padding, 5, 0, 5),
                card_right_spacing=10,
            )
        else:
            self._hide_btns()
            model = SongMiniCardListModel(
                create_reader(self._app.recently_played.list_songs()),
                fetch_cover_wrapper(self._app),
            )
            view = SongMiniCardListView(**self._view_options)
            view.setModel(model)
            view.play_song_needed.connect(self._app.playlist.play_model)
            delegate = SongMiniCardListDelegate(
                view,
                card_min_width=self.width() - self.width() // 6,
                card_height=40,
                card_padding=(5 + SongMiniCardListDelegate.img_padding, 5, 0, 5),
                card_right_spacing=10,
            )
        view.setItemDelegate(delegate)
        self._stacked_layout.addWidget(view)
        self._stacked_layout.setCurrentWidget(view)
        self._update_curated_radio_view()
        self._update_ai_radio_config_visibility()

    def _hide_btns(self):
        for btn in self._btns:
            btn.hide()

    def _show_btns(self):
        for btn in self._btns:
            btn.show()

    def paintEvent(self, e):
        super().paintEvent(e)

        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)

        # Draw shadow effect on the left side.
        painter.save()
        shadow_width = self._shadow_width
        rect = QRect(0, 0, shadow_width, self.height())
        gradient = QLinearGradient(QPointF(rect.topRight()), QPointF(rect.topLeft()))
        gradient.setColorAt(0, acolor("black", 70))
        gradient.setColorAt(0.05, acolor("black", 60))
        gradient.setColorAt(0.1, acolor("black", 30))
        gradient.setColorAt(0.2, acolor("black", 5))
        gradient.setColorAt(1, acolor("black", 0))
        painter.setBrush(gradient)
        painter.drawRect(rect)
        painter.restore()

        # Draw a rect to fill the remain background.
        painter.setBrush(self.palette().color(QPalette.ColorRole.Base))
        painter.drawRect(shadow_width, 0, self.width() - shadow_width, self.height())

    def showEvent(self, e):
        super().showEvent(e)
        # On a small player the queue can cover the entire window.
        self._close_btn.setVisible(self.x() < 100)
        self.show_tab(self._tabbar.currentIndex())

    def eventFilter(self, obj, event):
        """
        Hide myself when the app is resized.
        """
        if obj is self._app and event.type() == QEvent.Type.Resize:
            self.hide()
        return False


class PlaybackModeSwitch(TextButton):
    def __init__(self, app, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._app = app

        self.update_text()
        self.clicked.connect(self.switch_playback_mode)
        self._app.playlist.playback_mode_changed.connect(
            self.on_playback_mode_changed, aioqueue=True
        )
        self.setToolTip(t("playback-mode-change"))

    def switch_playback_mode(self):
        playlist = self._app.playlist
        index = PlaybackModes.index(playlist.playback_mode)
        if index < len(PlaybackModes) - 1:
            new_index = index + 1
        else:
            new_index = 0
        playlist.playback_mode = PlaybackModes[new_index]

    def update_text(self):
        self.setText(PlaybackModeName[self._app.playlist.playback_mode])

    def on_playback_mode_changed(self, _):
        self.update_text()
