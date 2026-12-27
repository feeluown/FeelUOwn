import argparse
import asyncio
import logging
import os
import signal
import socket
import sys
import time
import warnings

from feeluown.app import AppMode, create_app, create_config
from feeluown.plugin import plugins_mgr
from feeluown.utils.utils import is_port_inuse, win32_is_port_binded
from feeluown.fuoexec import fuoexec_load_rcfile, fuoexec_init
from feeluown.utils.dispatch import Signal  # noqa: E402

from .base import ensure_dirs, setup_config, setup_logger  # noqa: E402

logger = logging.getLogger(__name__)


def run_app(args: argparse.Namespace):
    args, config = before_start_app(args)

    loop_factory = None

    # Python 3.10 does not support specifying event loop factory in
    # asyncio.run. Use set_event_loop_policy instead, and the policy
    # is set in before_start_app.
    if sys.version_info.major == 3 and sys.version_info.minor <= 10:
        asyncio.run(start_app(args, config))
    else:
        if AppMode.gui in AppMode(config.MODE):
            from PyQt6.QtWidgets import QApplication
            from feeluown.utils.compat import PatchedQEventLoop

            _ = QApplication(['FeelUOwn'])
            loop_factory = PatchedQEventLoop

        with asyncio.Runner(loop_factory=loop_factory) as runner:
            runner.run(start_app(args, config))


def before_start_app(args):
    """
    Prepare things that app depends on and initialize things which don't depend on app.
    """
    bench = os.getenv('FUO_BENCH', '').strip().lower() in ('1', 'true', 'yes')
    t0 = time.perf_counter() if bench else 0

    def _mark(tag):
        if bench:
            logger.info(f'[bench] {tag}: {(time.perf_counter() - t0) * 1000:.1f}ms')

    config = create_config()
    _mark('create_config')

    # Light scan plugins, they may define some configurations.
    # --no-plugins / FEELUOWN_NO_PLUGINS=1 skips the scan for faster startup.
    # NOTE: do not mutate os.environ here; light_scan() already honors the
    # env var, and persisting it would leak across in-process calls (tests).
    no_plugins = getattr(args, 'no_plugins', False) or \
        os.getenv('FEELUOWN_NO_PLUGINS', '').strip().lower() in ('1', 'true', 'yes')
    if not no_plugins:
        plugins_mgr.light_scan()
    else:
        logger.info('Skip light scan plugins (--no-plugins).')
    _mark('light_scan')
    plugins_mgr.init_plugins_config(config)
    _mark('init_plugins_config')

    # Load rcfile.
    #
    # In an ideal world, users are capable to do anything in rcfile,
    # including monkeypatch, so we should load rcfile as early as possible
    fuoexec_load_rcfile(config)
    _mark('load_rcfile')

    # Initialize config.
    #
    # Extract config items from args and setup config object.
    # Arg has higher priority than config. If a parameter was set both in
    # args and config, the arg can override the value.
    setup_config(args, config)

    # Precheck.
    #
    # When precheck failed, show error hint and exit.
    precheck(args, config)

    # Prepare.
    #
    # Ensure requirements, raise SystemExit if failed.
    ensure_dirs()
    setup_logger(config)
    # Ignore all warnings since it will pollute the output.
    if AppMode.cli in AppMode(config.MODE):
        warnings.filterwarnings("ignore")

    # Run.
    #
    if AppMode.gui in AppMode(config.MODE):
        # Disable sandbox so that webpage can be loaded (in some cases)
        #   https://stackoverflow.com/a/74325318/4302892
        os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX', '1')
        if sys.platform == 'win32':
            # Enable auto scale by default so that it can work well with HiDPI display.
            os.environ.setdefault('QT_AUTO_SCREEN_SCALE_FACTOR', '1')
        elif sys.platform == 'darwin':
            # Use native event loop on macOS, so that some native service such as
            # nowplaying can work.
            os.environ.setdefault('QT_EVENT_DISPATCHER_CORE_FOUNDATION', '1')
        no_webengine = getattr(args, 'no_webengine', False) or \
            os.getenv('FEELUOWN_NO_WEBENGINE', '').strip().lower() \
            in ('1', 'true', 'yes')
        if no_webengine:
            logger.info('Skip QtWebEngineWidgets import (--no-webengine).')
            # Propagate CLI flag to env so GUI code (e.g. login dialog,
            # imported later) can reliably detect the disabled state via
            # FEELUOWN_NO_WEBENGINE instead of only checking import success.
            # Overwriting here is intentional: an explicit --no-webengine
            # means web views must stay disabled for this run.
            os.environ['FEELUOWN_NO_WEBENGINE'] = '1'
        else:
            try:
                # HELP: QtWebEngineWidgets must be imported before a
                #   QCoreApplication instance is created.
                import PyQt6.QtWebEngineWidgets  # type: ignore # noqa
            except ImportError:
                logger.info('import QtWebEngineWidgets failed')
        _mark('webengine_import')
        if sys.version_info.major == 3 and sys.version_info.minor <= 10:
            from feeluown.utils.compat import DefaultQEventLoopPolicy
            asyncio.set_event_loop_policy(DefaultQEventLoopPolicy())
    _mark('before_start_app_done')
    return args, config


