from typing import TYPE_CHECKING, Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel

from feeluown.i18n import t
from feeluown.library import (
    Collection,
    BriefAlbumModel,
    SupportsRecListDailyPlaylists,
    BriefVideoModel,
    BriefSongModel,
)
from feeluown.utils.reader import create_reader
from feeluown.utils.aio import run_fn
from feeluown.gui.widgets.header import LargeHeader
from feeluown.gui.widgets.img_card_list import (
    AlbumCardListView,
    AlbumCardListModel,
    AlbumFilterProxyModel,
    AlbumCardListDelegate,
    PlaylistCardListView,
    PlaylistCardListModel,
    PlaylistFilterProxyModel,
    PlaylistCardListDelegate,
    VideoCardListView,
    VideoCardListModel,
    VideoCardListDelegate,
)
from feeluown.gui.widgets.song_minicard_list import (
    SongMiniCardListView,
    SongMiniCardListDelegate,
    SongMiniCardListModel,
)
from feeluown.gui.widgets.selfpaint_btn import FoldButton

if TYPE_CHECKING:
    from feeluown.app.gui_app import GuiApp


PlaylistCardMinWidth = 140
PlaylistCardSpacing = 25
SongCardHeight = 48
SongCardPadding = (0, 5, 12, 5)
VideoCardMinWidth = 200


def create_song_list_view(app: "GuiApp", row_count: int) -> SongMiniCardListView:
    songs_list_view = SongMiniCardListView(
        no_scroll_v=True,
        fixed_row_count=row_count,
    )
    songs_list_view.setItemDelegate(
        SongMiniCardListDelegate(
            songs_list_view,
            card_height=SongCardHeight,
            card_padding=SongCardPadding,
            card_right_spacing=0,
        )
    )
    songs_list_view.play_song_needed.connect(app.playlist.play_model)
    return songs_list_view


def _resolve_collapsed_row_count(item_count: int, default_row_count: int) -> int:
    # Keep one-row collections compact; otherwise fixed-row layouts leave obvious
    # blank space in discovery panels.
    return 1 if item_count == 1 else default_row_count


class Panel(QWidget):
    # Shared panel chrome for homepage/discovery recommendation blocks.
    def __init__(self, title, body, *, app: "GuiApp", provider=None):
        super().__init__(parent=None)

        self.icon_label = QLabel(self)
        self.header = LargeHeader(title)
        self.body = body
        font = body.font()
        font.setPixelSize(14)
        body.setFont(font)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(10)

        self._h_layout = QHBoxLayout()
        self._h_layout.setSpacing(5)
        self._layout.addLayout(self._h_layout)
        self._h_layout.addWidget(self.header)
        self.header_extra = QHBoxLayout()
        self._h_layout.addLayout(self.header_extra)
        self._h_layout.addStretch(1)
        # The homepage can mix sources. Discovery already identifies its provider.
        self.icon_label.hide()
        if provider is not None:
            pvd_ui = app.pvd_ui_mgr.get(provider.identifier)
            if pvd_ui is not None:
                icon = QIcon(pvd_ui.get_colorful_svg())
                self.icon_label.setPixmap(icon.pixmap(15, 15))
                self._h_layout.addWidget(self.icon_label)
                self.icon_label.show()
            label = QLabel(provider.name)
            label.setObjectName("panel_source")
            label.setTextFormat(Qt.TextFormat.PlainText)
            self._h_layout.addWidget(label)
        self.fold_unfold_btn = FoldButton(folded=True)
        self._h_layout.addWidget(self.fold_unfold_btn)
        self._h_layout.addSpacing(20)

        self._layout.addWidget(self.body)

    async def render(self):
        pass


class _PlaylistsPanelBase(Panel):
    def __init__(
        self,
        title: str,
        app: "GuiApp",
        *,
        initial_row_count: int = 2,
        provider=None,
    ):
        self._app = app
        self._initial_row_count = initial_row_count
        self._collapsed_row_count = initial_row_count
        self.playlist_list_view = PlaylistCardListView(
            no_scroll_v=True, fixed_row_count=self._initial_row_count
        )
        # Bind once at init to avoid duplicate signal connections after re-render.
        self.playlist_list_view.show_playlist_needed.connect(
            lambda model: self._app.browser.goto(model=model)
        )
        # Keep card visual style consistent between homepage and discovery page.
        self.playlist_list_view.setItemDelegate(
            PlaylistCardListDelegate(
                self.playlist_list_view,
                card_min_width=PlaylistCardMinWidth,
                card_spacing=PlaylistCardSpacing,
            )
        )
        super().__init__(title, self.playlist_list_view, app=app, provider=provider)

        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)

    def _show_more_or_less(self, checked):
        # Folded keeps a predictable compact height; unfolded shows all rows.
        if checked:
            self.playlist_list_view.set_fixed_row_count(self._collapsed_row_count)
        else:
            self.playlist_list_view.set_fixed_row_count(-1)

    def set_playlists(self, playlists):
        if not playlists:
            return
        self._collapsed_row_count = _resolve_collapsed_row_count(
            len(playlists), self._initial_row_count
        )
        self.playlist_list_view.set_fixed_row_count(self._collapsed_row_count)
        model = PlaylistCardListModel.create(create_reader(playlists), self._app)
        filter_model = PlaylistFilterProxyModel()
        filter_model.setSourceModel(model)
        self.playlist_list_view.setModel(filter_model)


