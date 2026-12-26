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

    Both entry points use PlaylistMode.fm and share the same playback queue.
    Choose the entry point by what should happen when the queue runs out.

    * activate() preserves the callback API used by plugins and SimilarSongRadio.
      FM asks for another batch and warns if the station supplies too few songs.
    * start_curated() takes the whole program up front. Reaching the end is
      normal, so FM calls stop_curated() and keeps the listening history.

    Either kind of station can replace upcoming songs via fm.candidates.replace()
    without changing how FM handles the end of the queue.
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
        self._feedback_revision = 0
        pl.mode_changed.connect(self._on_playlist_mode_changed)
        pl.eof_reached.connect(self._on_playlist_eof_reached)
        pl.cleared.connect(self._discard_curated_radio)
        pl.songs_added.connect(self._queue_changed)
        pl.songs_removed.connect(self._queue_changed)
        pl.songs_reordered.connect(self._on_songs_reordered)
        pl.playback_mode_changed.connect(self._queue_changed)
        pl.play_model_handling.connect(self._on_play_model_handling)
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
        # New feedback invalidates an assistant's pending selection, but must
        # not invalidate a pending EOF for the same song and queue.
        return f"{self._queue_version}-{self._feedback_revision}"

    @property
    def _queue_version(self):
        # next() moves the cursor before media preparation emits song_changed.
        return f"{self._revision}-{self._playlist.current_song_index()}"

    def _queue_changed(self, *_):
        self._revision = uuid4().hex
        if self._curated_radio is not None:
            self.curated_radio_changed.emit()

    def activate(self, fetch_songs_func, reset=True):
        """Start a continuous station that fetches songs on demand.

        A curated program is replaced automatically. If a continuous station
        is already active, this call has no effect. Call deactivate() first
        to switch between continuous stations.

        :param fetch_songs_func: A sync or async callable taking the minimum
            song count. Raise ProviderIOError if the provider request fails.
        :param reset: Clear the queue and request the first batch immediately.
            If False, wait for the next end-of-queue signal before fetching.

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

    def start_curated(self, songs_with_reasons, *, title=None, intent=None):
        """Start a finite program from resolved (song, reason) pairs.

        Replace any active station and its upcoming songs. Keep the current
        song playing, or start playback if no song is selected. Each start
        creates a new CuratedRadio with a fresh listening history.
        """
        with self._playlist.queue_transaction():
            if self.is_active:
                self.deactivate()
            self._playlist.mode = PlaylistMode.fm
            self._curated_radio = CuratedRadio(self._playlist, self._app.player)
            self._set_curated_songs(songs_with_reasons, title, intent)

    def steer_curated(self, songs_with_reasons, *, title=None, intent=None):
        """Replace upcoming songs and keep the current program's listening history."""
        with self._playlist.queue_transaction():
            if not self._has_active_curated_radio:
                raise RuntimeError("No active curated radio")
            self._set_curated_songs(songs_with_reasons, title, intent)

    def give_curated_feedback(self, radio, song, kind, enabled=True):
        """Apply feedback only to the program and song the listener saw."""
        with self._playlist.queue_transaction():
            if (
                radio is not self._curated_radio or not self._has_active_curated_radio
                or song is None or song != self._playlist.current_song
            ):
                return
            radio.set_feedback(song, kind, enabled)
            self._feedback_revision += 1
            if kind == "disliked" and enabled:
                self._playlist.advance()
            self.curated_radio_changed.emit()

    def _set_curated_songs(self, songs_with_reasons, title, intent):
        assert self._curated_radio is not None
        songs = self._curated_radio.update(
            songs_with_reasons, title=title, intent=intent
        )
        self.candidates.replace(songs)
        if self._playlist.current_song is None:
            self._playlist.next()
            self._app.player.resume()

    def stop_curated(self):
        """Stop playback, drop the remaining songs and retain the program history.

        Both an explicit stop and natural completion take this path.
        Continuous stations are unaffected.
        """
        with self._playlist.queue_transaction():
            radio = self._curated_radio
            if radio is None or not radio.active:
                return
            radio.finish()
            self._playlist.cancel_pending_playback()
            self.deactivate()
            self._playlist.set_current_song_none()

    def deactivate(self):
        """Leave either kind of radio without interrupting the current song.

        Continuous stations keep their queued songs. Leaving an active curated
        program discards its upcoming songs and history. Use stop_curated()
        to stop playback and keep the program available for later queries.
        """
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
        # stop_curated() calls finish() before leaving FM. Keep that finished
        # program readable in normal mode until another station or song takes over.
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
                self._finish_if_current, self._queue_version
            )

    def _finish_if_current(self, version):
        with self._playlist.queue_transaction():
            if version == self._queue_version:
                self.stop_curated()

    def _on_play_model_handling(self, model):
        if self._curated_radio is not None and model not in self._playlist.list():
            self._discard_curated_radio()
        # Even a request for a queued song invalidates pending program changes
        # before the model upgrade can yield control.
        self._queue_changed()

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
