# pylint: disable=duplicate-code
from feeluown.app.gui_app import GuiApp
from feeluown.i18n import t
from feeluown.utils.aio import run_fn, run_afn
from feeluown.gui.page_containers.table import Renderer, TableContainer
from feeluown.gui.page_containers.scroll_area import ScrollArea
from feeluown.library import (
    SupportsCurrentUserDislikeSongsReader,
    SupportsCurrentUserDislikeRemoveSong,
)
from .template import render_error_message


async def render(req, **kwargs):
    app: GuiApp = req.ctx["app"]
    pvd_ui = app.current_pvd_ui_mgr.get()
    if pvd_ui is None:
        await render_error_message(app, t("provider-unknown-cannot-view"))
        return

    scroll_area = ScrollArea()
    # it should not use TableContainer.songs_table to show
    # the dislike song list. For example, the TableContainer.songs_table
    # has a fixed context menu, which is not suitable for the dislike song list.
    # TODO: Maybe design a widget to show the dislike list.
    table_container = TableContainer(app, scroll_area)
    scroll_area.setWidget(table_container)
    app.ui.right_panel.set_body(scroll_area)
    renderer = DislikeRenderer(pvd_ui.provider)
    await table_container.set_renderer(renderer)


class DislikeRenderer(Renderer):
    def __init__(self, provider):
        self._provider = provider

    async def render(self):
        self.meta_widget.show()
        self.meta_widget.title = t("music-blacklisted")
        if not isinstance(self._provider, SupportsCurrentUserDislikeSongsReader):
            self.show_desc(
                t(
                    "provider-unsupported",
                    providerName=self._provider.name,
                    resType="dislike",
                )
            )
            return
        if isinstance(self._provider, SupportsCurrentUserDislikeRemoveSong):
            self.songs_table.remove_song_func = lambda song: run_afn(
                self.dislike_remove_song, song
            )
        reader = await run_fn(self._provider.current_user_dislike_create_songs_rd)
        self.show_songs(reader)
        self.toolbar.hide()

    async def dislike_remove_song(self, song):
        await run_fn(self._provider.current_user_dislike_remove_song, song)
        await self.render()
