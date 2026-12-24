import asyncio
import inspect
import logging
from typing import TYPE_CHECKING
from uuid import uuid4

from feeluown.excs import ProviderIOError
from feeluown.i18n import t
from feeluown.utils.dispatch import Signal

from .curated_radio import CuratedRadio
from .fm_candidates import FMCandidateManager
from .playlist import PlaylistMode

if TYPE_CHECKING:
    from feeluown.app import App

logger = logging.getLogger(__name__)


class FM:
    """FeelUOwn's radio controller, historically exposed to plugins as app.fm.

    Continuous stations such as SimilarSongRadio pass a fetch callback to
    activate(). CuratedRadio supplies its songs up front via start_curated().
    FM switches stations and handles the end of the queue. Both kinds of
    station can replace their upcoming songs through fm.candidates, with
    Playlist owning the only queue.
    """

    def __init__(self, app: "App"):
        self._app = app
        self._playlist = pl = app.playlist
        self._fetch_task: asyncio.Future | None = None
        self._fetch_songs_task_name = "fm-fetch-songs"
        self._fetch_songs_func = None
        self._minimum_per_fetch = 3
        self.candidates = FMCandidateManager(app)

        self._curated_radio: CuratedRadio | None = None
        self.curated_radio_changed = Signal()
        # A client can start a program from an ordinary queue. Its version
        # must already reflect any changes made while matching songs.
        self._revision = uuid4().hex
        pl.mode_changed.connect(self._on_playlist_mode_changed)
        pl.eof_reached.connect(self._on_playlist_eof_reached)
        pl.cleared.connect(self._discard_curated_radio)
        pl.external_play_requested.connect(self._discard_curated_radio)
        pl.songs_added.connect(self._queue_changed)
        pl.songs_removed.connect(self._queue_changed)
        pl.songs_reordered.connect(self._on_songs_reordered)
        pl.playback_mode_changed.connect(self._queue_changed)
        pl.play_model_handling.connect(self._queue_changed)
        pl.song_changed.connect(self._on_song_changed)

    @property
    def is_active(self):
        """Whether any radio station is active, including provider radio."""
        return self._playlist.mode is PlaylistMode.fm

    @property
    def curated_radio(self) -> CuratedRadio | None:
        """Current or just-ended curated program, absent for continuous radio."""
        return self._curated_radio

    @property
    def _has_active_curated_radio(self) -> bool:
        return self._curated_radio is not None and self._curated_radio.active

    @property
    def state_version(self):
        # next() moves the cursor before media preparation emits song_changed.
        return f"{self._revision}-{self._playlist.current_song_index()}"

    def _queue_changed(self, *_):
        self._revision = uuid4().hex
        if self._curated_radio is not None:
            self.curated_radio_changed.emit()

    def activate(self, fetch_songs_func, reset=True):
        """Start a continuous station that fetches songs on demand.

        :param fetch_songs_func: A sync or async callable taking the minimum
            song count. Raise ProviderIOError if the provider request fails.
        :param reset: Clear the playlist and play the next song.

        .. versionadded:: 3.7.11
           The *reset* parameter.
        """
        if self._has_active_curated_radio:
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

    def start_curated(self, tracks, *, title=None, intent=None):
        """Start a finite program from resolved (song, reason) pairs.

        Keep the current song playing. Each start begins a new listening history.
        """
        with self._playlist.queue_transaction():
            if self.is_active:
                self.deactivate()
            self._playlist.mode = PlaylistMode.fm
            self._curated_radio = CuratedRadio(self._playlist, self._app.player)
            self._set_curated_tracks(tracks, title, intent)

    def steer_curated(self, tracks, *, title=None, intent=None):
        """Replace the unplayed part of the current program."""
        with self._playlist.queue_transaction():
            if not self._has_active_curated_radio:
                raise RuntimeError("No active curated radio")
            self._set_curated_tracks(tracks, title, intent)

    def _set_curated_tracks(self, tracks, title, intent):
        assert self._curated_radio is not None
        songs = self._curated_radio.update(tracks, title=title, intent=intent)
        self.candidates.replace(songs)
        if self._playlist.current_song is None:
            self._playlist.next()
            self._app.player.resume()

    def stop_curated(self):
        """End the program and retain its listening history for later queries."""
        with self._playlist.queue_transaction():
            radio = self._curated_radio
            if radio is None or not radio.active:
                return
            radio.finish()
            self._playlist.cancel_pending_playback()
            self.deactivate()
            self._playlist.set_current_song_none()

    def deactivate(self):
        """Leave radio mode without interrupting the current song."""
        if self._curated_radio is not None and self.candidates.list_candidates():
            self.candidates.replace([])
        self._playlist.mode = PlaylistMode.normal

    def _discard_curated_radio(self):
        if self._curated_radio is None:
            return
        if self._curated_radio.active:
            self.deactivate()
        else:
            self._curated_radio = None
            self.curated_radio_changed.emit()

    def _on_playlist_mode_changed(self, mode):
        # Only an explicit stop or natural end keeps a program readable.
        radio = self._curated_radio
        if radio is not None and (mode is PlaylistMode.fm or radio.active):
            radio.finish()
            self._curated_radio = None
            self.curated_radio_changed.emit()
        self._queue_changed()
        if mode is PlaylistMode.fm:
            return
        self._fetch_songs_func = None
        self._cancel_pending_fetch()
        logger.info("FM mode deactivated")

    def _on_playlist_eof_reached(self):
        if self._fetch_songs_func is not None:
            self._fetch_more_songs()
        elif self._has_active_curated_radio:
            # MPV can signal EOF on its thread while the queue lock is held.
            self._app.task_mgr.loop.call_soon_threadsafe(
                self._finish_if_current, self.state_version
            )

    def _finish_if_current(self, version):
        with self._playlist.queue_transaction():
            if version == self.state_version:
                self.stop_curated()

    def _on_song_changed(self, song):
        radio = self._curated_radio
        if song is not None and radio is not None and not radio.active:
            self._discard_curated_radio()
        self._queue_changed()

    def _on_songs_reordered(self, *_):
        # Replacing candidates keeps FM active. A fetch for the previous
        # queue must not advance the new one or end the station.
        self._cancel_pending_fetch()
        self._queue_changed()

    def _cancel_pending_fetch(self):
        if self._fetch_task is not None:
            self._fetch_task = None
            self._app.task_mgr.get_or_create(self._fetch_songs_task_name).cancel()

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
        if len(songs) < self._minimum_per_fetch:
            logger.info(t("track-radio-not-enough", locale="en-US"))
            self._app.show_msg(t("track-radio-not-enough"))
            self.deactivate()
            return
        for song in songs:
            self._playlist.fm_add(song)
        self._playlist.next()

    def _on_songs_fetched(self, future):
        with self._playlist.queue_transaction():
            # The fetch may have completed just before a station or queue change.
            if future is not self._fetch_task:
                return
            try:
                songs = future.result()
            except asyncio.CancelledError:
                return
            except ProviderIOError:
                logger.exception("fm-fetch-songs io error")
            else:
                self._feed_playlist(songs)
            finally:
                # Feeding the queue can synchronously trigger another EOF.
                if future is self._fetch_task:
                    self._fetch_task = None
