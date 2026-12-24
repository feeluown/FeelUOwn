"""Finite, externally curated programs on the player's existing FM queue."""

from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import uuid4

from feeluown.library import BriefSongModel
from feeluown.utils.dispatch import Signal

from .playlist import PlaylistMode

if TYPE_CHECKING:
    from feeluown.app import App


def _key(song):
    # A brief song may be upgraded to a full model during playback.
    return song.source, song.identifier


@dataclass
class _Session:
    title: str = ""
    intent: str = ""
    active: bool = True
    reasons: dict = field(default_factory=dict)
    events: deque = field(default_factory=lambda: deque(maxlen=50))
    played: int = 0


class RadioProgram:
    """Manage one externally curated program independently of the client.

    RadioProgram uses FM's finite mode to play a fixed sequence. FM handles
    station changes and routes the end of the queue here. Playlist holds the
    only copy of the playback queue, so steering replaces its upcoming songs
    in place. The program keeps the intent, selection notes and listening
    history available to the next client, even after playback ends.
    """

    def __init__(self, app: "App"):
        self._app = app
        self._playlist = pl = app.playlist
        self._session: _Session | None = None
        self._loading: BriefSongModel | None = None
        self._revision = uuid4().hex
        self.changed = Signal()

        pl.mode_changed.connect(self._mode_changed)
        pl.cleared.connect(self.discard)
        pl.external_play_requested.connect(self.discard)
        pl.songs_added.connect(self._touch)
        pl.songs_removed.connect(self._touch)
        pl.songs_reordered.connect(self._touch)
        pl.playback_mode_changed.connect(self._touch)
        pl.play_model_handling.connect(self._touch)
        pl.song_changed.connect(self._touch)
        pl.song_changed_v2.connect(self._song_changed)
        pl.song_removed_by_user.connect(self._removed)
        pl.song_skipped.connect(self._skipped)
        pl.song_play_failed.connect(self._failed)
        app.player.media_loaded.connect(self._loaded)
        app.player.media_loading_failed.connect(self._loading_failed)

    @property
    def is_active(self):
        return self._session is not None and self._session.active

    @property
    def state_version(self):
        # next() moves the cursor before media preparation emits song_changed.
        return f"{self._revision}-{self._playlist.current_song_index()}"

    def _touch(self, *_):
        self._revision = uuid4().hex
        if self._session is not None:
            self.changed.emit()

    def _describe(self, song):
        return {
            "title": song.title,
            "artists_name": song.artists_name,
            "duration": song.duration_ms,
            "source": song.source,
            "identifier": song.identifier,
            "reason": self._session.reasons.get(_key(song), "") if self._session else "",
        }

    def get_state(self):
        with self._playlist.queue_transaction():
            return self._read_state()

    def _read_state(self):
        pl = self._playlist
        session = self._session
        index = pl.current_song_index()
        upcoming = pl.list_fm_candidates() if self.is_active else []
        remaining = len(pl) - (0 if index is None else index + 1)
        status = "idle"
        if session is not None:
            status = "active" if session.active else "ended"
        return {
            "state_version": self.state_version,
            "status": status,
            "current_song": self._describe(pl.current_song) if pl.current_song else None,
            "queue_remaining": remaining if session is None else len(upcoming),
            "title": session.title if session else "",
            "intent": session.intent if session else "",
            "upcoming": [self._describe(song) for song in upcoming],
            "events": list(session.events) if session else [],
        }

    def check(self, action, expected_version):
        if action in ("steer", "stop") and not self.is_active:
            return "SESSION_INACTIVE"
        if expected_version != self.state_version:
            return "CONFLICT"
        return None

    def apply(self, action, expected_version, tracks=(), title=None, intent=None):
        """Commit already resolved (song, reason) pairs without yielding."""
        with self._playlist.queue_transaction():
            error = self.check(action, expected_version)
            if error:
                return {"ok": False, "code": error}
            if action != "stop":
                return self._program(action, tracks, title, intent)
            self.stop()
            return {"ok": True, "state_version": self.state_version}

    def _program(self, action, tracks, title, intent):
        pl = self._playlist
        # Entering FM from shuffle switches back to the original order.
        songs = pl.list_unshuffled()
        start = songs.index(pl.current_song) + 1 if pl.current_song is not None else 0
        seen = {_key(song) for song in songs[:start]}
        accepted = []
        results = []
        for song, reason in tracks:
            if song is None:
                results.append("unmatched")
            elif _key(song) in seen:
                results.append("duplicate")
            else:
                seen.add(_key(song))
                accepted.append((song, reason))
                results.append("matched")
        if not accepted:
            return {"ok": False, "code": "NO_MATCHES", "results": results}

        if action == "start":
            self._app.fm.activate_finite(on_eof=self._on_eof)
            self._session = _Session()
        session = self._session
        assert session is not None
        if title is not None:
            session.title = title
        if intent is not None:
            session.intent = intent
        session.reasons.update({_key(s): reason for s, reason in accepted})
        pl.replace_fm_candidates([s for s, _ in accepted])
        if pl.current_song is None:
            pl.next()
            self._app.player.resume()
        return {"ok": True, "results": results, "state_version": self.state_version}

    def _on_eof(self):
        # EOF can arrive on the MPV thread while the playlist lock is held.
        self._app.task_mgr.loop.call_soon_threadsafe(
            self.apply, "stop", self.state_version
        )

    def stop(self):
        if self._session is None or not self._session.active:
            return
        # Mark the session as ended before leaving FM so its history survives.
        self._session.active = False
        self._loading = None
        self._playlist.cancel_pending_playback()
        self._app.fm.deactivate()
        self._playlist.set_current_song_none()

    def _detach(self):
        self._session = self._loading = None
        self.changed.emit()

    def discard(self):
        """An explicit change of queue or station supersedes the program."""
        if self.is_active:
            self._app.fm.deactivate()
        elif self._session is not None:
            self._detach()

    def _mode_changed(self, mode):
        if self._session and (mode is PlaylistMode.fm or self.is_active):
            self._detach()
        self._touch()

    def _song_changed(self, song, media):
        if self.is_active:
            self._loading = song if media is not None else None
        elif self._session is not None and song is not None:
            self._detach()

    def _record(self, event, song):
        session = self._session
        if session is None or not session.active:
            return
        item = {"type": event, "song": self._describe(song)}
        if event == "played":
            session.played += 1
            item["number"] = session.played
        session.events.append(item)

    def _loaded(self):
        if self._loading is not None:
            self._record("played", self._loading)
            self._loading = None

    def _loading_failed(self):
        if self._loading is not None:
            self._failed(self._loading)
            self._loading = None

    def _failed(self, song):
        self._record("play_failed", song)

    def _removed(self, song):
        self._record("removed", song)

    def _skipped(self, song):
        self._record("skipped", song)
