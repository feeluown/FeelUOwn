from datetime import date
from math import cos, pi, sin
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPalette, QPen

from feeluown.gui.helpers import painter_save
from feeluown.gui.widgets.selfpaint_btn import SelfPaintAbstractIconTextButton

SIDEBAR_ITEM_LEFT_PADDING = 12
SIDEBAR_ICON_SLOT_WIDTH = 20
SIDEBAR_ICON_CENTER_X = SIDEBAR_ITEM_LEFT_PADDING + SIDEBAR_ICON_SLOT_WIDTH / 2
SIDEBAR_ICON_TEXT_GAP = 11
SIDEBAR_TEXT_LEFT_X = (
    SIDEBAR_ITEM_LEFT_PADDING + SIDEBAR_ICON_SLOT_WIDTH + SIDEBAR_ICON_TEXT_GAP
)
SIDEBAR_ITEM_RIGHT_PADDING = 10
SIDEBAR_HEADER_RIGHT_PADDING = 6
SIDEBAR_ROW_HEIGHT = 30
SIDEBAR_HOME_HEIGHT = 34
SIDEBAR_PILL_RADIUS = 6.0

CUSTOM_COLLECTION_ICONS: tuple[str, ...] = ("vinyl", "party", "ambient")

# 12x12 pixel marks for local collections, painted as crisp rectangles.
COLLECTION_ICON_PIXELS: dict[str, tuple[str, ...]] = {
    "library": (
        "............",
        "....XX......",
        ".XX.xx..X...",
        ".xx.xx..XX..",
        ".xx.XX..xx..",
        ".xx.xx..xx..",
        ".xx.xx...xx.",
        ".XX.xx...xx.",
        ".xx.XX...XX.",
        ".xx.xx...xx.",
        ".dd.dd....d.",
        "............",
    ),
    "later": (
        "............",
        ".XXXXXXXXXX.",
        "..x......x..",
        "..x.XXXX.x..",
        "...x.xx.x...",
        "....xXXx....",
        "....x..x....",
        "...x.xx.x...",
        "..x.xxxx.x..",
        "..xXXXXXXx..",
        ".xxxxxxxxxx.",
        "............",
    ),
    "vinyl": (
        "....xxxx....",
        "..xXXxxxxx..",
        ".xXxxxxxxxx.",
        ".Xxx....xxx.",
        "xxx..XX..xxx",
        "xxx.XddX.xxx",
        "xxx.XddX.xxx",
        "xxx..XX..xxx",
        ".xxx....xxd.",
        ".xxxxxxxxdx.",
        "..xxxxddxx..",
        "....xxxx....",
    ),
    "party": (
        "............",
        "..X......X..",
        "...X....X...",
        "..xxxxxxxx..",
        ".xxxxxxxxxx.",
        "xxx..xx..xxx",
        "xxxxxxxxxxxx",
        "x.xxxxxxxx.x",
        "x.x......x.x",
        "...xx..xx...",
        "............",
        "............",
    ),
    "ambient": (
        "............",
        "........XX..",
        "........XX..",
        "....X.......",
        "...XXX......",
        "...xXx...X..",
        "..xxxxx.XXX.",
        "..xxxxxxxdx.",
        ".xxxxddxxddx",
        "xxxddddddddd",
        "............",
        "............",
    ),
}

_COLLECTION_FESTIVE_PALETTES: dict[str, tuple[str, str, str]] = {
    "library": ("83bafa", "d8e6ff", "5e7dac"),
    "later": ("eeb269", "ffda90", "b77544"),
    "vinyl": ("fe9487", "ffe2bc", "b65e5b"),
    "party": ("b79bf9", "f1ceff", "8661bd"),
    "ambient": ("83d3ba", "e1f5c4", "48928a"),
}

_COLLECTION_GRAY_DARK: tuple[str, str, str] = ("c4c4c4", "e2e2e2", "898989")
_COLLECTION_GRAY_LIGHT: tuple[str, str, str] = ("626262", "414141", "888888")


def is_dark_palette(palette: QPalette) -> bool:
    # A transparent sidebar viewport can report a black Window in either theme.
    return palette.text().color().lightness() > 128


def is_new_years_day(today: Optional[date] = None) -> bool:
    """Return True only on January 1st for the festive collection icon easter egg."""
    current = date.today() if today is None else today
    return current.month == 1 and current.day == 1


def sidebar_text_color(palette, active=False):
    color = palette.text().color()
    if palette.currentColorGroup() == QPalette.ColorGroup.Disabled:
        color.setAlpha(95)
    else:
        color.setAlpha(245 if active else 220)
    return color


def paint_sidebar_item_bg(painter, rect, palette, *, active=False, hovered=False):
    """Use the same selection marker for buttons and list items."""
    if not active and not hovered:
        return
    with painter_save(painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        color = palette.text().color()
        color.setAlpha(22 if active else 12)
        painter.setBrush(color)
        painter.drawRoundedRect(rect, SIDEBAR_PILL_RADIUS, SIDEBAR_PILL_RADIUS)
        if active:
            color.setAlpha(215)
            painter.setBrush(color)
            bar = QRectF(rect.left() + 0.5, rect.center().y() - 8, 2.5, 16)
            painter.drawRoundedRect(bar, 1.25, 1.25)


def draw_sidebar_text(painter, rect, text, palette, *, active=False, has_icon=True):
    left = SIDEBAR_TEXT_LEFT_X if has_icon else SIDEBAR_ITEM_LEFT_PADDING
    area = rect.adjusted(left, 0, -SIDEBAR_ITEM_RIGHT_PADDING, 0)
    with painter_save(painter):
        if active:
            font = painter.font()
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
        painter.setPen(sidebar_text_color(palette, active))
        elided = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, int(area.width())
        )
        painter.drawText(
            area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided
        )


