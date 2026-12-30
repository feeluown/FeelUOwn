from PyQt6.QtCore import Qt, QEvent, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget,
    QStackedWidget,
    QVBoxLayout,
    QHBoxLayout,
    QApplication,
    QLabel,
    QListView,
    QLineEdit,
    QMenu,
)
from PyQt6.QtGui import QLinearGradient, QPainter, QPalette

from feeluown.i18n import t
from feeluown.player import PlaybackMode, PlaylistMode, SongsRadio
from feeluown.gui.helpers import fetch_cover_wrapper, esc_hide_widget
from feeluown.gui.components.curated_radio import CuratedRadioView
from feeluown.gui.components.player_playlist import (
    PlayerPlaylistView,
    PlaylistDelegate,
    FMCandidatePlaylistDelegate,
)
from feeluown.gui.widgets.textbtn import TextButton
from feeluown.gui.widgets.nowplaying import NowPlayingButton, NowPlayingLayout
from feeluown.gui.widgets.song_minicard_list import (
    SongMiniCardListView,
    SongMiniCardListModel,
)
from feeluown.utils.reader import create_reader


PlaybackModeName = {
    PlaybackMode.one_loop: t("playback-mode-single-repeat"),
    PlaybackMode.sequential: t("playback-mode-sequential"),
    PlaybackMode.loop: t("playback-mode-loop"),
    PlaybackMode.random: t("playback-mode-random"),
}
PlaybackModes = list(PlaybackModeName.keys())


