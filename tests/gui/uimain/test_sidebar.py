from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPalette

from feeluown.collection import CollectionType
from feeluown.gui.uimain.sidebar import LeftPanel
from feeluown.gui.widgets.my_music import MyMusicModel
from feeluown.gui.widgets.playlists import PlaylistsModel
from feeluown.player.smart_playlist import SmartPlaylistManager


@pytest.fixture
def sidebar(qtbot, app_mock):
    app_mock.config.ENABLE_NEW_HOMEPAGE = True
    app_mock.config.ENABLE_INTERNAL_AI_CLIENT = False
    app_mock.width.return_value = 960
    app_mock.pl_uimgr.model = PlaylistsModel(None)
    app_mock.mymusic_uimgr.model = MyMusicModel(None)
    app_mock.smart_mgr = SmartPlaylistManager(app_mock)
    panel = LeftPanel(app_mock)
    qtbot.addWidget(panel)
    return panel


def test_sidebar_only_tints_matching_window_and_page_backgrounds(sidebar):
    sidebar.show()
    panel = sidebar.p
    palette = panel.palette()
    palette.setColor(QPalette.ColorRole.Base, QColor("white"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("navy"))

    def background(window):
        palette.setColor(QPalette.ColorRole.Window, window)
        panel.setPalette(palette)
        return panel.grab().toImage().pixelColor(3, 3)

    tinted = background(QColor("white"))
    assert tinted.red() < tinted.blue()
    assert background(QColor("linen")) == QColor("linen")
    assert background(QColor("white")) == tinted


def test_sidebar_syncs_selection_on_navigation(sidebar):
    panel = sidebar.p
    provider = panel.provider_bar
    panel.collections_view.model().add(
        SimpleNamespace(identifier=202, type=CollectionType.mixed, name="Road Trip")
    )
    provider.playlists_view.model().add(
        SimpleNamespace(source="qq", identifier="pl1", name="Quiet Morning")
    )

    sidebar.sync_active_page("/homepage")
    assert panel.home_btn.is_active()
    sidebar.sync_active_page("/colls/202")
    assert not panel.home_btn.is_active()
    assert panel.collections_view.selectedIndexes()[0].row() == 0
    sidebar.sync_active_page("/rec?source=qq")
    assert provider.discovery_btn.is_active()
    assert not panel.collections_view.selectedIndexes()
    sidebar.sync_active_page("/my_fav")
    assert not provider.discovery_btn.is_active()
    assert provider.fav_btn.is_active()

    # Returning from search should restore the same playlist selection.
    for _ in range(2):
        sidebar.sync_active_page("/models/qq/playlists/pl1")
        assert not provider.fav_btn.is_active()
        assert provider.playlists_view.selectedIndexes()[0].row() == 0
        sidebar.sync_active_page("/search?q=hello")
        assert not provider.playlists_view.selectedIndexes()


def test_sidebar_fold_top_and_section_toggle(sidebar):
    panel = sidebar.p
    sidebar.show()
    panel.provider_bar.fold_top_btn.click()
    assert panel.home_btn.isHidden() and panel.collections_con.isHidden()
    panel.provider_bar.fold_top_btn.click()
    assert panel.home_btn.isVisible() and panel.collections_con.isVisible()
    panel.collections_con._toggle_btn.click()
    assert panel.collections_view.isHidden()
    panel.collections_con._toggle_btn.click()
    assert panel.collections_view.isVisible()


def test_smart_playlists_collapsed_by_default(sidebar):
    panel = sidebar.p

    # Smart playlists start collapsed; collections keep their expanded default.
    assert panel.smart_view.isHidden()
    assert not panel.collections_view.isHidden()

    sidebar.show()
    assert not panel.smart_view.isVisible()
    assert panel.collections_view.isVisible()

    panel.smart_con.toggle_view()
    assert panel.smart_view.isVisible()

    panel.smart_con.toggle_view()
    assert not panel.smart_view.isVisible()


def test_avatar_renders_provider_svg_logo(sidebar, tmp_path):
    svg_path = tmp_path / "provider.svg"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<circle cx="12" cy="12" r="10" fill="#22cc66"/></svg>',
        encoding="utf-8",
    )
    pvd_ui = SimpleNamespace(
        provider=SimpleNamespace(name="Demo Music"),
        get_colorful_svg=lambda: str(svg_path),
    )
    avatar = sidebar.p.provider_bar.avatar
    avatar._on_current_pvd_ui_changed(pvd_ui, None)
    assert avatar.accessibleName() == "Demo Music"

    img = QImage(190, 36, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    with QPainter(img) as painter:
        avatar.draw_icon(painter)
    assert img.pixelColor(22, 18).name() == "#22cc66"