class SidebarNavButton(SelfPaintAbstractIconTextButton):
    def __init__(self, icon_kind, text, height=SIDEBAR_ROW_HEIGHT, parent=None):
        super().__init__(text=text, height=height, parent=parent)
        self._icon_kind = icon_kind
        self._active = False
        self.setMinimumWidth(0)
        self.setAccessibleName(text)

    def is_active(self):
        return self._active

    def set_active(self, active):
        if self._active != active:
            self._active = active
            self.update()

    def paint_border_bg_when_hover(self, painter, radius=3):
        paint_sidebar_item_bg(
            painter, QRectF(self.rect()), self.palette(),
            active=self._active, hovered=self.isEnabled() and self.underMouse(),
        )

    def draw_icon(self, painter):
        draw_sidebar_icon(
            painter, self._icon_kind, SIDEBAR_ICON_CENTER_X, self.height() / 2,
            17, sidebar_text_color(self.palette(), self._active),
        )

    def draw_text(self, painter):
        draw_sidebar_text(
            painter, QRectF(self.rect()), self._text, self.palette(), active=self._active
        )


def draw_sidebar_icon(painter, kind, cx, cy, size, color):
    """Draw a sidebar icon centered at (cx, cy) on a 24-unit grid."""
    with painter_save(painter):
        painter.translate(cx - size / 2, cy - size / 2)
        painter.scale(size / 24, size / 24)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(color, 1.7)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        path = QPainterPath()
        if kind == "home":
            path.moveTo(2, 11)
            path.lineTo(12, 2)
            path.lineTo(22, 11)
            path.moveTo(4.5, 9.5)
            path.lineTo(4.5, 21)
            path.lineTo(19.5, 21)
            path.lineTo(19.5, 9.5)
            path.addRect(QRectF(10, 14, 4, 7))
        elif kind == "compass":
            painter.drawEllipse(QPointF(12, 12), 9.75, 9.75)
            path.moveTo(16.8, 7.2)
            path.lineTo(13.7, 13.7)
            path.lineTo(10.3, 10.3)
            painter.fillPath(path, color)
            path.moveTo(13.7, 13.7)
            path.lineTo(7.2, 16.8)
            path.lineTo(10.3, 10.3)
            path.lineTo(16.8, 7.2)
        elif kind == "star":
            path.moveTo(12, 2)
            for i in range(1, 11):
                angle = i * pi / 5 - pi / 2
                radius = 10.5 if i % 2 == 0 else 5.4
                path.lineTo(12 + radius * cos(angle), 12.5 + radius * sin(angle))
        elif kind == "songlist":
            for y, right in ((5, 13), (11, 10.5), (17, 7)):
                path.moveTo(2, y)
                path.lineTo(right, y)
            path.moveTo(17, 17)
            path.lineTo(17, 6.5)
            path.lineTo(22, 5)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(14, 17.5), 3.0, 2.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "user":
            painter.drawEllipse(QPointF(12, 8.2), 4, 4)
            path.moveTo(4.6, 20.2)
            path.cubicTo(6, 14.6, 18, 14.6, 19.4, 20.2)
        else:
            raise ValueError(f"Unsupported sidebar icon kind: {kind}")
        painter.drawPath(path)


def collection_pixel_colors(
    name: str,
    *,
    dark: bool = True,
    festive: Optional[bool] = None,
) -> dict[str, QColor]:
    """Return pixel-cell color map for a collection icon."""
    if name not in COLLECTION_ICON_PIXELS:
        raise ValueError(f"Unsupported collection icon: {name}")
    is_festive = is_new_years_day() if festive is None else festive
    if is_festive:
        hex_values = _COLLECTION_FESTIVE_PALETTES[name]
    else:
        hex_values = _COLLECTION_GRAY_DARK if dark else _COLLECTION_GRAY_LIGHT
    colors = {key: QColor("#" + code) for key, code in zip("xXd", hex_values)}
    if is_festive and not dark:
        colors = {key: color.darker(132) for key, color in colors.items()}
    return colors


def draw_collection_pixel_icon(
    painter: QPainter,
    name: str,
    cx: float,
    cy: float,
    size: float = 18.0,
    *,
    dark: bool = True,
    festive: Optional[bool] = None,
) -> None:
    """Draw a 12x12 pixel collection mark centered at (cx, cy)."""
    colors = collection_pixel_colors(name, dark=dark, festive=festive)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    step = size / 12.0
    for row_idx, row in enumerate(COLLECTION_ICON_PIXELS[name]):
        for col_idx, cell in enumerate(row):
            if cell != ".":
                painter.fillRect(
                    QRectF(
                        cx + (col_idx - 6) * step,
                        cy + (row_idx - 6) * step,
                        step,
                        step,
                    ),
                    colors[cell],
                )
    painter.restore()
