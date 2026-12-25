"""Pixel decorations shared by the homepage and the main player."""

from math import cos, sin, tau
from time import monotonic

from PyQt6.QtCore import QEasingCurve, QSize, Qt, QRectF, QTimeLine
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget

from feeluown.gui import festival
from feeluown.gui.helpers import painter_save
from feeluown.i18n import t


_TREE = (
    "......y......",
    ".....yyy.....",
    "......y......",
    ".....ggg.....",
    "....gggrg....",
    "...wwgwgww...",
    "....gyggg....",
    "...gggggyg...",
    "..wwggrggww..",
    "...grggggg...",
    "..gggggyggg..",
    ".wwwgggggwww.",
    ".....ooo.....",
)
_SUN = (
    "...........yy...........",
    "....y....yyyyyy.........",
    "...yyy..yyyyyyyy....y...",
    "....y..oooooooooo.......",
    "......oooooooooooo......",
    "......rrrrrrrrrrrr......",
    "...bb...rrrrrrrr..bbb...",
    ".bb..bbb..oooo..bb...bb.",
    "......bbyyyyyyybbb......",
    "....bb....ooo.....bb....",
    ".........bbbbb..........",
)
_COLORS = dict(y="#ffcc64", o="#ff9957", r="#fa695d", b="#6b95ef",
               g="#3da775", w="#e0fff3")


class FestivalGreeting(QWidget):
    """Use the spare header width without pushing the source or controls out."""

    def sizeHint(self):
        width = self.fontMetrics().horizontalAdvance(self.accessibleName())
        return QSize(64 + width, 22)

    def refresh(self):
        text = ""
        if festival.current == festival.NEW_YEAR:
            text = t("festival-new-year", year=festival.new_year())
        elif festival.current == festival.CHRISTMAS:
            text = t("festival-christmas")
        font = self.font()
        font.setPixelSize(14)
        font.setBold(True)
        self.setFont(font)
        self.setAccessibleName(text)
        self.updateGeometry()
        self.setVisible(bool(text))
        self.update()

    def paintEvent(self, event):
        christmas = festival.current == festival.CHRISTMAS
        grid = _TREE if christmas else _SUN
        step = min(2, self.height() / len(grid))
        end = 6 + len(grid[0]) * step
        if end > self.width():
            return
        with QPainter(self) as painter:
            y = (self.height() - len(grid) * step) / 2
            for row in grid:
                for x, pixel in enumerate(row):
                    if pixel != ".":
                        painter.fillRect(QRectF(6 + x * step, y, step, step),
                                         QColor(_COLORS[pixel]))
                y += step
            text = self.accessibleName()
            rect = self.rect().adjusted(int(end) + 7, 0, 0, 0)
            if painter.fontMetrics().horizontalAdvance(text) <= rect.width():
                painter.setPen(festival.color("accent", self.palette()))
                painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, text)


