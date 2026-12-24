from unittest.mock import Mock

from feeluown.library import SupportsSongSimilar
from feeluown.player import SongRadio, SongsRadio
from feeluown.player.radio import SimilarSongRadio


def test_similar_song_radio_skips_removed_seeds(app_mock, song, song1, song2):
    provider = Mock(spec=SupportsSongSimilar)
    provider.song_list_similar.return_value = [song, song2]
    app_mock.library.get.return_value = provider
    app_mock.playlist.list.return_value = [song1]

    source = SimilarSongRadio(app_mock, [song, song1])
    assert source.fetch_songs_func(1) == [song2]
    provider.song_list_similar.assert_called_once_with(song1)


def test_single_and_multiple_song_radio_sources(app_mock, song, song1, song2):
    provider = Mock(spec=SupportsSongSimilar)
    provider.song_list_similar.return_value = [song1, song2]
    app_mock.library.get.return_value = provider
    app_mock.playlist.list.return_value = [song, song1]

    single = SongRadio.create(app_mock, song)
    multiple = SongsRadio(app_mock, [song, song1])
    assert single.fetch_songs_func(1) == [song1, song2]
    assert multiple.fetch_songs_func(1) == [song2]
