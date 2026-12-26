import pytest
from PyQt6.QtCore import QRect, Qt

from feeluown.gui.widgets.nowplaying import NowPlayingButton, NowPlayingLayout


def layout(width, height, *, lyrics=True, reading=False, lyrics_tab=True):
    return NowPlayingLayout(
        width, height, has_lyrics=lyrics, reading=reading, lyrics_tab=lyrics_tab
    )


@pytest.mark.parametrize("width", [320, 360, 400, 639, 640, 680, 960, 1280])
@pytest.mark.parametrize("height", [140, 210, 289, 290, 420, 536, 740])
def test_nowplaying_content_fits_available_space(width, height):
    area = QRect(0, 0, width, height)
    for has_lyrics, reading in ((False, False), (True, False), (True, True)):
        view = layout(width, height, lyrics=has_lyrics, reading=reading)
        assert view.cover.height() == view.cover.width()
        for item in (view.cover, view.title, view.subtitle):
            assert item.isValid() and area.contains(item)
            if view.show_panel:
                assert area.contains(view.panel)
                assert not view.panel.intersects(item)
        assert not view.title.intersects(view.cover)
        if not view.line.isEmpty():
            assert area.contains(view.line)
            assert not view.line.intersects(view.cover)


def test_no_lyrics_centers_art_but_keeps_other_tabs_available():
    view = layout(960, 536, lyrics=False)
    assert not view.show_panel
    assert abs(view.cover.center().x() - 480) <= 1
    comments = layout(960, 536, lyrics=False, lyrics_tab=False)
    assert comments.show_panel
    assert comments.cover.right() < comments.panel.left()


@pytest.mark.parametrize("width, height", [(640, 140), (960, 536), (1280, 720)])
def test_queue_replaces_the_whole_right_column(width, height):
    for lyrics in (False, True):
        view = NowPlayingLayout(
            width, height, has_lyrics=lyrics, reading=False, lyrics_tab=True, queue=True
        )
        assert not view.show_panel
        for item in (view.cover, view.title, view.actions):
            assert item.right() < width // 2


def test_compact_reading_keeps_room_for_navigation():
    cover = layout(400, 420)
    reading = layout(400, 420, reading=True)
    assert cover.compact and not cover.show_panel
    assert not cover.line.isEmpty()
    assert reading.show_panel and reading.line.isEmpty()
    assert reading.cover.width() < cover.cover.width()
    assert reading.panel.top() > reading.cover.bottom()
    assert layout(360, 140).short


def test_nowplaying_button_uses_full_hit_area(qtbot):
    button = NowPlayingButton(None, icon="compact", tooltip="Small window")
    qtbot.addWidget(button)
    button.resize(36, 34)
    button.show()
    with qtbot.waitSignal(button.clicked):
        qtbot.mouseClick(
            button, Qt.MouseButton.LeftButton, pos=button.rect().bottomLeft()
        )
    assert button.accessibleName() == "Small window"
