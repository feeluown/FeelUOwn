from typing import TYPE_CHECKING, Callable

import asyncio
import inspect
import logging

from feeluown.excs import ProviderIOError
from feeluown.player import PlaylistMode
from feeluown.player.fm_candidates import FMCandidateManager
from feeluown.i18n import t

if TYPE_CHECKING:
    from feeluown.app import App

logger = logging.getLogger(__name__)


class FM:
    """Manage FM mode and what happens when the playlist runs out of songs.

    A continuous station supplies a function to fetch more songs. A finite
    station supplies its own end-of-queue handler. The playlist owns the
    queue in both cases. Leaving FM mode disconnects the handler and cancels
    outstanding fetches, even if the playlist changed mode directly.
    """

    def __init__(self, app: "App"):
        """
        :type app: feeluown.app.App
        """
        self._app = app

        self._fetch_task = None
        self._fetch_songs_task_name = "fm-fetch-songs"
        self._fetch_songs_func = None  # fn(number_to_fetch)
        self._on_finite_eof: Callable[[], None] | None = None
        self._minimum_per_fetch = 3
        self.candidates = FMCandidateManager(app)

        self._app.playlist.mode_changed.connect(self._on_playlist_mode_changed)

    def activate(self, fetch_songs_func, reset=True):
        """Start a continuous station that fetches songs on demand.

        :param fetch_songs_func: `func(minimum, *args, **kwargs): -> list`
            or `async func(minimum, *args, **kwargs): -> list`
            please ensure that fetch_songs_func can receive keyword arguments,
            we may send some keyword args(such as timeout) in the future.
            If exception occured in fetch_songs_func, it should raise
            :class:`feeluown.excs.ProviderIOError`.
        :param reset: reset the playlist and play the next song

        .. versionadded:: 3.7.11
           The *reset* parameter.
        """
        if self._on_finite_eof is not None:
            self.deactivate()
        if self.is_active:
            logger.warning("FM already activated")
            return
        self._fetch_songs_func = fetch_songs_func
        self._app.playlist.eof_reached.connect(self._fetch_more_songs)
        self._app.playlist.mode = PlaylistMode.fm
        if reset is True:
            self._app.playlist.clear()
            self._app.playlist.next()
            self._app.player.resume()
        logger.info("FM mode activated")

    def activate_finite(self, *, on_eof: Callable[[], None]):
        """Keep the current song and let the caller supply the upcoming tracks.

        Call on_eof when the last track ends. The caller decides how to
        finish the session and when to deactivate FM.
        """
        if self.is_active:
            self.deactivate()
        self._on_finite_eof = on_eof
        self._app.playlist.eof_reached.connect(on_eof)
        self._app.playlist.mode = PlaylistMode.fm

    def deactivate(self):
        """Leave FM mode, dropping any unplayed part of a finite station."""
        pl = self._app.playlist
        if self._on_finite_eof is not None and pl.list_fm_candidates():
            pl.replace_fm_candidates([])
        pl.mode = PlaylistMode.normal

    @property
    def is_active(self):
        """Whether the playlist is in FM mode, regardless of the station."""
        return self._app.playlist.mode is PlaylistMode.fm

    def _fetch_more_songs(self):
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
        if self._on_finite_eof is not None:
            self._app.playlist.eof_reached.disconnect(self._on_finite_eof)
            self._on_finite_eof = None
        else:
            self._app.playlist.eof_reached.disconnect(self._fetch_more_songs)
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
