import socket
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from feeluown.app import AppMode
from feeluown.entry_points import run_app
from feeluown.server.dslv2 import parse
from feeluown.server.handlers import handle_request


class TestActivationStartup(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(
            MODE=AppMode.server | AppMode.gui, ALLOW_LAN_CONNECT=False,
            RPC_PORT=34567, PUBSUB_PORT=34568,
        )
        self.widgets = MagicMock()
        self.connect = MagicMock()
        self.sock = self.connect.return_value.__enter__.return_value
        self.busy = MagicMock(return_value=True)
        for mock in (
            patch.dict(sys.modules, {'PyQt6.QtWidgets': self.widgets}),
            patch.object(socket, 'create_connection', self.connect),
            patch.object(run_app, 'is_port_inuse', self.busy),
            patch.object(run_app, 'win32_is_port_binded', self.busy),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def check_exit(self, code):
        with self.assertRaises(SystemExit) as exc:
            run_app.precheck(None, self.config)
        self.assertEqual(exc.exception.code, code)

    def test_second_launch(self):
        self.sock.recv.side_effect = [
            b'OK rpc ', b'2.0\r\n', b'ACK OK 9\r\n', b'activated\r\n',
        ]
        self.check_exit(0)
        self.assertEqual(self.connect.call_args.args, (('127.0.0.1', 34567),))
        self.sock.sendall.assert_called_once_with(b'activate\r\n')
        self.widgets.QMessageBox.assert_not_called()

    def test_unrelated_listener(self):
        self.sock.recv.return_value = b'HTTP'
        self.check_exit(1)
        self.sock.sendall.assert_not_called()
        self.widgets.QMessageBox().show.assert_called_once_with()

    def test_failed_activation(self):
        for reply in (TimeoutError(), b'ACK Oops 0\r\n', b'ACK OK 0\r\n',
                      b'ACK OK 9\r\nwrongbody\r\n', b''):
            with self.subTest(reply=reply):
                self.sock.recv.side_effect = [b'OK rpc 2.0\r\n', reply]
                self.check_exit(1)
                self.widgets.QMessageBox().show.assert_called_once_with()
                self.widgets.reset_mock()

    def test_slow_greeting_uses_one_deadline(self):
        self.sock.recv.return_value = b'OK'
        with patch.object(run_app, 'time') as clock:
            clock.monotonic.side_effect = [0, 0, 0.6, 1.1]
            self.check_exit(1)
        self.sock.recv.assert_called_once()
        self.sock.sendall.assert_not_called()

    def test_pubsub_only_conflict(self):
        self.busy.side_effect = [False, True]
        self.check_exit(1)
        self.connect.assert_not_called()

    def test_daemon_launch(self):
        self.config.MODE = AppMode.server
        with patch('builtins.print') as output:
            self.check_exit(1)
        output.assert_called_once()
        self.connect.assert_not_called()


class TestActivationHandler(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = MagicMock(has_gui=True)
        self.session = MagicMock()
        self.session.options.rpc_version = '2.0'
        self.peer = self.session.writer.get_extra_info
        self.peer.return_value = ('127.0.0.1', 12345)

    async def test_restore_minimized_window(self):
        from PyQt6.QtCore import Qt

        state = Qt.WindowState
        for previous in (
            state.WindowNoState, state.WindowMaximized, state.WindowFullScreen,
        ):
            with self.subTest(previous=previous):
                self.app.reset_mock()
                self.app.windowState.return_value = previous | state.WindowMinimized
                response = await handle_request(
                    parse('activate'), self.app, self.session
                )
                self.assertEqual((response.code, response.text), ('OK', 'activated'))
                self.app.assert_has_calls([
                    call.setWindowState(previous), call.show(),
                    call.raise_(), call.activateWindow(),
                ])

    async def test_show_hidden_window(self):
        from PyQt6.QtCore import Qt

        self.app.windowState.return_value = Qt.WindowState.WindowNoState
        response = await handle_request(parse('activate'), self.app, self.session)
        self.assertEqual((response.code, response.text), ('OK', 'activated'))
        self.app.setWindowState.assert_not_called()
        self.app.assert_has_calls([call.show(), call.raise_(), call.activateWindow()])

    async def test_no_gui_or_remote_peer(self):
        for gui, host in [(False, '127.0.0.1'), (True, '192.0.2.1')]:
            with self.subTest(gui=gui, host=host):
                self.app.has_gui = gui
                self.peer.return_value = (host, 12345)
                response = await handle_request(
                    parse('activate'), self.app, self.session
                )
                self.assertEqual(response.code, 'Oops')
                self.app.activateWindow.assert_not_called()
