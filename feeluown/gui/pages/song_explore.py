from feeluown.gui.components.song_explore import SongExploreView
from feeluown.i18n import t
from .template import mount_scroll_area_view, render_error_message


async def render(req, **kwargs):
    app = req.ctx["app"]
    song = req.ctx["model"]
    provider = app.library.get(song.source)
    if provider is None:
        await render_error_message(
            app, t("track-source-provider-missing", providerName=song.source)
        )
        return

    view = SongExploreView(app, song, provider)
    scroll_area = mount_scroll_area_view(app, view)
    await view.render(scroll_area.verticalScrollBar())
