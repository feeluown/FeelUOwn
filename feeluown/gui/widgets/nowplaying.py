"""Layout and painted controls for the Now Playing surface."""

from PyQt6.QtCore import Qt, QPointF, QRect, QRectF
from PyQt6.QtGui import QFont, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import QAbstractButton


def draw_playing_bars(painter, left, center_y, color):
    """Mark the live line in both the reader and the one-line preview."""
    for i, height in enumerate((6, 12, 16, 9, 5)):
        rect = QRectF(left + 4 * i, center_y - height / 2, 2.5, height)
        painter.fillRect(rect, color)


class NowPlayingLayout:
    """Measure the content area above the transport controls in logical pixels."""

    compact_width = 640
    short_height = 290
    min_width = 320
    min_height = 140

    def __init__(self, width, height, *, has_lyrics, reading, lyrics_tab, queue=False):
        self.queue = queue
        self.compact = width < self.compact_width
        self.short = height < self.short_height
        self.show_panel = not queue and (has_lyrics or not lyrics_tab) and (
            not self.compact or (reading and not self.short)
        )
        self.cover = QRect()
        self.panel = QRect()
        self.line = QRect()
        if self.compact:
            self._compact(width, height, has_lyrics)
        else:
            self._wide(width, height)

    def _wide(self, w, h):
        self.split = round(w * 0.515)
        self.panel = QRect(self.split - 40, 60, w - self.split + 18, h - 74)
        two_columns = self.show_panel or self.queue
        center = round(w * 0.243) if two_columns else w // 2
        if self.short:
            side = min(136, h - 80, self.split - 205)
            x = max(22, center - (side + 190) // 2)
            self.cover = QRect(x, (h - side) // 2 + 18, side, side)
            start = x + side + 16
            end = self.split - 46 if two_columns else min(w - 20, start + 188)
            self.title = QRect(start, h // 2 - 20, end - start, 28)
            self.subtitle = self.title.translated(0, 28)
            self.actions = self.title.translated(0, 55)
            return
        side = min(int(w * 0.36), h - 145, 530)
        self.cover = QRect(center - side // 2, max(57, (h - side - 50) // 2), side, side)
        x, y = self.cover.left(), self.cover.bottom() + 1
        self.title = QRect(x, y + 18, side, 31)
        self.actions = QRect(x, y + 49, side, 32)
        self.subtitle = self.actions.adjusted(0, 0, -110 if side >= 232 else -72, 0)

    def _compact(self, w, h, has_lyrics):
        if self.short or self.show_panel:
            side = 50 if self.show_panel else min(h - 60, 104)
            y = 55 if self.show_panel else (h - side + 38) // 2
            self.cover = QRect(22, y, side, side)
            x = self.cover.right() + 17
            mid = y + side // 2
            gap = 54 if self.show_panel else 16
            top = mid - (35 if self.short and has_lyrics else 25)
            self.title = QRect(x, top, w - x - gap, 24)
            self.subtitle = self.title.translated(0, 24)
            self.subtitle.setHeight(22)
            if self.show_panel:
                self.panel = QRect(0, 110, w, h - 110)
            elif has_lyrics:
                self.line = QRect(x, mid + 10, w - x - 16, 32)
            return
        side = min(h - (172 if has_lyrics else 140), w - 66, 300)
        y = (h - side - (64 if has_lyrics else 30)) // 2
        self.cover = QRect((w - side) // 2, y, side, side)
        self.title = QRect(20, y + side + 16, w - 40, 26)
        self.subtitle = self.title.translated(0, 26)
        self.subtitle.setHeight(24)
        if has_lyrics:
            self.line = QRect(16, h - 53, w - 32, 44)


class NowPlayingButton(QAbstractButton):
    """An eliding text button with optional hand-drawn icon or tab underline."""

    def __init__(self, parent, text="", *, icon="", tooltip=""):
        super().__init__(parent)
        self.symbol = icon
        self.accent = None
        self.centered = True
        self.setText(text)
        font = self.font()
        font.setPixelSize(16 if icon == "font" else 14)
        self.setFont(font)
        self.setToolTip(tooltip or text)
        self.setAccessibleName(tooltip or text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = self.palette().text().color()
        if self.underMouse() or self.hasFocus():
            shade = self.palette().text().color()
            shade.setAlphaF(0.07)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(shade)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(0, 1, 0, -1), 5, 5)
        if not self.isChecked():
            ink.setAlphaF(0.56 if self.symbol == "tab" else 0.77)
        painter.setPen(
            QPen(
                ink,
                1.5,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        middle = self.height() / 2
        if self.symbol == "line":
            self._draw_lyric(painter)
            return
        if self.text():
            font = self.font()
            font.setWeight(
                QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Medium
            )
            painter.setFont(font)
            margin = 3 if self.symbol == "tab" else 6
            box = self.rect().adjusted(margin, 0, -margin, 0)
            if self.symbol == "back":
                box.adjust(24, 0, 0, 0)
                edge = self.palette().text().color()
                edge.setAlphaF(0.18)
                painter.fillRect(QRectF(self.width() - 1, middle - 7, 1, 14), edge)
            elif self.symbol == "font":
                box.adjust(0, 0, -14, 0)
            label = painter.fontMetrics().elidedText(
                self.text(), Qt.TextElideMode.ElideRight, box.width()
            )
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
            if self.symbol == "tab" and self.isChecked():
                painter.drawLine(
                    8, self.height() - 2, self.width() - 8, self.height() - 2
                )

        painter.translate(self.width() / 2, middle)
        self._draw_symbol(painter, ink)

    def _draw_symbol(self, painter, ink):
        def stroke(*points):
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.symbol in ("back", "down", "font"):
            if self.symbol == "down":
                painter.translate(self.width() / 2 - 16, 0)
            if self.symbol == "back":
                painter.translate(15 - self.width() / 2, 0)
            if self.symbol == "font":
                painter.translate(16, 0)
                painter.scale(0.65, 0.65)
            stroke((-6, -3), (0, 3), (6, -3))
        elif self.symbol == "more":
            painter.setBrush(ink)
            painter.setPen(Qt.PenStyle.NoPen)
            for x in (-6, 0, 6):
                painter.drawEllipse(QPointF(x, 0), 1.6, 1.6)
        elif self.symbol == "compact":
            stroke((9, 2), (9, -6), (-9, -6), (-9, 6), (-1, 6))
            painter.fillRect(QRect(1, 0, 10, 7), ink)
        elif self.symbol == "expand":
            for _ in range(2):
                stroke((1, -1), (7, -7))
                stroke((1, -7), (7, -7), (7, -1))
                painter.rotate(180)
        elif self.symbol == "pin":
            if not self.isChecked():
                painter.rotate(34)
            else:
                painter.setBrush(ink)
            stroke((-4, -7), (4, -7))
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(-3, -7),
                        QPointF(-3, -1),
                        QPointF(-5, 2),
                        QPointF(5, 2),
                        QPointF(3, -1),
                        QPointF(3, -7),
                    ]
                )
            )
            stroke((0, 2), (0, 8))
        else:
            self._draw_queue_symbol(painter, ink, stroke)

    def _draw_queue_symbol(self, painter, ink, stroke):
        if self.symbol == "locate":
            painter.drawEllipse(QPointF(), 6, 6)
            painter.setBrush(ink)
            painter.drawEllipse(QPointF(), 1.5, 1.5)
            for _ in range(4):
                painter.drawLine(6, 0, 9, 0)
                painter.rotate(90)
        elif self.symbol in ("loop", "one_loop"):
            for _ in range(2):
                stroke((-8, -1), (-8, -3), (-6, -5), (6, -5))
                stroke((4, -8), (7, -5), (4, -2))
                painter.rotate(180)
            if self.symbol == "one_loop":
                stroke((-1.5, -1), (0, -2), (0, 2))
        elif self.symbol == "sequential":
            stroke((-8, -5), (4, -5))
            stroke((-8, 0), (0, 0))
            stroke((-8, 5), (8, 5))
            stroke((5, 2), (8, 5), (5, 8))
        elif self.symbol == "random":
            stroke((-8, -5), (-5, -5), (4, 5), (8, 5))
            stroke((-8, 5), (-5, 5), (-3, 3))
            stroke((2, -3), (4, -5), (8, -5))
            for y in (-5, 5):
                stroke((5, y - 2.5), (8, y), (5, y + 2.5))

    def _draw_lyric(self, painter):
        font = self.font()
        font.setPixelSize(16)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        fm = painter.fontMetrics()
        label = fm.elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width() - 32
        )
        left = (
            (self.width() - fm.horizontalAdvance(label) - 28) // 2
            if self.centered
            else 0
        )
        draw_playing_bars(painter, left, self.height() / 2, self.accent)
        painter.setPen(self.palette().text().color())
        painter.drawText(
            self.rect().adjusted(left + 28, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )
