import asyncio
from types import SimpleNamespace

import pytest
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QLabel

from feeluown.gui.pages.homepage import RecDailySongsPanel, View
from feeluown.gui.uimain.player_bar import PlayerControlPanel


def test_homepage_tracks_current_cover_and_source(qtbot, app_mock, song):
    app_mock.pvd_ui_mgr.get.return_value = None
    app_mock.playlist.current_song = song
    bar = PlayerControlPanel(app_mock)
    app_mock.ui.player_bar = bar
    qtbot.addWidget(bar)
    provider = SimpleNamespace(name="Music", identifier="test")
    panel = RecDailySongsPanel(app_mock, provider)
    qtbot.addWidget(panel)

    # The source name must remain available even without a provider UI.
    assert panel.findChild(QLabel, "panel_source").text() == provider.name
    assert panel.songs_list_view.playing_song == song
    cover = QImage(20, 20, QImage.Format.Format_RGB32)
    cover.fill(QColor("#007799"))
    bar.cover_label.show_img(cover)
    assert panel.songs_list_view.playing_color == bar.accent
    assert bar.accent.saturation() > 0
    app_mock.playlist.current_song = None
    bar.on_metadata_changed(None)
    assert panel.songs_list_view.playing_song is None
    assert panel.songs_list_view.playing_color == bar.palette().text().color()


@pytest.mark.asyncio
async def test_cancelling_homepage_render_cancels_pending_panels(
    qtbot, app_mock, monkeypatch
):
    app_mock.ai = None
    app_mock.config.NEW_HOMEPAGE_SETTINGS = {
        "contents": [{"name": "RecListDailySongs", "provider": "test"}]
    }
    app_mock.library.get.return_value = SimpleNamespace(
        name="Music", identifier="test", rec_list_daily_songs=lambda: []
    )
    app_mock.pvd_ui_mgr.get.return_value = None
    started = asyncio.Event()
    pending = asyncio.get_running_loop().create_future()

    async def load_songs(self):
        started.set()
        await pending

    monkeypatch.setattr(RecDailySongsPanel, "render", load_songs)
    view = View(app_mock)
    qtbot.addWidget(view)
    task = asyncio.create_task(view.render())
    await asyncio.wait_for(started.wait(), timeout=1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert pending.cancelled()
