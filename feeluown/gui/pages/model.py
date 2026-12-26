import asyncio
import logging

from requests.exceptions import RequestException

from feeluown.excs import ResourceNotFound
from feeluown.gui.base_renderer import TabBarRendererMixin
from feeluown.gui.page_containers.table import Renderer
from feeluown.gui.widgets.songs import ColumnsMode
from feeluown.i18n import t
from feeluown.library import (
    ModelType,
    SupportsAlbumSongsReader,
    SupportsArtistAlbumsReader,
    SupportsArtistContributedAlbumsReader,
    SupportsArtistSongsReader,
    SupportsPlaylistRemoveSong,
    SupportsPlaylistSongsReader,
    reverse,
)
from feeluown.utils.aio import run_fn, run_afn
from feeluown.utils.reader import create_reader
from .template import render_error_message

logger = logging.getLogger(__name__)


async def render(req, **kwargs):
    app = req.ctx["app"]
    model = req.ctx["model"]
    page = req.uri
    app.ui.page_view.set_body(app.ui.table_container)
    upgrade, renderer_cls = {
        ModelType.artist: (app.library.artist_upgrade, ArtistRenderer),
        ModelType.album: (app.library.album_upgrade, AlbumRenderer),
        ModelType.playlist: (app.library.playlist_upgrade, PlaylistRenderer),
    }[model.meta.model_type]
    try:
        model = await run_fn(upgrade, model)
    except (ResourceNotFound, RequestException) as exc:
        if page == app.browser.current_page:
            await render_error_message(
                app, t("provider-network-error", errorMessage=str(exc))
            )
        return
    if page == app.browser.current_page:
        renderer = renderer_cls(model, int(req.query.get("tab_index", 1)))
        table = app.ui.table_container
        await table.set_renderer(renderer, keep_header=table.meta_widget.model == model)


class ModelRenderer(Renderer, TabBarRendererMixin):
    def __init__(self, model, tab_index=1):
        self.model = model
        self.tab_index = tab_index
        self.tabs = [(t("description"),), (t("track"),)]

    def render_by_tab_index(self, tab_index):
        self._app.browser.goto(model=self.model, query={"tab_index": tab_index})

    async def render(self):
        self.meta_widget.title = self.model.name
        self.meta_widget.model = self.model
        self.meta_widget.source = self._get_source_alias(self.model.source)
        self.meta_widget.show()
        self.render_tab_bar()
        await asyncio.gather(self._show_cover(), self._show_tab())

    async def _show_cover(self):
        try:
            media = await run_fn(self._app.library.model_get_cover_media, self.model)
            if media and self.container.is_current(self):
                await self.show_cover_media(
                    media,
                    reverse(self.model) + "/cover",
                    as_background=self.model.meta.model_type == ModelType.artist,
                )
        except (ResourceNotFound, RequestException):
            logger.warning("Could not load cover for %s", self.model, exc_info=True)

    async def _show_tab(self):
        if self.tab_index == 0:
            self.show_desc(self.model.description or t("description-empty"))
            return
        try:
            await self._show_items(self._app.library.get(self.model.source))
        except (ResourceNotFound, RequestException) as exc:
            if self.container.is_current(self):
                self.show_desc(t("provider-network-error", errorMessage=str(exc)))

    async def _show_items(self, provider):
        raise NotImplementedError


class ArtistRenderer(ModelRenderer):
    def __init__(self, artist, tab_index):
        super().__init__(artist, tab_index)
        self.tabs.extend([(t("album"),), (t("track-contributed-albums"),)])

    async def _show_items(self, provider):
        if self.tab_index == 1:
            if not isinstance(provider, SupportsArtistSongsReader):
                self.show_desc(t("provider-unsupported-fetch-artist"))
                return
            reader = await run_fn(provider.artist_create_songs_rd, self.model)
            if self.container.is_current(self):
                self.show_songs(
                    reader, show_count=True, columns_mode=ColumnsMode.artist
                )
            return

        if self.tab_index == 2:
            if not isinstance(provider, SupportsArtistAlbumsReader):
                self.show_desc(t("provider-unsupported-fetch-artist-works"))
                return
            fetch = provider.artist_create_albums_rd
        else:
            if not isinstance(provider, SupportsArtistContributedAlbumsReader):
                self.show_desc(t("provider-unsupported-fetch-artist-contributed-works"))
                return
            fetch = provider.artist_create_contributed_albums_rd
        reader = await run_fn(fetch, self.model)
        if self.container.is_current(self):
            self.show_albums(reader)
            self.toolbar.show()


class AlbumRenderer(ModelRenderer):
    async def render(self):
        album = self.model
        self.meta_widget.released_at = album.released
        self.meta_widget.creator = album.artists_name
        if album.song_count >= 0 or album.songs:
            self.meta_widget.songs_count = (
                album.song_count if album.song_count >= 0 else len(album.songs)
            )
        await super().render()

    async def _show_items(self, provider):
        album = self.model
        if album.songs or album.song_count == 0:
            reader = create_reader(album.songs)
        elif isinstance(provider, SupportsAlbumSongsReader):
            reader = await run_fn(provider.album_create_songs_rd, album)
        else:
            self.show_desc(t("provider-unsupported-fetch-album"))
            return
        if self.container.is_current(self):
            self.show_songs(reader, show_count=True, columns_mode=ColumnsMode.album)


class PlaylistRenderer(ModelRenderer):
    async def render(self):
        self.meta_widget.creator = self.model.creator_name
        await super().render()

    async def _show_items(self, provider):
        if not isinstance(provider, SupportsPlaylistSongsReader):
            self.show_desc(t("provider-unsupported-fetch-playlist"))
            return
        reader = await run_fn(provider.playlist_create_songs_rd, self.model)
        if self.container.is_current(self):
            self.show_songs(reader, show_count=True, columns_mode=ColumnsMode.playlist)
            if isinstance(provider, SupportsPlaylistRemoveSong):
                self.songs_table.remove_song_func = self.remove_song

    def remove_song(self, song):
        async def do():
            provider = self._app.library.get(self.model.source)
            if await run_fn(provider.playlist_remove_song, self.model, song):
                if self.container.is_current(self):
                    await self._show_tab()
                self._app.show_msg(t("track-playlist-remove-succ", songTitle=song))
            else:
                self._app.show_msg(t("track-playlist-remove-fail", songTitle=song))

        run_afn(do)
