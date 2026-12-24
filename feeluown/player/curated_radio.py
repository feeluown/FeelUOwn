"""A radio program whose songs are supplied up front."""

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

from feeluown.library import BriefSongModel


def song_key(song: BriefSongModel):
    # Upgrading a brief model during playback changes its class and hash.
    return song.source, song.identifier


@dataclass(frozen=True)
class ListeningEvent:
    kind: str
    song: BriefSongModel
    reason: str
    number: int | None = None


class CuratedRadio:
    """One finite program, including its selection notes and listening history.

    FM creates a new instance on start and reuses it when steering. Each
    selection goes to the playlist in full. There is no queue here to refill
    at EOF. Once finish() detaches the playback listeners, clients can still
    read the program without later playback changing its history.
    """

    def __init__(self, playlist, player):
        self.title = ""
        self.intent = ""
        self.events: deque[ListeningEvent] = deque(maxlen=50)
        self._reasons: dict = {}
        self._played = 0
        self._loading: BriefSongModel | None = None
        self._listeners = [
            (playlist.song_changed_v2, self._song_changed),
            (playlist.song_removed_by_user, self._removed),
            (playlist.song_skipped, self._skipped),
            (playlist.song_play_failed, self._failed),
            (player.media_loaded, self._loaded),
            (player.media_loading_failed, self._loading_failed),
        ]
        for signal, listener in self._listeners:
            signal.connect(listener)

    @property
    def active(self):
        return bool(self._listeners)

    def finish(self):
        for signal, listener in self._listeners:
            signal.disconnect(listener)
        self._listeners.clear()
        self._loading = None

    def update(
        self,
        songs_with_reasons: Iterable[tuple[BriefSongModel, str]],
        *,
        title: str | None = None,
        intent: str | None = None,
    ) -> list[BriefSongModel]:
        """Keep the selection notes and return the songs for the playback queue."""
        if title is not None:
            self.title = title
        if intent is not None:
            self.intent = intent
        songs = []
        for song, reason in songs_with_reasons:
            self._reasons[song_key(song)] = reason
            songs.append(song)
        return songs

    def reason_for(self, song):
        return self._reasons.get(song_key(song), "")

    def feedback_for(self, song, kind):
        """Find an explicit reaction in this program's recent history."""
        return next(
            (e for e in reversed(self.events) if e.song == song and e.kind == kind),
            None,
        )

    def set_feedback(self, song, kind, enabled):
        """Keep feedback local to this program. Undo removes the reaction."""
        if kind not in ("liked", "disliked", "more_like_this"):
            raise ValueError(f"Unknown radio feedback: {kind}")
        event = self.feedback_for(song, kind)
        if enabled and event is None:
            self._record(kind, song)
        elif not enabled and event is not None:
            self.events.remove(event)

    def _record(self, kind, song):
        number = None
        if kind == "played":
            self._played += 1
            number = self._played
        self.events.append(ListeningEvent(kind, song, self.reason_for(song), number))

    def _song_changed(self, song, media):
        # A selection only counts as played once the player loads its media.
        self._loading = song if media is not None else None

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
