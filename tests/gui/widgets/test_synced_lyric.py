from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import (
    QAbstractAnimation,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QKeySequence,
    QPainter,
    QPalette,
    QWheelEvent,
)

from feeluown.gui.components.nowplaying_lyrics import NowplayingLyricView
from feeluown.gui.widgets.synced_lyric import SyncedLyricView, format_timestamp_ms
from feeluown.i18n import t
from feeluown.player import Lyric, State
from feeluown.player.lyric import Line
from feeluown.utils.dispatch import Signal


SAMPLE_LRC = "\n".join(
    [
        "[00:42.00]微风经过空荡的站台",
        "[00:49.00]你停在那盏路灯下",
        "[00:54.00]一条小路拐了个弯",
        "[01:00.00]我跟着路标一直走",
        "[01:06.00]穿过那片树林",
        "[01:12.00]路边的店还没打烊",
        "[01:18.50]你说这地方有些眼熟",
        "[01:25.00]此刻远处汽笛传来",
        "[01:36.00]在去海边的路上",
        "[01:43.00]我忽然想起你的名字",
        "[01:50.00]在旧外套的口袋里",
        "[01:57.00]找到了当年的车票",
        "[02:04.00]海面倒映着灯塔",
        "[02:11.00]车窗外一排松树",
        "[02:18.00]越过了山脊",
        "[02:25.00]没来得及道别",
        "[02:32.00]江面上闪烁的碎银",
    ]
)

WRAPPED_LRC = "\n".join(
    [
        "[00:05.00]Short opening line",
        "[00:10.00]A deliberately long English lyric line that must wrap "
        "cleanly across multiple visual rows without jumping when active",
        "[00:15.00]",
        "[00:20.00]Another short line after an instrumental break",
        "[00:25.00]Final line in the sample track",
    ]
)


def _row_point(view: SyncedLyricView, row_index: int, x_offset: float = 60.0) -> QPoint:
    row = view._rows[row_index]
    y = view.height() * 0.5 + (row.first_line_center_y - view.scroll_y)
    return QPoint(int(x_offset), int(y))


def _send_wheel(
    view: SyncedLyricView,
    *,
    angle_y: int = 0,
    pixel_y: int = 0,
    pos: QPointF | None = None,
) -> None:
    point = pos if pos is not None else QPointF(view.width() / 2.0, view.height() / 2.0)
    event = QWheelEvent(
        point,
        view.mapToGlobal(point),
        QPoint(0, pixel_y),
        QPoint(0, angle_y),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    view.wheelEvent(event)


def _render_rgba64(widget: SyncedLyricView, bg: QColor) -> QImage:
    image = QImage(
        widget.width(),
        widget.height(),
        QImage.Format.Format_RGBA64_Premultiplied,
    )
    image.fill(bg)
    painter = QPainter(image)
    widget.render(painter)
    painter.end()
    return image


def _make_palette(*, bg: str, text: str) -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Base, QColor(bg))
    palette.setColor(QPalette.ColorRole.Window, QColor(bg))
    palette.setColor(QPalette.ColorRole.Text, QColor(text))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(text))
    return palette


class _PaintSpy(QObject):
    def __init__(self, target: QObject):
        super().__init__(target)
        self.count = 0
        target.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            self.count += 1
        return False


def test_format_timestamp_ms():
    assert format_timestamp_ms(-500) == "00:00"
    assert format_timestamp_ms(0) == "00:00"
    assert format_timestamp_ms(72500) == "01:12"
    assert format_timestamp_ms(3661000) == "1:01:01"


def test_stable_geometry_and_wrapping_across_line_changes(qtbot):
    lyric = Lyric.from_content(WRAPPED_LRC)
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(320, 360)
    view.set_lyric(lyric)

    assert len(view._rows[1].segments) > 1
    assert view._rows[2].is_blank

    snapshot = [(r.y, r.height, r.segments, r.first_line_center_y) for r in view._rows]
    for idx in range(len(view._rows)):
        view.set_current_index(idx, animated=False)
        after = [(r.y, r.height, r.segments, r.first_line_center_y) for r in view._rows]
        assert after == snapshot


