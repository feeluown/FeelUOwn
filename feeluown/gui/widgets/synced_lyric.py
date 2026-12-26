from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import Optional

from PyQt6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QPolygonF,
    QTextLayout,
    QTextOption,
)
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from feeluown.gui.widgets.nowplaying import draw_playing_bars
from feeluown.i18n import t
from feeluown.player.lyric import Lyric

_NORMAL_BASE_PX = 21
_COMPACT_BASE_PX = 18
_ZOOM_STEP = 2
_ZOOM_MIN = -6
_ZOOM_MAX = 12


def format_timestamp_ms(ms: int) -> str:
    """Format milliseconds as ``MM:SS``, or ``H:MM:SS`` when >= 1 hour."""
    total_seconds = max(0, int(ms) // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _with_alpha(color: QColor, alpha: float) -> QColor:
    result = QColor(color)
    result.setAlphaF(max(0.0, min(1.0, alpha)))
    return result


@dataclass(frozen=True)
class _RowLayout:
    y: float
    height: float
    center_y: float
    first_line_center_y: float
    first_line_width: float
    segments: tuple[str, ...]
    line_height: float
    v_pad: float
    is_blank: bool


class SyncedLyricView(QWidget):
    """Palette-driven synced lyric reader with smooth follow and manual browsing."""

    seek_requested = pyqtSignal(float)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._lines: list[str] = []
        self._timestamps: list[int] = []
        self._rows: list[_RowLayout] = []
        self._row_bottoms: list[float] = []
        self._layout_width: int = -1

        self._current_index: Optional[int] = None
        self._selected_index: int = -1
        self._hover_index: int = -1
        self._hover_follow: bool = False
        self._browsing: bool = False
        self._compact: bool = False
        self._zoom_delta: int = 0
        self._accent: Optional[QColor] = None

        self._scroll_y: float = 0.0
        self._scroll_anim = QVariantAnimation(self)
        self._setup_ui()

    @property
    def compact(self) -> bool:
        return self._compact

    @property
    def font_pixel_size(self) -> int:
        base = _COMPACT_BASE_PX if self._compact else _NORMAL_BASE_PX
        return base + self._zoom_delta

    @property
    def is_browsing(self) -> bool:
        return self._browsing

    @property
    def current_index(self) -> Optional[int]:
        return self._current_index

    @property
    def selected_index(self) -> int:
        return self._selected_index

    @property
    def scroll_y(self) -> float:
        return self._scroll_y

    def set_lyric(self, lyric: Optional[Lyric]) -> None:
        """Load a :class:`Lyric` and reset browsing, selection, and scroll state."""
        self._scroll_anim.stop()
        self._lines = [line.strip() for line in lyric.lines] if lyric else []
        self._timestamps = lyric.timestamps if lyric else []
        self._current_index = lyric.current_index if lyric else None
        self._selected_index = -1
        self._hover_index = -1
        self._hover_follow = False
        self._browsing = False
        self.setToolTip("")
        self._update_cursor()
        self._rebuild_layout(preserve_scroll=False)
        self.update()

    def set_current_index(self, index: Optional[int], *, animated: bool = True) -> None:
        """Update the active lyric line without disturbing manual browsing."""
        if index == self._current_index:
            return
        self._current_index = index
        if not self._browsing and index is not None:
            self._scroll_to_row(index, animated=animated)
        self.update()

    def set_accent(self, color: QColor) -> None:
        self._accent = color
        self.update()

    def set_compact(self, compact: bool) -> None:
        """Switch between wide and compact reader proportions."""
        if compact == self._compact:
            return
        self._compact = compact
        self._rebuild_layout(preserve_scroll=True)
        self.update()

    def zoom_in(self) -> None:
        """Increase lyric font size by one step."""
        self._set_zoom_delta(self._zoom_delta + _ZOOM_STEP)

    def zoom_out(self) -> None:
        """Decrease lyric font size by one step."""
        self._set_zoom_delta(self._zoom_delta - _ZOOM_STEP)

    def reset_zoom(self) -> None:
        """Restore the default lyric font size."""
        self._set_zoom_delta(0)

    def follow_current(self, *, animated: bool = True) -> None:
        """Resume automatic following and smoothly scroll to the active line."""
        self._browsing = False
        self._hover_follow = False
        self._update_cursor()
        if self._current_index is not None:
            self._scroll_to_row(self._current_index, animated=animated)
        elif self._rows:
            self._scroll_to_row(0, animated=animated)
        self.update()

    def copy_selected(self) -> bool:
        """Copy the currently selected lyric line to the system clipboard."""
        if not 0 <= self._selected_index < len(self._lines):
            return False
        text = self._lines[self._selected_index]
        if not text:
            return False
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False
        clipboard.setText(text)
        return True

    def sizeHint(self) -> QSize:
        return QSize(420, 360)

    def _setup_ui(self) -> None:
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._scroll_anim.setDuration(260)
        self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim.valueChanged.connect(self._on_scroll_anim_value)

    def paintEvent(self, event) -> None:
        del event
        if not self._rows or self.width() <= 0 or self.height() <= 0:
            return

        w = float(self.width())
        h = float(self.height())
        ink = self.palette().color(QPalette.ColorRole.Text)
        accent = self._accent or ink
        bars_left, text_left, right_margin, pill_left, pill_right = (
            self._horizontal_metrics(w)
        )
        text_width = max(1.0, w - text_left - right_margin)
        right_edge = w - right_margin

        normal_font = self._lyric_font(QFont.Weight.Normal)
        bold_font = self._lyric_font(QFont.Weight.DemiBold)
        ts_font = self._timestamp_font()
        ts_fm = QFontMetricsF(ts_font)
        ts_gap = 14.0 if self._compact else 16.0

        footer_h = self._footer_height()
        list_bottom = h - footer_h if self._browsing else h
        focus_y = h * 0.5

        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
        )

        # Clip scrolling rows above the overlay footer zone to avoid overlap
        # while keeping row geometry invariant (no layout jumps).
        painter.save()
        painter.setClipRect(QRectF(0.0, 0.0, w, max(0.0, list_bottom)))
        content_top = self._scroll_y - focus_y
        start_idx = bisect_right(self._row_bottoms, content_top)

        for i in range(start_idx, len(self._rows)):
            row = self._rows[i]
            row_top = focus_y + (row.y - self._scroll_y)
            if row_top >= list_bottom:
                break
            row_bottom = row_top + row.height
            row_center = focus_y + (row.center_y - self._scroll_y)
            first_cy = focus_y + (row.first_line_center_y - self._scroll_y)
            last_cy = row_bottom - row.v_pad - row.line_height / 2.0
            dist_from_edge = min(last_cy, list_bottom - first_cy)
            edge_fade = max(
                0.0,
                min(
                    1.0,
                    (dist_from_edge - row.line_height * 0.25)
                    / max(1.0, row.line_height * 0.75),
                ),
            )
            if edge_fade <= 0.0:
                continue

            is_current = i == self._current_index
            is_selected = i == self._selected_index
            is_hovered = i == self._hover_index

            if (is_selected or is_hovered) and not row.is_blank:
                pill_alpha = (0.12 if is_hovered else 0.10) if is_selected else 0.057
                pill_inset = 2.0 if self._compact else 4.0
                pill_rect = QRectF(
                    pill_left,
                    row_top + pill_inset,
                    max(0.0, pill_right - pill_left),
                    max(0.0, row.height - 2.0 * pill_inset),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_with_alpha(ink, pill_alpha * edge_fade))
                painter.drawRoundedRect(pill_rect, 6.0, 6.0)

            if is_current:
                draw_playing_bars(
                    painter, bars_left, first_cy, _with_alpha(accent, edge_fade)
                )

            if not row.is_blank:
                if is_current:
                    painter.setFont(bold_font)
                    text_alpha = edge_fade
                else:
                    painter.setFont(normal_font)
                    norm_dist = min(1.0, abs(row_center - focus_y) / max(1.0, focus_y))
                    base_alpha = 0.24 + 0.52 * (1.0 - norm_dist**1.6)
                    if is_hovered or is_selected:
                        base_alpha = max(base_alpha, 0.85)
                    text_alpha = base_alpha * edge_fade
                painter.setPen(_with_alpha(ink, text_alpha))
                for seg_idx, segment in enumerate(row.segments):
                    seg_rect = QRectF(
                        text_left,
                        row_top + row.v_pad + seg_idx * row.line_height,
                        text_width,
                        row.line_height,
                    )
                    painter.drawText(
                        seg_rect,
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        segment,
                    )

                if is_hovered and i < len(self._timestamps):
                    ts_text = format_timestamp_ms(self._timestamps[i])
                    ts_width = ts_fm.horizontalAdvance(ts_text)
                    if row.first_line_width + ts_gap + ts_width <= text_width:
                        painter.setFont(ts_font)
                        painter.setPen(_with_alpha(ink, 0.48 * edge_fade))
                        ts_rect = QRectF(
                            right_edge - ts_width - 4.0,
                            first_cy - row.line_height / 2.0,
                            ts_width + 4.0,
                            row.line_height,
                        )
                        painter.drawText(
                            ts_rect,
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                            ts_text,
                        )

        painter.restore()

        if self._browsing:
            self._paint_footer(painter, w, h, ink, accent)

    def wheelEvent(self, event) -> None:
        if not self._rows:
            event.ignore()
            return
        pixel_delta = event.pixelDelta().y()
        angle_delta = event.angleDelta().y()
        if pixel_delta != 0:
            delta = float(pixel_delta)
        elif angle_delta != 0:
            delta = (angle_delta / 120.0) * self._wheel_step()
        else:
            event.ignore()
            return

        self._scroll_anim.stop()
        self._browsing = True
        self._scroll_y = self._clamp_scroll(self._scroll_y - delta)
        self._hover_index = -1
        self._hover_follow = False
        self.setToolTip("")
        self._update_cursor()
        self.update()
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        hover_follow = self._browsing and self._follow_button_rect().contains(pos)
        hover_index = -1 if hover_follow else self._hit_test_row(pos)

        if hover_follow != self._hover_follow or hover_index != self._hover_index:
            self._hover_follow = hover_follow
            self._hover_index = hover_index
            self.setToolTip(t("nowplaying-seek") if hover_index >= 0 else "")
            self._update_cursor()
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._browsing:
                if self._follow_button_rect().contains(pos) or (
                    self._show_live_line()
                    and pos.y() >= self.height() - self._footer_height()
                ):
                    self.follow_current(animated=True)
                    event.accept()
                    return
            row_idx = self._hit_test_row(pos)
            if row_idx != self._selected_index:
                self._selected_index = row_idx
                self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._browsing and pos.y() >= self.height() - self._footer_height():
                event.accept()
                return
            row_idx = self._hit_test_row(pos)
            if 0 <= row_idx < len(self._timestamps):
                target_ms = self._timestamps[row_idx]
                prev_current = self._current_index
                self._selected_index = -1
                self._hover_index = -1
                self._hover_follow = False
                self._browsing = False
                self.setToolTip("")
                self._update_cursor()
                self.seek_requested.emit(target_ms / 1000.0)
                if self._current_index == prev_current:
                    self._scroll_to_row(row_idx, animated=True)
                self.update()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selected()
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        row_idx = self._hit_test_row(QPointF(event.pos()))
        if row_idx < 0:
            event.ignore()
            return
        if row_idx != self._selected_index:
            self._selected_index = row_idx
            self.update()
        menu = QMenu(self)
        copy_label = QApplication.translate("QWidgetTextControl", "&Copy")
        action = menu.addAction(copy_label)
        assert action is not None
        action.setShortcut(QKeySequence.StandardKey.Copy)
        action.triggered.connect(self.copy_selected)
        menu.exec(event.globalPos())
        menu.deleteLater()
        event.accept()

    def leaveEvent(self, event) -> None:
        if self._hover_index != -1 or self._hover_follow:
            self._hover_index = -1
            self._hover_follow = False
            self.setToolTip("")
            self._update_cursor()
            self.update()
        super().leaveEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != self._layout_width:
            self._rebuild_layout(preserve_scroll=True)
        self.update()

    def hideEvent(self, event) -> None:
        # Complete any in-flight follow animation so scroll state stays exact
        # while hidden without burning frames offscreen.
        if self._scroll_anim.state() == QAbstractAnimation.State.Running:
            target = self._scroll_anim.endValue()
            self._scroll_anim.stop()
            if target is not None:
                self._scroll_y = self._clamp_scroll(float(target))
        super().hideEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        ev_type = event.type()
        if ev_type in (
            QEvent.Type.PaletteChange,
            QEvent.Type.ApplicationPaletteChange,
            QEvent.Type.StyleChange,
        ):
            self.update()
        elif ev_type in (QEvent.Type.FontChange, QEvent.Type.ApplicationFontChange):
            self._rebuild_layout(preserve_scroll=True)
            self.update()

    def _set_zoom_delta(self, delta: int) -> None:
        clamped = max(_ZOOM_MIN, min(_ZOOM_MAX, delta))
        if clamped == self._zoom_delta:
            return
        self._zoom_delta = clamped
        self._rebuild_layout(preserve_scroll=True)
        self.update()

    def _lyric_font(self, weight: QFont.Weight) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(self.font_pixel_size)
        font.setWeight(weight)
        return font

    def _timestamp_font(self) -> QFont:
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPixelSize(12 if self._compact else 13)
        return font

    def _follow_font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(13 if self._compact else 14)
        font.setWeight(QFont.Weight.Medium)
        return font

    def _horizontal_metrics(
        self, width: float
    ) -> tuple[float, float, float, float, float]:
        # Bars, text, right margin and hover bounds.
        if self._compact:
            return 22, 54, 22, 44, width - 12
        return 4, 40, 24, 29, width - 12

    def _footer_height(self) -> float:
        return min(48 if self._compact else 56, max(36, self.height() / 3))

    def _wheel_step(self) -> float:
        first = self._rows[0]
        return max(28, first.line_height + 2 * first.v_pad)

    def _clamp_scroll(self, value: float) -> float:
        if not self._rows:
            return 0.0
        lo = self._rows[0].center_y
        hi = self._rows[-1].center_y
        return max(lo, min(hi, value))

    def _capture_scroll_anchor(self) -> Optional[tuple[int, float]]:
        if not self._rows:
            return None
        idx = bisect_right(self._row_bottoms, self._scroll_y)
        idx = min(max(0, idx), len(self._rows) - 1)
        row = self._rows[idx]
        frac = (self._scroll_y - row.y) / max(1.0, row.height)
        return idx, max(0.0, min(1.0, frac))

    def _rebuild_layout(self, *, preserve_scroll: bool) -> None:
        anchor = self._capture_scroll_anchor() if preserve_scroll else None
        width = self.width()
        self._layout_width = width

        if not self._lines:
            self._rows = []
            self._row_bottoms = []
            self._scroll_anim.stop()
            self._scroll_y = 0.0
            return

        effective_width = float(width if width > 0 else self.sizeHint().width())
        _, text_left, right_margin, _, _ = self._horizontal_metrics(effective_width)
        text_width = max(1.0, effective_width - text_left - right_margin)

        # Lay out every row with the heavier DemiBold font so highlighting the
        # current line never changes line breaks or row heights.
        bold_font = self._lyric_font(QFont.Weight.DemiBold)
        fm = QFontMetricsF(bold_font)
        line_height = max(1.0, fm.height() * 1.1)
        base_px = _COMPACT_BASE_PX if self._compact else _NORMAL_BASE_PX
        base_pad = 5.5 if self._compact else 9.0
        v_pad = round(base_pad * (self.font_pixel_size / base_px), 1)
        blank_height = round(line_height * 0.55 + v_pad, 1)

        option = QTextOption(Qt.AlignmentFlag.AlignLeft)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

        rows: list[_RowLayout] = []
        bottoms: list[float] = []
        y = 0.0
        for text in self._lines:
            segments = (
                self._wrap_text(text, bold_font, option, text_width) if text else ()
            )
            height = 2 * v_pad + len(segments) * line_height if text else blank_height
            center = y + height / 2
            rows.append(
                _RowLayout(
                    y=y,
                    height=height,
                    center_y=center,
                    first_line_center_y=y + v_pad + line_height / 2 if text else center,
                    first_line_width=fm.horizontalAdvance(segments[0]) if text else 0,
                    segments=segments,
                    line_height=line_height,
                    v_pad=v_pad,
                    is_blank=not text,
                )
            )
            y += height
            bottoms.append(y)

        self._rows = rows
        self._row_bottoms = bottoms
        self._scroll_anim.stop()
        if self._browsing and anchor is not None:
            index, fraction = anchor
            row = rows[index]
            self._scroll_y = self._clamp_scroll(row.y + fraction * row.height)
        else:
            self._scroll_y = rows[self._current_index or 0].center_y

    @staticmethod
    def _wrap_text(
        text: str, font: QFont, option: QTextOption, max_width: float
    ) -> tuple[str, ...]:
        normalized = text.replace("\r\n", "\u2028").replace("\n", "\u2028")
        layout = QTextLayout(normalized, font)
        layout.setTextOption(option)
        # QTextLine offsets count UTF-16 code units, including surrogate pairs.
        encoded = normalized.encode("utf-16-le")
        segments: list[str] = []
        layout.beginLayout()
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max_width)
            start = line.textStart()
            length = line.textLength()
            segment = encoded[start * 2 : (start + length) * 2].decode("utf-16-le")
            segments.append(segment.rstrip())
        layout.endLayout()
        return tuple(segments) if segments else (text,)

    def _scroll_to_row(self, index: int, *, animated: bool) -> None:
        if not 0 <= index < len(self._rows):
            return
        target = self._clamp_scroll(self._rows[index].center_y)
        if not animated or not self.isVisible() or abs(target - self._scroll_y) < 0.5:
            self._scroll_anim.stop()
            self._scroll_y = target
            self.update()
            return
        if (
            self._scroll_anim.state() == QAbstractAnimation.State.Running
            and self._scroll_anim.endValue() is not None
            and abs(float(self._scroll_anim.endValue()) - target) < 0.5
        ):
            return
        self._scroll_anim.stop()
        self._scroll_anim.setStartValue(self._scroll_y)
        self._scroll_anim.setEndValue(target)
        self._scroll_anim.start()

    def _on_scroll_anim_value(self, value) -> None:
        self._scroll_y = float(value)
        self.update()

    def _show_live_line(self) -> bool:
        if not self._browsing or self._current_index is None:
            return False
        row = self._rows[self._current_index]
        top = self.height() / 2 + row.y - self._scroll_y
        bottom = self.height() - self._footer_height()
        return not row.is_blank and (top + row.height <= 14 or top >= bottom - 14)

    def _follow_arrow_direction(self) -> int:
        if self._current_index is None or not self._rows:
            return 0
        diff = self._rows[self._current_index].center_y - self._scroll_y
        if abs(diff) <= 2.0:
            return 0
        return 1 if diff > 0 else -1

    def _follow_button_rect(self) -> QRectF:
        w = float(self.width())
        h = float(self.height())
        _, _, right_margin, _, _ = self._horizontal_metrics(w)
        footer_h = self._footer_height()
        fy = h - footer_h / 2.0
        font = self._follow_font()
        fm = QFontMetricsF(font)
        label = t("nowplaying-follow")
        label_w = fm.horizontalAdvance(label)
        has_arrow = self._follow_arrow_direction() != 0
        arrow_space = 18.0 if has_arrow else 0.0
        pad_x = 8.0
        btn_w = arrow_space + label_w + 2.0 * pad_x
        btn_h = max(28.0, fm.height() + 10.0)
        btn_right = min(w - 8.0, w - right_margin + pad_x)
        btn_left = max(8.0, btn_right - btn_w)
        return QRectF(btn_left, fy - btn_h / 2.0, max(0.0, btn_right - btn_left), btn_h)

    def _paint_footer(
        self,
        painter: QPainter,
        w: float,
        h: float,
        ink: QColor,
        accent: QColor,
    ) -> None:
        bars_left, text_left, right_margin, _, _ = self._horizontal_metrics(w)
        footer_h = self._footer_height()
        divider_y = h - footer_h + 0.5
        fy = h - footer_h / 2.0
        right_edge = w - right_margin
        btn_rect = self._follow_button_rect()

        if self._show_live_line():
            assert self._current_index is not None
            divider_left = bars_left if self._compact else text_left
            painter.setPen(QPen(_with_alpha(ink, 0.12), 1.0))
            painter.drawLine(
                QPointF(divider_left, divider_y), QPointF(right_edge, divider_y)
            )
            draw_playing_bars(painter, divider_left, fy, accent)

            live_x = divider_left + 27
            live_w = btn_rect.left() - 12.0 - live_x
            if live_w > 16.0:
                live_font = QFont(self.font())
                live_font.setPixelSize(14 if self._compact else 15)
                live_font.setWeight(QFont.Weight.Medium)
                painter.setFont(live_font)
                painter.setPen(_with_alpha(ink, 0.88))
                elided = QFontMetricsF(live_font).elidedText(
                    self._lines[self._current_index],
                    Qt.TextElideMode.ElideRight,
                    live_w,
                )
                painter.drawText(
                    QRectF(live_x, fy - footer_h / 2.0, live_w, footer_h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided,
                )

        if self._hover_follow:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_with_alpha(ink, 0.06))
            painter.drawRoundedRect(btn_rect, 6.0, 6.0)

        arrow_dir = self._follow_arrow_direction()
        pad_x = 8.0
        if arrow_dir != 0:
            ax = btn_rect.left() + pad_x + 5.0
            sign = float(arrow_dir)
            arrow_pen = QPen(
                _with_alpha(ink, 0.92 if self._hover_follow else 0.75),
                1.4,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(arrow_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(ax, fy - 5.5 * sign), QPointF(ax, fy + 5.5 * sign))
            painter.drawPolyline(
                QPolygonF(
                    [
                        QPointF(ax - 3.8, fy + 1.8 * sign),
                        QPointF(ax, fy + 5.5 * sign),
                        QPointF(ax + 3.8, fy + 1.8 * sign),
                    ]
                )
            )

        painter.setFont(self._follow_font())
        painter.setPen(_with_alpha(ink, 0.95 if self._hover_follow else 0.80))
        label_rect = btn_rect.adjusted(pad_x, 0.0, -pad_x, 0.0)
        painter.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            t("nowplaying-follow"),
        )

    def _hit_test_row(self, pos: QPointF) -> int:
        if not self._rows or self.width() <= 0 or self.height() <= 0:
            return -1
        w = float(self.width())
        h = float(self.height())
        list_bottom = h - self._footer_height() if self._browsing else h
        if pos.y() < 0.0 or pos.y() >= list_bottom:
            return -1
        _, _, _, pill_left, pill_right = self._horizontal_metrics(w)
        if pos.x() < pill_left or pos.x() > pill_right:
            return -1

        content_y = self._scroll_y + (pos.y() - h * 0.5)
        if content_y < 0.0 or content_y >= self._row_bottoms[-1]:
            return -1
        idx = bisect_right(self._row_bottoms, content_y)
        if 0 <= idx < len(self._rows) and not self._rows[idx].is_blank:
            return idx
        return -1

    def _update_cursor(self) -> None:
        if self._hover_follow:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()
