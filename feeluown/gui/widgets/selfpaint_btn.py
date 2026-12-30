from PyQt6.QtCore import QPoint, Qt, QRect, QRectF, QTimer, QPointF, pyqtSignal
from PyQt6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QMenu
from PyQt6.QtGui import QColor, QPainter, QPalette, QPainterPath, QPen

import os
import sys

from feeluown.i18n import t
from feeluown.gui.drawers import (
    HomeIconDrawer,
    PlusIconDrawer,
    TriangleIconDrawer,
    CalendarIconDrawer,
    RankIconDrawer,
    StarIconDrawer,
    VolumeIconDrawer,
    SearchIconDrawer,
    FireIconDrawer,
    EmojiIconDrawer,
    AIIconDrawer,
)
from feeluown.gui.helpers import darker_or_lighter, painter_save
from feeluown.gui import festival


def _is_test_env():
    """Skip custom painting in tests (see cover_label._is_test_env)."""
    return (
        os.getenv('PYTEST_CURRENT_TEST') is not None
        or 'pytest' in sys.modules
    )


def _skip_paint_in_test(fn):
    """Decorator: no-op paintEvent under pytest to avoid offscreen
    segfaults from stale paint events after widget teardown."""
    def wrapper(self, *args, **kwargs):
        if _is_test_env():
            return
        return fn(self, *args, **kwargs)
    return wrapper


def set_pen_width(painter, width):
    pen = painter.pen()
    pen.setWidthF(width)
    painter.setPen(pen)


def set_pen_1_5(painter):
    set_pen_width(painter, 1.5)


class SelfPaintAbstractButton(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # It seems macOS platform does not turn this attribute on by default.
        # The following two attrs are only needed on macOS, and they don't
        # cause any side effects on other platforms.
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect, True)

    @_skip_paint_in_test
    def paintEvent(self, _):
        raise NotImplementedError("paintEvent must be implemented")

    def hitButton(self, pos: QPoint) -> bool:
        # QPushButton use style().subElementRect().contains to check if it is hit.
        # style().subElementRect is really small for buttons. So it does not
        # work well for small buttons (tested on macOS).
        return self.rect().contains(pos)

    def paint_border_bg_when_hover(self, painter, radius=3):
        opt = QStyleOptionButton()
        self.initStyleOption(opt)

        if opt.state & QStyle.StateFlag.State_MouseOver:
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            color = self.palette().color(QPalette.ColorRole.Window)
            painter.setBrush(darker_or_lighter(color, 120))
            painter.drawRoundedRect(self.rect(), radius, radius)
            painter.restore()


def paint_button_symbol(button, path, *, fill=False):
    painter = QPainter(button)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = button.palette().windowText().color()
    if button.isChecked():
        color = QColor("#d75a4a")
    elif not button.underMouse():
        color.setAlpha(200)
    painter.translate(button.width() / 2, button.height() / 2)
    scale = min(button.width(), button.height(), 18) / 24
    painter.scale(scale, scale)
    painter.translate(-12, -12)
    pen = QPen(color, 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    if fill:
        painter.setBrush(color)
    painter.drawPath(path)


class HeartButton(SelfPaintAbstractButton):
    def paintEvent(self, event):
        path = QPainterPath()
        path.moveTo(12, 20)
        path.cubicTo(10, 18.5, 3, 14, 3, 9)
        path.cubicTo(3, 4, 8.5, 2, 12, 6.5)
        path.cubicTo(15.5, 2, 21, 4, 21, 9)
        path.cubicTo(21, 14, 14, 18.5, 12, 20)
        path.closeSubpath()
        paint_button_symbol(self, path, fill=self.isChecked())


class SelfPaintAbstractIconTextButton(SelfPaintAbstractButton):
    def __init__(self, text="", height=30, padding=0.25, parent=None):
        super().__init__(parent=parent)

        self._padding: int = int(height * padding if padding < 1 else padding)
        self._text_width = self.fontMetrics().horizontalAdvance(text)
        self._text = text

        self.setFixedHeight(height)
        self.setMinimumWidth(height + self._text_width)

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        self.paint_border_bg_when_hover(painter)
        self.draw_icon(painter)
        self.draw_text(painter)

    def draw_text(self, painter):
        text_rect = QRectF(
            self.height(),
            0,
            self.width() - self.height() - self._padding,
            self.height(),
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )

    def draw_icon(self, painter):
        raise NotImplementedError


class SelfPaintAbstractSquareButton(SelfPaintAbstractButton):
    def __init__(self, length=30, padding=0.25, parent=None):
        """
        All buttons should has similar paddings.
        """
        super().__init__(parent)
        self._padding = int(length * padding) if padding < 1 else int(padding)
        self._body_width = length - 2 * self._padding
        self._body_rect = QRect(
            self._padding, self._padding, self._body_width, self._body_width
        )
        self.setFixedSize(length, length)

    def paint_round_bg(self, painter, color=None):
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        if color is None:
            color = darker_or_lighter(self.palette().window().color(), 120)
        painter.setBrush(color)
        painter.drawEllipse(self.rect())
        painter.restore()

    def paint_round_bg_when_hover(self, painter, color=None):
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        if opt.state & QStyle.StateFlag.State_MouseOver:
            self.paint_round_bg(painter, color)


class ArrowAbstractButton(SelfPaintAbstractSquareButton):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        width = self.width()
        half = width // 2
        half_half = half // 2
        self._top = QPoint(half, half_half)
        self._left = QPoint(half_half, half)
        self._right = QPoint(half_half + half, half)
        self._bottom = QPoint(half, half + half_half)

        self.vertexes = [self._top, self._left, self._right, self._bottom]

    @property
    def cross(self):
        raise NotImplementedError

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        set_pen_1_5(painter)
        for vertex in self.vertexes:
            if vertex != self.cross:
                painter.drawLine(self.cross, vertex)


class LeftArrowButton(ArrowAbstractButton):
    @property
    def cross(self):
        return self._left


class RightArrowButton(ArrowAbstractButton):
    @property
    def cross(self):
        return self._right


class SearchSwitchButton(SelfPaintAbstractSquareButton):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._plus_drawer = PlusIconDrawer(self.width(), self._padding)
        self._search_drawer = SearchIconDrawer(self.width(), self._padding)
        # 0.21 = 1.414 / 2 - 0.5
        self._translate_p = QPoint(self.width() // 2, -int(self.width() * 0.21))

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)

        # When the button size is very large, the line and the ellipse
        # will not be together.
        if self.isChecked():
            with painter_save(painter):
                painter.translate(self._translate_p)
                painter.rotate(45)
                self._plus_drawer.draw(painter)
        else:
            self._search_drawer.draw(painter)


class SettingsButton(SelfPaintAbstractSquareButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.setToolTip(t("configuration-button"))

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)

        pen = painter.pen()
        pen.setWidth(2)
        painter.setPen(pen)
        x = self.width() // 2
        painter.drawPoint(QPoint(x, int(self.width() * 0.3)))
        painter.drawPoint(QPoint(x, int(self.width() * 0.5)))
        painter.drawPoint(QPoint(x, int(self.width() * 0.7)))


class FoldButton(SelfPaintAbstractSquareButton):
    def __init__(self, *, folded=False, parent=None):
        super().__init__(length=20, parent=parent)
        self.setCheckable(True)
        # Checked means collapsed. A down chevron indicates more content.
        self.setChecked(folded)
        self.on_toggled(folded)
        self.toggled.connect(self.on_toggled)

    def on_toggled(self, checked):
        self.setToolTip(t("fold-expand") if checked else t("fold-collapse"))
        self.setAccessibleName(self.toolTip())

    @_skip_paint_in_test
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        painter.translate(self.width() // 2, self.height() // 2)
        if not self.isChecked():
            painter.rotate(180)
        set_pen_1_5(painter)
        painter.drawPolyline(QPoint(-4, -2), QPoint(0, 2), QPoint(4, -2))


class PlusButton(SelfPaintAbstractSquareButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.drawer = PlusIconDrawer(self.width(), self._padding)

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        self.drawer.draw(painter)


class TriagleButton(SelfPaintAbstractSquareButton):
    def __init__(self, direction="up", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.drawer = TriangleIconDrawer(
            self.width(), self._padding, direction=direction
        )

    def set_direction(self, direction):
        self.drawer.set_direction(direction)

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        self.drawer.draw(painter)


class RecentlyPlayedButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("recently-played"), **kwargs):
        super().__init__(text, **kwargs)

    def draw_icon(self, painter):
        pen_width = 1.5
        pen = painter.pen()
        pen.setWidthF(pen_width)
        painter.setPen(pen)
        x = y = self._padding
        length = self.height() - self._padding * 2
        center = self.height() // 2
        icon_rect = QRect(x, y, length, length)
        spacing = int(pen_width) + 3
        painter.drawArc(icon_rect, 250 * 16, 280 * 16)
        painter.drawLine(
            QPoint(center, center),
            QPoint(
                self.height() - self._padding - spacing - self._padding // 3, center
            ),
        )
        painter.drawLine(
            QPoint(center, center), QPoint(center, self._padding + spacing)
        )
        pen.setWidthF(pen_width * 2)
        painter.setPen(pen)
        painter.drawPoint(QPoint(self._padding, center))


class AIButton(SelfPaintAbstractIconTextButton):
    def __init__(self, *args, **kwargs):
        super().__init__("AI", *args, **kwargs)
        self.ai_icon = AIIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.ai_icon.draw(painter, self.palette())


class DiscoveryButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("discovery"), **kwargs):
        super().__init__(text=text, **kwargs)

        self._timer = QTimer(self)

        length = self.height()
        self._half = length // 2
        self._v1 = self._half - self._padding
        self._v2 = self._v1 / 2.5

        self._triagle = QPainterPath(QPointF(-self._v2, 0))
        self._triagle.lineTo(QPointF(0, self._v1))
        self._triagle.lineTo(QPointF(0, self._v2))
        self._rotate = 0
        self._rotate_mod = 360

        # self._timer.timeout.connect(self.on_timeout)
        # self._timer.start(30)

    def on_timeout(self):
        self._rotate = (self._rotate + 2) % self._rotate_mod
        self.update()

    def draw_icon(self, painter: QPainter):
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        set_pen_1_5(painter)
        painter.save()
        painter.translate(self._half, self._half)
        painter.rotate(self._rotate)
        for ratio in range(4):
            painter.rotate(90 * ratio)
            painter.drawPath(self._triagle)
        painter.restore()


class HomeButton(SelfPaintAbstractIconTextButton):
    def __init__(self, *args, **kwargs):
        super().__init__(t("homepage"), *args, **kwargs)
        self.home_icon = HomeIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.home_icon.paint(painter)


class CalendarButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("calender"), *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.calendar_icon = CalendarIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.calendar_icon.paint(painter)


class RankButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("top-list"), *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.rank_icon = RankIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.rank_icon.paint(painter)


class StarButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("favorites"), *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.star_icon = StarIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.star_icon.paint(painter)


class HotButton(SelfPaintAbstractIconTextButton):
    def __init__(self, text=t("hot"), *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.hot_icon = FireIconDrawer(self.height(), self._padding)

    def draw_icon(self, painter):
        self.hot_icon.paint(painter)


class EmojiButton(SelfPaintAbstractIconTextButton):
    def __init__(self, emoji: str, text=t("emoji-expression"), *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.emoji_icon = EmojiIconDrawer(emoji, self.height(), self._padding)

    def draw_icon(self, painter):
        self.emoji_icon.paint(painter)


class PlayButton(SelfPaintAbstractSquareButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.drawer = TriangleIconDrawer(
            self.width(), self._padding, direction="right", brush=True
        )

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        self.drawer.draw(painter)


class _PlaybackButton(SelfPaintAbstractSquareButton):
    festival_role: str | None = None

    def _prepare_painter(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = None
        role = self.festival_role
        if role and festival.current and self.isEnabled():
            group = self.parentWidget()
            assert group is not None
            if role == "play" or group.underMouse():
                color = festival.color(role, self.palette())
                painter.setPen(color)
                color.setAlphaF(0.12)
        self.paint_round_bg_when_hover(painter, color)


class PlayPauseButton(_PlaybackButton):
    def __init__(self, *args, draw_circle=True, **kwargs):
        super().__init__(*args, **kwargs)

        self._draw_circle = draw_circle
        self.setCheckable(True)
        self.drawer = TriangleIconDrawer(
            self.width(), self._padding, direction="right", brush=True
        )
        self._radius = self.width() // 2

        # Calculate line rect properties.
        p0 = self.drawer.triangle[0]
        p1 = self.drawer.triangle[1]
        p2 = self.drawer.triangle[2]
        small_y = min(p1.y(), p2.y())
        big_y = max(p1.y(), p2.y())
        height = big_y - small_y
        x = p0.x()
        x2 = p1.x()
        x_move = abs(x2 - x) / 8
        self._line_half_width = 1
        self._line1_rect = QRectF(
            x - x_move - self._line_half_width,
            small_y,
            self._line_half_width * 2,
            height,
        )
        self._line2_rect = QRectF(
            x2 + x_move - self._line_half_width,
            small_y,
            self._line_half_width * 2,
            height,
        )
        self._translate_x = -0.125 * self._body_width
        self._pen_width = 1.5
        self._inner_rect = QRectF(
            self._pen_width,
            self._pen_width,
            self.width() - 2 * self._pen_width,
            self.height() - 2 * self._pen_width,
        )

    def set_draw_circle(self, draw_circle: bool):
        self._draw_circle = draw_circle
        self.update()

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        self._prepare_painter(painter)
        set_pen_width(painter, self._pen_width)
        if self.isChecked():
            with painter_save(painter):
                painter.translate(self._translate_x, 0)
                painter.setBrush(painter.pen().color())
                painter.drawRoundedRect(
                    self._line1_rect, self._line_half_width, self._line_half_width
                )
                painter.drawRoundedRect(
                    self._line2_rect, self._line_half_width, self._line_half_width
                )
        else:
            self.drawer.draw(painter)
        if self._draw_circle is True:
            painter.drawEllipse(self._inner_rect)


class _PlayXButton(_PlaybackButton):
    def __init__(self, direction, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.drawer = TriangleIconDrawer(
            self.width(), self._padding, direction=direction, brush=False
        )
        p0 = self.drawer.triangle[0]
        p1 = self.drawer.triangle[1]
        p2 = self.drawer.triangle[2]

        # When the directory is 'right'
        # left distance (before): body_width // 4
        # left distance (now): body_width//2 - body_width*0.75//2
        self._body_translate = -0.125 if direction == "right" else 0.125

        # Line rect properties.
        small_y = min(p1.y(), p2.y())
        big_y = max(p1.y(), p2.y())
        half_width = 1.5
        height = big_y - small_y
        x = p0.x()
        self._line = QPointF(x, small_y), QPointF(x, big_y)
        self._line_rect = QRectF(x - half_width, small_y, half_width * 2, height)

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        self._prepare_painter(painter)
        with painter_save(painter):
            painter.translate(self._body_translate * self._body_width, 0)
            self.drawer.draw(painter)
            with painter_save(painter):
                set_pen_1_5(painter)
                painter.setBrush(painter.pen().color())
                painter.drawLine(*self._line)


class PlayNextButton(_PlayXButton):
    remove_and_play_next = pyqtSignal()

    def __init__(self, *args, **kwargs):
        super().__init__("right", *args, **kwargs)

    def contextMenuEvent(self, event):
        menu = QMenu()
        action = menu.addAction(t('track-playlist-remove'))
        action.triggered.connect(self.remove_and_play_next.emit)
        menu.exec(event.globalPos())


class PlayPreviousButton(_PlayXButton):
    def __init__(self, *args, **kwargs):
        super().__init__("left", *args, **kwargs)


class MVButton(SelfPaintAbstractSquareButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.rectangle_height = int(self.width() * 0.618)
        self.rectangle_y = (self.height() - self.rectangle_height) // 2
        self.drawer = TriangleIconDrawer(
            self.width(), self.width() * 0.35, direction="right", brush=True
        )

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        rect = QRect(1, self.rectangle_y, self.width() - 2, self.rectangle_height)
        with painter_save(painter):
            set_pen_1_5(painter)
            if opt.state & QStyle.StateFlag.State_MouseOver:
                color = self.palette().color(QPalette.ColorRole.Window)
                painter.setBrush(darker_or_lighter(color, 120))
            painter.drawRoundedRect(rect, 3, 3)
        self.drawer.draw(painter)


class VolumeButton(SelfPaintAbstractSquareButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.drawer = VolumeIconDrawer(self.width(), self._padding)

    def set_volume(self, volume):
        self.drawer.set_volume(volume)
        self.update()

    @_skip_paint_in_test
    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.paint_round_bg_when_hover(painter)
        self.drawer.draw(painter, self.palette())


if __name__ == "__main__":
    from PyQt6.QtWidgets import QHBoxLayout, QVBoxLayout

    from feeluown.gui.components.network_status import NetworkStatusButton
    from feeluown.gui.debug import simple_layout

    length = 40

    with simple_layout(QVBoxLayout) as layout:
        l1 = QHBoxLayout()
        l2 = QHBoxLayout()
        l3 = QVBoxLayout()
        layout.addLayout(l1)
        layout.addLayout(l2)
        layout.addLayout(l3)

        l1.addWidget(LeftArrowButton(length=length))
        right = RightArrowButton(length=length)
        right.setDisabled(True)
        l1.addWidget(right)
        l1.addWidget(SearchSwitchButton(length=length))
        l1.addWidget(SettingsButton(length=length))
        l1.addWidget(RecentlyPlayedButton(height=length))

        l1.addWidget(TriagleButton(length=length, direction="up"))
        l1.addWidget(CalendarButton(height=length))

        l2.addWidget(PlayPreviousButton(length=length))
        l2.addWidget(PlayPauseButton(length=60))
        l2.addWidget(PlayNextButton(length=length))
        volume_button = VolumeButton(length=length)
        volume_button.set_volume(60)
        l2.addWidget(volume_button)
        network_status_button = NetworkStatusButton(length=length)
        network_status_button.update_proxy_status({"http": "http://127.0.0.1:7890"})
        l2.addWidget(network_status_button)
        l2.addStretch(0)

        l3.addWidget(HotButton(height=length))
        l3.addWidget(HomeButton(height=length))
        l3.addWidget(AIButton(height=length))
        l3.addWidget(DiscoveryButton(height=length))
        l3.addWidget(RankButton(height=length))
        l3.addWidget(StarButton(height=length))
        l3.addWidget(EmojiButton("😁", "开心", height=length))
        l3.addWidget(EmojiButton("🔥", "热门", height=length))
        l3.addStretch(0)
