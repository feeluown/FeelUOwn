import time
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QImage

from feeluown.utils.reader import create_reader
from feeluown.library.models import CommentModel, BriefUserModel, BriefCommentModel
from feeluown.gui.widgets.comment_list import CommentListModel, CommentListView
from feeluown.gui.widgets.cover_label import CoverLabel
from feeluown.gui.widgets.frameless import ResizableFramelessContainer
from feeluown.gui.widgets.size_grip import CornerSizeGrip


def test_corner_grip_resizes_without_moving_the_window(qtbot):
    window = ResizableFramelessContainer()
    qtbot.addWidget(window)
    window.resize(240, 200)
    window.move(30, 30)
    grip = CornerSizeGrip(window)
    grip.setGeometry(222, 182, 18, 18)
    window.show()
    origin = window.pos()
    start = grip.rect().center()
    end = start + QPoint(30, 20)
    qtbot.mousePress(grip, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(grip, pos=end)
    qtbot.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=end)
    assert window.pos() == origin
    assert (window.width(), window.height()) == (270, 220)


def test_cover_keeps_pixel_density_when_resized(qapp, qtbot, monkeypatch):
    monkeypatch.setattr(qapp, "devicePixelRatio", lambda: 2.0)
    cover = CoverLabel()
    qtbot.addWidget(cover)
    cover.resize(80, 80)
    image = QImage(320, 320, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    cover.show_img(image)
    cover.resize(120, 120)
    cover.drawer.maybe_update_pixmap()
    pixmap = cover.drawer.get_pixmap()
    assert pixmap.devicePixelRatio() == 2.0
    assert pixmap.width() == 240


def test_comment_list_view(qtbot):
    user = BriefUserModel(identifier='fuo-bot',
                          source='fuo',
                          name='随风而去')
    content = ('有没有一首歌会让你很想念，有没有一首歌你会假装听不见，'
               '听了又掉眼泪，却按不下停止健')
    brief_comment = BriefCommentModel(identifier='ouf',
                                      user_name='world',
                                      content='有没有人曾告诉你')
    comment = CommentModel(identifier='fuo',
                           source='fuo',
                           user=user,
                           liked_count=1,
                           content=content,
                           time=int(time.time()),
                           parent=brief_comment,)
    comment2 = comment.model_copy()
    comment2.content = 'hello world'

    reader = create_reader([comment, comment2, comment])
    model = CommentListModel(reader)
    widget = CommentListView()
    widget.setModel(model)
    widget.show()

    qtbot.addWidget(widget)
