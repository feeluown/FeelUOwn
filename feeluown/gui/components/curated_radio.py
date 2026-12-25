from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from feeluown.gui.widgets.labels import ElidedLineLabel
from feeluown.gui.widgets.textbtn import TextButton
from feeluown.i18n import t


def _remaining(upcoming):
    if not upcoming:
        return t("radio-program-last")
    parts = [t("radio-program-remaining", count=len(upcoming))]
    seconds = 0
    for song in upcoming:
        # Brief songs may have only a display duration, e.g. 03:45.
        fields = song.duration_ms.split(":")
        if len(fields) not in (2, 3) or not all(f.isdecimal() for f in fields):
            break
        duration = 0
        for field in fields:
            duration = duration * 60 + int(field)
        if not duration:
            break
        seconds += duration
    else:
        parts.append(t("radio-program-minutes", minutes=max(1, round(seconds / 60))))
    parts.append(t("radio-program-finite"))
    return " · ".join(parts)


class CuratedRadioView(QWidget):
    """Show a finite program and its controls above the playback queue."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self._fm = app.fm
        self._title = ElidedLineLabel()
        self._remaining = ElidedLineLabel()
        self._next = ElidedLineLabel()
        self._reason = ElidedLineLabel()
        self._stop = TextButton(t("radio-program-stop"))
        self._stop.clicked.connect(self._fm.stop_curated)
        self._desktop = TextButton(t("radio-card-title"))
        self._desktop.setCheckable(True)
        self._desktop.clicked.connect(app.ui.radio_card.setVisible)
        app.ui.radio_card.visibility_changed.connect(self._desktop.setChecked)
        self.setup_ui()
        self.hide()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 4, 16, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.addWidget(self._title, 1)
        header.addWidget(self._desktop)
        header.addWidget(self._stop)
        layout.addLayout(header)
        for label in (self._title, self._remaining, self._next, self._reason):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        for label in (self._remaining, self._next, self._reason):
            layout.addWidget(label)
        font = self._title.font()
        font.setBold(True)
        self._title.setFont(font)

    def refresh(self, on_queue_tab, *, compact=False):
        radio = self._fm.curated_radio
        if not on_queue_tab or radio is None:
            self.hide()
            return
        upcoming = self._fm.candidates.list_candidates()
        title = radio.title or t("radio-program-title")
        if compact and not radio.active:
            title = t("radio-program-ended")
        self._title.set_src_text(title)
        self._remaining.setVisible(not compact)
        self._remaining.set_src_text(
            _remaining(upcoming) if radio.active else t("radio-program-ended")
        )
        reason = radio.intent
        if upcoming:
            song = upcoming[0]
            self._next.set_src_text(
                t("radio-program-next", title=song.title, artist=song.artists_name)
            )
            reason = radio.reason_for(song) or reason
        self._next.setVisible(not compact and bool(upcoming))
        self._reason.set_src_text(reason)
        self._reason.setVisible(not compact and bool(reason))
        self._desktop.setVisible(radio.active)
        self._stop.setVisible(radio.active)
        self.show()
