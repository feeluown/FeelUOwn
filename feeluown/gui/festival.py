"""One local calendar for the main window and its custom-painted widgets."""

from datetime import date
import os

from PyQt6.QtCore import QEvent, Qt, QTime, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QWidget

from feeluown.gui.helpers import get_qapp


CHRISTMAS = "christmas"
NEW_YEAR = "new-year"
_DAYS = {(12, 25): CHRISTMAS, (1, 1): NEW_YEAR}
# As with the application palette, all painters see the same selection.
current: str | None = None


def for_date(today: date) -> str | None:
    return _DAYS.get((today.month, today.day))


def new_year() -> str:
    """Preview the upcoming year when running outside Jan 1."""
    today = date.today()
    return str(today.year if for_date(today) == NEW_YEAR else today.year + 1)


class FestivalTimer(QTimer):
    changed = pyqtSignal()
    midnight = pyqtSignal()
    celebrate = pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setSingleShot(True)
        self.setTimerType(Qt.TimerType.PreciseTimer)
        self.enabled = True
        self.last_shown = None
        self._pending = current is not None
        if parent is not None:
            parent.installEventFilter(self)
        legacy = {"1": NEW_YEAR, "0": "off"}.get(os.getenv("FEELUOWN_NEW_YEAR", ""))
        self.preview = os.getenv("FEELUOWN_FESTIVAL") or legacy
        self.timeout.connect(self._tick)
        get_qapp().applicationStateChanged.connect(self.sync)
        self.sync()

    def set_enabled(self, enabled: bool):
        self.enabled = enabled
        self.sync()

    def eventFilter(self, obj, event):
        if self._pending and event.type() in (
            QEvent.Type.WindowActivate, QEvent.Type.Show, QEvent.Type.WindowStateChange
        ):
            QTimer.singleShot(0, self._try_celebrate)
        return False

    def _try_celebrate(self):
        window = self.parent()
        if not self._pending or not isinstance(window, QWidget):
            return
        if not window.isVisible() or window.isMinimized() or not window.isActiveWindow():
            return
        self._pending = False
        if self.preview is None:
            today = date.today().isoformat()
            if self.last_shown == today:
                return
            self.last_shown = today
        self.celebrate.emit(current)

    def _tick(self):
        previous = current
        self.sync()
        # Only a live rollover can mark a song, never opening the app or previewing.
        if (
            current == NEW_YEAR and previous != current
            and QTime.currentTime().msecsSinceStartOfDay() < 1500
        ):
            self.midnight.emit()

    @pyqtSlot()
    def sync(self):
        global current
        selected = None
        if self.enabled and self.preview is None:
            # Align with local minute boundaries and recover after sleep.
            elapsed = QTime.currentTime().msecsSinceStartOfDay() % 60_000
            self.start(60_000 - elapsed)
            selected = for_date(date.today())
        else:
            self.stop()
            if self.enabled and self.preview in _DAYS.values():
                selected = self.preview

        if selected != current:
            current = selected
            self._pending = bool(current)
            self.changed.emit()
            if self._pending:
                QTimer.singleShot(0, self._try_celebrate)


# Light and dark variants. Only the center button is colored at rest.
_COLORS = {
    NEW_YEAR: {
        "previous": ("#8059b4", "#b79bf9"),
        "play": ("#cd4b2c", "#ff9073"),
        "next": ("#b87400", "#f3be6a"),
    },
    CHRISTMAS: {
        "previous": ("#11734f", "#86dfb6"),
        "play": ("#915716", "#ffedbf"),
        "next": ("#b23147", "#ff929e"),
    },
}


def color(role: str, palette: QPalette, day: str | None = None) -> QColor:
    day = day or current
    assert day is not None
    if role == "accent":
        role = "previous" if day == CHRISTMAS else "play"
    elif role == "spark":
        role = "previous" if day == CHRISTMAS else "next"
    light, dark = _COLORS[day][role]
    return QColor(dark if palette.window().color().lightness() <= 150 else light)
