from typing import cast

from PyQt6.QtCore import Qt, QObject, QCoreApplication, QEvent
from PyQt6.QtGui import QKeySequence as KS, QMouseEvent, QShortcut


class HotkeyManager(QObject):
    """Centralized management of shortcuts for various components."""

    def __init__(self, app):
        super().__init__(app)
        self._app = app

    def initialize(self):
        app = self._app
        ui = self._app.ui

        # magicbox
        QShortcut(KS("Ctrl+F"), app).activated.connect(self._show_search)

        # player
        QShortcut(KS(Qt.Key.Key_Space), app).activated.connect(app.player.toggle)

        def p_shortcut_connect(k, cb):  # an alias to simplify code
            sc = QShortcut(KS(k), ui.pc_panel)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(cb)

        p_shortcut_connect(Qt.Key.Key_Right, self._player_forward_a_little)
        p_shortcut_connect(Qt.Key.Key_Left, self._player_backward_a_little)
        p_shortcut_connect(Qt.Key.Key_Up, self._player_volume_up_a_little)
        p_shortcut_connect(Qt.Key.Key_Down, self._player_volume_down_a_little)

        # browser
        QShortcut(KS.StandardKey.Back, app).activated.connect(app.browser.back)
        QShortcut(KS.StandardKey.Forward, app).activated.connect(app.browser.forward)

        # install event filter on app
        q_app = cast(QCoreApplication, QCoreApplication.instance())
        q_app.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress:
            # The event can be QContextMenuEvent.
            if not isinstance(event, QMouseEvent):
                return False
            button = event.button()
            if button == Qt.MouseButton.BackButton:
                self._app.browser.back()
                return True
            elif button == Qt.MouseButton.ForwardButton:
                self._app.browser.forward()
                return True
        return False

    def _show_search(self):
        self._app.ui.nowplaying_overlay.dismiss()
        self._app.ui.toolbar.show_and_focus_magicbox()

    def _player_forward_a_little(self):
        old_position = self._app.player.position
        duration = self._app.player.duration
        if None not in (old_position, duration):
            self._app.player.position = min(duration - 1, old_position + 5)

    def _player_backward_a_little(self):
        old_position = self._app.player.position
        if old_position is not None:
            self._app.player.position = max(0, old_position - 5)

    def _player_volume_up_a_little(self):
        self._app.player.volume = min(100, self._app.player.volume + 10)

    def _player_volume_down_a_little(self):
        self._app.player.volume = max(0, self._app.player.volume - 10)
