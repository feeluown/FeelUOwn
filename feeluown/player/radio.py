from collections import deque
from typing import TYPE_CHECKING, List

from feeluown.library import SupportsSongSimilar, BriefSongModel

if TYPE_CHECKING:
    from feeluown.app import App


class SimilarSongRadio:
    """Find recommendations by following providers' similar-song links.

    Each instance keeps the seeds and recommendations for one station.
    SongRadio and SongsRadio use this implementation to supply batches to
    FM on demand. Editing the queue can remove seeds. Newly inserted songs
    do not automatically become seeds.
    """

    def __init__(self, app: 'App', songs: List[BriefSongModel]):
        self._app = app
        self._stack = deque(songs)
        # Providers may recommend A from B after recommending B from A.
        self._songs_set = set(songs)

    def fetch_songs_func(self, number: int) -> List[BriefSongModel]:
        """Fetch similar songs for FM, skipping seeds removed from the queue."""

        valid_songs: List[BriefSongModel] = []

        while len(valid_songs) < number:
            if not self._stack:
                break
            song = self._stack.popleft()
            if song not in self._app.playlist.list():
                continue
            provider = self._app.library.get(song.source)
            if not isinstance(provider, SupportsSongSimilar):
                continue
            songs = provider.song_list_similar(song)
            for song in songs:
                if song not in self._songs_set:
                    valid_songs.append(song)

        # TODO: sort the songs by similarity
        for song in valid_songs:
            self._stack.append(song)
            self._songs_set.add(song)
        return valid_songs


class SongRadio:
    """Recommend songs from a single seed song."""

    def __init__(self, app: 'App', song):
        self._app = app
        self.root_song = song
        self._radio = SimilarSongRadio(app, [song])

    @classmethod
    def create(cls, app, song):
        provider = app.library.get(song.source)
        if provider is not None and isinstance(provider, SupportsSongSimilar):
            return cls(app, song)
        raise ValueError('the provider must support list similar song')

    def fetch_songs_func(self, number):
        return self._radio.fetch_songs_func(number)


class SongsRadio:
    """Recommend songs from multiple seed songs."""

    def __init__(self, app: 'App', songs: List[BriefSongModel]):
        self._app = app
        self._radio = SimilarSongRadio(self._app, songs)

    def fetch_songs_func(self, number):
        return self._radio.fetch_songs_func(number)
