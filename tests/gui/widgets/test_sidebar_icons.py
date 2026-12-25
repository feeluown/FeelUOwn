from datetime import date
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPalette
from PyQt6.QtWidgets import QStyle, QStyleOptionViewItem

from feeluown.collection import CollectionType
from feeluown.gui.components.collections import CollectionListModel
from feeluown.gui.widgets.playlists import PlaylistsModel, PlaylistsView
from feeluown.gui.widgets.sidebar_icons import (
    COLLECTION_ICON_PIXELS,
    SIDEBAR_ROW_HEIGHT,
    collection_pixel_colors,
    is_new_years_day,
)
from feeluown.gui.widgets.textlist import TextlistDelegate


def test_collection_colors_are_festive_only_on_new_years_day(qapp):
    assert is_new_years_day(date(2027, 1, 1))
    assert not is_new_years_day(date(2026, 12, 31))
    assert not is_new_years_day(date(2027, 1, 2))
    palette = QPalette()
    for text in (QColor("black"), QColor("white"), QColor("midnightblue")):
        palette.setColor(QPalette.ColorRole.Text, text)
        for name in COLLECTION_ICON_PIXELS:
            shades = collection_pixel_colors(name, palette=palette, festive=False)
            festive = collection_pixel_colors(name, palette=palette, festive=True)
            assert all(c.name() == text.name() for c in shades.values())
            assert 0 < shades["d"].alpha() < shades["x"].alpha() < shades["X"].alpha()
            assert any(c.saturation() > 0 for c in festive.values())


def test_collection_icons_follow_type_and_identifier(qapp):
    model = CollectionListModel(None)
    kinds = (CollectionType.sys_library, CollectionType.sys_pool, CollectionType.mixed)
    for kind in kinds:
        model.add(SimpleNamespace(type=kind, name="Music", identifier=3))
    assert [model.index(i, 0).data(model.IconRole) for i in range(3)] == [
        "library", "later", "vinyl"
    ]
    assert model.index(2, 0).data() == "Music"
    model.remove(model.items[0])
    assert model.index(1, 0).data(model.IconRole) == "vinyl"


@pytest.mark.parametrize("dark", (True, False))
def test_sidebar_delegate_draws_selection_and_icon(qapp, dark):
    model = CollectionListModel(None)
    model.add(SimpleNamespace(type=CollectionType.sys_library, name="Library"))
    img = QImage(180, SIDEBAR_ROW_HEIGHT, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    option = QStyleOptionViewItem()
    option.rect = img.rect()
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("transparent"))
    palette.setColor(QPalette.ColorRole.Text, QColor("white" if dark else "black"))
    option.palette = palette
    option.state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Selected
    with QPainter(img) as painter:
        TextlistDelegate().paint(painter, option, model.index(0, 0))
    # The selection marker and icon must both stand out from the background.
    background = img.pixelColor(36, 15).alpha()
    assert img.pixelColor(1, 15).alpha() > background > 0
    icon = img.pixelColor(15, 15)
    assert icon.alpha() > background
    assert (icon.lightness() > 128) == dark


def test_sidebar_playlist_rows_after_removal(qtbot):
    view = PlaylistsView(None)
    qtbot.addWidget(view)
    model = PlaylistsModel(view)
    view.setModel(model)
    fav = SimpleNamespace(name="Favorites")
    own = SimpleNamespace(name="Jazz")
    model.add(fav, is_fav=True)
    model.add(own)
    assert view.height() == 2 * SIDEBAR_ROW_HEIGHT
    assert model.index(0, 0).data() == "Jazz"
    assert model.index(0, 0).data(model.IconRole) == "songlist"
    assert model.index(1, 0).data(model.IconRole) == "star"
    model.remove(own)
    assert view.height() == SIDEBAR_ROW_HEIGHT
    assert model.index(0, 0).data(model.IconRole) == "star"
    model.clear()
    assert view.height() == 0