async def start_app(args, config, sentinal=None):
    """
    The param sentinal is currently only used for unittest.
    """
    Signal.setup_aio_support()

    # create_app takes about 300ms.
    app = create_app(args, config)

    # Do fuoexec initialization before app initialization.
    fuoexec_init(app)

    # Initialize app with config.
    #
    # all objects can do initialization here. some objects may emit signal,
    # some objects may connect with others signals.
    app.initialize()

    app.initialized.emit(app)

    def sighanlder(signum, _):
        logger.info('Signal %d is received', signum)
        app.exit()

    # Handle signals.
    signal.signal(signal.SIGTERM, sighanlder)
    signal.signal(signal.SIGINT, sighanlder)

    if sentinal is None:
        sentinal: asyncio.Future = asyncio.Future()

    def shutdown(_):
        # Since about_to_shutdown signal may emit multiple times
        # (QApplication.aboutToQuit emits multiple times),
        # we should check if it is already done firstly.
        if not sentinal.done():
            sentinal.set_result(0)

    app.about_to_shutdown.connect(shutdown, weak=False)

    # GUI state must be load before running app, otherwise, it does not take effects.
    app.load_and_apply_state()
    logger.info("Load app last state...")

    # App can exit in several ways.
    #
    # GUI mode:
    # 1. QApplication.quit. QApplication.quit can be called under several circumstances
    #    1. User press CMD-Q on macOS.
    #    2. User clicks the tray icon exit button.
    # 2. SIGTERM is received.
    #
    # Daemon mode:
    # 1. Ctrl-C
    # 2. SIGTERM
    app.run()
    logger.info("App started")
    app.started.emit(app)

    await sentinal

    Signal.teardown_aio_support()


def _activate_existing_gui(port):
    """Allow one second for the entire local RPC v2 exchange."""
    deadline = time.monotonic() + 1

    def remaining():
        timeout = deadline - time.monotonic()
        if timeout <= 0:
            raise TimeoutError
        return timeout

    def expect(sock, frame):
        while frame:
            sock.settimeout(remaining())
            chunk = sock.recv(len(frame))
            if not chunk or not frame.startswith(chunk):
                return False
            frame = frame[len(chunk):]
        return True

    try:
        with socket.create_connection(('127.0.0.1', port), timeout=remaining()) as sock:
            if not expect(sock, b'OK rpc 2.0\r\n'):
                return False
            sock.settimeout(remaining())
            sock.sendall(b'activate\r\n')
            return expect(sock, b'ACK OK 9\r\nactivated\r\n')
    except OSError:
        return False


def precheck(args, config):
    # Check if there will be any errors that cause start failure.
    # If there is an error, err_msg will not be empty.
    err_msg = ''

    if AppMode.cli in AppMode(config.MODE):
        # If daemon is not started, some commands can be meaningless,
        # such as `status`, `toggle`, `next`, etc. However, some other
        # commands can still be usefule. For instance, when people
        # want to fetch a song's playable url or see the lyric of a song,
        # they may run `fuo show fuo://xxx/songs/12345`. When people
        # want to make an audition of some music, they run
        # `fuo play fuo://xxx/songs/12345`. Under these circumstances,
        # we should try to make feeluown work as they expected to.
        if args.cmd not in ('show', 'play', 'search'):
            err_msg = f"Run {args.cmd} failed, can't connect to fuo server."

    # Check if ports are in use.
    if AppMode.server in AppMode(config.MODE):
        if sys.platform == 'win32':
            host = '0.0.0.0' if config.ALLOW_LAN_CONNECT else '127.0.0.1'
            rpc_used = win32_is_port_binded(host, config.RPC_PORT)
            used = rpc_used or win32_is_port_binded(host, config.PUBSUB_PORT)
        else:
            # Maybe use the same checking method as windows on other platforms.
            rpc_used = is_port_inuse(config.RPC_PORT)
            used = rpc_used or is_port_inuse(config.PUBSUB_PORT)
        if rpc_used and AppMode.gui in AppMode(config.MODE):
            if _activate_existing_gui(config.RPC_PORT):
                sys.exit(0)
        if used:
            err_msg = (
                'App fails to start services because '
                f'either port {config.RPC_PORT} or {config.PUBSUB_PORT} '
                'was already in use. '
                'Please check if there was another FeelUOwn instance.'
            )

    if err_msg:
        if AppMode.gui in AppMode(config.MODE):
            from PyQt6.QtWidgets import QMessageBox, QApplication
            qapp = QApplication([])
            w = QMessageBox()
            w.setText(err_msg)
            # The type annotation for `finished` is wrong.
            w.finished.connect(lambda _: QApplication.quit())  # type: ignore
            w.show()
            qapp.exec()
        else:
            print(err_msg)
        sys.exit(1)
