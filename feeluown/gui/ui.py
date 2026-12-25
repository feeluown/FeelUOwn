import logging
from PyQt6.QtWidgets import QSizePolicy, QSplitter, QVBoxLayout

from feeluown.gui import festival
from feeluown.gui.widgets.festival import Celebration
from feeluown.gui.components.desktop_radio import DesktopRadioCard
from feeluown.gui.widgets.separator import Separator
from feeluown.gui.widgets.settings import SettingsDialog
from feeluown.gui.widgets.messageline import MessageLine
from feeluown.gui.widgets.mpv_ import MpvOpenGLWidget

from feeluown.gui.uimain.lyric import LyricWindow
from feeluown.gui.uimain.sidebar import LeftPanel
from feeluown.gui.uimain.page_view import RightPanel
from feeluown.gui.uimain.player_bar import TopPanel
from feeluown.gui.uimain.playlist_overlay import PlaylistOverlay
from feeluown.gui.uimain.nowplaying_overlay import NowplayingOverlay

logger = logging.getLogger(__name__)


class Ui:

    def __init__(self, app):
        self._app = app
        # Let the following widgets access ui object during init.
        self._app.ui = self
        self._layout = QVBoxLayout(app)
        self._top_separator = Separator(app)
        self._splitter = QSplitter(app)

        # Create widgets that don't rely on other widgets first.
        self.ai_chat_overlay = None
        if app.ai is not None:
            try:
                from feeluown.gui.uimain.ai_chat import create_aichat_overlay
            except ImportError as e:
                logger.warning(f"AIChatOverlay is not available: {e}")
            else:
                self.ai_chat_overlay = create_aichat_overlay(app, parent=app)
                self.ai_chat_overlay.hide()
        self.lyric_window = LyricWindow(self._app)
        self.lyric_window.hide()
        self.radio_card = DesktopRadioCard(app)

        # NOTE: Components named by position should only be used
        # to organize the UI layout, o not add any functional methods to them.
        self._message_line = MessageLine()
        self.top_panel = TopPanel(app, app)
        self.sidebar = self._left_panel_con = LeftPanel(self._app)
        self.left_panel = self._left_panel_con.p
        self.page_view = self.right_panel = RightPanel(self._app, self._splitter)
        self.toolbar = self.bottom_panel = self.right_panel.bottom_panel
        self.mpv_widget = MpvOpenGLWidget(self._app)

        # alias
        self.magicbox = self.bottom_panel.magicbox
        self.player_bar = self.pc_panel = self.top_panel.pc_panel
        self.playlist_overlay = PlaylistOverlay(app, parent=app)
        self.playlist_overlay.hide()
        self.nowplaying_overlay = NowplayingOverlay(app, parent=app)
        self.table_container = self.right_panel.table_container
        # backward compatible, old name is songs_table_container
        self.songs_table_container = self.table_container
        self.songs_table = self.table_container.songs_table
        self.back_btn = self.bottom_panel.back_btn
        self.forward_btn = self.bottom_panel.forward_btn

        self.toolbar.mini_btn.clicked.connect(self.nowplaying_overlay.open_compact)
        self.toolbar.settings_btn.clicked.connect(self._open_settings_dialog)

        self._setup_ui()
        self.festival = festival.FestivalTimer(app)
        self.celebration = Celebration(app)
        self.festival.changed.connect(self._refresh_festival)
        self.festival.midnight.connect(self.player_bar.progress_slider.mark_midnight)
        self.festival.celebrate.connect(self._celebrate)
        self.magicbox.celebration_requested.connect(self._celebrate)

    def _setup_ui(self):
        self._app.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )

        self._splitter.setHandleWidth(0)
        self._splitter.addWidget(self._left_panel_con)
        self._splitter.addWidget(self.right_panel)
        self._message_line.hide()
        self.nowplaying_overlay.hide()

        self.right_panel.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._splitter.setStretchFactor(1, 1)

        self._layout.addWidget(self._splitter)
        self._layout.addWidget(self.nowplaying_overlay, 1)
        self._layout.addWidget(self.mpv_widget)
        self._layout.addWidget(self._message_line)
        self._layout.addWidget(self._top_separator)
        self._layout.addWidget(self.top_panel)

        self._layout.setSpacing(0)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.top_panel.layout().setSpacing(0)
        self.top_panel.layout().setContentsMargins(0, 0, 0, 0)

        self._app.resize(960, 600)

    def create_settings_dialog(self):
        dialog = SettingsDialog(self._app, self._app)
        dialog.festival_checkbox.setChecked(self.festival.enabled)
        dialog.festival_checkbox.toggled.connect(self.festival.set_enabled)
        return dialog

    def preview_new_year(self, enabled: bool | None = None):
        name = {True: festival.NEW_YEAR, False: "off", None: None}[enabled]
        self.preview_festival(name)

    def preview_festival(self, name: str | None = None):
        """Preview 'christmas', 'new-year', 'off', or resume the calendar."""
        self.festival.preview = name
        self.festival.sync()

    def _celebrate(self, day):
        slider = self.player_bar.progress_slider
        start = slider.handle_center() if slider.maximum() else slider.rect().center()
        self.celebration.start(day, slider.mapTo(self._app, start))

    def _refresh_festival(self):
        self.celebration.stop()
        self.left_panel.home_btn.update()
        viewport = self.left_panel.collections_view.viewport()
        assert viewport is not None
        viewport.update()
        self.player_bar.progress_slider.clear_mark()
        self.player_bar.update()

    def _open_settings_dialog(self):
        dialog = self.create_settings_dialog()
        dialog.exec()

    def set_listening(self, enabled):
        # An overlay alone would leave the browser's minimum width in effect.
        # Keep its widgets (including their scroll positions) out of the layout
        # while the same main window is being used as a small player.
        self.playlist_overlay.hide()
        self._splitter.setVisible(not enabled)
        self._top_separator.setVisible(not enabled)
        self.top_panel.set_listening(enabled)
        self.nowplaying_overlay.setVisible(enabled)
        self._layout.activate()

    def toggle_player_bar(self):
        if self.top_panel.isVisible():
            self.top_panel.hide()
            self._top_separator.hide()
        else:
            self.top_panel.show()
            self._top_separator.show()
