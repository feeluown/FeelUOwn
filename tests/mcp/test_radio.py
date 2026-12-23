import asyncio

import pytest

from feeluown import mcpserver
from feeluown.excs import ProviderIOError
from feeluown.library import BriefSongModel, SimpleSearchResult
from feeluown.mcpserver import RadioTrack, radio_apply, radio_get_state
from feeluown.player import FM, Playlist
from feeluown.serializers import serialize


@pytest.fixture
def app(app_mock, library, mocker, song):
    app_mock.library = library
    app_mock.ai = None
    app_mock.playlist = Playlist(app_mock, [song])
    app_mock.playlist._current_song = song
    app_mock.fm = FM(app_mock)
    mocker.patch.object(mcpserver, "get_app", return_value=app_mock)
    return app_mock


@pytest.mark.asyncio
async def test_mixed_program_without_internal_ai(app, song, song2, provider, mocker):
    match = BriefSongModel(
        source="fake", identifier="x", title="Night  Train", artists_name="MOON"
    )
    mocker.patch.object(
        provider, "search", return_value=SimpleSearchResult(q="", songs=[match])
    )
    suggestion = RadioTrack("night train", "Moon", reason="Gentle piano")
    exact = RadioTrack(model=serialize("python", song2))
    idle = radio_get_state()
    assert idle["status"] == "idle"
    result = await radio_apply(
        "start", idle["state_version"],
        [suggestion, RadioTrack("Night Train (Live)", "Moon"), exact, exact],
        title="Midnight",
    )
    assert result["results"] == ["matched", "unmatched", "matched", "duplicate"]
    assert app.playlist.list() == [song, match, song2]
    state = radio_get_state()
    assert state["title"] == "Midnight"
    assert state["upcoming"][0]["reason"] == "Gentle piano"
    assert state["current_song"]["title"] == song.title
    assert state["state_version"] == result["state_version"]
    assert (await radio_apply("stop", state["state_version"]))["ok"]
    assert radio_get_state()["status"] == "ended"
    assert (await radio_apply("restore", radio_get_state()["state_version"]))["ok"]
    assert app.playlist.list() == [song]


@pytest.mark.asyncio
async def test_invalid_and_missing_tracks_do_not_replace_queue(app, song, mocker):
    search = mocker.patch.object(
        app.library, "a_match_song_by_name", side_effect=ProviderIOError()
    )
    version = radio_get_state()["state_version"]
    tracks = [RadioTrack("Missing", "Artist"), RadioTrack(model={})]
    assert (await radio_apply("steer", version, tracks))["code"] == "SESSION_INACTIVE"
    assert (await radio_apply("start", version, []))["code"] == "INVALID_TRACKS"
    assert (await radio_apply("start", version, tracks * 11))["code"] == "INVALID_TRACKS"
    assert (await radio_apply("restore", version))["code"] == "NO_SNAPSHOT"
    search.assert_not_called()
    result = await radio_apply("start", version, tracks)
    assert result["code"] == "NO_MATCHES"
    assert result["results"] == ["unmatched", "unmatched"]
    assert radio_get_state()["state_version"] == version
    assert app.playlist.list() == [song]
    assert not app.fm.is_active


@pytest.mark.asyncio
async def test_concurrent_steer_checks_version_at_commit(
    app, song1, song2, song3, mocker
):
    entered, release = asyncio.Event(), asyncio.Event()

    async def slow(*_):
        entered.set()
        await release.wait()
        return song3

    mocker.patch.object(app.library, "a_match_song_by_name", slow)
    await radio_apply("start", radio_get_state()["state_version"],
                      [RadioTrack(model=serialize("python", song1))])
    version = radio_get_state()["state_version"]
    delayed = asyncio.create_task(
        radio_apply("steer", version, [RadioTrack("Slow", "Artist")])
    )
    await asyncio.wait_for(entered.wait(), 1)
    result = await radio_apply(
        "steer", version, [RadioTrack(model=serialize("python", song2))]
    )
    assert result["ok"]
    release.set()
    assert (await delayed)["code"] == "CONFLICT"
    assert app.fm.candidates.list_candidates() == [song2]


@pytest.mark.asyncio
async def test_search_concurrency_and_order(app, mocker):
    running = peak = 0

    async def search(title, artists_name):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0)
        running -= 1
        return BriefSongModel(source="fake", identifier=title, title=title)

    mocker.patch.object(app.library, "a_match_song_by_name", search)
    tracks = [RadioTrack(f"Song {i}", "Artist") for i in range(10)]
    await radio_apply("start", radio_get_state()["state_version"], tracks)
    assert 1 < peak <= 3
    assert [s.title for s in app.fm.candidates.list_candidates()] == [
        t.title for t in tracks
    ]
