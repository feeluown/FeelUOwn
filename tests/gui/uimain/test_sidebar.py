from PyQt6.QtGui import QStandardItemModel

from feeluown.gui.uimain.sidebar import _LeftPanel
from feeluown.player.smart_playlist import SmartPlaylistManager


def _make_panel(app_mock):
    app_mock.pl_uimgr.model = QStandardItemModel()
    app_mock.mymusic_uimgr.model = QStandardItemModel()
    app_mock.config.ENABLE_NEW_HOMEPAGE = True
    app_mock.ai = None
    app_mock.width.return_value = 1200
    app_mock.smart_mgr = SmartPlaylistManager(app_mock)
    return _LeftPanel(app_mock)


def test_smart_playlists_collapsed_by_default(qtbot, app_mock):
    panel = _make_panel(app_mock)
    qtbot.addWidget(panel)

    # Smart playlists start collapsed; collections keep their expanded default.
    assert panel.smart_view.isHidden()
    assert not panel.collections_view.isHidden()

    panel.show()
    assert not panel.smart_view.isVisible()
    assert panel.collections_view.isVisible()

    panel.smart_con.toggle_view()
    assert panel.smart_view.isVisible()

    panel.smart_con.toggle_view()
    assert not panel.smart_view.isVisible()
