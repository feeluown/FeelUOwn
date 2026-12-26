import time
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPalette

from feeluown.utils.reader import create_reader
from feeluown.library.models import CommentModel, BriefUserModel, BriefCommentModel
from feeluown.gui.widgets.comment_list import CommentListModel, CommentListView
from feeluown.gui.widgets.cover_label import CoverLabel, cover_accent
from feeluown.gui.widgets.magicbox import MagicBox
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


def test_magicbox_prompt_follows_the_prefix(app_mock, qtbot):
    box = MagicBox(app_mock)
    qtbot.addWidget(box)

    def prompt():
        image = QImage(34, box.height(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        with QPainter(image) as painter:
            box._draw_prompt(painter)
        return image

    search = prompt()
    box.setText("a > b")
    assert prompt() == search
    box.clear()
    qtbot.keyClicks(box, ">")
    command = prompt()
    assert command != search
    qtbot.keyClicks(box, ">>")
    python = prompt()
    assert python != search and python != command
    qtbot.keyClick(box, Qt.Key.Key_Backspace)
    assert prompt() == command
    box.setText("> snow")
    assert prompt() == command
    box.setText(">>> 1 + 1")
    assert prompt() == python
    box.clear()
    assert prompt() == search


def test_magicbox_prompt_keeps_filter_and_search_text_separate(app_mock, qtbot):
    app_mock.browser.local_storage = {}
    box = MagicBox(app_mock)
    qtbot.addWidget(box)
    qtbot.keyClicks(box, "#")
    with qtbot.waitSignal(box.filter_text_changed) as filtered:
        qtbot.keyClicks(box, "a")
    assert filtered.args == ["a"]
    box.clear()
    qtbot.keyClicks(box, "album")
    qtbot.keyClick(box, Qt.Key.Key_Return)
    app_mock.browser.goto.assert_called_once_with(page="/search", query={"q": "album"})


def test_cover_accent_uses_same_hue_across_themes(qapp):
    cover = QImage(20, 20, QImage.Format.Format_ARGB32)
    cover.fill(QColor("#00bbdd"))
    cover.setPixelColor(0, 0, QColor("red"))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Base, QColor("black"))
    dark = cover_accent(cover, palette)
    palette.setColor(QPalette.ColorRole.Base, QColor("white"))
    light = cover_accent(cover, palette)
    assert dark.hue() == light.hue()
    assert abs(light.hue() - cover.pixelColor(1, 1).hue()) <= 10
    assert dark.lightness() > light.lightness()


def test_cover_accent_falls_back_to_text_for_missing_or_neutral_art(qapp):
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Text, QColor("#444444"))
    cover = QImage(20, 20, QImage.Format.Format_ARGB32)
    for color in (QColor("gray"), QColor(0, 200, 120, 0)):
        cover.fill(color)
        assert cover_accent(cover, palette) == palette.text().color()
    assert cover_accent(None, palette) == palette.text().color()
    assert cover_accent(QImage(), palette) == palette.text().color()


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
