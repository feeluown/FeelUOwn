"""Selection notes and listening history for one externally curated broadcast."""

from collections import deque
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


class RadioSession:
    """The selection notes and listening history of one finite program.

    FM creates a fresh session on start and reuses it when steering. The
    session observes playback through signals only. It never controls FM,
    changes playback or keeps a separate queue. After finish(), clients can
    still read the history without later songs being added to it.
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

    def update(self, tracks, title=None, intent=None):
        if title is not None:
            self.title = title
        if intent is not None:
            self.intent = intent
        self._reasons.update((song_key(song), reason) for song, reason in tracks)

    def reason_for(self, song):
        return self._reasons.get(song_key(song), "")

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
