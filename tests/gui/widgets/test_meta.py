from datetime import datetime

import pytest
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QWidget

from tests.helpers import is_travis_env
from feeluown.gui.widgets.meta import TableMetaWidget


# TODO: use xvfb in travis env
# example: https://github.com/pytest-dev/pytest-qt/blob/master/.travis.yml
@pytest.mark.skipif(is_travis_env, reason="travis env has no display")
def test_table_meta(qtbot, app_mock):
    p_widget = QWidget()
    widget = TableMetaWidget(app_mock, p_widget)
    qtbot.addWidget(p_widget)
    widget.title = "我喜欢的音乐"
    widget.subtitle = "嘿嘿"
    widget.creator = "cosven"
    widget.updated_at = datetime.now()
    widget.desc = "<pre><code>print('hello world')</code><pre>"


def test_meta_recovers_full_title_and_clears_cover(qtbot, app_mock):
    widget = TableMetaWidget(app_mock)
    qtbot.addWidget(widget)
    title = "A very long playlist title & <a literal tag>"
    widget.title = title
    widget.songs_count = 12
    widget.set_cover_image(QImage(16, 16, QImage.Format.Format_RGB32))
    widget.resize(310, 180)
    widget.show()
    title_width = widget.title_label.fontMetrics().horizontalAdvance(title)
    assert widget.title_label.width() < title_width
    assert widget.title_label.text() != title
    assert widget.title_label.toolTip() == title
    assert "<code" not in widget.meta_label.text()
    assert widget.cover_label.isVisible()
    # Allow for the platform font and the cover growing with the window.
    widget.resize(widget.sizeHint().width() * 2, 180)

    def check_full_title():
        assert widget.title_label.width() >= title_width
        assert widget.title_label.text() == title

    qtbot.waitUntil(check_full_title)
    widget.set_cover_image(None)
    assert widget.cover_label.isHidden()