def draw_spark(painter, x, y, size, color, *, snow=False):
    """A snowflake or four-point star on a 9 by 9 grid."""
    with painter_save(painter):
        painter.translate(x, y)
        painter.scale(size / 9, size / 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for _ in range(4):
            painter.drawRect(QRectF(-0.5, -4.5, 1, 5))
            if snow:
                painter.drawRect(QRectF(-1.5, -3.5, 3, 1))
                for i in (1, 2, 3):
                    painter.drawRect(QRectF(i - 0.5, i - 0.5, 1, 1))
            else:
                painter.drawRect(QRectF(-1.5, -2.5, 3, 2))
            painter.rotate(90)


def _glow(painter, x, y, rx, ry, color, alpha):
    with painter_save(painter):
        painter.translate(x, y)
        painter.scale(rx, ry)
        gradient = QRadialGradient(0, 0, 1)
        color = QColor(color)
        color.setAlphaF(alpha)
        gradient.setColorAt(0, color)
        color.setAlpha(0)
        gradient.setColorAt(1, color)
        painter.fillRect(QRectF(-1, -1, 2, 2), gradient)


def draw_player_bar(painter, rect, center, palette):
    """The same buttons move between the main, listening and compact layouts."""
    w, h = rect.width(), rect.height()
    x, y = center.x(), center.y()
    dark = palette.window().color().lightness() <= 150
    christmas = festival.current == festival.CHRISTMAS
    left, mid, right = (("#2ac878", "#76d86e", "#ee324d") if christmas else
                        ("#b04ba0", "#ff654e", "#ffb046"))
    strength = 0.50 if dark else 0.32
    _glow(painter, 0, h, w * .56, 54, left, strength)
    _glow(painter, w * .22, h, w * .36, 24, mid, strength)
    _glow(painter, w, h, w * .65, 34, right, strength)
    _glow(painter, x, y, 35, 35, "#ffbe55" if christmas else mid, strength * .6)

    color = festival.color("spark", palette)
    phase = monotonic() * 2
    for dx, dy, size in ((29, -17, 13), (-25, 17, 9), (21, 21, 7), (-18, -21, 4)):
        color.setAlphaF(0.8 + 0.2 * sin(phase + dx))
        draw_spark(painter, x + dx, y + dy, size, color, snow=christmas)


class Celebration(QWidget):
    """A short, click-through effect over the main window."""

    def __init__(self, parent):
        super().__init__(parent)
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.timeline = QTimeLine(2400, self)
        self.timeline.setEasingCurve(QEasingCurve.Type.Linear)
        self.timeline.valueChanged.connect(self.update)
        self.timeline.finished.connect(self.hide)

    def start(self, day, origin):
        self.timeline.stop()
        self.day = day
        self.origin = origin
        window = self.parentWidget()
        assert window is not None
        self.setGeometry(window.rect())
        self.raise_()
        self.show()
        self.timeline.start()

    def stop(self):
        self.timeline.stop()
        self.hide()

    def paintEvent(self, event):
        t = self.timeline.currentValue()
        with QPainter(self) as painter:
            if self.day == festival.CHRISTMAS:
                painter.setOpacity(min(1, 6 * t, 3 * (1 - t)))
                color = festival.color("accent", self.palette(), self.day)
                for i in range(32):
                    x = i * 0.618 % 1 * self.width() + 12 * sin(6 * t + i)
                    y = (i * 0.37 % 1 + t * .5) * self.height() - 70
                    draw_spark(painter, x, y, 6 + (i % 5) * 2, color, snow=True)
            else:
                self._firework(painter, t)

    def _firework(self, painter, t):
        height = min(300, self.origin.y() * .5)
        painter.translate(self.origin)
        # A short rising trail, then a burst with staggered, falling tips.
        for i in range(18):
            y = (min(t / .32, 1) - i * .05) * height
            if y > 0:
                painter.setOpacity(min(1, 2 * (1 - t)) * (1 - i / 26))
                size = 10 if not i else 3
                draw_spark(painter, i % 3 - 1, -y, size, QColor("#ffd375"))
        if t < .32:
            return
        painter.translate(0, -height)
        elapsed = (t - .32) / .68
        painter.setOpacity(1 - elapsed)
        _glow(painter, 0, 0, 55, 55, "#ff9733", .55)
        for i in range(24):
            angle = tau * i / 24
            radius = min(95, height * .6) * (1 if i % 2 else .7)
            color = QColor(("#ff8a72", "#ffc458", "#cc94fc", "#ffdd8c")[i % 4])
            for j in range(11):
                age = max(0, elapsed - j * .025)
                r = radius * (1 - (1 - age) ** 4)
                x, y = cos(angle) * r, sin(angle) * r + age * age * 52
                painter.setOpacity((1 - elapsed ** 2) * (1 - j * .055))
                if not j:
                    draw_spark(painter, x, y, 9, color)
                else:
                    painter.fillRect(round(x), round(y), 4, 4, color)
