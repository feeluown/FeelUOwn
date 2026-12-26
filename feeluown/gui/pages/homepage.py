import logging
from typing import TYPE_CHECKING, Optional, TypeVar, Generic

from PyQt6.QtWidgets import QWidget, QVBoxLayout

from feeluown.i18n import t
from feeluown.library import (
    SupportsRecListDailyPlaylists,
    SupportsRecACollectionOfSongs,
    Collection,
    SupportsRecListDailySongs,
    Provider,
    SupportsRecACollectionOfVideos,
)
from feeluown.utils.aio import run_fn, gather, run_afn
from feeluown.gui.widgets.img_card_list import (
    VideoCardListView,
    VideoCardListModel,
    VideoCardListDelegate,
)
from feeluown.gui.widgets.song_minicard_list import SongMiniCardListModel
from feeluown.gui.widgets.selfpaint_btn import PlayPauseButton
from feeluown.gui.widgets.festival import FestivalGreeting
from feeluown.gui.helpers import BgTransparentMixin
from feeluown.gui.components.recommendation_panel import Panel, RecPlaylistsPanel
from feeluown.gui.components.recommendation_panel import create_song_list_view
from feeluown.gui.pages.template import render_scroll_area_view

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp

logger = logging.getLogger(__name__)


async def render(req, **kwargs):
    await render_scroll_area_view(req, View)


P = TypeVar("P", bound=Provider)


class SongsBasePanel(Panel, Generic[P]):
    """
    Base panel class for show a list of songs.
    """

    def __init__(self, title: str, app: "GuiApp", provider: P):
        self._app = app
        self._provider = provider
        self._initial_row_count = 3
        self.songs_list_view = songs_list_view = create_song_list_view(
            self._app,
            self._initial_row_count,
        )
        super().__init__(title, songs_list_view, app=app, provider=provider)

        self.play_all_btn = PlayPauseButton(length=22, padding=6)
        self.play_all_btn.setCheckable(False)
        self.play_all_btn.festival_role = "play"
        app.ui.festival.changed.connect(self.play_all_btn.update)
        self.play_all_btn.setToolTip(t("play-all-button"))
        self.play_all_btn.setAccessibleName(self.play_all_btn.toolTip())
        self._h_layout.insertWidget(1, self.play_all_btn)
        app.playlist.song_changed.connect(self._update_playing, aioqueue=True)
        app.ui.player_bar.accent_changed.connect(self._update_playing)
        self._update_playing()

        # Connect buttons
        self.play_all_btn.clicked.connect(lambda: run_afn(self._play_all))
        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)

    def _update_playing(self, *_):
        self.songs_list_view.set_playing_song(
            self._app.playlist.current_song, self._app.ui.player_bar.accent
        )

    def _show_more_or_less(self, checked):
        if checked:
            self.songs_list_view.set_fixed_row_count(self._initial_row_count)
        else:
            self.songs_list_view.set_fixed_row_count(-1)

    async def _play_all(self):
        songs = await run_fn(self.songs_list_view.model().get_reader().readall)
        self._app.playlist.set_models(songs, next_=True)
        self._app.player.resume()

    def set_reader(self, reader):
        songs_model = SongMiniCardListModel.create(reader, self._app)
        self.songs_list_view.setModel(songs_model)


class RecDailySongsPanel(SongsBasePanel[SupportsRecListDailySongs]):
    def __init__(self, app: "GuiApp", provider: SupportsRecListDailySongs):
        super().__init__(t("recommended-daily-playlist"), app, provider)

    async def render(self):
        songs = await run_fn(self._provider.rec_list_daily_songs)
        self.set_reader(songs)


class RecSongsPanel(SongsBasePanel[SupportsRecACollectionOfSongs]):
    def __init__(self, app: "GuiApp", provider: SupportsRecACollectionOfSongs):
        super().__init__(t("recommended-feelin-lucky"), app, provider)

    async def render(self):
        coll: Collection = await run_fn(self._provider.rec_a_collection_of_songs)
        self.set_reader(coll.models)
        self.header.setText(coll.name)


