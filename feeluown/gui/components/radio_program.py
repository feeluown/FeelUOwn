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
        fields = song["duration"].split(":")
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


class RadioProgramView(QWidget):
    """Show a finite program and its controls above the playback queue."""

    def __init__(self, program, parent=None):
        super().__init__(parent)
        self._program = program
        self._title = ElidedLineLabel()
        self._remaining = ElidedLineLabel()
        self._next = ElidedLineLabel()
        self._reason = ElidedLineLabel()
        self._stop = TextButton(t("radio-program-stop"))
        self._restore = TextButton(t("radio-program-restore"))
        self._stop.clicked.connect(program.stop)
        self._restore.clicked.connect(program.restore)
        self.setup_ui()
        self.hide()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 10)
        layout.setSpacing(4)
        for label in (self._title, self._remaining, self._next, self._reason):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            layout.addWidget(label)
        font = self._title.font()
        font.setBold(True)
        self._title.setFont(font)
        actions = QHBoxLayout()
        actions.addWidget(self._stop)
        actions.addWidget(self._restore)
        actions.addStretch()
        layout.addLayout(actions)

    def refresh(self, on_queue_tab):
        state = self._program.get_state()
        if not on_queue_tab or state["status"] not in ("active", "ended"):
            self.hide()
            return
        active = state["status"] == "active"
        upcoming = state["upcoming"]
        self._title.set_src_text(state["title"] or t("radio-program-title"))
        self._remaining.set_src_text(
            _remaining(upcoming) if active else t("radio-program-ended")
        )
        reason = state["intent"]
        if upcoming:
            song = upcoming[0]
            self._next.set_src_text(t("radio-program-next", title=song["title"],
                                      artist=song["artists_name"]))
            reason = song["reason"] or reason
        self._next.setVisible(bool(upcoming))
        self._reason.set_src_text(reason)
        self._reason.setVisible(bool(reason))
        self._stop.setVisible(active)
        self._restore.setVisible(state["can_restore"])
        self.show()