class PlaylistOverlay(QWidget):
    """A side panel on the desktop, or a full page above the mini player controls."""

    visibility_changed = pyqtSignal()
    short_height = 250

    def __init__(self, app, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._app = app
        self._panel = app.ui.top_panel
        self._shadow_width = 0
        self._ai_radio_btn = None
        self._ai_radio_config_view = None
        self._curated_radio_view = CuratedRadioView(app, self)
        self._player_playlist_view = PlayerPlaylistView(app, no_scroll_v=False)
        self._recent_view = SongMiniCardListView(no_scroll_v=False)
        self._recent_view.play_song_needed.connect(app.playlist.play_model)
        self.setup_ui()

        self._queue_model = self._player_playlist_view.source_model
        assert self._queue_model is not None
        self._queue_model.rowsInserted.connect(self._update_count)
        self._queue_model.rowsRemoved.connect(self._update_count)
        self._queue_model.modelReset.connect(self._update_count)
        filter_model = self._player_playlist_view.filter_model
        filter_model.rowsInserted.connect(self._refresh_queue_empty)
        filter_model.rowsRemoved.connect(self._refresh_queue_empty)
        filter_model.modelReset.connect(self._refresh_queue_empty)
        self._update_count()
        app.playlist.song_changed.connect(self._update_playing, aioqueue=True)
        app.ui.player_bar.accent_changed.connect(self._update_playing)
        app.fm.curated_radio_changed.connect(
            self._update_curated_radio_view, aioqueue=True
        )
        self._update_ai_radio_config_visibility()
        esc_hide_widget(self)
        q_app = QApplication.instance()
        assert q_app is not None
        q_app.focusChanged.connect(self.on_focus_changed)  # type: ignore
        app.installEventFilter(self)
        self._panel.installEventFilter(self)

    def setup_ui(self):
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(10, 4, 10, 6)
        header.setSpacing(2)
        self._tabs = []
        for index, key in enumerate(("playlist-queue", "playlist-recent")):
            tab = NowPlayingButton(self, t(key), icon="tab")
            tab.setCheckable(True)
            tab.setFixedHeight(36)
            tab.setMaximumWidth(tab.fontMetrics().horizontalAdvance(t(key)) + 18)
            tab.clicked.connect(lambda _, i=index: self.show_tab(i))
            self._tabs.append(tab)
            header.addWidget(tab, 1)
        header.addStretch()
        self._playback_mode_switch = PlaybackModeSwitch(self._app, self)
        self._locate = NowPlayingButton(
            self, icon="locate", tooltip=t("jump-to-playing-track")
        )
        self._more = NowPlayingButton(self, icon="more", tooltip=t("nowplaying-more"))
        self._close_btn = NowPlayingButton(self, icon="down", tooltip=t("playlist-hide"))
        self._locate.clicked.connect(self._locate_current)
        self._more.clicked.connect(self._show_menu)
        self._close_btn.clicked.connect(self.hide)
        self._queue_actions = (self._playback_mode_switch, self._locate, self._more)
        for button in (*self._queue_actions, self._close_btn):
            button.setFixedSize(32, 32)
            header.addWidget(button)
        self._layout.addLayout(header)
        self._search_container = QWidget(self)
        search_layout = QHBoxLayout(self._search_container)
        search_layout.setContentsMargins(10, 2, 10, 4)
        search_layout.setSpacing(0)
        self._search_edit = QLineEdit(self._search_container)
        self._search_edit.setPlaceholderText(t("playlist-search-placeholder"))
        self._search_edit.setAccessibleName(t("playlist-search-placeholder"))
        self._search_edit.setFixedHeight(32)
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(self._on_search_text_changed)
        search_layout.addWidget(self._search_edit)
        self._layout.addWidget(self._search_container)
        self._layout.addWidget(self._curated_radio_view)
        # Keep the MCP program independent of the legacy AI radio controls.
        if self._app.config.ENABLE_INTERNAL_AI_CLIENT:
            self._setup_internal_ai_radio()

        self._stack = QStackedWidget(self)
        for view, delegate in (
            (self._player_playlist_view, FMCandidatePlaylistDelegate),
            (self._recent_view, PlaylistDelegate),
        ):
            view.setViewMode(QListView.ViewMode.ListMode)
            view.setWrapping(False)
            view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            view.setUniformItemSizes(True)
            view.setItemDelegate(delegate(self._app, view))
            self._stack.addWidget(view)
        self._layout.addWidget(self._stack, 1)
        self._empty = QLabel(self)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self._layout.addWidget(self._empty, 1)

    def _show_menu(self):
        menu = QMenu(self)
        menu.addAction(t("song-radio-mode"), self.enter_songs_radio)
        menu.addSeparator()
        menu.addAction(t("playlist-clear"), self._app.playlist.clear)
        menu.exec(self._more.mapToGlobal(self._more.rect().bottomRight()))
        menu.deleteLater()

    def _setup_internal_ai_radio(self):
        self._ai_radio_btn = TextButton(t("ai-radio-title"))
        self._layout.addWidget(self._ai_radio_btn, 0, Qt.AlignmentFlag.AlignLeft)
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
        if not self.isVisible() or new is None or new is self or self.isAncestorOf(new):
            return
        # The player bar remains usable while browsing the queue.
        if new is not self._panel and not self._panel.isAncestorOf(new):
            self.hide()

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
            radio_active and self._stack.currentIndex() == 0
        )

    def _update_curated_radio_view(self):
        self._curated_radio_view.refresh(
            self._stack.currentIndex() == 0, compact=self.height() < self.short_height
        )

    def _show_ai_chat_overlay(self):
        overlay = self._app.ui.ai_chat_overlay
        if overlay is not None:
            overlay.show()
            overlay.raise_()

    def _on_search_text_changed(self, text):
        self._player_playlist_view.set_filter_text(text)
        if self._stack.currentIndex() == 0:
            self._refresh_queue_empty()

    def _clear_search(self):
        if self._search_edit.text():
            self._search_edit.clear()

    def _locate_current(self):
        self._clear_search()
        self._player_playlist_view.locate_current_song()

    def _update_count(self, *_):
        count = self._queue_model.rowCount()
        tab = self._tabs[0]
        tab.setText(f"{t('playlist-queue')}  {count}")
        tab.setMaximumWidth(tab.fontMetrics().horizontalAdvance(tab.text()) + 18)
        if self._stack.currentIndex() == 0:
            self._refresh_queue_empty()

    def _refresh_queue_empty(self, *_):
        if self._stack.currentIndex() != 0:
            return
        if self._queue_model.rowCount() == 0:
            self._set_empty(True, "playlist-empty")
        elif (
            self._player_playlist_view.filter_text
            and self._player_playlist_view.filter_model.rowCount() == 0
        ):
            self._set_empty(True, "playlist-search-no-results")
        else:
            self._set_empty(False, "playlist-empty")

    def _set_empty(self, empty, key):
        self._empty.setText(t(key))
        self._empty.setVisible(empty)
        self._stack.setVisible(not empty)

    def _update_playing(self, *_):
        if self.isVisible():
            song = self._app.playlist.current_song
            for view in (self._player_playlist_view, self._recent_view):
                view.set_playing_song(song, self._app.ui.player_bar.accent)
            self._locate.setEnabled(song is not None)

    def show_tab(self, index):
        self._stack.setCurrentIndex(index)
        for i, tab in enumerate(self._tabs):
            tab.setChecked(i == index)
        for btn in (*self._queue_actions, self._ai_radio_btn):
            if btn is not None:
                btn.setVisible(index == 0)
        self._search_container.setVisible(index == 0)
        self._update_curated_radio_view()
        self._update_ai_radio_config_visibility()
        if index == 0:
            self._update_count()
            self._player_playlist_view.locate_current_song()
        else:
            songs = self._app.recently_played.list_songs()
            model = SongMiniCardListModel(
                create_reader(songs), fetch_cover_wrapper(self._app)
            )
            self._recent_view.setModel(model)
            self._set_empty(not songs, "playlist-recent-empty")

    def open(self):
        self._sync_geometry()
        self.show()
        self.raise_()
        self.setFocus()

    def _sync_geometry(self):
        width = self._app.width()
        compact = width < NowPlayingLayout.compact_width
        listening = self._app.ui.nowplaying_overlay.isVisible()
        if compact:
            panel_width = width
        elif listening:
            panel_width = width - width // 2
        else:
            panel_width = min(440, max(360, round(width * 0.36)))
        self._shadow_width = 0 if compact or listening else 8
        top = 9 if listening and not compact else 0
        self._layout.setContentsMargins(self._shadow_width, top, 0, 0)
        height = self._panel.y() if self._panel.isVisible() else self._app.height()
        self.setGeometry(width - panel_width, 0, panel_width, height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        was_short = event.oldSize().height() < self.short_height
        if was_short != (event.size().height() < self.short_height):
            self._update_curated_radio_view()

    def paintEvent(self, e):
        painter = QPainter(self)
        x = self._shadow_width
        if x:
            gradient = QLinearGradient(0, 0, x, 0)
            shade = self.palette().text().color()
            shade.setAlphaF(0)
            gradient.setColorAt(0, shade)
            shade.setAlphaF(0.10)
            gradient.setColorAt(1, shade)
            painter.fillRect(0, 0, x, self.height(), gradient)
        painter.fillRect(x, 0, self.width() - x, self.height(), self.palette().base())

    def showEvent(self, e):
        super().showEvent(e)
        self.visibility_changed.emit()
        self.show_tab(0)
        self._update_playing()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._clear_search()
        self.visibility_changed.emit()

    def eventFilter(self, obj, event):
        if self.isVisible() and (
            event.type() == QEvent.Type.Resize
            or (obj is self._panel and event.type() == QEvent.Type.Move)
        ):
            self._sync_geometry()
        return False


class PlaybackModeSwitch(NowPlayingButton):
    def __init__(self, app, parent):
        super().__init__(parent)
        self._playlist = app.playlist
        self.clicked.connect(self.switch_playback_mode)
        self._playlist.playback_mode_changed.connect(self._refresh, aioqueue=True)
        self._playlist.mode_changed.connect(self._refresh, aioqueue=True)
        self._refresh()

    def switch_playback_mode(self):
        index = PlaybackModes.index(self._playlist.playback_mode)
        self._playlist.playback_mode = PlaybackModes[(index + 1) % len(PlaybackModes)]

    def _refresh(self, *_):
        mode = self._playlist.playback_mode
        self.symbol = mode.name
        self.setEnabled(self._playlist.mode is not PlaylistMode.fm)
        self.setToolTip(f"{PlaybackModeName[mode]} · {t('playback-mode-change')}")
        self.setAccessibleName(self.toolTip())
        self.update()