def test_wrapped_lyric_preserves_non_bmp_characters(qtbot):
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(240, 300)
    line = "🌊沿着海岸线散步" * 8
    view.set_lyric(Lyric.from_content("[00:01]" + line))
    assert len(view._rows[0].segments) > 1
    assert "".join(view._rows[0].segments) == line


def test_five_accent_bars_and_live_theme_switch(qtbot):
    lyric = Lyric.from_content(SAMPLE_LRC)
    lyric.update_position(103)  # index 9
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(483, 474)
    view.set_lyric(lyric)
    view.show()
    qtbot.waitExposed(view)

    light_accent = QColor("#1e5b88")
    view.setPalette(_make_palette(bg="#ffffff", text="#111111"))
    view.set_accent(light_accent)
    qtbot.wait(20)

    img_light = _render_rgba64(view, QColor("#ffffff"))
    cy = int(view.height() * 0.5)
    # Five bars start at x=4.0, step=4.0, width=2.5 -> solid columns at 5, 9, 13, 17, 21.
    for bx in (5, 9, 13, 17, 21):
        assert img_light.pixelColor(bx, cy) == light_accent
    # Gaps between bars stay background white.
    for gx in (7, 11, 15, 19):
        assert img_light.pixelColor(gx, cy) == QColor("#ffffff")

    # Verify live palette & accent switches trigger Paint events automatically.
    spy = _PaintSpy(view)
    dark_accent = QColor("#7cb8f0")
    view.setPalette(_make_palette(bg="#181818", text="#f0f0f0"))
    view.set_accent(dark_accent)
    qtbot.waitUntil(lambda: spy.count > 0)

    img_dark = _render_rgba64(view, QColor("#181818"))
    for bx in (5, 9, 13, 17, 21):
        assert img_dark.pixelColor(bx, cy) == dark_accent


@pytest.mark.parametrize("zoom_steps", [0, 2])
def test_hover_tooltip_and_timestamp_space_check(qtbot, zoom_steps):
    lyric = Lyric.from_content(WRAPPED_LRC)
    lyric.update_position(5)
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(480, 360)
    view.set_lyric(lyric)
    view.show()

    for _ in range(zoom_steps):
        view.zoom_in()

    # Center each target. With different font metrics the long second line
    # can push the blank third line completely outside the viewport.
    center_y = view.height() // 2
    qtbot.mouseMove(view, QPoint(80, center_y))
    assert view._hover_index == 0
    assert view.toolTip() == t("nowplaying-seek")

    view.set_current_index(2, animated=False)
    qtbot.mouseMove(view, QPoint(100, center_y))
    assert view._hover_index == -1
    assert view.toolTip() == ""

    # Narrow widget: timestamp should not collide with wrapped long line (index 1).
    view.resize(260, 360)
    view.set_current_index(1, animated=False)
    qtbot.mouseMove(view, QPoint(120, center_y))
    assert view._hover_index == 1
    row = view._rows[1]
    assert len(row.segments) > 1
    # Ensure paint completes cleanly in narrow mode with hover active.
    _render_rgba64(view, QColor("#ffffff"))


def test_single_select_and_copy(qtbot):
    lyric = Lyric.from_content(SAMPLE_LRC)
    lyric.update_position(103)  # index 9
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(483, 474)
    view.set_lyric(lyric)
    view.show()

    seeks = []
    view.seek_requested.connect(seeks.append)

    pt = _row_point(view, 8, x_offset=100)
    qtbot.mouseClick(view, Qt.MouseButton.LeftButton, pos=pt)
    assert view.selected_index == 8
    assert seeks == []
    assert not view.is_browsing

    # Copy via the platform's standard Copy key sequence.
    view.setFocus()
    combo = QKeySequence(QKeySequence.StandardKey.Copy)[0]
    qtbot.keyClick(view, combo.key(), combo.keyboardModifiers())
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    assert clipboard.text() == "在去海边的路上"

    # Clicking outside row bounds clears selection.
    qtbot.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert view.selected_index == -1


