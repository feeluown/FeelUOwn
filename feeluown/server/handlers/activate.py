from typing import TYPE_CHECKING, cast

from .base import AbstractHandler
from .excs import HandlerException

if TYPE_CHECKING:
    from feeluown.app.mixed_app import MixedApp


class ActivateHandler(AbstractHandler):
    cmds = 'activate'

    def handle(self, cmd):
        if self.session is None:
            raise HandlerException('Local RPC session required')
        peer = self.session.writer.get_extra_info('peername')
        if not peer or peer[0] != '127.0.0.1':
            raise HandlerException('Local RPC session required')

        if not self._app.has_gui:
            raise HandlerException('No GUI to activate')

        from PyQt6.QtCore import Qt

        app = cast('MixedApp', self._app)
        state = app.windowState()
        if state & Qt.WindowState.WindowMinimized:
            app.setWindowState(state & ~Qt.WindowState.WindowMinimized)
        app.show()
        app.raise_()
        app.activateWindow()
        return 'activated'
