from typing import Optional

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import (
    QSlider, QAbstractSlider, QStyle, QStyleOptionSlider, QToolTip,
)

from feeluown.gui import festival
from feeluown.gui.widgets.festival import draw_spark
from feeluown.gui.widgets.labels import format_second
from feeluown.gui.helpers import IS_MACOS
from feeluown.player import State
from feeluown.i18n import t


class DraggingContext:
    def __init__(self):
        self.is_media_changed = False


class ProgressSlider(QSlider):
    def __init__(self, app, parent=None):
        super().__init__(parent)

        self._app = app
        self._dragging_ctx: Optional[DraggingContext] = None

        self.setToolTip(t("drag-to-seek-progress"))
        self.setRange(0, 0)  # User can't drag the slider control when range is empty.
        self.setOrientation(Qt.Orientation.Horizontal)

        self.sliderPressed.connect(self.on_pressed)
        self.sliderReleased.connect(self.on_released)
        self.actionTriggered.connect(self.on_action_triggered)

        self._app.player.duration_changed.connect(self.update_total, aioqueue=True)
        self._app.player_pos_per300ms.changed.connect(self.update_progress)
        self._app.player.media_changed.connect(self.on_media_changed)

        if IS_MACOS:
            self.setMinimumHeight(25)  # otherwise, the handler can't show properly

    def update_total(self, s):
        s = s or 0
        self.setRange(0, int(s))

    def update_progress(self, s):
        # Only update progress when it is not dragging.
        if not self.is_dragging:
            s = s or 0
            self.setValue(int(s))

    @property
    def is_dragging(self):
        return self._dragging_ctx is not None

    def on_pressed(self):
        self._dragging_ctx = DraggingContext()
        if self._app.player.state is State.playing:
            self._app.player.pause()

    def on_released(self):
        # Only set position if the player has a valid media and the media is changed.
        assert self._dragging_ctx is not None
        if not self._dragging_ctx.is_media_changed:
            self.maybe_update_player_position(self.value())
        self._dragging_ctx = None

        # Update progress after dragging.
        self.update_progress(self._app.player.position)

    def on_media_changed(self, media):
        if self._dragging_ctx is not None:
            self._dragging_ctx.is_media_changed = True

    def on_action_triggered(self, action):
        # SliderAction.SliderMove is handled seperately. Just ignore it.
        if action not in (
            QAbstractSlider.SliderAction.SliderNoAction,
            QAbstractSlider.SliderAction.SliderMove,
        ):
            slider_position = self.sliderPosition()
            self.maybe_update_player_position(slider_position)

    def maybe_update_player_position(self, position):
        if self._app.player.current_media:
            self._app.player.position = position
            # No matter if the player is paused/stopped before dragging,
            # we resume the player. Bilibili web player did the same.
            self._app.player.resume()


class MainProgressSlider(ProgressSlider):
    """Decorate only the main seek bar. Keep the native slider in charge of input."""

    _midnight: int | None = None

    def handle_center(self, value=None):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        if value is not None:
            option.sliderPosition = value
        style = self.style()
        assert style is not None
        return style.subControlRect(
            QStyle.ComplexControl.CC_Slider, option,
            QStyle.SubControl.SC_SliderHandle, self,
        ).center()

    def mark_midnight(self):
        player = self._app.player
        if player.state is State.playing and self.maximum() > 0:
            self._midnight = int(player.position)
            self.update()

    def clear_mark(self):
        self._midnight = None

    def on_media_changed(self, media):
        super().on_media_changed(media)
        self.clear_mark()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not festival.current or not self.maximum():
            return
        pos = self.handle_center(self._midnight)
        x, y = pos.x(), pos.y()
        if self._midnight is None:
            x += 10 if x + 15 < self.width() else -10
            y -= 5
        with QPainter(self) as painter:
            color = festival.color("spark", self.palette())
            snow = festival.current == festival.CHRISTMAS
            draw_spark(painter, x, y, 9, color, snow=snow)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and self._midnight is not None:
            if abs(event.pos().x() - self.handle_center(self._midnight).x()) <= 7:
                text = t("festival-midnight", time=format_second(self._midnight),
                         year=festival.new_year())
                QToolTip.showText(event.globalPos(), text, self)
                return True
        return super().event(event)
