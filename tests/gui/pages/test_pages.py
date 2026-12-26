import asyncio
from unittest.mock import AsyncMock

import pytest

from feeluown.library import (
    BriefArtistModel,
    BriefAlbumModel,
    BriefUserModel,
    CommentModel,
    SongModel,
    PlaylistModel,
    SearchType,
    SimpleSearchResult,
)
from feeluown.player import Lyric
from feeluown.utils.dispatch import Signal
from feeluown.utils.router import Request
from feeluown.gui.pages.model import (
    ArtistRenderer,
    AlbumRenderer,
    render as render_model,
)
from feeluown.gui.pages.song_explore import render as render_song_explore
from feeluown.gui.components.song_explore import SongExploreView
from feeluown.gui.components.search import SearchResultView
from feeluown.gui.widgets.magicbox import KeySourceIn, KeyType
from feeluown.gui.page_containers.scroll_area import ScrollArea
from feeluown.gui.page_containers.table import TableContainer
from feeluown.gui.uimain.page_view import RightPanel


@pytest.fixture
def guiapp(qtbot, app_mock, library):
    rp = RightPanel(app_mock)
    app_mock.library = library
    app_mock.browser.current_page = ""
    app_mock.ui.table_container = rp.table_container
    app_mock.ui.page_view = rp
    app_mock.ui.toolbar = rp.bottom_panel
    app_mock.ui.magicbox = rp.bottom_panel.magicbox
    app_mock.ui.right_panel = rp
    qtbot.addWidget(rp)
    return app_mock


@pytest.mark.asyncio
async def test_render_artist_v2(
    guiapp,
    ekaf_provider,
    ekaf_artist0,
):
    artistv2 = BriefArtistModel(
        source=ekaf_provider.identifier, identifier=ekaf_artist0.identifier
    )
    ctx = {"model": artistv2, "app": guiapp}
    req = Request("", "", {}, {}, ctx)
    await render_model(req)
    table = guiapp.ui.table_container
    assert table.current_table is table.songs_table
    assert table.page_tabs.tabs.count() == 4
    assert table.page_tabs.tabs.currentIndex() == 1
    assert guiapp.ui.toolbar._stacked_widget.currentWidget() is guiapp.ui.magicbox
    assert table.toolbar.parentWidget() is table.page_tabs


@pytest.mark.asyncio
async def test_render_album_v2(
    guiapp,
    ekaf_provider,
    ekaf_album0,
):
    albumv2 = BriefAlbumModel(
        source=ekaf_provider.identifier, identifier=ekaf_album0.identifier
    )
    ctx = {"model": albumv2, "app": guiapp}
    req = Request("", "", {}, {}, ctx)
    # Should render without occur.
    await render_model(req)


@pytest.mark.asyncio
async def test_render_song_v2(guiapp, ekaf_provider):
    song = SongModel(
        source=ekaf_provider.identifier,
        identifier="0",
        title="",
        album=None,
        artists=[],
        duration=0,
    )
    ctx = {"model": song, "app": guiapp}
    req = Request("", "", {}, {}, ctx)
    # No error should occur.
    await render_song_explore(req)
    view = guiapp.ui.right_panel.findChild(SongExploreView)
    assert view.body.count() == 1
    assert view.page_tabs.tabs.isHidden()
    assert view.cover_label.isHidden()


@pytest.mark.asyncio
async def test_render_song_v2_with_non_exists_album(guiapp, ekaf_provider):
    """
    When the album does not exist, the rendering process should succeed.
    This test case tests that every exceptions, which raised by library, should
    be correctly catched.
    """
    song = SongModel(
        source=ekaf_provider.identifier,
        identifier="0",
        title="",
        album=BriefAlbumModel(source=ekaf_provider.identifier, identifier="not_exist"),
        artists=[],
        duration=0,
    )
    ctx = {"model": song, "app": guiapp}
    req = Request("", "", {}, {}, ctx)
    # No error should occur.
    await render_song_explore(req)


@pytest.mark.asyncio
async def test_render_playlist_v2(guiapp, ekaf_provider):
    playlist = PlaylistModel(
        source=ekaf_provider.identifier,
        identifier="does_not_exist",
        name="",
        cover="",
        description="",
    )
    ctx = {"model": playlist, "app": guiapp}
    req = Request("", "", {}, {}, ctx)

    # ekaf_provider does not support create songs reader for playlist currently.
    await render_model(req)
    table = guiapp.ui.table_container
    assert table.desc_widget.text()
    assert table.page_tabs.tabs.count() == 2
    assert table.page_tabs.tabs.currentIndex() == 1
    table.page_tabs.tabs.setCurrentIndex(0)
    guiapp.browser.goto.assert_called_once_with(model=playlist, query={"tab_index": 0})


@pytest.mark.asyncio
async def test_song_has_separate_sections(
    guiapp, ekaf_song0, ekaf_provider, monkeypatch
):
    monkeypatch.setattr(
        ekaf_provider, "song_list_hot_comments", lambda _: [], raising=False
    )
    monkeypatch.setattr(ekaf_provider, "song_get_lyric", lambda _: None, raising=False)
    monkeypatch.setattr(ekaf_provider, "song_list_similar", lambda _: [], raising=False)
    req = Request("", "", {}, {}, {"app": guiapp, "model": ekaf_song0})
    await render_song_explore(req)
    view = guiapp.ui.right_panel.findChild(SongExploreView)
    assert view.page_tabs.tabs.count() == 3
    assert view.body.currentIndex() == 0
    view.page_tabs.tabs.setCurrentIndex(2)
    assert view.body.currentIndex() == 2
    view.play_btn.click()
    guiapp.playlist.play_model.assert_called_once_with(ekaf_song0)
    view.credits.linkActivated.emit("0")
    guiapp.browser.goto.assert_called_once_with(model=ekaf_song0.artists[0])


@pytest.mark.asyncio
async def test_song_cover_scrolls_away_and_tabs_stay_visible(
    guiapp, ekaf_song0, ekaf_album0, ekaf_provider, monkeypatch, qtbot
):
    comment = CommentModel(
        identifier="1",
        user=BriefUserModel(identifier="1", name="A"),
        content="A comment that wraps when the window narrows. " * 3,
        liked_count=0,
        time=0,
    )
    monkeypatch.setattr(
        ekaf_provider, "song_list_hot_comments", lambda _: [comment] * 12, raising=False
    )
    monkeypatch.setattr(ekaf_provider, "song_get_lyric", lambda _: None, raising=False)
    monkeypatch.setattr(ekaf_album0, "cover", "cover.png")
    guiapp.img_mgr.get = AsyncMock(return_value=b"P6\n1 1\n255\nabc")
    panel = guiapp.ui.right_panel
    panel.resize(740, 520)
    panel.show()
    req = Request("", "", {}, {}, {"app": guiapp, "model": ekaf_song0})
    await render_song_explore(req)
    area = panel.findChild(ScrollArea)
    view = area.widget()
    bar = area.verticalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > view.page_tabs.y())
    assert view.cover_label.isVisible()
    assert view.comments_view.verticalScrollBar().maximum() == 0

    bar.setValue(bar.maximum())
    assert view.y() + view.cover_label.geometry().bottom() < 0
    assert view.y() + view.page_tabs.y() == 0

    # An empty tab must not inherit the height of the hidden comment list.
    view.page_tabs.tabs.setCurrentIndex(1)
    qtbot.waitUntil(lambda: bar.maximum() == 0)
    assert view.page_tabs.y() > view.cover_label.geometry().bottom()


@pytest.mark.asyncio
async def test_live_lyrics_scroll_only_when_reading_lyrics(
    guiapp, ekaf_song0, ekaf_provider, monkeypatch, qtbot
):
    monkeypatch.setattr(ekaf_provider, "song_list_similar", lambda _: [], raising=False)
    lyric = Lyric.from_content("\n".join(f"[00:{i:02}.00]Line {i}" for i in range(50)))
    lyric.update_position(24)
    guiapp.playlist.current_song = ekaf_song0
    guiapp.live_lyric.current_lyrics = (lyric, None)
    guiapp.live_lyric.line_changed = Signal()
    panel = guiapp.ui.right_panel
    panel.resize(740, 520)
    panel.show()
    req = Request("", "", {}, {}, {"app": guiapp, "model": ekaf_song0})
    await render_song_explore(req)
    area = panel.findChild(ScrollArea)
    view = area.widget()
    bar = area.verticalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0)
    lyric.update_position(25)
    guiapp.live_lyric.line_changed.emit(lyric.current_s)
    assert bar.value() == 0

    view.page_tabs.tabs.setCurrentIndex(1)
    lyric.update_position(26)
    guiapp.live_lyric.line_changed.emit(lyric.current_s)
    assert bar.value() == 0
    view.page_tabs.tabs.setCurrentIndex(0)
    qtbot.waitUntil(lambda: bar.value() > 0)
    assert view.lyric_view.currentRow() == 26
    assert view.lyric_view.verticalScrollBar().maximum() == 0


@pytest.mark.asyncio
async def test_stale_cover_and_tabs_do_not_replace_a_new_page(
    guiapp, ekaf_artist0, ekaf_album0
):
    table = guiapp.ui.table_container
    first = ArtistRenderer(ekaf_artist0, 1)
    await table.set_renderer(first)
    image = asyncio.Future()

    async def download(*args):
        return await image

    guiapp.img_mgr.get = AsyncMock(side_effect=download)
    fetch = asyncio.create_task(first.show_cover_media(None, "old", True))
    await asyncio.sleep(0)
    await table.set_renderer(AlbumRenderer(ekaf_album0, 0))
    image.set_result(b"P6\n1 1\n255\nabc")
    await fetch
    assert guiapp.ui.right_panel._pixmap is None
    assert table.page_tabs.tabs.count() == 2
    assert not table.desc_widget.isHidden()
    assert table.toolbar.isHidden()
    table.page_tabs.tabs.setCurrentIndex(1)
    guiapp.browser.goto.assert_called_once_with(
        model=ekaf_album0, query={"tab_index": 1}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [0, 2])
async def test_search_shares_one_tab_row_even_without_results(
    qtbot, guiapp, ekaf_song0, monkeypatch, count
):
    async def search(*args, **kwargs):
        for _ in range(count):
            yield SimpleSearchResult(q="test", source="ekaf", songs=[ekaf_song0])

    monkeypatch.setattr(guiapp.library, "a_search", search)
    guiapp.browser.local_storage = {KeySourceIn: "ekaf"}
    view = SearchResultView(guiapp)
    qtbot.addWidget(view)
    await view.search_and_render("test", SearchType.so, ["ekaf"])
    assert len(view.findChildren(TableContainer)) == count
    assert view.body.page_tabs.tabs.count() == 5
    view.body.page_tabs.tabs.setCurrentIndex(1)
    assert guiapp.browser.local_storage[KeyType] == SearchType.al.value
    guiapp.browser.goto.assert_called_once_with(
        page="/search",
        query={"type": SearchType.al.value, "q": "test", "source_in": "ekaf"},
    )
