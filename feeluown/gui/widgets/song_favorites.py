"""A non-modal pair of favorite buttons attached to a playback control."""

from PyQt6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel, QPushButton

from feeluown.gui.widgets.selfpaint_btn import HeartButton
from feeluown.i18n import t


class _ProviderHeart(HeartButton):
    def __init__(self, parent):
        super().__init__(parent)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._advance)

    def _advance(self):
        self._angle = (self._angle - 20) % 360
        self.update()

    def set_busy(self, busy):
        self.setDisabled(busy)
        if busy:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def paintEvent(self, event):
        if not self._timer.isActive():
            super().paintEvent(event)
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.translate(self.width() / 2, self.height() / 2)
            painter.setPen(QPen(self.palette().windowText().color(), 1.5))
            painter.drawArc(QRectF(-6, -6, 12, 12), self._angle * 16, 260 * 16)


class SongFavoritesPopup(QFrame):
    """Stay inside the player window so hovering never steals focus."""

    opened = pyqtSignal()

    def __init__(self, anchor, provider_name):
        super().__init__(anchor.window())
        self.hide()
        self._anchor = anchor
        self._open_timer = QTimer(self)
        self._open_timer.setSingleShot(True)
        self._open_timer.setInterval(400)
        self._open_timer.timeout.connect(self._open)
        self._close_timer = QTimer(self)
        self._close_timer.setSingleShot(True)
        self._close_timer.setInterval(220)
        self._close_timer.timeout.connect(self.dismiss)
        anchor.installEventFilter(self)
        self.setup_ui(provider_name)

    def setup_ui(self, provider_name):
        self.setObjectName("song_favorites")
        self.setStyleSheet(
            "QFrame#song_favorites { background: palette(window);"
            " border: 1px solid palette(mid); border-radius: 8px; }"
        )
        self.local = HeartButton(self)
        self.remote = _ProviderHeart(self)
        self.login_hint = QLabel(t("song-favorites-login"), self)
        self.login_hint.hide()
        self.retry = QPushButton(t("song-favorites-retry"), self)
        self.retry.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry.setFixedHeight(30)
        self.retry.setStyleSheet(
            "QPushButton { border: none; padding: 0 6px; }"
            "QPushButton:enabled:hover { text-decoration: underline; }"
        )
        self.retry.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        self.retry.hide()
        layout = QGridLayout(self)
        layout.setContentsMargins(14, 6, 8, 6)
        layout.setSpacing(2)
        layout.setColumnStretch(0, 1)
        for row, (name, button) in enumerate((
            (t("song-favorites-local"), self.local),
            (provider_name, self.remote),
        )):
            button.setCheckable(True)
            button.setFixedSize(30, 30)
            button.setAccessibleName(name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            label = QLabel(name, self)
            label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(label, row, 0)
            layout.addWidget(button, row, 1, Qt.AlignmentFlag.AlignRight)
        layout.setRowMinimumHeight(1, 30)
        layout.addWidget(self.login_hint, 1, 1, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.retry, 1, 1, Qt.AlignmentFlag.AlignRight)
        self.setMinimumWidth(184)

    def _show_action(self, action):
        for widget in (self.remote, self.retry, self.login_hint):
            widget.setVisible(widget is action)

    def show_login_hint(self):
        self.remote.set_busy(False)
        self._show_action(self.login_hint)

    def show_retry(self):
        self.remote.set_busy(False)
        self._show_action(self.retry)

    def show_heart(self, checked):
        self.remote.setChecked(checked)
        self.remote.set_busy(False)
        self._show_action(self.remote)

    def show_loading(self):
        self.remote.set_busy(True)
        self._show_action(self.remote)

    def _open(self):
        self.opened.emit()
        self.adjustSize()
        parent = self._anchor.window()
        pos = self._anchor.mapTo(parent, QPoint(0, 0))
        x = pos.x() + (self._anchor.width() - self.width()) // 2
        y = pos.y() - self.height() - 4
        if y < 0:
            y = pos.y() + self._anchor.height() + 4
        if y + self.height() > parent.height():
            # The floating toolbar only has room beside the heart.
            x = pos.x() - self.width() - 4
            if x < 0:
                x = pos.x() + self._anchor.width() + 4
            y = (parent.height() - self.height()) // 2
        self.move(max(0, min(x, parent.width() - self.width())), y)
        self.show()
        self.raise_()

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.Enter:
            self._close_timer.stop()
            if not self.isVisible():
                self._open_timer.start()
        elif kind == QEvent.Type.Leave:
            self._open_timer.stop()
            self._close_timer.start()
        elif kind in (QEvent.Type.Hide, QEvent.Type.Move):
            self.dismiss()
        elif kind == QEvent.Type.ToolTip:
            return True
        return False

    def enterEvent(self, event):
        self._close_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._close_timer.start()
        super().leaveEvent(event)

    def dismiss(self):
        self._open_timer.stop()
        self._close_timer.stop()
        self.remote.set_busy(False)
        self.hide()
