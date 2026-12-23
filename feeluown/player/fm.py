from typing import TYPE_CHECKING

import asyncio
import inspect
import logging

from feeluown.excs import ProviderIOError
from feeluown.player import PlaylistMode
from feeluown.player.fm_candidates import FMCandidateManager
from feeluown.player.radio_program import RadioProgram
from feeluown.i18n import t

if TYPE_CHECKING:
    from feeluown.app import App

logger = logging.getLogger(__name__)


class FM:
    """FM

    We can activate/deactivate playlist fm mode throught this FM manager.
    We also listen to playlist mode changed signal, when playlist exit
    fm mode, we will do some cleaning so that fm is completely deactivated.

    .. note::

        In fact, FM and playlist are a whole. Seperating them brings
        more clear API, which also cause some problems. For example,
        others can deactivate fm mode through playlist or FM, which
        maybe a bit confusing.
    """

    def __init__(self, app: "App"):
        """
        :type app: feeluown.app.App
        """
        self._app = app

        self._fetch_task = None
        self._fetch_songs_task_name = "fm-fetch-songs"
        self._fetch_songs_func = None  # fn(number_to_fetch)
        self._minimum_per_fetch = 3
        self.candidates = FMCandidateManager(app)
        self.program = RadioProgram(app)

        self._app.playlist.mode_changed.connect(self._on_playlist_mode_changed)

    def activate(self, fetch_songs_func, reset=True):
        """change playlist mode to fm

        :param fetch_songs_func: None for a finite program, otherwise
            `func(minimum, *args, **kwargs): -> list`
            or `async func(minimum, *args, **kwargs): -> list`
            please ensure that fetch_songs_func can receive keyword arguments,
            we may send some keyword args(such as timeout) in the future.
            If exception occured in fetch_songs_func, it should raise
            :class:`feeluown.excs.ProviderIOError`.
        :param reset: reset the playlist and play the next song

        .. versionadded:: 3.7.11
           The *reset* parameter.
        """
        if self.program.is_active:
            self.program.discard()
        if self.is_active:
            logger.warning("fm already actiavted")
            return
        self._fetch_songs_func = fetch_songs_func
        self._app.playlist.eof_reached.connect(self._on_playlist_eof_reached)
        self._app.playlist.mode = PlaylistMode.fm
        if reset is True:
            self._app.playlist.clear()
            self._app.playlist.next()
            self._app.player.resume()
        logger.info("fm mode actiavted")

    def deactivate(self):
        """deactivate fm mode"""
        self._app.playlist.mode = PlaylistMode.normal

    @property
    def is_active(self):
        """if fm mode is still active

        We can only activate fm mode by using `activate` method, but we can
        deactivate it through `deactivate` method or `playlist.mode.setter`.
        """
        return self._app.playlist.mode is PlaylistMode.fm

    def _on_playlist_eof_reached(self):
        if self._fetch_songs_func is None:
            self.program.on_eof()
            return
        if self._fetch_task is not None:
            return

        task_spec = self._app.task_mgr.get_or_create(self._fetch_songs_task_name)
        if inspect.iscoroutinefunction(self._fetch_songs_func):
            task = task_spec.bind_coro(self._fetch_songs_func(self._minimum_per_fetch))
        else:
            task = task_spec.bind_blocking_io(
                self._fetch_songs_func, self._minimum_per_fetch
            )
        self._fetch_task = task
        task.add_done_callback(self._on_songs_fetched)

    def _on_playlist_mode_changed(self, mode):
        if mode is PlaylistMode.fm:
            return
        self._on_playlist_fm_mode_exited()

    def _on_playlist_fm_mode_exited(self):
        """when playlist fm mode exited,"""
        self._app.playlist.eof_reached.disconnect(self._on_playlist_eof_reached)
        self._fetch_songs_func = None
        if self._fetch_task is not None:
            self._fetch_task.cancel()
            self._fetch_task = None
        logger.info("fm mode deactivated")

    def _feed_playlist(self, songs):
        for song in songs:
            self._app.playlist.fm_add(song)
        self._app.playlist.next()

    def _on_songs_fetched(self, future):
        # A completed executor job can still deliver its callback after a switch.
        if future is not self._fetch_task:
            return
        try:
            songs = future.result()
        except asyncio.CancelledError:
            return
        except ProviderIOError:
            logger.exception("fm-fetch-songs io error")
        else:
            if len(songs) < self._minimum_per_fetch:
                logger.info(t("track-radio-not-enough", locale="en-US"))
                self._app.show_msg(t("track-radio-not-enough"))
                self.deactivate()
            else:
                self._feed_playlist(songs)
        finally:
            # Feeding the queue can synchronously trigger another EOF.
            if future is self._fetch_task:
                self._fetch_task = None
