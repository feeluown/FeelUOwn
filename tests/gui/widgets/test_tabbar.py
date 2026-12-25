import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QPushButton

from tests.helpers import cannot_run_qt_test
from feeluown.gui.widgets.tabbar import PageTabRow, TableTabBar


@pytest.mark.skipif(cannot_run_qt_test, reason="")
def test_tabbar(qtbot):
    tabbar = TableTabBar()
    qtbot.addWidget(tabbar)
    tabbar.artist_mode()
    with qtbot.waitSignal(tabbar.show_albums_needed):
        tabbar.tabBarClicked.emit(1)

    tabbar.library_mode()
    with qtbot.waitSignal(tabbar.show_artists_needed):
        tabbar.tabBarClicked.emit(1)


def test_page_tabs_keep_their_width_and_only_signal_user_changes(qtbot):
    row = PageTabRow()
    qtbot.addWidget(row)
    changes = []
    tabs = row.tabs
    tabs.currentChanged.connect(changes.append)
    labels = ["Description", "Tracks", "Albums", "Contributed works"]
    row.set_tabs(labels, 1)
    row.resize(700, 44)
    row.show()
    widths = [tabs.tabRect(i).width() for i in range(tabs.count())]
    assert widths[3] > widths[1]
    assert tabs.tabRect(0).left() == 0
    assert not changes
    qtbot.mouseClick(tabs, Qt.MouseButton.LeftButton, pos=tabs.tabRect(3).center())
    assert changes == [3]
    assert widths == [tabs.tabRect(i).width() for i in range(tabs.count())]
    row.set_tabs(["Tracks"])
    assert tabs.isHidden()
    assert changes == [3]


def test_page_tabs_leave_room_for_actions_in_a_narrow_window(qtbot):
    button = QPushButton("Play All")
    row = PageTabRow(actions=button)
    qtbot.addWidget(row)
    row.set_tabs(["Description", "Tracks", "Albums", "Contributed works"])
    row.resize(340, 44)
    row.show()
    tabs = row.tabs
    assert tabs.usesScrollButtons()
    assert tabs.geometry().right() < button.geometry().left()
    tabs.setCurrentIndex(3)
    assert tabs.rect().contains(tabs.tabRect(3).center())
