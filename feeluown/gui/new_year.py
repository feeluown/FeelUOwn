"""Shared New Year's Day styling for the sidebar and main player."""

from datetime import date
import os

from PyQt6.QtCore import Qt, QTime, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QPalette

from feeluown.gui.helpers import get_qapp


# The startup override and live preview are local to this process.
preview: bool | None = {"1": True, "0": False}.get(os.getenv("FEELUOWN_NEW_YEAR", ""))


def is_new_years_day(today: date | None = None) -> bool:
    if today is None:
        if preview is not None:
            return preview
        today = date.today()
    return today.month == 1 and today.day == 1


class NewYearTimer(QTimer):
    """Notify the main UI when the New Year's Day styling changes."""

    changed = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setSingleShot(True)
        self.setTimerType(Qt.TimerType.PreciseTimer)
        self.timeout.connect(self.sync)
        get_qapp().applicationStateChanged.connect(self.sync)
        self._festive = is_new_years_day()
        self.sync()

    @pyqtSlot()
    def sync(self):
        if preview is None:
            # Align checks to local minute boundaries to catch midnight and
            # recover from sleep even if the application stays active.
            elapsed = QTime.currentTime().msecsSinceStartOfDay() % 60_000
            self.start(60_000 - elapsed)
        else:
            self.stop()

        festive = is_new_years_day()
        if festive != self._festive:
            self._festive = festive
            self.changed.emit()


_SUNRISE = {
    # Light and dark variants of the same three hues.
    "previous": ("#8059b4", "#b79bf9"),
    "play": ("#cd4b2c", "#ff9073"),
    "next": ("#b87400", "#f3be6a"),
}


def sunrise_color(role: str, palette: QPalette, hovered: bool) -> QColor | None:
    """Reveal the two outer colors when the pointer enters the transport group."""
    if not is_new_years_day() or (role != "play" and not hovered):
        return None
    light, dark = _SUNRISE[role]
    return QColor(dark if palette.window().color().lightness() <= 150 else light)
