from typing import TYPE_CHECKING

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QAction, QFont, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import QMenu, QStackedWidget, QWidget

from feeluown.gui.components.menu import SongMenuInitializer
from feeluown.gui.components.nowplaying import (
    NowplayingArtwork,
    NowplayingCommentListView,
    NowplayingSimilarSongsView,
)
from feeluown.gui.components.nowplaying_lyrics import NowplayingLyricView
from feeluown.gui.components.overlay import AppOverlayContainer
from feeluown.gui.helpers import set_default_font_families
from feeluown.gui.widgets.compact_window import CompactWindowFrame
from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.gui.widgets.nowplaying import NowPlayingButton, NowPlayingLayout
from feeluown.i18n import t
from feeluown.library import fmt_artists_names

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


class NowplayingOverlay(QWidget):
    """Use the main window for listening and leave its browser intact underneath."""

    default_small_size = QSize(400, 500)

    def __init__(self, app: "GuiApp", parent=None):
        super().__init__(parent)
        self._app = app
        self._bar = app.ui.player_bar
        self._frame = CompactWindowFrame(app)
        self._compact = False
        self._reading = False
        self._short_height = 0
        self._browser_geometry = QByteArray()
        self._small_geometry = QByteArray()
        self._has_lyrics = False
        self._setup_ui()
        app.player.metadata_changed.connect(self._on_metadata, aioqueue=True)
        app.live_lyric.lyrics_changed.connect(self._on_lyrics, aioqueue=True)
        app.live_lyric.line_changed.connect(self._on_line, aioqueue=True)
        app.playlist.song_mv_changed.connect(self._on_mv, aioqueue=True)
        # Reapplying the application stylesheet also resets label fonts.
        app.theme_mgr.theme_changed.connect(self._reflow)
        app.ui.playlist_overlay.visibility_changed.connect(self._reflow)
        self._bar.accent_changed.connect(self._update_accent)
        self._update_accent()

    def _setup_ui(self):
        self.setMinimumSize(NowPlayingLayout.min_width, NowPlayingLayout.min_height)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(QPalette.ColorRole.Base)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.artwork = NowplayingArtwork(self._app, self)
        self.title = ElidedLineLabel(parent=self)
        self.subtitle = ElidedLineLabel(parent=self)
        for label in (self.title, self.subtitle):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)

        self.stacked_widget = QStackedWidget(self)
        self.lyric_view = NowplayingLyricView(self._app)
        self.comments_view = NowplayingCommentListView(self._app)
        self.similar_songs_view = NowplayingSimilarSongsView(self._app)
        self.similar_songs_view.play_song_needed.connect(self._app.playlist.play_model)
        set_default_font_families(self.comments_view)
        self.tabs = []
        for view, key in (
            (self.lyric_view, "track-lyrics"),
            (self.comments_view, "track-hot-comments"),
            (self.similar_songs_view, "similar-tracks"),
        ):
            self.stacked_widget.addWidget(view)
            tab = NowPlayingButton(self, t(key), icon="tab")
            tab.setCheckable(True)
            tab.clicked.connect(lambda _, v=view: self._select(v))
            self.tabs.append(tab)
        self.tabs[0].setChecked(True)
        self.back_btn = NowPlayingButton(
            self, t("nowplaying-title"), icon="back", tooltip=t("nowplaying-back")
        )
        self.back_btn.clicked.connect(self.dismiss)
        self.size_btn = NowPlayingButton(
            self, icon="compact", tooltip=t("nowplaying-mini")
        )
        self.size_btn.clicked.connect(self.toggle_size)
        self.pin_btn = NowPlayingButton(self, icon="pin", tooltip=t("nowplaying-pin"))
        self.pin_btn.setCheckable(True)
        self.pin_btn.toggled.connect(self._set_pinned)
        self.more_btn = NowPlayingButton(self, icon="more", tooltip=t("nowplaying-more"))
        self.more_btn.clicked.connect(self._more_menu)
        self.mv_btn = NowPlayingButton(self, "MV", tooltip=t("play-track-movie"))
        self.mv_btn.clicked.connect(self._play_mv)
        self.lyric_options = NowPlayingButton(
            self, "Aa", icon="font", tooltip=t("lyric-font")
        )
        self.lyric_options.clicked.connect(self._lyric_menu)
        self.line = NowPlayingButton(self, icon="line", tooltip=t("track-lyrics"))
        self.line.clicked.connect(lambda: self._select(self.lyric_view))
        self.collapse = NowPlayingButton(
            self, icon="down", tooltip=t("nowplaying-cover")
        )
        self.collapse.clicked.connect(self.back)
        for shortcut, callback in (
            (QKeySequence(QKeySequence.StandardKey.ZoomIn), self.lyric_view.zoom_in),
            (QKeySequence(QKeySequence.StandardKey.ZoomOut), self.lyric_view.zoom_out),
            (QKeySequence("Ctrl+0"), self.lyric_view.reset_zoom),
        ):
            QShortcut(shortcut, self).activated.connect(callback)

    def open(self):
        if not self.isHidden():
            return
        self._browser_geometry = self._app.saveGeometry()
        self._app.ui.set_listening(True)
        # Keep the original like and source controls, including their signal
        # connections and the source switcher's context menu.
        self._bar.like_btn.setParent(self)
        self._bar.source_info.setParent(self)
        self._on_metadata(self._app.player.current_metadata)
        self._on_lyrics(*self._app.live_lyric.current_lyrics)
        self._on_mv(self._app.playlist.current_song, self._app.playlist.current_song_mv)
        self.setFocus()

    def open_compact(self):
        """Enter the mini player even when the library is still open."""
        # The tray can open the player over a video or search results.
        self._app.watch_mgr.unkeep_and_exit_fullwindow_mode()
        for overlay in self._app.findChildren(
            AppOverlayContainer, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            overlay.hide()
        self.open()
        if not self._compact:
            self._app.ui.playlist_overlay.hide()
            self.toggle_size()

    def dismiss(self):
        if self.isHidden():
            return
        self._leave_reading_mode()
        if self._compact:
            self._small_geometry = self._app.saveGeometry()
        self.pin_btn.setChecked(False)
        # Restore before exposing the browser so its hidden page never reflows
        # at the small player's width (or loses its scroll position).
        self.hide()
        if self._compact:
            self._set_compact(False)
        self._app.restoreGeometry(self._browser_geometry)
        self._app.ui.set_listening(False)

    def back(self):
        if self._compact and self.stacked_widget.isVisible():
            self._leave_reading_mode()
            self._reflow()
        else:
            self.dismiss()

    def _leave_reading_mode(self):
        self._reading = False
        # Undo the temporary height added by _select before saving the mini player.
        if (
            self._compact
            and self._short_height
            and self._app.height() == self.default_small_size.height()
        ):
            self._app.resize(self._app.width(), self._short_height)
        self._short_height = 0

    def toggle_size(self):
        if self._compact:
            # Expanding explicitly returns to the library. Dragging the edge
            # still lets the user resize Now Playing into its wide layout.
            self.dismiss()
        elif not self._small_geometry.isEmpty():
            self._app.restoreGeometry(self._small_geometry)
        else:
            if self._app.isMaximized() or self._app.isFullScreen():
                self._app.showNormal()
            self._app.resize(self.default_small_size)

    def _set_pinned(self, enabled):
        # Changing QWidget flags would hide and recreate the main window.
        window = self._app.windowHandle()
        assert window is not None
        window.setFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)

    def dump_state(self):
        browser = self._browser_geometry
        small = self._small_geometry
        if self.isHidden():
            browser = self._app.saveGeometry()
        elif self._compact:
            small = self._app.saveGeometry()
        return {
            "browser": browser.toBase64().data().decode("ascii"),
            "small": small.toBase64().data().decode("ascii"),
        }

    def apply_state(self, state):
        if state.get("browser"):
            self._app.restoreGeometry(
                QByteArray.fromBase64(state["browser"].encode("ascii"))
            )
        if state.get("small"):
            self._small_geometry = QByteArray.fromBase64(state["small"].encode("ascii"))

    def _select(self, view):
        self._reading = self._compact
        if self._compact and self.height() < NowPlayingLayout.short_height:
            self._short_height = self._app.height()
            self._app.resize(self._app.width(), self.default_small_size.height())
        self.stacked_widget.setCurrentWidget(view)
        for i, tab in enumerate(self.tabs):
            tab.setChecked(i == self.stacked_widget.currentIndex())
        self._reflow()

    def _on_metadata(self, metadata):
        metadata = metadata or {}
        title = metadata.get("title") or t("nowplaying-idle")
        artists = fmt_artists_names(metadata.get("artists", []))
        subtitle = "  ·  ".join(filter(None, (artists, metadata.get("album"))))
        for label, text in ((self.title, title), (self.subtitle, subtitle)):
            label.set_src_text(text)
            label.setToolTip(text)

    def _on_mv(self, _, mv):
        self.mv_btn.setEnabled(mv is not None)
        self._reflow()

    def _on_lyrics(self, lyric, *_):
        self._has_lyrics = bool(lyric and lyric.lines)
        self._on_line(self._app.live_lyric.current_line)
        self._reflow()

    def _on_line(self, line):
        self.line.setText(line.origin or t("track-lyrics"))

    def _update_accent(self):
        self.line.accent = self._bar.accent
        self.line.update()

    def _play_mv(self):
        mv = self._app.playlist.current_song_mv
        if mv is not None:
            self._app.playlist.set_current_model(mv)
            self.artwork.show_video()

    def _lyric_menu(self):
        menu = QMenu(self)
        self._add_zoom_actions(menu)
        menu.addSeparator()
        self._desktop_lyrics_action(menu)
        menu.exec(self.lyric_options.mapToGlobal(self.lyric_options.rect().bottomLeft()))
        menu.deleteLater()

    def _add_zoom_actions(self, menu):
        menu.addAction(t("nowplaying-larger"), self.lyric_view.zoom_in)
        menu.addAction(t("nowplaying-smaller"), self.lyric_view.zoom_out)
        menu.addAction(t("nowplaying-reset"), self.lyric_view.reset_zoom)

    def _desktop_lyrics_action(self, menu):
        self._add_toggle(
            menu,
            t("tray-desktop-lyrics"),
            self._bar.toggle_lyric_btn.click,
            self._app.ui.lyric_window.isVisible(),
        )

    @staticmethod
    def _add_toggle(menu, text, callback, checked):
        action = QAction(text, menu)
        action.setCheckable(True)
        action.setChecked(checked)
        action.triggered.connect(callback)
        menu.addAction(action)

    def _more_menu(self):
        menu = QMenu(self)
        if self._compact:
            menu.addAction(t("nowplaying-back"), self.dismiss)
            menu.addAction(
                t("track-hot-comments"), lambda: self._select(self.comments_view)
            )
            menu.addAction(
                t("similar-tracks"), lambda: self._select(self.similar_songs_view)
            )
            if self.lyric_view.isVisible():
                self._add_zoom_actions(menu.addMenu(t("lyric-font")))
            self._desktop_lyrics_action(menu)
        else:
            self._add_toggle(
                menu, t("nowplaying-pin"), self.pin_btn.toggle, self.pin_btn.isChecked()
            )
        if self.mv_btn.isEnabled() and not self.mv_btn.isVisible():
            menu.addAction(t("play-track-movie"), self._play_mv)
        if self._app.player.video_format:
            menu.addAction(t("show-track-movie"), self.artwork.show_video)
        self._add_toggle(
            menu,
            t("nowplaying-watch"),
            self._bar.toggle_watch_btn.click,
            self._app.playlist.watch_mode,
        )
        song = self._app.playlist.current_song
        if song:
            menu.addSeparator()
            initializer = SongMenuInitializer(self._app, song)
            initializer.apply(menu, include_mv=False)
        menu.exec(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))
        menu.deleteLater()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def _set_compact(self, compact):
        self._compact = compact
        self._frame.set_compact(compact)
        self.lyric_view.set_compact(compact)
        self.size_btn.symbol = "expand" if compact else "compact"
        hint = t("nowplaying-back" if compact else "nowplaying-mini")
        self.size_btn.setToolTip(hint)
        self.size_btn.setAccessibleName(hint)
        self.size_btn.update()

    def _reflow(self):
        if self.isHidden():
            return
        w = self.width()
        layout = NowPlayingLayout(
            w,
            self.height(),
            has_lyrics=self._has_lyrics,
            queue=self._app.ui.playlist_overlay.isVisible(),
            reading=self._reading,
            lyrics_tab=self.stacked_widget.currentWidget() is self.lyric_view,
        )
        if self._compact != layout.compact:
            self._set_compact(layout.compact)
            self._app.ui.top_panel.set_listening(True, layout.compact)
        self.stacked_widget.setGeometry(layout.panel)
        self.stacked_widget.setVisible(layout.show_panel)
        self.artwork.setGeometry(layout.cover)
        self.line.centered = not layout.short
        self.line.setGeometry(layout.line)
        self.line.setVisible(not layout.line.isEmpty())
        self._place_heading(layout)
        self._place_actions(layout)

    def _place_heading(self, layout):
        centered = self._compact and not (layout.short or layout.show_panel)
        align = (
            Qt.AlignmentFlag.AlignCenter
            if centered
            else (Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        )
        small = self.width() < 800 or layout.cover.width() < 275
        title_size = (
            18
            if layout.short or (self._compact and layout.show_panel)
            else (21 if small else 24)
        )
        for label, rect, size in (
            (self.title, layout.title, title_size),
            (self.subtitle, layout.subtitle, 13 if small and not centered else 15),
        ):
            label.setAlignment(align)
            font = label.font()
            font.setPixelSize(size)
            if label is self.title:
                font.setWeight(QFont.Weight.Bold)
            label.setFont(font)
            label.setGeometry(rect)

    def _place_actions(self, layout):
        w = self.width()
        source = self._bar.song_source_label
        # Keep source text stable as clients connect and disconnect.
        reserved = (
            self._bar.mcp_indicator.width() if self._app.config.ENABLE_MCP_SERVER else 0
        )
        like = self._bar.like_btn
        self.back_btn.setVisible(not self._compact)
        self.pin_btn.setVisible(self._compact)
        self.collapse.setVisible(self._compact and layout.show_panel)
        self.lyric_options.setVisible(not self._compact and not layout.queue)
        for tab in self.tabs:
            tab.setVisible(not self._compact and not layout.queue)
        if self._compact:
            self.mv_btn.hide()
            self.size_btn.setGeometry(10, 7, 34, 34)
            like.move(w - 113, 13)
            self.pin_btn.setGeometry(w - 80, 8, 32, 32)
            self.more_btn.setGeometry(w - 42, 8, 32, 32)
            self.collapse.setGeometry(14, 47, w - 28, 66)
            source_left, source_right, center = 50, w - 130, 24
        else:
            back_width = (
                self.back_btn.fontMetrics().horizontalAdvance(self.back_btn.text()) + 43
            )
            self.back_btn.setGeometry(16, 12, back_width, 38)
            source_left, center = 31 + back_width, 31
            # Borrow the gap before the tabs on narrow two-column windows.
            size_x = layout.split - 118
            if reserved:
                size_x = min(
                    layout.split - 62, max(size_x, source_left + 100 + reserved)
                )
            self.size_btn.setGeometry(size_x, 14, 36, 34)
            source_right = size_x - 7
            self.lyric_options.setGeometry(w - 82, 12, 62, 38)
            self._place_tabs(layout.split - 8, w - 80)
            actions = layout.actions
            start = actions.left() if layout.short else actions.right() - 105
            y = actions.center().y()
            show_mv = self.mv_btn.isEnabled() and (
                layout.short or actions.width() >= 232
            )
            like.move(start + (0 if show_mv else 38), y - 11)
            self.mv_btn.setGeometry(start + 32, y - 16, 36, 32)
            self.mv_btn.setVisible(show_mv)
            self.more_btn.setGeometry(start + 77, y - 16, 32, 32)
        source.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        width = source_right - source_left
        source.set_compact(
            not self._compact and w < 840, width_limit=width - reserved
        )
        self._bar.source_info.setGeometry(source_left, center - 7, width, 15)
        self._bar.source_info.show()
        like.show()

    def _place_tabs(self, left, right):
        first = t("track-lyrics" if self._has_lyrics else "nowplaying-cover")
        self.tabs[0].setText(first)
        self.tabs[0].setToolTip(first)
        self.tabs[0].setAccessibleName(first)
        font = self.tabs[0].font()
        font.setPixelSize(13 if self.width() < 750 else 14)
        font.setWeight(QFont.Weight.DemiBold)
        widths = []
        for tab in self.tabs:
            tab.setFont(font)
            widths.append(tab.fontMetrics().horizontalAdvance(tab.text()))
        padding = min(24, (right - left - sum(widths)) // len(widths))
        for tab, width in zip(self.tabs, widths):
            width += padding
            tab.setGeometry(left, 12, width, 38)
            left += width