def test_double_click_seeks_in_seconds_and_resumes_follow(qtbot):
    lyric = Lyric.from_content(SAMPLE_LRC)
    lyric.update_position(103)  # index 9
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(483, 474)
    view.set_lyric(lyric)
    view.show()

    seeks = []
    view.seek_requested.connect(seeks.append)

    # Pause follow via wheel, then double-click line 6 ([01:18.50] = 78.5s).
    _send_wheel(view, angle_y=120 * 3)
    assert view.is_browsing
    pt = _row_point(view, 6, x_offset=100)
    qtbot.mouseDClick(view, Qt.MouseButton.LeftButton, pos=pt)

    assert seeks == [pytest.approx(78.5)]
    assert not view.is_browsing
    assert view.selected_index == -1


def test_wheel_pauses_follow_indefinitely_and_footer_only_when_offscreen(qtbot):
    lyric = Lyric.from_content(SAMPLE_LRC)
    lyric.update_position(96)  # index 8
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(483, 474)
    view.set_lyric(lyric)
    view.show()

    # Smooth follow starts animation when visible and line advances.
    view.set_current_index(9, animated=True)
    assert view._scroll_anim.state() == QAbstractAnimation.State.Running

    # Wheel up 1 notch: stops animation, enters browsing, current still onscreen.
    _send_wheel(view, angle_y=120)
    assert view._scroll_anim.state() == QAbstractAnimation.State.Stopped
    assert view.is_browsing
    assert not view._show_live_line()
    assert view._follow_arrow_direction() == 1
    browsed_y = view.scroll_y

    # Multiple line changes must NOT resume follow or move scroll_y.
    for next_idx in (10, 11, 12, 13):
        view.set_current_index(next_idx, animated=True)
    assert view.is_browsing
    assert view.current_index == 13
    assert view.scroll_y == pytest.approx(browsed_y)
    # Current line (13) has now moved offscreen below -> live line appears.
    assert view._show_live_line()
    assert view._follow_arrow_direction() == 1

    # Scroll far past current line -> current is offscreen above -> arrow up.
    _send_wheel(view, pixel_y=-600)
    assert view.is_browsing
    assert view._show_live_line() or view.scroll_y > view._rows[13].center_y
    assert view._follow_arrow_direction() == -1

    # Clicking the back-to-current button resumes follow.
    btn_center = view._follow_button_rect().center().toPoint()
    qtbot.mouseClick(view, Qt.MouseButton.LeftButton, pos=btn_center)
    assert not view.is_browsing
    qtbot.waitUntil(
        lambda: view._scroll_anim.state() == QAbstractAnimation.State.Stopped
    )
    assert view.scroll_y == pytest.approx(view._rows[13].center_y, abs=1.0)


