from feeluown.gui.components.song_explore import SongExploreView
from feeluown.i18n import t
from .template import render_error_message, render_scroll_area_view


async def render(req, **kwargs):
    app = req.ctx["app"]
    song = req.ctx["model"]
    provider = app.library.get(song.source)
    if provider is None:
        await render_error_message(
            app, t("track-source-provider-missing", providerName=song.source)
        )
        return

    await render_scroll_area_view(
        req, lambda app: SongExploreView(app, song, provider)
    )
