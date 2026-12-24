import asyncio
import inspect
import logging
from typing import TYPE_CHECKING
from uuid import uuid4

from feeluown.excs import ProviderIOError
from feeluown.i18n import t
from feeluown.utils.dispatch import Signal

from .fm_candidates import FMCandidateManager
from .playlist import PlaylistMode
from .radio_session import RadioSession

if TYPE_CHECKING:
    from feeluown.app import App

logger = logging.getLogger(__name__)


class FM:
    """FeelUOwn's radio controller, historically exposed to plugins as app.fm.

    FM owns station changes and the end-of-queue policy. Continuous stations
    use activate() to fetch more songs on demand. An externally curated
    program uses start_session() and stops at the end. RadioSession holds
    that program's context and history. Playlist owns the queue in both cases.
    """

    def __init__(self, app: "App"):
        self._app = app
        self._playlist = pl = app.playlist
        self._fetch_task: asyncio.Future | None = None
        self._fetch_songs_task_name = "fm-fetch-songs"
        self._fetch_songs_func = None
        self._minimum_per_fetch = 3
        self.candidates = FMCandidateManager(app)

        self._session: RadioSession | None = None
        self.session_changed = Signal()
        # A client can start a session from an ordinary queue. Its version
        # must already reflect any changes made while matching songs.
        self._revision = uuid4().hex
        pl.mode_changed.connect(self._on_playlist_mode_changed)
        pl.eof_reached.connect(self._on_playlist_eof_reached)
        pl.cleared.connect(self._discard_session)
        pl.external_play_requested.connect(self._discard_session)
        pl.songs_added.connect(self._queue_changed)
        pl.songs_removed.connect(self._queue_changed)
        pl.songs_reordered.connect(self._queue_changed)
        pl.playback_mode_changed.connect(self._queue_changed)
        pl.play_model_handling.connect(self._queue_changed)
        pl.song_changed.connect(self._on_song_changed)

    @property
    def is_active(self):
        """Whether any radio station is active, including provider radio."""
        return self._playlist.mode is PlaylistMode.fm

    @property
    def session(self) -> RadioSession | None:
        """Current or just-ended curated program, absent for continuous radio."""
        return self._session

    @property
    def can_steer(self):
        """Only a running, externally curated session accepts a new track list."""
        return self._session is not None and self._session.active

    @property
    def state_version(self):
        # next() moves the cursor before media preparation emits song_changed.
        return f"{self._revision}-{self._playlist.current_song_index()}"

    def _queue_changed(self, *_):
        self._revision = uuid4().hex
        if self._session is not None:
            self.session_changed.emit()

    def activate(self, fetch_songs_func, reset=True):
        """Start a continuous station that fetches songs on demand.

        :param fetch_songs_func: A sync or async callable taking the minimum
            song count. Raise ProviderIOError if the provider request fails.
        :param reset: Clear the playlist and play the next song.

        .. versionadded:: 3.7.11
           The *reset* parameter.
        """
        if self.can_steer:
            self.deactivate()
        if self.is_active:
            logger.warning("FM already activated")
            return
        self._fetch_songs_func = fetch_songs_func
        self._playlist.mode = PlaylistMode.fm
        if reset:
            self._playlist.clear()
            self._playlist.next()
            self._app.player.resume()
        logger.info("FM mode activated")

    def start_session(self, tracks, *, title=None, intent=None):
        """Start a finite program from resolved (song, reason) pairs.

        Keep the current song playing. Starting again replaces the session,
        including its listening history.
        """
        with self._playlist.queue_transaction():
            if self.is_active:
                self.deactivate()
            self._playlist.mode = PlaylistMode.fm
            self._session = RadioSession(self._playlist, self._app.player)
            self._set_tracks(tracks, title, intent)

    def steer_session(self, tracks, *, title=None, intent=None):
        """Replace the unplayed part of the current program."""
        with self._playlist.queue_transaction():
            if not self.can_steer:
                raise RuntimeError("No active radio session")
            self._set_tracks(tracks, title, intent)

    def _set_tracks(self, tracks, title, intent):
        assert self._session is not None
        self._session.update(tracks, title, intent)
        self._playlist.replace_fm_candidates([song for song, _ in tracks])
        if self._playlist.current_song is None:
            self._playlist.next()
            self._app.player.resume()

    def stop_session(self):
        """Stop curated playback and retain the session for later queries."""
        with self._playlist.queue_transaction():
            if self._session is None or not self._session.active:
                return
            self._session.finish()
            self._playlist.cancel_pending_playback()
            self.deactivate()
            self._playlist.set_current_song_none()

    def deactivate(self):
        """Leave radio mode without interrupting the current song."""
        if self._session is not None and self._playlist.list_fm_candidates():
            self._playlist.replace_fm_candidates([])
        self._playlist.mode = PlaylistMode.normal

    def _discard_session(self):
        if self._session is None:
            return
        if self.can_steer:
            self.deactivate()
        else:
            self._session = None
            self.session_changed.emit()

    def _on_playlist_mode_changed(self, mode):
        # Only an explicit stop or natural end keeps the session readable.
        if self._session is not None and (mode is PlaylistMode.fm or self.can_steer):
            self._session.finish()
            self._session = None
            self.session_changed.emit()
        self._queue_changed()
        if mode is PlaylistMode.fm:
            return
        self._fetch_songs_func = None
        if self._fetch_task is not None:
            self._fetch_task.cancel()
            self._fetch_task = None
        logger.info("FM mode deactivated")

    def _on_playlist_eof_reached(self):
        if self.can_steer:
            # MPV can signal EOF on its thread while the queue lock is held.
            self._app.task_mgr.loop.call_soon_threadsafe(
                self._finish_if_current, self.state_version
            )
        elif self._fetch_songs_func is not None:
            self._fetch_more_songs()

    def _finish_if_current(self, version):
        with self._playlist.queue_transaction():
            if version == self.state_version:
                self.stop_session()

    def _on_song_changed(self, song):
        if song is not None and self._session is not None and not self._session.active:
            self._discard_session()
        self._queue_changed()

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