def test_preserve_scroll_on_same_song_resize_compact_zoom_and_hide_show(qtbot):
    lyric = Lyric.from_content(WRAPPED_LRC + "\n" + SAMPLE_LRC)
    lyric.update_position(120)
    view = SyncedLyricView()
    qtbot.addWidget(view)
    view.resize(483, 474)
    view.set_lyric(lyric)
    view.show()

    # Scroll manually so row 4 sits at center.
    _send_wheel(view, angle_y=120)
    view._scroll_y = view._rows[4].center_y
    assert view.is_browsing

    # Height-only resize keeps exact scroll_y.
    scroll_before = view.scroll_y
    view.resize(483, 340)
    assert view.is_browsing
    assert view.scroll_y == pytest.approx(scroll_before)

    # Width resize (changes wrapping on row 1) keeps row 4 centered.
    view.resize(280, 340)
    assert view.is_browsing
    assert view.scroll_y == pytest.approx(view._rows[4].center_y, abs=1.0)

    # Compact toggle and zoom preserve browsing anchor on row 4.
    view.set_compact(True)
    assert view.compact
    assert view.font_pixel_size == 18
    assert view.is_browsing
    assert view.scroll_y == pytest.approx(view._rows[4].center_y, abs=1.0)

    view.zoom_in()
    assert view.font_pixel_size == 20
    assert view.scroll_y == pytest.approx(view._rows[4].center_y, abs=1.0)

    view.zoom_out()
    view.zoom_out()
    assert view.font_pixel_size == 16
    view.reset_zoom()
    assert view.font_pixel_size == 18

    # Hide and show on the same song preserves scroll and browsing state.
    saved_scroll = view.scroll_y
    view.hide()
    view.set_current_index(12, animated=True)
    view.show()
    assert view.is_browsing
    assert view.scroll_y == pytest.approx(saved_scroll)


@pytest.mark.asyncio
async def test_nowplaying_lyric_view_wiring_seek_accent_and_song_reset(qtbot):
    class _Bar(QObject):
        accent_changed = pyqtSignal()

        def __init__(self):
            super().__init__()
            self.accent = QColor("#2a6f97")

    lyric1 = Lyric.from_content(SAMPLE_LRC)
    lyric1.update_position(96)  # index 8
    live_lyric = SimpleNamespace(
        current_lyrics=(lyric1, None),
        lyrics_changed=Signal(),
        line_changed=Signal(),
    )
    player = SimpleNamespace(
        position=96.0,
        state=State.paused,
        current_media=object(),
        resume=Mock(),
    )
    bar = _Bar()
    app = SimpleNamespace(
        live_lyric=live_lyric,
        player=player,
        ui=SimpleNamespace(player_bar=bar),
    )

    Signal.setup_aio_support()
    try:
        view = NowplayingLyricView(app)
        qtbot.addWidget(view)
        view.resize(483, 474)
        assert not view._rows
        view.show()
        assert view.current_index == 8
        assert view._accent == QColor("#2a6f97")

        # Accent update from player_bar.
        bar.accent = QColor("#c8553d")
        bar.accent_changed.emit()
        assert view._accent == QColor("#c8553d")

        # Live line change updates reader.
        lyric1.update_position(103)  # index 9
        live_lyric.line_changed.emit(Line(lyric1.current_s, "", False))
        await Signal.aioqueue.async_q.join()
        assert view.current_index == 9

        # User browses, then double-clicks line 6 ([01:18.50]) -> seeks in seconds.
        _send_wheel(view, angle_y=120 * 3)
        assert view.is_browsing
        pt = _row_point(view, 6, x_offset=100)
        qtbot.mouseDClick(view, Qt.MouseButton.LeftButton, pos=pt)
        assert player.position == pytest.approx(78.5)
        player.resume.assert_called_once()
        assert not view.is_browsing

        # Browse again, then switch song -> resets browse, selection, scroll.
        _send_wheel(view, angle_y=120 * 2)
        view._selected_index = 4
        view.zoom_in()
        zoomed_px = view.font_pixel_size

        view.hide()
        lyric2 = Lyric.from_content(WRAPPED_LRC)
        lyric2.update_position(5)
        live_lyric.current_lyrics = (lyric2, None)
        live_lyric.lyrics_changed.emit(lyric2, None)
        await Signal.aioqueue.async_q.join()
        view.show()
        assert not view.is_browsing
        assert view.selected_index == -1
        assert view.current_index == 0
        assert view.font_pixel_size == zoomed_px

        # Empty lyrics clears cleanly.
        live_lyric.current_lyrics = (None, None)
        live_lyric.lyrics_changed.emit(None, None)
        await Signal.aioqueue.async_q.join()
        assert view._rows == []
        assert view.current_index is None
    finally:
        Signal.teardown_aio_support()