class RecPlaylistsPanel(_PlaylistsPanelBase):
    def __init__(
        self,
        app: "GuiApp",
        provider: SupportsRecListDailyPlaylists,
        *,
        initial_row_count: int = 2,
        show_icon: bool = True,
    ):
        self._provider = provider
        super().__init__(
            t("recommended-playlist"),
            app,
            initial_row_count=initial_row_count,
            provider=provider if show_icon else None,
        )

    async def render(self):
        playlists = await run_fn(self._provider.rec_list_daily_playlists)
        self.set_playlists(playlists)


class RecPlaylistsCollectionPanel(_PlaylistsPanelBase):
    def __init__(
        self,
        app: "GuiApp",
        provider_id: str,
        collection: Collection,
        *,
        initial_row_count: int = 2,
    ):
        self._playlists = collection.models
        super().__init__(
            collection.name,
            app,
            initial_row_count=initial_row_count,
        )

    async def render(self):
        self.set_playlists(self._playlists)


class RecSongsCollectionPanel(Panel):
    def __init__(
        self,
        app: "GuiApp",
        provider_id: str,
        collection: Collection,
        *,
        initial_row_count: int = 3,
    ):
        self._app = app
        self._songs: Sequence[BriefSongModel] = collection.models
        self._initial_row_count = initial_row_count
        self._collapsed_row_count = initial_row_count
        self.songs_list_view = create_song_list_view(
            self._app, self._initial_row_count
        )

        super().__init__(collection.name, self.songs_list_view, app=app)
        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)

    def _show_more_or_less(self, checked):
        if checked:
            self.songs_list_view.set_fixed_row_count(self._collapsed_row_count)
        else:
            self.songs_list_view.set_fixed_row_count(-1)

    async def render(self):
        if not self._songs:
            return
        self._collapsed_row_count = _resolve_collapsed_row_count(
            len(self._songs), self._initial_row_count
        )
        self.songs_list_view.set_fixed_row_count(self._collapsed_row_count)
        model = SongMiniCardListModel.create(create_reader(self._songs), self._app)
        self.songs_list_view.setModel(model)


class RecAlbumsCollectionPanel(Panel):
    def __init__(
        self,
        app: "GuiApp",
        provider_id: str,
        collection: Collection,
        *,
        initial_row_count: int = 2,
    ):
        self._app = app
        self._albums: Sequence[BriefAlbumModel] = collection.models
        self._initial_row_count = initial_row_count
        self._collapsed_row_count = initial_row_count
        self.album_list_view = AlbumCardListView(
            no_scroll_v=True, fixed_row_count=self._initial_row_count
        )
        self.album_list_view.show_album_needed.connect(
            lambda model: self._app.browser.goto(model=model)
        )
        self.album_list_view.setItemDelegate(
            AlbumCardListDelegate(
                self.album_list_view,
                card_min_width=PlaylistCardMinWidth,
                card_spacing=PlaylistCardSpacing,
            )
        )

        super().__init__(collection.name, self.album_list_view, app=app)
        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)

    def _show_more_or_less(self, checked):
        if checked:
            self.album_list_view.set_fixed_row_count(self._collapsed_row_count)
        else:
            self.album_list_view.set_fixed_row_count(-1)

    async def render(self):
        if not self._albums:
            return
        self._collapsed_row_count = _resolve_collapsed_row_count(
            len(self._albums), self._initial_row_count
        )
        self.album_list_view.set_fixed_row_count(self._collapsed_row_count)
        model = AlbumCardListModel.create(create_reader(self._albums), self._app)
        filter_model = AlbumFilterProxyModel()
        filter_model.setSourceModel(model)
        self.album_list_view.setModel(filter_model)


class RecVideosCollectionPanel(Panel):
    def __init__(
        self,
        app: "GuiApp",
        provider_id: str,
        collection: Collection,
        *,
        initial_row_count: int = 2,
    ):
        self._app = app
        self._videos: Sequence[BriefVideoModel] = collection.models
        self._initial_row_count = initial_row_count
        self._collapsed_row_count = initial_row_count
        self.video_list_view = VideoCardListView(
            no_scroll_v=True, fixed_row_count=self._initial_row_count
        )
        self.video_list_view.setItemDelegate(
            VideoCardListDelegate(
                self.video_list_view,
                card_min_width=VideoCardMinWidth,
            )
        )
        self.video_list_view.play_video_needed.connect(self._app.playlist.play_model)

        super().__init__(collection.name, self.video_list_view, app=app)
        self.fold_unfold_btn.clicked.connect(self._show_more_or_less)

    def _show_more_or_less(self, checked):
        if checked:
            self.video_list_view.set_fixed_row_count(self._collapsed_row_count)
        else:
            self.video_list_view.set_fixed_row_count(-1)

    async def render(self):
        if not self._videos:
            return
        self._collapsed_row_count = _resolve_collapsed_row_count(
            len(self._videos), self._initial_row_count
        )
        self.video_list_view.set_fixed_row_count(self._collapsed_row_count)
        model = VideoCardListModel.create(self._videos, self._app)
        self.video_list_view.setModel(model)