class RecVideosPanel(Panel):
    def __init__(self, app: "GuiApp", provider: SupportsRecACollectionOfVideos):
        self._app = app
        self._provider = provider
        self._initial_row_count = 2
        self.video_list_view = video_list_view = VideoCardListView(
            no_scroll_v=True, fixed_row_count=self._initial_row_count
        )
        video_list_view.setItemDelegate(
            VideoCardListDelegate(
                video_list_view,
                card_min_width=200,
            )
        )
        super().__init__(
            t("recommended-videos"), video_list_view, app=app, provider=provider
        )

        # Connect the fold_unfold_btn to show more or less videos
        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)
        video_list_view.play_video_needed.connect(self._app.playlist.play_model)

    def _show_more_or_less(self, checked):
        if checked:
            self.video_list_view.set_fixed_row_count(self._initial_row_count)
        else:
            self.video_list_view.set_fixed_row_count(-1)

    async def render(self):
        coll = await run_fn(self._provider.rec_a_collection_of_videos)
        videos = coll.models
        if videos:
            model = VideoCardListModel.create(videos, self._app)
            self.video_list_view.setModel(model)
            self.header.setText(coll.name)
        else:
            self.header.setText(t("recommended-videos-missing"))
            self.video_list_view.hide()


class View(QWidget, BgTransparentMixin):
    def __init__(self, app: "GuiApp"):
        super().__init__(parent=None)
        self._app = app

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(24, 8, 4, 0)
        self._layout.setSpacing(20)

    async def render(self):
        renders = []
        if self._app.ai is not None:
            from feeluown.gui.components.ai_radio_card import AIRadioCard

            card = AIRadioCard(self._app)
            self._layout.addWidget(card)
            renders.append(card.render())

        settings = self._app.config.NEW_HOMEPAGE_SETTINGS
        first_panel = True
        for content in settings.get("contents", []):
            name = content["name"]
            if name == "RecListDailySongs":
                panel = self._handle_rec_list_daily_songs(content)
            elif name == "RecListDailyPlaylists":
                panel = self._handle_rec_list_daily_playlists(content)
            elif name == "RecACollectionOfSongs":
                panel = self._handle_rec_a_collection_of_songs(content)
            elif name == "RecACollectionOfVideos":
                panel = self._handle_rec_a_collection_of_videos(content)
            else:
                continue
            if panel is not None:
                if first_panel:
                    first_panel = False
                    greeting = FestivalGreeting()
                    panel.header_extra.addWidget(greeting)
                    self._app.ui.festival.changed.connect(greeting.refresh)
                    greeting.refresh()
                self._layout.addWidget(panel)
                renders.append(panel.render())
        await gather(*renders)

    def _handle_rec_a_collection_of_videos(self, content: dict) -> Optional[Panel]:
        source = content["provider"]
        provider = self._app.library.get(source)
        if isinstance(provider, SupportsRecACollectionOfVideos):
            return RecVideosPanel(self._app, provider)
        logger.warning(
            f"Invalid homepage content: {content}, "
            f"provider {source} not found or not supported"
        )
        return None

    def _handle_rec_list_daily_songs(self, content: dict) -> Optional[Panel]:
        source = content["provider"]
        provider = self._app.library.get(source)
        if isinstance(provider, SupportsRecListDailySongs):
            return RecDailySongsPanel(self._app, provider)
        logger.warning(
            f"Invalid homepage content: {content}, "
            f"provider {source} not found or not supported"
        )
        return None

    def _handle_rec_list_daily_playlists(self, content: dict) -> Optional[Panel]:
        source = content["provider"]
        provider = self._app.library.get(source)
        if isinstance(provider, SupportsRecListDailyPlaylists):
            # Homepage can mix panels from multiple providers, keep provider icon
            # visible to disambiguate each section's source.
            return RecPlaylistsPanel(self._app, provider, show_icon=True)
        logger.warning(
            f"Invalid homepage content: {content}, "
            f"provider {source} not found or not supported"
        )
        return None

    def _handle_rec_a_collection_of_songs(self, content: dict) -> Optional[Panel]:
        source = content["provider"]
        provider = self._app.library.get(source)
        if isinstance(provider, SupportsRecACollectionOfSongs):
            return RecSongsPanel(self._app, provider)
        logger.warning(
            f"Invalid homepage content: {content}, "
            f"provider {source} not found or not supported"
        )
        return None
