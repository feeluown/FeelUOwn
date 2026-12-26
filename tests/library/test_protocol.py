import json

import pytest

from feeluown.library import (
    BriefAlbumModel,
    BriefArtistModel,
    BriefSongModel, SongModel,
    BriefUserModel, UserModel,
    VideoModel,
    CommentSort,
    SupportsSongComments,
    SupportsSongHotComments,
)
from feeluown.library.model_protocol import (
    BriefAlbumProtocol,
    BriefArtistProtocol,
    BriefSongProtocol, SongProtocol,
    BriefUserProtocol, UserProtocol,
    VideoProtocol,
)


def test_protocols():
    values = dict(identifier='0', source='test')

    brief_album = BriefAlbumModel(**values)
    brief_artist = BriefArtistModel(**values)
    brief_song = BriefSongModel(**values)
    brief_user = BriefUserModel(**values)

    song = SongModel(artists=[brief_artist],
                     album=brief_album,
                     title='',
                     duration=0,
                     **values)
    user = UserModel(**values)
    video = VideoModel(title='',
                       artists=[],
                       cover='',
                       duration=0,
                       **values)

    # BriefAlbumProtocol
    assert isinstance(brief_album, BriefAlbumProtocol)

    # BriefArtistprotocol
    assert isinstance(brief_artist, BriefArtistProtocol)

    # BriefSongProtocol
    assert isinstance(brief_song, BriefSongModel)
    assert isinstance(song, BriefSongProtocol)

    # SongProtocol
    assert isinstance(song, SongProtocol)

    # BriefUserProtocol
    assert isinstance(brief_user, BriefUserProtocol)
    assert isinstance(user, BriefUserProtocol)

    # UserProtocol
    assert isinstance(user, UserProtocol)

    # VideoProtocol
    assert isinstance(video, VideoProtocol)


def test_sorted_comment_support_is_independent_of_legacy_hot_comments():
    class LegacyProvider:
        def song_list_hot_comments(self, song):
            return []

    class SortedProvider:
        def song_list_comments(self, song, *, sort="hot", limit=10):
            return []

    legacy = LegacyProvider()
    sorted_provider = SortedProvider()
    assert isinstance(legacy, SupportsSongHotComments)
    assert not isinstance(legacy, SupportsSongComments)
    assert isinstance(sorted_provider, SupportsSongComments)
    assert not isinstance(sorted_provider, SupportsSongHotComments)


@pytest.mark.parametrize("sort", list(CommentSort))
def test_comment_sort_works_with_string_based_provider_adapters(sort):
    endpoints = {"hot": "GetHot", "recommended": "GetRecommended", "latest": "GetNew"}
    assert endpoints[sort] == endpoints[sort.value]
    payload = json.loads(json.dumps({"sort": sort}))
    assert payload["sort"] == sort.value
    assert CommentSort(payload["sort"]) is sort
